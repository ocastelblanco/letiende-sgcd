#!/usr/bin/env bash
# Despliega a producción los workflows de n8n-workflows/ (PUT por la API + reactivación).
# Los 5 originales ya existen en producción (nunca se borra nada). Los nuevos (subworkflows 10, 11, 12, 13, 40, 41, 42, 20, 21, 22, 30, 31 y 32 y el router 00) se crean
# en orden la primera vez; su ID de producción queda en n8n-workflows/id-map.json y scripts/lib/remap-ids.py sustituye
# en cada Execute Workflow el ID de dev por el de producción (falla si queda alguno). El 21 (cron) se despliega inactivo.
#
# Uso:
#   bash scripts/deploy-workflows.sh            simulación: compara y valida, no modifica nada
#   bash scripts/deploy-workflows.sh --apply    despliega
#   ... --apply --solo-nuevos                   despliega solo los workflows nuevos y no vuelve a escribir los originales
#   ... --apply --retirar-viejos                además desactiva WF01 y WF03 (Telegram Trigger propio), para que el router conserve el webhook
#
# Condiciones (si alguna falla, aborta antes de tocar nada):
#   - hay un respaldo de menos de 1 hora, con sumas SHA-256 correctas (bash scripts/backup.sh --verify)
#   - cada JSON es válido y trae name, nodes, connections y settings
#   - ningún JSON lleva campos de solo lectura (active, tags, staticData, meta, pinData...)
# WF03 se despliega al final: al activarse, su Telegram Trigger se queda con el webhook del bot
# (hoy apunta a WF03; ADR-012 lo resolverá con un router único). El script avisa si la URL cambia.
# No revierte solo: el retroceso es restaurar el respaldo o reimportar los JSON anteriores.
# Los secretos se leen de credentials.env; nunca se pasan como argumento.
# Con `sh script.sh` (en macOS, bash en modo POSIX) fallan construcciones de bash: relanzar con bash
if [ -z "${BASH_VERSION:-}" ] || shopt -oq posix; then exec /usr/bin/env bash "$0" "$@"; fi
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
set -a
# shellcheck disable=SC1091
source credentials.env
set +a
TMP_WF="$(mktemp)"
trap 'rm -f "$TMP_WF"' EXIT

MODE="dry-run"
SOLO_NUEVOS=0
RETIRAR=0
for arg in "$@"; do
  case "$arg" in
    --apply) MODE="apply" ;;
    --solo-nuevos) SOLO_NUEVOS=1 ;;
    --retirar-viejos) RETIRAR=1 ;;
    *) echo "uso: $0 [--apply] [--solo-nuevos] [--retirar-viejos]" >&2; exit 1 ;;
  esac
done

API="https://n8n.letiende.co/api/v1"
BACKUP_MAX_AGE_S=3600
# archivo:id de producción (inmutables, ver CLAUDE.md). WF03 va al final a propósito.
WORKFLOWS="05-metricas:RxayCUeh3qCY2JIY"
# Flujos viejos con Telegram Trigger propio: ya no se despliegan. Un Telegram Trigger activo vuelve a registrar su webhook cada vez que n8n
# arranca y le quita el bot al router (ADR-012); --retirar-viejos los desactiva. WF04 también: su cron tomaba las piezas aprobadas,
# las pasaba a publishing y fallaba al armar el paquete (2026-11-04); la publicación vuelve en la Fase 5
# WF02 se retiró el 2026-12-07 (auditoría OWASP): su webhook sgcd-generacion no tenía autenticación y WF20/WF11 ya hacen su trabajo
RETIRADOS="01-ingesta:ZE5IjN2YzTX15Qm4 02-generacion:lF8QngxsBPpgta2G 03-revision:unOTijMfyurxMcB1 04-publicacion:4z8wU9qrV4rw5NC2"
# archivos nuevos, en orden de dependencia (los subworkflows antes que quien los llama); NO_ACTIVAR se crea y se deja inactivo
NEW_WORKFLOWS="10-extraer-visual 11-redactar-captions 12-validar-captions 13-preparar-imagen 40-publicar-instagram 41-reintentar-publicaciones 42-comprobar-acceso-instagram 32-enviar-revision 20-procesar-pieza 21-reintentar-pendientes 22-revisar-plazos 30-recibir-pieza 31-atender-revision 00-router-telegram"
NO_ACTIVAR=""
EXISTENTES="$WORKFLOWS"
READONLY="active tags staticData meta pinData versionId activeVersionId triggerCount shared isArchived description id"

