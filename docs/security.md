# Seguridad — datos personales, dependencias y verificación OWASP

> Referencia de seguridad del SGCD. Las reglas de código (OWASP Top 10) están en [`CLAUDE.md`](../CLAUDE.md); los procedimientos de rotación, en [`operations.md`](operations.md). Este documento recoge lo que se guarda de las personas, la política de dependencias y el estado de la verificación OWASP.

## 1. Datos personales que guarda el sistema

Le Tiende trata estos datos como responsable, bajo la Ley 1581 de 2012. El sistema no tiene cuentas de usuario propias: las personas son el equipo autorizado en Telegram.

| Dato | Dónde | Para qué | Quién accede | Retención |
|---|---|---|---|---|
| ID de Telegram y nombre de quien actúa | `review_actions.actor_telegram_id`, `actor_name` | Trazabilidad de quién aprobó, editó, objetó o descartó | Equipo técnico (Supabase, llave `service_role`) | 12 meses, sin anonimizar (ver «Retención y supresión») |
| Texto de ediciones y objeciones | `review_actions.detail` | Auditar los cambios y medir la calidad | Equipo técnico | 12 meses |
| Nota de la pieza (pie de foto) | `content_items.notes` | Dar contexto a la IA | Equipo técnico | 12 meses desde la creación de la pieza |
| Chat y mensajes de Telegram | Servidores de Telegram; referencias en `content_items` | Canal de trabajo del equipo | Equipo autorizado | Lo define Telegram |
| Imágenes de las piezas | Telegram, y a la API de Gemini al procesar | Generar el texto | Equipo técnico; Google (API de Gemini, nivel gratuito, proyecto «SGCD-Gratis») | Lo definen Telegram y Google |
| Datos de ejecución de n8n | Base de datos de n8n en la VM | Diagnóstico | Quien tenga acceso al editor de n8n | 14 días (`EXECUTIONS_DATA_MAX_AGE`, máximo 336 h) |

**Reglas actuales**

- Solo `TELEGRAM_ALLOWED_USER_IDS` y los chats permitidos pueden actuar. Cualquier otro intento queda en `error_log` y no se atiende.
- Las tablas de `public` tienen RLS activo. El único acceso es la llave `service_role`, que vive en `credentials.env` y en el `.env` de la VM.
- Las imágenes no se guardan con el bot token en la URL: la base guarda una referencia (`telegram:<file_id>`), y esa misma referencia viaja entre workflows. La URL de descarga, que Telegram obliga a armar con el token, se construye solo dentro del nodo «Descargar imagen» de WF10 y no sale de él (ni en la salida ni en los errores), así que no queda en los datos de ejecución de n8n.

**Retención y supresión (decidido 2026-12-07)**

- Quienes actúan en el sistema son los socios de Le Tiende y, de forma ocasional, colaboradores. Por eso se retiene todo lo de `review_actions` y `content_items.notes` durante **12 meses**, sin anonimizar, y pasado ese plazo se borra.
- **Supresión a petición:** si una persona pide borrar sus datos, el equipo técnico elimina sus filas de `review_actions` (por `actor_telegram_id`) y vacía `detail` y `notes` de lo que ella escribió. Se responde dentro de los plazos de la Ley 1581 (15 días hábiles para reclamos).
- **Borrado automático:** `supabase/migration-008-retencion-12-meses.sql` crea `public.purge_personal_data()` y la programa con `pg_cron` cada día a las 03:00 (Bogotá). Borra las filas de `review_actions` con más de 12 meses y vacía `content_items.notes` de las piezas con más de 12 meses; las piezas no se borran (tienen claves foráneas desde `metrics`, `publish_log` y `error_log`). **Aplicada en producción el 2026-12-07** (`apply_migration`, `retencion_12_meses`); la primera corrida es el 2026-12-08 a las 03:00 y no debería borrar nada (la acción más vieja tiene menos de 12 meses).

**Gemini: se mantiene el nivel gratuito (decidido 2026-12-07)**

