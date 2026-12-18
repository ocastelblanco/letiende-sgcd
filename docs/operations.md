# Operación — runbook

> Procedimientos para desplegar, respaldar, probar y diagnosticar el SGCD. Todos los comandos se ejecutan desde la raíz del repositorio. Los secretos viven en `credentials.env` (ignorado por git) y **nunca** se escriben en un comando: se cargan con

```bash
set -a && source credentials.env && set +a
```

y se usan como `$VARIABLE`. Los scripts ya leen `credentials.env` por su cuenta; no se pasan secretos como argumento.

## 1. Reglas de oro

1. **Producción no se edita directamente con IA.** Todo workflow se construye y valida en la instancia de desarrollo y se despliega con `scripts/deploy-workflows.sh`.
2. **La instancia de desarrollo comparte Supabase y los chats de Telegram con producción.** Lo que pruebes ahí deja datos reales y mensajes reales en el grupo; los scripts de prueba borran lo suyo, pero avisa al equipo antes de lanzar pruebas.
3. **Un respaldo reciente antes de desplegar.** El script de despliegue aborta si no hay uno de menos de 1 hora con sumas SHA-256 correctas.
4. **Los scripts se corren de uno en uno** (`bash scripts/…`), nunca en paralelo.
5. **No se habilita la facturación de Gemini** (ADR-013) ni se activa *Continue on Fail* en nodos HTTP.

## 2. Instancia de desarrollo

```bash
docker compose -f infrastructure/docker-compose.dev.yml up -d     # n8n en http://127.0.0.1:5678
docker compose -f infrastructure/docker-compose.dev.yml down       # detenerla
```

Requiere Docker Desktop en marcha. Si la instancia queda vacía (por ejemplo, tras *Clean Data*), `python3 scripts/bootstrap-dev.py` la reconstruye: crea el owner, una API key nueva en `credentials.env`, importa los workflows con IDs nuevos (y los reescribe en `n8n-workflows/`) y deja inactivos los crons 21, 22, 41 y 42, porque dev comparte datos con producción. Los workflows se construyen con el servidor MCP `n8n-mcp` apuntando a desarrollo (`N8N_MCP_TARGET=dev`, ver `scripts/n8n-mcp.sh`) y se guardan como JSON en `n8n-workflows/`. Los JSON no llevan campos de solo lectura (`active`, `tags`, `staticData`, `meta`, `pinData`).

## 3. Respaldo

```bash
bash scripts/backup.sh --verify                 # respalda y verifica que el dump restaura
bash scripts/backup.sh --verify-only backups/<carpeta>   # verifica un respaldo existente
```

Guarda en `backups/<fecha>/` (fuera de git, contiene datos sensibles): los workflows vivos de n8n (por túnel SSH), la base de datos de n8n (`pg_dump`), la configuración de la VM y el esquema `public` de Supabase. La verificación restaura el dump en un Postgres local desechable y requiere Docker.

## 4. Despliegue a producción

```bash
bash scripts/backup.sh --verify
bash scripts/deploy-workflows.sh                                          # simulación: compara y valida
bash scripts/deploy-workflows.sh --apply                                  # despliega todo
bash scripts/deploy-workflows.sh --apply --solo-nuevos --retirar-viejos   # solo los nuevos; desactiva los retirados
```

El script:

- exige el respaldo reciente y valida cada JSON (nombre, nodos, conexiones, ajustes y ausencia de campos de solo lectura) **antes** de tocar nada;
- crea en orden los workflows nuevos la primera vez; su ID de producción queda en `n8n-workflows/id-map.json` y `scripts/lib/remap-ids.py` sustituye en cada *Execute Workflow* el ID de desarrollo por el de producción (falla si queda alguno);
- reactiva cada workflow tras actualizarlo, desactiva los de la lista `RETIRADOS` con `--retirar-viejos` y avisa si la URL del webhook de Telegram cambió;
- **no revierte solo:** el retroceso es restaurar el respaldo o reimportar los JSON anteriores.

Si un cambio no requiere workflows (scripts de prueba, documentación), no hay que desplegar nada.

### Después de desplegar

```bash
python3 scripts/prueba-router-t0030.py     # seguridad del router y flujo completo en producción
curl -s -o /dev/null -w '%{http_code}\n' https://n8n.letiende.co/healthz   # debe responder 200
```

Comprueba también que los workflows esperados estén activos y los retirados (01, 03, 04) inactivos, y que el webhook de Telegram siga apuntando al router (`python3 scripts/set-telegram-webhook.py` sin `--apply` muestra el estado sin cambiarlo).

## 5. Pruebas de integración

