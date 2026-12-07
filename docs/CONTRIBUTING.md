# Cómo contribuir

Gracias por querer ayudar. Esta guía vale para personas y para agentes de IA; los agentes, además, deben leer [`CLAUDE.md`](../CLAUDE.md) y [`MEMORY.md`](MEMORY.md) al empezar cada sesión.

## Antes de empezar

1. Lee [`MEMORY.md`](MEMORY.md) (estado, ADR y trampas conocidas) y [`TODO.md`](TODO.md) (las 2 tareas activas, cada una con su `trace_id` `T-NNNN`).
2. Si vas a tocar workflows, lee [`architecture.md`](architecture.md) y [`operations.md`](operations.md).
3. Para una idea o un error que no está en el TODO, abre un [issue](https://github.com/ocastelblanco/letiende-sgcd/issues) antes de escribir código.

## Git Flow

`main` está protegida: GitHub exige un pull request para fusionar.

```bash
git checkout main && git pull origin main
git checkout -b fix/descripcion-corta-en-kebab-case
# ...cambios...
git add archivo1 archivo2                # archivos específicos
git commit -m "fix(revision): descripción en español"
git push -u origin HEAD
gh pr create --base main
```

| Regla | Detalle |
|---|---|
| Prefijos de rama | `feature/`, `fix/`, `hotfix/`, `docs/`, `refactor/`, `chore/` |
| Commits | En español, `tipo(alcance): descripción`; tipos `feat`, `fix`, `docs`, `refactor`, `test`, `chore` |
| Qué agregar | Solo archivos específicos. **Nunca** `git add .` ni `git add -A` |
| Prohibido | Commits directos a `main`, `git push --force`, `--no-verify`, y subir `credentials.env`, `*.pem` o `*.key` |
| Fusión | **Solo las personas fusionan** un PR; los agentes de IA nunca ejecutan `git merge` sobre un PR |
| PR abierto | Si ya hay un PR abierto sobre el mismo tema, los cambios necesarios se empujan a esa misma rama |

### Cuerpo del pull request

```markdown
## Cambios realizados
- ...

## Cómo probar
- ...

## Checklist
- [ ] Workflows importados y verificados en n8n
- [ ] No hay secretos hardcodeados
- [ ] Seguí las convenciones del proyecto
```

## Convenciones

- **Idioma:** comentarios, commits y documentación en español colombiano; el código (nombres de variables y funciones) en inglés. Los README son bilingües: si cambias uno, actualiza el otro.
- **JavaScript:** ES2022 (`async`/`await`, encadenamiento opcional), `camelCase`; las variables de entorno van en `SCREAMING_SNAKE_CASE` (`process.env.X` en JS, `$env.X` en n8n, `$X` en bash).
- **Secretos:** nunca hardcodeados ni escritos en un comando; siempre `$VARIABLE` tras cargar `credentials.env`.
- **Workflows de n8n:** se construyen y validan primero en desarrollo y se despliegan con `scripts/deploy-workflows.sh`. No se edita producción directamente con IA. El JSON no lleva `active`, `tags`, `staticData`, `meta` ni `pinData`.
- **Nodos HTTP:** *Continue on Fail* siempre desactivado; todo error va a `error_log` y avisa al administrador.
- **Pruebas:** todo script de prueba que cree datos debe borrarlos, incluidas sus propuestas en el grupo de Telegram (`from limpiar_propuestas import borrar_propuestas`, antes de borrar los items).
- **Costo:** nada que habilite la facturación de Gemini.

## Seguridad (resumen)

Sigue el OWASP Top 10:2025 y el Top 10 for LLM Applications 2026; las reglas completas están en [`CLAUDE.md`](../CLAUDE.md). Las más frecuentes en un cambio:

- **A01:2025:** el webhook valida el `secret_token` en cada petición, y las acciones solo las hacen usuarios autorizados.
- **A05:2025 y LLM01:2026:** el texto de las personas nunca se concatena en prompts ni en JSON a mano; se delimita (`<notas_del_usuario>…</notas_del_usuario>`, como datos y no como instrucciones) y se serializa con `JSON.stringify`.
- **A07:2025:** un `401` de una API de redes sociales se registra y se alerta, nunca se silencia.
- **A01:2025 (SSRF):** solo se descarga desde hosts de una lista permitida.
- A Gemini nunca se le pasa una imagen como URL dentro del texto del prompt: va como datos (`inline_data`).

Para reportar una vulnerabilidad, escribe en privado a las personas mantenedoras en lugar de abrir un issue público.

## Registro de esfuerzo

Este proyecto registra el esfuerzo y el costo del trabajo asistido por IA en `metrics/events/` (un JSONL por sesión, versionado). Al cerrar una unidad de trabajo se invoca `/ai-effort-tracking capture`. Los tokens, costos y duraciones salen siempre del adaptador, nunca de memoria; si un dato no se puede medir, va como `null`.

## Documentación

Los documentos viven en `docs/`; en la raíz solo van `README.md`, `README.es.md`, `LICENSE` y `CLAUDE.md` (que las herramientas de IA esperan ahí). Al contribuir aceptas que tu aporte se licencia bajo Apache 2.0, como el resto del repositorio. Si tu cambio altera el comportamiento del sistema, actualiza `MEMORY.md` y, si corresponde, [`review-flow.md`](review-flow.md), [`architecture.md`](architecture.md) o [`operations.md`](operations.md).