- El flujo usa el proyecto **SGCD-Gratis** (`gen-lang-client-0504667110`, activo). **SGCD-Prepago** (`gen-lang-client-0772425569`) está inactivo y queda como respaldo (ADR-013).
- En el nivel gratuito Google puede usar el contenido enviado para mejorar sus productos. Se acepta porque las piezas son contenido que se publica.
- **Regla:** a Gemini no se envían imágenes ni textos con datos personales de terceros (caras de personas identificables, nombres, documentos, teléfonos). Quien suba una pieza que los contenga debe retirarlos antes. Si el trabajo exige enviarlos, hay que pasar a SGCD-Prepago, cuyos términos no permiten ese uso.
- No se releyeron los términos vigentes de Google; conviene revisarlos al menos una vez al año.

## 2. Dependencias vulnerables

Política **propuesta** (a confirmar por el equipo) para corregir una dependencia o imagen con una vulnerabilidad conocida:

| Severidad | Plazo |
|---|---|
| Crítica | 7 días |
| Alta | 14 días |
| Media o baja | 30 días, o en la siguiente actualización |

- La imagen de n8n y las de Postgres y Caddy llevan versión fija en `infrastructure/docker-compose.yml`. Actualizarlas es una tarea explícita, nunca `latest`.
- El escaneo de secretos corre en cada PR (`.github/workflows/secret-scan.yml`).
- La Lambda de video (`lambda/video-processor/`) todavía no se despliega. Tiene `package-lock.json` (el Dockerfile usa `npm ci`), declara `USER 1000`, usa `nodejs:24` y descarga FFmpeg con el SHA-256 fijado; `npm audit` da 0 vulnerabilidades en producción (18 moderadas, solo en `jest`, de desarrollo). Si el sitio de FFmpeg publica otra versión, el build falla a propósito: se actualizan los SHA tras verificar el `.md5` del sitio.

## 3. Verificación OWASP

Usa la skill [`owasp-security-verification`](skills.md). Los resultados completos describen debilidades, así que **no se versionan**: `.owasp/results.json`, `history/` y `report.*` están en `.gitignore`. Solo `.owasp/profile.json` va al repositorio.

**Línea base (2026-12-07)** — skill 1.1.0, ASVS 5.0.0 nivel 2, Top 10:2025 y LLM Top 10:2025: 63 chequeos aplicables, 98 % con evidencia, 9 fallas.

**Corrida con la skill 2.0.0 (2026-12-07)** — misma base, LLM Top 10:2026 y AISVS 1.01: 9 → 5 fallas, 54 cumplen, 1 sin verificar (BASE-05), 3 no aplican.

| Estado | Fallas |
|---|---|
| Resuelto | Webhook heredado sin autenticación (WF02 retirado), notas del usuario sin delimitar en el prompt, falta de HSTS en Caddy, política de dependencias y de datos personales (retención de 12 meses con borrado automático), acciones del CI sin fijar por SHA, lockfile y `USER` de la Lambda de video, y bot token en los datos de ejecución de n8n (BASE-25) |
| Abierto | Nada en la última corrida. Para la Fase 6: workflow de CI con `npm test` y `npm audit` de la Lambda cuando se implemente |

Las excepciones de N8N-01 (webhook del router y workflows retirados) están en `.owasp/profile.json` con justificación y vencimiento. Las referencias de `CLAUDE.md`, `README` y `CONTRIBUTING` usan Top 10:2025 y LLM Top 10:2026.

**Corrida del 2026-12-07 tras cerrar BASE-25** (skill 2.0.0): 0 fallas, 60 cumplen, 0 sin verificar, 3 no aplican. Las ejecuciones de producción anteriores al despliegue conservan el token del bot hasta caducar (14 días); las posteriores no lo contienen.

**Verificación en vivo antes de la Fase 5 (2026-12-08, T-0043)**: modo `live` autorizado sobre `https://n8n.letiende.co`, solo GET, HEAD y OPTIONS. Resultado: 6 chequeos cumplen, 1 falla, 1 no aplica y 1 queda sin verificar. `report`: 0 fallas, 60 cumplen y 3 no aplican en los chequeos de código.
- **Cumplen:** HSTS `max-age=31536000` (LIVE-01, así que el Caddyfile con HSTS ya está en la VM), LIVE-03, sin CORS abierto (LIVE-04), TLS 1.1 o menor rechazado (LIVE-06), redirección 308 a HTTPS (LIVE-07) y LIVE-08.
- **No aplica:** LIVE-05. **Sin verificar:** LIVE-09.
- **Falla LIVE-02:** la CSP solo se enviaba como `Content-Security-Policy-Report-Only`. La emite n8n, no Caddy.
- **Job de retención:** `purge-personal-data` corrió `succeeded` el 2026-12-08 a las 08:00 UTC.