fail() { echo "✗ $*" >&2; exit 1; }
api() { curl -sf -H "X-N8N-API-KEY: $N8N_API_KEY" -H "Content-Type: application/json" "$@"; }
webhook_url() {
  curl -s "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/getWebhookInfo" \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["result"].get("url",""))'
}
# nodos y estado activo de un workflow vivo: "N activo|inactivo"
live_state() {
  api "$API/workflows/$1" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["nodes"]), "activo" if d["active"] else "inactivo")'
}

# ID de producción de un workflow nuevo según id-map.json ("" si aún no existe)
prod_id() { python3 -c "import json,sys; print(json.load(open('n8n-workflows/id-map.json'))['prod'].get(sys.argv[1]) or '')" "$1"; }
save_prod_id() {
  python3 - "$1" "$2" <<'PY'
import json, sys
p = 'n8n-workflows/id-map.json'
m = json.load(open(p)); m['prod'][sys.argv[1]] = sys.argv[2]
open(p, 'w').write(json.dumps(m, ensure_ascii=False, indent=2) + '\n')
PY
}
node_count() { python3 -c "import json; print(len(json.load(open('n8n-workflows/$1.json'))['nodes']))"; }
inactive_wanted() { case " $NO_ACTIVAR " in *" $1 "*) return 0;; *) return 1;; esac; }

echo "→ [1/4] Condiciones previas"
LAST_BACKUP="$(find backups -mindepth 1 -maxdepth 1 -type d | sort | tail -n 1)"
[ -n "$LAST_BACKUP" ] || fail "no hay respaldos: ejecuta bash scripts/backup.sh --verify"
BACKUP_AGE=$(( $(date +%s) - $(stat -f %m "$LAST_BACKUP/SHA256SUMS" 2>/dev/null || stat -c %Y "$LAST_BACKUP/SHA256SUMS") ))
[ "$BACKUP_AGE" -le "$BACKUP_MAX_AGE_S" ] || fail "el último respaldo ($LAST_BACKUP) tiene $((BACKUP_AGE / 60)) min; el máximo es $((BACKUP_MAX_AGE_S / 60))"
( cd "$LAST_BACKUP" && shasum -a 256 -c SHA256SUMS --quiet ) || fail "sumas de verificación del respaldo incorrectas"
echo "   respaldo: $LAST_BACKUP ($((BACKUP_AGE / 60)) min, sumas OK)"
for pair in $WORKFLOWS $(for f in $NEW_WORKFLOWS; do echo "$f:"; done); do
  f="n8n-workflows/${pair%%:*}.json"
  python3 - "$f" "$READONLY" <<'PY' || fail "$f no es un workflow desplegable"
import json, sys
w = json.load(open(sys.argv[1]))
missing = [k for k in ("name", "nodes", "connections", "settings") if k not in w]
bad = [k for k in sys.argv[2].split() if k in w]
if missing or bad:
    sys.exit(f"faltan {missing}, sobran {bad}")
PY
done
for f in $NEW_WORKFLOWS; do
  echo "   $f: $(python3 scripts/lib/remap-ids.py "n8n-workflows/$f.json" --check)" || fail "$f conserva IDs de dev"
done
# Un workflow que usa una credencial de n8n que aún no existe en producción no se despliega (WF40: python3 scripts/instagram-credencial.py prod)
for f in $NEW_WORKFLOWS; do
  remapeado="$(python3 scripts/lib/remap-ids.py "n8n-workflows/$f.json")" || fail "$f conserva IDs de dev"
  case "$remapeado" in *PENDIENTE:credencial-*) fail "$f usa una credencial que no existe en producción: python3 scripts/instagram-credencial.py prod" ;; esac
done
echo "   JSON válidos y sin campos de solo lectura"

echo "→ [2/4] Estado actual en producción"
HOOK_BEFORE="$(webhook_url)"
echo "   webhook de Telegram: ${HOOK_BEFORE##*/webhook/}"
for pair in $WORKFLOWS; do
  f="${pair%%:*}"; id="${pair##*:}"
  nodes_file="$(python3 -c "import json; print(len(json.load(open('n8n-workflows/$f.json'))['nodes']))")"
  echo "   $f: vivo $(live_state "$id") | archivo $nodes_file nodos"
done