| Script | Qué comprueba | Apunta por defecto a |
|---|---|---|
| `prueba-router-t0030.py` | Seguridad del router (403/200 y `error_log`) y flujo completo hasta aprobar | **Producción** |
| `prueba-usuarios-t0038.py` | Solo los usuarios autorizados pueden actuar | Desarrollo (`URL` opcional) |
| `prueba-review-actions-t0035.py` | Trazabilidad en `review_actions` | Desarrollo (`URL` opcional) |
| `prueba-objeciones-t0039.py` | Una objeción abierta bloquea la aprobación; negrita en ediciones; descartar una aprobada | Desarrollo (`URL` opcional) |
| `prueba-plazos-t0040.py` | Recordatorio a las 24 h, `stalled` a las 48 h y reabrir | Desarrollo (`--prod` para producción) |
| `prueba-foto-archivo.py` | Una imagen enviada como archivo llega a revisión; botones de piezas inexistentes | Desarrollo |
| `medir-fase3.py` | Mide el flujo de punta a punta (p50/p95, tasa de éxito) | Producción (`--url` para cambiarlo) |
| `scripts/lib/eval-score.test.mjs` | Puntuación de captions (`node --test scripts/lib/`) | — |

Todas borran los datos que crean, incluidas sus propuestas del grupo de Telegram (`scripts/limpiar_propuestas.py`; Telegram solo deja borrar mensajes de menos de 48 h). Algunas dependen de tiempos de espera: `prueba-objeciones-t0039.py` puede fallar una corrida suelta por temporización; si falla, repítela antes de investigar.

### Evaluación de calidad con el set dorado

```bash
node scripts/eval-gemini.mjs --dry-run     # plan y consumo de cuota, sin llamar a la API
```

Consume cuota de Gemini: se corre fuera del horario de operación. Las opciones y el formato del set están en `golden-set/README.md`. El set real (`golden-set/pieces`, `images`, `results`) está ignorado por git; solo `golden-set/synthetic/` se versiona.

## 6. Diagnóstico

| Síntoma | Dónde mirar |
|---|---|
| El bot avisa «⚠️ NN - …: mensaje. Ejecución: 12345» | Esa ejecución en n8n (editor → Ejecuciones) y la fila de `error_log` |
| Una pieza no avanza | `select step, status, attempt, error_type from pipeline_steps where content_item_id = '<id>' order by started_at;` |
| «Esta propuesta era de prueba o ya no existe» | La pieza se borró; el bot quita los botones al pulsar uno |
| `gemini_blocked` (HTTP 400 «copyright/recitation») | Gemini bloquea portadas con reseñas o textos largos. WF10 ya reintenta con un prompt estricto y luego con el modelo alterno; si falla igual, la pieza queda en `error` y quien la envió recibe el aviso |
| 429 de Gemini | Normal al agotar la cuota diaria: el paso queda en `waiting_quota` y WF21 reintenta tras el reinicio (02:00–03:00 en Bogotá) |
| `meta_auth` (WF40 o el chequeo diario de WF42: token de Instagram rechazado) | Alerta 🔑 al administrador (WF42 la repite cada día a las 8:00 mientras el token siga mal) y, si venía de WF40, la pieza queda en `error`. Genera un token nuevo, actualiza `credentials.env` y corre `python3 scripts/instagram-credencial.py prod` |
| `meta_limit`, `meta_http`, `meta_container_*` (WF40) | Fallos pasajeros: la pieza vuelve a `approved` y WF41 la retoma a los 15 min (60 min si fue el límite diario), hasta 3 intentos fallidos; al tercero pasa a `error` con alerta |
| `publish_ambiguous` o «la pieza SÍ se publicó» (WF40) | La pieza queda en `publishing` y **nunca se reintenta sola**: revisa `@letiende_parkway`. Si se publicó, guarda su `instagram_post_id` a mano y pásala a `published`; si no, devuélvela a `approved` |
| `unauthorized_user` en `error_log` | Alguien fuera de `TELEGRAM_ALLOWED_USER_IDS` pulsó un botón; revisa si hay que autorizarlo |
| Webhook de Telegram con otra URL | Solo el router debe tenerlo; los workflows 01 y 03 deben estar inactivos |

## 7. Rotación y seguridad

- Ante cualquier sospecha de compromiso, rota la credencial en su proveedor y actualiza `credentials.env` y el `.env` de la VM (ver `scripts/set-vm-env.sh`). Rotar `N8N_ENCRYPTION_KEY` invalida las credenciales guardadas en n8n.
- Los tokens de Instagram expiran a los 60 días; un `401` de una API social siempre debe registrarse en `error_log` y alertar al administrador.
- No modificar `EXECUTIONS_DATA_MAX_AGE` más allá de 336 h (14 días) ni exponer el puerto 5678 sin pasar por Caddy.