**LIVE-02, CSP obligatoria (2026-12-15).** n8n 2.41.6 la admite con `N8N_CONTENT_SECURITY_POLICY=default`, que vuelve obligatoria su propia política: `script-src <nonce> 'strict-dynamic' 'unsafe-eval'; object-src 'none'; base-uri 'none'`. Fuente: `packages/@n8n/config/src/configs/security.config.ts` y `content-security-policy.ts` en la etiqueta `n8n@2.41.6`. La cabecera se aplica solo a respuestas HTML que no traen su propia política, así que no toca el webhook de Telegram (JSON) ni las páginas de formularios, que tienen la suya.
- **Prueba en dev:** Chrome sin interfaz controlado por el protocolo de depuración. Se recorrieron inicio de sesión, lista de workflows, el canvas de «20 - Procesar pieza» (24 de 24 nodos), el panel de un nodo Code con su editor, credenciales y ajustes. **0 violaciones de CSP y 0 excepciones de JavaScript.** El único error de consola fue el 401 esperado antes de iniciar sesión.
- **Limitación:** `'unsafe-eval'` sigue en la política porque el evaluador de expresiones del editor (`legacy`, el predeterminado) lo necesita. 2.41.6 ya trae el motor QuickJS para el editor (`N8N_EXPRESSION_ENGINE_FRONTEND=quickjs`, marcado como experimental en el backend). Pero la prueba e2e de n8n con CSP sin `'unsafe-eval'` existe solo en la rama principal, no en esta versión, y todavía tolera un `eval` conocido en `assets/vendor.js` (una prueba de `zod`). No se quita por ahora; se revisa en una actualización de n8n.
- **Desplegada en producción el 2026-12-15** (`deploy-n8n.sh --apply`, respaldo `backups/2026-12-15_1346`): 11 de 15 workflows activos (igual que antes), `healthz` 200 y el webhook del router sin secreto sigue en 403. `/`, `/signin` y `/home/workflows` envían `Content-Security-Policy`. El usuario abrió en el editor de producción todos los nodos Code de los workflows 00 y 31 sin problemas.
- **`live` tras el despliegue:** LIVE-02 pasó de falla a revisión: «Sin frame-ancestors (solo X-Frame-Options)». `X-Frame-Options: SAMEORIGIN` ya impedía enmarcar el editor, pero ASVS pide la directiva de CSP.
- **`frame-ancestors 'self'` (decisión del usuario):** `N8N_CONTENT_SECURITY_POLICY` pasa de `default` a la política escrita completa, que es la de n8n 2.41.6 más `frame-ancestors 'self'`. n8n acepta una cadena de política y valida comillas y directivas repetidas (`content-security-policy.js` de `@n8n/config`, leído en el contenedor). A cambio, la política ya no sigue sola a la de n8n: **compararla con `DEFAULT_CONTENT_SECURITY_POLICY` en cada actualización de n8n.** En dev, la cabecera trae `frame-ancestors 'self'`, y el recorrido del editor (canvas de 24 nodos y editor de un nodo Code) dio 0 violaciones y 0 excepciones.
- **`frame-ancestors` en producción (2026-12-15):** respaldo `backups/2026-12-15_1844` y `deploy-n8n.sh --apply`. 11 de 15 workflows activos, `healthz` 200 y el router sin secreto sigue en 403. `live`: **LIVE-02 cumple**, junto con LIVE-01, 03, 04, 06, 07 y 08 (LIVE-05 no aplica, LIVE-09 sin verificar). `report`: 0 fallas, 60 cumplen y 3 no aplican. El usuario revisó los nodos Code de los workflows 03 y 12 en el editor de producción, sin problemas.

