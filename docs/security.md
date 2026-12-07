# Seguridad — datos personales, dependencias y verificación OWASP

> Referencia de seguridad del SGCD. Las reglas de código (OWASP Top 10) están en [`CLAUDE.md`](../CLAUDE.md); los procedimientos de rotación, en [`operations.md`](operations.md). Este documento recoge lo que se guarda de las personas, la política de dependencias y el estado de la verificación OWASP.

## 1. Datos personales que guarda el sistema

Le Tiende trata estos datos como responsable, bajo la Ley 1581 de 2012. El sistema no tiene cuentas de usuario propias: las personas son el equipo autorizado en Telegram.

| Dato | Dónde | Para qué | Quién accede | Retención |
|---|---|---|---|---|
| ID de Telegram y nombre de quien actúa | `review_actions.actor_telegram_id`, `actor_name` | Trazabilidad de quién aprobó, editó, objetó o descartó | Equipo técnico (Supabase, llave `service_role`) | Sin plazo definido (ver abajo) |
| Texto de ediciones y objeciones | `review_actions.detail` | Auditar los cambios y medir la calidad | Equipo técnico | Sin plazo definido |
| Nota de la pieza (pie de foto) | `content_items.notes` | Dar contexto a la IA | Equipo técnico | Mientras exista la pieza |
| Chat y mensajes de Telegram | Servidores de Telegram; referencias en `content_items` | Canal de trabajo del equipo | Equipo autorizado | Lo define Telegram |
| Imágenes de las piezas | Telegram, y a la API de Gemini al procesar | Generar el texto | Equipo técnico; Google (API de Gemini, nivel gratuito) | Lo definen Telegram y Google |
| Datos de ejecución de n8n | Base de datos de n8n en la VM | Diagnóstico | Quien tenga acceso al editor de n8n | 14 días (`EXECUTIONS_DATA_MAX_AGE`, máximo 336 h) |

**Reglas actuales**

- Solo `TELEGRAM_ALLOWED_USER_IDS` y los chats permitidos pueden actuar. Cualquier otro intento queda en `error_log` y no se atiende.
- Las tablas de `public` tienen RLS activo. El único acceso es la llave `service_role`, que vive en `credentials.env` y en el `.env` de la VM.
- Las imágenes no se guardan con el bot token en la URL: la base guarda una referencia (`telegram:<file_id>`).

**Por decidir (abierto)**

- Plazo de retención de `review_actions` (nombre y texto de las acciones) y procedimiento de supresión si una persona lo pide.
- Si los términos de uso de datos del nivel gratuito de Gemini son compatibles con enviar imágenes que puedan contener datos personales. No se verificaron; hoy las imágenes son afiches y portadas.

## 2. Dependencias vulnerables

Política **propuesta** (a confirmar por el equipo) para corregir una dependencia o imagen con una vulnerabilidad conocida:

| Severidad | Plazo |
|---|---|
| Crítica | 7 días |
| Alta | 14 días |
| Media o baja | 30 días, o en la siguiente actualización |

- La imagen de n8n y las de Postgres y Caddy llevan versión fija en `infrastructure/docker-compose.yml`. Actualizarlas es una tarea explícita, nunca `latest`.
- El escaneo de secretos corre en cada PR (`.github/workflows/secret-scan.yml`).
- La Lambda de video (`lambda/video-processor/`) todavía no se despliega. Antes de la Fase 6 necesita un `package-lock.json`, un `USER` no root en el Dockerfile y `npm audit`.

## 3. Verificación OWASP

Usa la skill [`owasp-security-verification`](skills.md). Los resultados completos describen debilidades, así que **no se versionan**: `.owasp/results.json`, `history/` y `report.*` están en `.gitignore`. Solo `.owasp/profile.json` va al repositorio.

**Línea base (2026-12-07)** — skill en su versión 1.1.0, ASVS 5.0.0 nivel 2, Top 10:2025 y LLM Top 10:2025: 63 chequeos aplicables, 98 % con evidencia, 9 fallas.

| Estado | Fallas |
|---|---|
| Resuelto en este cambio | Webhook heredado sin autenticación (retirado), notas del usuario sin delimitar en el prompt, falta de HSTS en Caddy, política de dependencias y de datos personales sin documentar |
| Abierto | Bot token en la URL de descarga de Telegram dentro de los datos de ejecución de n8n; lockfile y `USER` de la Lambda de video; acción de CI fijada por etiqueta y no por SHA |

**Siguiente verificación:** con la versión 2.0 de la skill y antes de la Fase 5 (publicación en Instagram: tokens, medios y publicación real).