for pair in $RETIRADOS; do
  echo "   ${pair%%:*}: vivo $(live_state "${pair##*:}") | retirado$([ "$RETIRAR" -eq 1 ] && echo " (se desactivará)" || echo " (usa --retirar-viejos para desactivarlo)")"
done
for f in $NEW_WORKFLOWS; do
  id="$(prod_id "$f")"
  if [ -z "$id" ]; then echo "   $f: no existe en producción (se creará) | archivo $(node_count "$f") nodos"
  else echo "   $f: vivo $(live_state "$id") | archivo $(node_count "$f") nodos"; fi
done

[ "$SOLO_NUEVOS" -eq 0 ] || EXISTENTES=""

if [ "$MODE" = "dry-run" ]; then
  echo "✓ Simulación completa. Nada se modificó."
  echo "  Para desplegar: bash scripts/deploy-workflows.sh --apply"
  exit 0
fi

echo "→ [3/4] Desplegar"
for f in $NEW_WORKFLOWS; do
  id="$(prod_id "$f")"
  # los IDs de los subworkflows ya creados están en id-map.json: se vuelve a remapear en cada vuelta
  python3 scripts/lib/remap-ids.py "n8n-workflows/$f.json" > "$TMP_WF" || fail "$f conserva IDs de dev"
  if ! python3 -c "import sys; sys.exit('PENDIENTE:' in open('$TMP_WF').read())"; then fail "$f referencia un subworkflow que aún no existe"; fi
  if [ -z "$id" ]; then
    id="$(api -X POST "$API/workflows" -d @"$TMP_WF" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')" || fail "no se pudo crear $f"
    save_prod_id "$f" "$id"
    echo "   $f creado ($id)"
  else
    api -X PUT "$API/workflows/$id" -d @"$TMP_WF" -o /dev/null || fail "PUT de $f falló"
  fi
  if inactive_wanted "$f"; then echo "   $f ✓ (queda inactivo)"
  else api -X POST "$API/workflows/$id/activate" -o /dev/null || fail "no se pudo activar $f"; echo "   $f ✓"; fi
done
for pair in $EXISTENTES; do
  f="${pair%%:*}"; id="${pair##*:}"
  api -X PUT "$API/workflows/$id" -d @"n8n-workflows/$f.json" -o /dev/null || fail "PUT de $f falló (los siguientes no se tocaron)"
  api -X POST "$API/workflows/$id/activate" -o /dev/null || fail "no se pudo activar $f"
  echo "   $f ✓"
done

if [ "$RETIRAR" -eq 1 ]; then
  for pair in $RETIRADOS; do
    f="${pair%%:*}"; id="${pair##*:}"
    api -X POST "$API/workflows/$id/deactivate" -o /dev/null || fail "no se pudo desactivar $f"
    echo "   $f desactivado"
  done
fi

echo "→ [4/4] Comprobaciones posteriores"
PROBLEMS=0
if [ "$RETIRAR" -eq 1 ]; then
  for pair in $RETIRADOS; do
    f="${pair%%:*}"; id="${pair##*:}"; got="$(live_state "$id")"
    case "$got" in *inactivo) echo "   $f: $got" ;; *) echo "   ⚠ $f sigue activo" >&2; PROBLEMS=1 ;; esac
  done
fi
for f in $NEW_WORKFLOWS; do
  id="$(prod_id "$f")"
  inactive_wanted "$f" && estado=inactivo || estado=activo
  want="$(node_count "$f") $estado"; got="$(live_state "$id")"
  [ "$got" = "$want" ] && echo "   $f: $got" || { echo "   ⚠ $f: esperaba '$want', hay '$got'" >&2; PROBLEMS=1; }
done
for pair in $EXISTENTES; do
  f="${pair%%:*}"; id="${pair##*:}"
  want="$(python3 -c "import json; print(len(json.load(open('n8n-workflows/$f.json'))['nodes']))") activo"
  got="$(live_state "$id")"
  [ "$got" = "$want" ] && echo "   $f: $got" || { echo "   ⚠ $f: esperaba '$want', hay '$got'" >&2; PROBLEMS=1; }
done
HOOK_AFTER="$(webhook_url)"
[ "$HOOK_AFTER" = "$HOOK_BEFORE" ] && echo "   webhook de Telegram sin cambios" || { echo "   ⚠ el webhook de Telegram cambió: $HOOK_BEFORE → $HOOK_AFTER" >&2; PROBLEMS=1; }
echo "   healthz público: $(curl -s -o /dev/null -w '%{http_code}' https://n8n.letiende.co/healthz)"
[ "$PROBLEMS" -eq 0 ] || { echo "✗ Desplegado con advertencias: revisa arriba." >&2; exit 1; }
echo "✓ Workflows desplegados (los nuevos activos${NO_ACTIVAR:+, salvo: $NO_ACTIVAR})"