- **T-0046, publicar en Instagram (2026-12-16):** el token y la firma viven solo en la credencial Custom Auth de n8n (limitada a `graph.facebook.com`; probado que n8n la niega a `example.com`) y no aparecen en los datos de ejecución ni en `error_log` (probado con token válido y con uno inválido). El token ya no está en el entorno del n8n de dev. Falla cerrado: sin `SGCD_INSTAGRAM_PUBLISH_MODE=live` no se publica. El `401` de Meta (`meta_auth`) deja fila en `error_log` y alerta al administrador. **Pendiente (resuelto en T-0050, falta desplegarlo):** el compose de producción inyectaba `INSTAGRAM_ACCESS_TOKEN`, `INSTAGRAM_APP_ID` y `INSTAGRAM_APP_SECRET` porque WF05 (métricas) los usaba; ahora WF05 usa la credencial y el compose ya no los inyecta.

- **T-0047, errores y reintentos de la publicación (2026-12-18):** ningún secreto nuevo: WF41 no toca el token (solo llama a WF40, que usa la credencial Custom Auth) y sus alertas enmascaran `access_token`, `appsecret_proof`, `Bearer` y el token del bot. Ningún 401 se silencia: `meta_auth` va directo a `error`, con fila en `error_log` y alerta, y nunca se reintenta. La publicación dudosa (Meta no respondió) nunca se reintenta sola, para no publicar dos veces. Riesgo conocido: dev y producción comparten Supabase, así que WF41 va inactivo en dev (su cron competiría con el de producción).

- **T-0048, chequeo diario del acceso (2026-12-18, desplegado en producción):** WF42 comprueba cada día que Meta acepta el token con una lectura de solo lectura (`content_publishing_limit`) por la credencial Custom Auth: no usa `debug_token`, así que la clave secreta de la app sigue fuera de n8n. Un 401 o un código de token (10, 102, 190, 200–299) deja `error_log` `meta_auth` y la alerta 🔑 al administrador, que se repite a diario (regla A07: ningún 401 se silencia). Probado en dev con un token inválido: ni el token ni la firma aparecen en la ejecución ni en `error_log`. **Nombre del workflow:** el escaneo de secretos (gitleaks y GitGuardian) marcó `id-map.json` cuando la clave se llamaba como «…revisar-**token**-instagram»: la palabra «token» en el nombre dispara las reglas genéricas aunque el valor sea un ID público de n8n. Por eso el workflow se llama `42-comprobar-acceso-instagram`; regla práctica: **no poner `token`, `key`, `secret` ni `password` en el nombre de un workflow** que vaya a `id-map.json`.

- **T-0050, WF05 con la credencial y token fuera del entorno (2026-12-18):** «GET Instagram Insights» pasa a la credencial Custom Auth: la URL ya no lleva `access_token` (antes el token quedaba en la URL de cada ejecución, contra BASE-25) y WF05 no usa ninguna variable `INSTAGRAM_*`. Probado en dev con un workflow temporal con los nodos reales: con token válido Meta acepta la autenticación; con uno inválido «Normalizar métricas Instagram» corta con `meta_auth` (antes un error de Meta se convertía en ceros sin aviso); sin token, firma ni clave secreta en los datos de ejecución. El compose de producción deja de inyectar `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_ACCESS_TOKEN` e `INSTAGRAM_USER_ID` y se desplegó a producción el 2026-12-18. Verificado por el usuario en la VM: `docker inspect` del contenedor solo muestra `SGCD_INSTAGRAM_*`, y se borraron las cuatro líneas del `.env` de la VM (compose válido, copia destruida con `shred`). Riesgo aceptado: los respaldos locales `backups/*/vm/.env` (fuera de git, solo en el equipo del usuario) conservan los valores anteriores; el usuario decidió dejarlos.

**Siguiente verificación:** `verify` al terminar la tarea de publicar de la Fase 5 (tokens de Instagram y publicación real).

## 4. Riesgos aceptados

| Fecha | Riesgo | Por qué se acepta | Mitigación |
|---|---|---|---|
| 2026-12-15 | El token de Instagram (usuario del sistema, sin vencimiento) trae `instagram_manage_messages`, que el flujo no usa, y puede publicar también en `bar23.co` | La configuración Unified login incluye ese permiso siempre y la consola no deja quitarlo; `bar23.co` puede usarse en este ciclo (ADR-016) | `appsecret_proof` obligatorio: el token solo no sirve sin la clave secreta. El token vive solo en `credentials.env` y en una credencial de n8n, nunca en datos de ejecución. El flujo publica únicamente en el ID fijo `INSTAGRAM_USER_ID`. Alerta diaria si el token deja de ser válido. Se revoca desde el portafolio comercial |
