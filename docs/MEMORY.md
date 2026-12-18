# MEMORY.md — Estado del proyecto SGCD Le Tiende

> Actualizar al cerrar cada sesión de trabajo relevante.

---

## 1. Estado actual

| Campo | Valor |
|---|---|
| Fecha de última sesión | 2026-12-15 |
| Rama principal | `main` (protegida: exige PR) |
| URL n8n | https://n8n.letiende.co |
| URL Supabase | https://iljbfgbndwfaqacxthty.supabase.co |
| IP VM Oracle | 150.136.139.189 |
| Plan vigente | `docs/plan-actualizacion.md` — **Fase 4 cerrada (2026-12-07); Fase 5 en curso** (publicación en Instagram; diseño cerrado en T-0042, `docs/fase5-diseno-instagram.md`) |
| Estado del servicio | ✅ HTTPS con Caddy (certificado hasta 2027-01-01, se renueva solo). n8n **2.41.6** en producción desde 2026-10-03 16:30 (hora de Bogotá), 5 workflows activos. Los flujos siguen sin ciclo completo |
| Flujo end-to-end | ✅ Completo en producción hasta la aprobación (ingesta → IA → revisión en equipo → WF40, hoy en `dry_run`: crea el contenedor en Meta pero no publica; WF41 reintenta fallos pasajeros). La publicación real se probó una vez desde dev el 2026-12-18; WF42 comprueba el acceso cada día (su primera ejecución, el 2026-12-19 a las 8:00, falta confirmarla) y queda la prueba de salida (T-0049). 25 piezas con decisión al 2026-12-07 |
| VM | E2.1.Micro — 2 vCPU, 954 MB RAM, swap 2 GB. Ubuntu 24.04.4 LTS, kernel 7.0.0-1013-oracle, Docker 29.8.2 (mantenimiento 2026-10-02) |
| Capacidad semanal sin costo | Preliminar: 1.400 piezas/semana con Flash-Lite, 56 con Flash (ADR-013) |

---

## 2. Funcionalidades completadas vs. pendientes

### Fase 1 — Infraestructura base
- [x] Repositorio Git con `.gitignore` y `credentials.env.example`
- [x] DNS Route 53 → registro A `n8n.letiende.co` → 150.136.139.189
- [x] Oracle Cloud VM con Docker + Docker Compose
- [x] ~~Nginx con SSL Let's Encrypt~~ → Caddy con HTTPS automático (T-0013, 2026-10-03)
- [x] Stack Docker: n8n 2.41.6 (fijada) + PostgreSQL 15 + Caddy 2.11.6
- [x] Cloudflare R2: 3 buckets creados con lifecycle rules (30/90 días)
- [x] Supabase: schema.sql aplicado (5 tablas + triggers)
- [x] Migration-001 aplicada (estado `ready_to_publish`)

### Fase 2 — Workflows de ingesta y generación
- [x] Workflow 01 — Ingesta (Telegram → Cloudinary/R2 → Supabase)
- [x] Workflow 02 — Generación con IA (Gemini 3 Flash Preview → captions → Supabase)
- [x] Workflow 03 — Revisión HITL (Telegram inline buttons + timeouts 24h/48h)
- [x] Workflow 04 — Publicación (empaquetado + entrega manual por Telegram)
- [x] Workflow 05 — Métricas y Reporte Semanal (creado en n8n, exportado localmente)
- [x] Credenciales n8n: Telegram Bot, Supabase, Gemini (httpHeaderAuth), Cloudinary
- [x] **Hotfix calidad de contenido IA** (visión por URL, tono bogotano, hashtags precisos, captions completos en 2 mensajes)
- [ ] Lambda video-processor: deploy a AWS pendiente
- [x] Validación `secret_token` en webhook Telegram (OWASP A01) — router único con `secret_token` en producción (T-0028, T-0033)

### Fase 3 — Publicación directa en RRSS
- [ ] Publicación directa en Instagram Graph API
- [ ] Publicación directa en YouTube Data API v3
- [ ] TikTok (bloqueado por aprobación de API)

### Fase 4 — Métricas y ajustes
- [ ] Monitor diario de cuotas (cron 09:00)
- [ ] Pruebas de carga y escenarios de error

---

## 3. ADRs (Architecture Decision Records)

### ADR-001 — Split de almacenamiento: Cloudinary (imágenes) + R2 (videos)
- **Fecha:** Semana 1 del proyecto
- **Estado:** Activo
- **Decisión:** Cloudinary para imágenes, Cloudflare R2 para videos
- **Razón:** El plan gratuito de Cloudinary permite solo 25 créditos/mes — los videos de gran tamaño los agotarían en días. R2 ofrece almacenamiento muy económico para archivos grandes sin límite práctico.
- **Consecuencias:** Dos sistemas de storage a gestionar; los workflows deben enrutar por tipo de activo.

### ADR-002 — Oracle Cloud Free Tier como infraestructura principal
- **Fecha:** Semana 1 del proyecto
- **Estado:** Activo
- **Decisión:** Usar Oracle Cloud VM gratuita (VM.Standard.A1.Flex ARM o E2.1.Micro) en lugar de n8n Cloud o un VPS de pago.
- **Razón:** Costo cero es un requisito de viabilidad del proyecto en esta etapa.
- **Consecuencias:** La instancia ARM tiene limitaciones (forma A1 no siempre disponible al crear — script `retry-a1-instance.sh`); si Oracle cambia las políticas de Free Tier, migración necesaria.

### ADR-003 — TikTok Plan B: entrega manual vía Telegram
- **Fecha:** Semana 2 del proyecto
- **Estado:** Activo
- **Decisión:** El Workflow 04 entrega el paquete de TikTok por Telegram para publicación manual.
- **Razón:** La API de TikTok Content Posting requiere aprobación que no está garantizada. No se puede asumir acceso.
- **Consecuencias:** `TIKTOK_API_APPROVED=false` por defecto. Cuando (y si) se apruebe, activar con `true` y activar la rama de API en WF4.

### ADR-004 — PostgreSQL en lugar de SQLite para n8n
- **Fecha:** Semana 1 del proyecto
- **Estado:** Activo
- **Decisión:** n8n usa PostgreSQL como backend de estado.
- **Razón:** SQLite no soporta escrituras concurrentes. Con múltiples workflows activos simultáneamente, SQLite causaría bloqueos.
- **Consecuencias:** Requiere PostgreSQL en el mismo Docker Compose; añade un servicio más al stack.

### ADR-006 — Gemini 3 Flash Preview como modelo de generación
- **Fecha:** 2026-04-30
- **Estado:** Activo
- **Decisión:** Usar `gemini-3-flash-preview` para generación de contenido.
- **Razón:** `gemini-1.5-flash` fue deprecado y `gemini-2.0-flash` dejó de aceptar nuevos usuarios. `gemini-2.5-flash` funciona pero devuelve 503 frecuentemente por alta demanda. `gemini-3-flash-preview` tiene disponibilidad consistente.
- **Consecuencias:** El modelo es preview y puede cambiar. `maxOutputTokens` debe ser al menos 8192 para que la respuesta JSON completa no se trunque.

### ADR-007 — Visión multimodal vía URL pública en prompt de texto
- **Fecha:** 2026-04-30
- **Estado:** ❌ **REFUTADO (2026-10-02)** — reemplazado por ADR-011
- **Prueba de refutación:** con la URL de Cloudinary de *La clase de griego* en el texto, `gemini-3-flash-preview` describió en tres corridas un Listerine, un vino chileno y un portátil Lenovo. La API no descarga URLs escritas en el prompt; el modelo inventa. Con la imagen enviada como `inline_data` la describió correctamente. El texto original se conserva abajo solo como registro histórico.
- **Decisión:** Pasar la URL pública de la imagen (Cloudinary) directamente en el prompt de texto de Gemini, en lugar de usar inlineData o File API.
- **Razón:** n8n 2.12.3 usa `filesystem-v2` para almacenar binarios descargados con `responseFormat: "file"`, haciendo imposible extraer base64 accesible. La File API de Gemini requiere multipart upload que es difícil de construir en n8n 2.12.3. Sin embargo, `gemini-3-flash-preview` puede analizar imágenes desde URLs públicas cuando la URL está incluida en el texto del prompt: `La imagen está disponible en: https://res.cloudinary.com/...`.
- **Consecuencias:** Gemini ahora "ve" la imagen y genera contenido preciso para el tema detectado. No se requiere descarga de binarios ni File API. Las imágenes deben tener URL pública accesible (Cloudinary lo garantiza).

### ADR-008 — HTTP Request nodes con `specifyBody: "json"` + `jsonBody` (no `body`)
- **Fecha:** 2026-04-30
- **Estado:** Activo — regla para todos los nodos HTTP
- **Decisión:** En n8n 2.12.3, todos los nodos HTTP Request que envían JSON deben usar `specifyBody: "json"` + `jsonBody` en lugar de `body` + `contentType: "json"`.
- **Razón:** n8n 2.12.3 auto-añade `bodyParameters: { parameters: [{"name": "", "value": ""}] }` cuando se configura `contentType: "json"` sin `specifyBody`. Esto causa que el campo `body` sea ignorado y se envíe `{"":""}`.
- **Consecuencias:** Todos los nodos HTTP que envían JSON deben seguir este patrón. Ya aplicado en WF01, WF02, WF03.

### ADR-010 — Mensaje de revisión dividido en 2 partes (Telegram)
- **Fecha:** 2026-04-30
- **Estado:** Activo
- **Decisión:** El mensaje de revisión HITL en Telegram se envía en 2 mensajes separados: (1) media + caption de Instagram + botones, (2) texto con captions completos de YouTube y TikTok.
- **Razón:** Telegram limita los captions de media a 1024 caracteres. Un solo mensaje con Instagram + YouTube + TikTok truncaba los captions de YouTube a 150 chars. Dividiendo en 2 mensajes, cada plataforma muestra su texto completo.
- **Consecuencias:** El aprobador recibe 2 notificaciones por contenido. Los botones de acción (aprobar/editar/regenerar/descartar) solo aparecen en el primer mensaje. El segundo mensaje es informativo solo.

### ADR-011 — Visión con la imagen enviada como datos (`inline_data`)
- **Fecha:** 2026-10-02
- **Estado:** Aceptado (se implementa en la Fase 3)
- **Decisión:** la imagen viaja a Gemini como base64 en `inline_data`, obtenida en un Code node con `this.helpers.getBinaryDataBuffer()`.
- **Razón:** prueba directa (ver ADR-007). El bloqueo `filesystem-v2` de n8n se resuelve con ese helper, que lee el binario sin importar dónde está guardado.
- **Consecuencias:** Cloudinary deja de ser necesario para la visión; sigue sirviendo para variantes de tamaño y URLs públicas de publicación.

### ADR-012 — Una sola entrada de Telegram y subworkflows
- **Fecha:** 2026-10-02
- **Estado:** Aceptado (Fase 3)
- **Decisión:** un único workflow con Telegram Trigger (`message` + `callback_query`, con `secret_token`) despacha a subworkflows mediante `Execute Workflow`. Se eliminan las llamadas HTTP entre workflows por la URL pública.
- **Razón:** Telegram admite un solo webhook por bot. WF01 y WF03 se lo quitaban mutuamente y los botones de aprobación no llegaban a ningún flujo.
- **Consecuencias:** se reemplazan los gotchas "webhook se reasigna a WF03" y los triggers HTTP entre flujos.

### ADR-013 — Costo de Gemini: proyecto sin facturación, con respaldo de pago
- **Fecha:** 2026-10-02 · **Revisado:** 2026-10-07 (T-0011)
- **Estado:** Aceptado (decisión híbrida, 2026-10-07)
- **Decisión:** el flujo usa el proyecto de AI Studio **`SGCD-Gratis`** (antes `letiende-sgcd`; `gen-lang-client-0504667110`, cuenta `letiende.co@gmail.com`), en **Nivel gratuito**, sin facturación: costo cero garantizado. El proyecto de pago **`SGCD-Prepago`** (antes «Contenidos n8n»; `gen-lang-client-0772425569`, Nivel 1, prepago con tope de COP 5.000) queda como respaldo **sin usar**; solo se activa si los datos de `pipeline_steps` muestran que la cuota gratuita no alcanza.
- **Razón:** la decisión provisional del 2026-10-03 era medir el consumo con la cuenta de pago, pero el flujo aún no completa un ciclo: no hay nada que medir y cada prueba de las Fases 2 y 3 cobraría. Hay un solo proyecto gratuito: no se multiplican cuotas (plan §3).
- **Consecuencias:** ante un 429 el item pasa a `waiting_quota` y se reintenta tras el reinicio diario (medianoche del Pacífico). Google puede usar el contenido de la capa gratuita para mejorar sus productos (aceptado: es contenido que se publica). La clave nueva (sufijo `ND5Q`) está en `credentials.env` y **en producción desde el 2026-10-07** (`.env` de la VM, con copia `.env.bak`; verificado dentro del contenedor). La clave de pago (`oUDQ`) ya no la usa n8n.

**Límites del proyecto `SGCD-Gratis` (Nivel gratuito), leídos en AI Studio el 2026-10-07:**

| Modelo (ID de la API) | RPM | TPM | RPD | Nota |
|---|---|---|---|---|
| Gemini 3.1 Flash-Lite (`gemini-3.1-flash-lite`) | 15 | 250K | 500 | Candidato para extracción visual |
| Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) | 15 | 250K | 500 | Candidato para redacción |
| Gemini 3 Flash (`gemini-3-flash-preview`, el actual) | 5 | 250K | 20 | |
| Gemini 3.5 / 3.6 / 3.7 / 3.8 Flash | 5 | 250K | 20 | Cada uno con cuota propia |
| Gemini 2.5 Flash / 2.5 Flash-Lite | 5 / 10 | 250K | 20 | |
| Gemma 4 26B / 31B | 30 | 16K | 14.4K | TPM bajo: una imagen puede no caber |
| Gemini 2.5 Pro, 3.1 Pro, generación de imagen y video | 0 | 0 | 0 | No disponibles sin facturación |

Comprobado por la API con la clave nueva: `gemini-3-flash-preview`, `gemini-3.1-flash-lite` y `gemini-3.5-flash-lite` responden 200.

**Capacidad preliminar (plan §3), suponiendo 2 llamadas por pieza por modelo** (`r` y `g` aún sin medir): con los dos pasos en modelos Flash-Lite, ⌊500 × 7 × 0,8 ÷ 2⌋ = **1.400 piezas/semana**; si la redacción usa un modelo Flash (20 RPD), el límite baja a **56 piezas/semana**. Recalcular con datos de `pipeline_steps`.

### ADR-014 — n8n-mcp local y entorno de desarrollo
- **Fecha:** 2026-10-02
- **Estado:** Aceptado (servidor instalado; la instancia dev llega en la Fase 1)
- **Decisión:** usar el servidor MCP `n8n-mcp` (MIT) en local, versión fijada, lanzado por `scripts/n8n-mcp.sh`, que carga `credentials.env` en tiempo de ejecución y desactiva la telemetría. Registrado en Claude Code con ámbito local: `claude mcp add -s local n8n-mcp -- "$(pwd)/scripts/n8n-mcp.sh"`. Los workflows se construyen en una instancia n8n de desarrollo en Docker local (`N8N_MCP_TARGET=dev`) y no en producción.
- **Razón:** el servicio hosted (`dashboard.n8n-mcp.com`) limita el plan gratuito a 100 llamadas/día, insuficientes para la Fase 3, y exige entregar la API key de n8n a un tercero. El servidor valida contra el esquema real de los nodos, que ataca la causa de los JSON escritos a mano con versiones viejas. El propio proyecto advierte no editar producción con IA.
- **Consecuencias:** las herramientas de gestión no funcionan contra producción hasta restablecer HTTPS (Fase 0). La base de nodos del servidor (n8n 2.41.4) solo coincide con la instancia después de la Fase 1. Actualizar el servidor es un cambio deliberado de `N8N_MCP_VERSION`.

### ADR-015 — Caddy en lugar de nginx + certbot
- **Fecha:** 2026-10-03
- **Estado:** Aceptado e implementado (T-0013)
- **Decisión:** Caddy 2.11.6 reemplaza a nginx como reverse proxy. Certificado de Let's Encrypt emitido y renovado por Caddy; certificado y cuenta ACME en el volumen `caddy_data`. Se deshabilitó `certbot.timer` en la VM.
- **Razón:** el certificado venció en junio porque certbot corría en el host con el plugin de nginx mientras nginx estaba en Docker: la renovación nunca funcionó, sin avisos. Con Caddy no hay un segundo componente que coordinar.
- **Consecuencias:** `nginx.conf` eliminado. El certificado actual vence el 2027-01-01; Caddy renueva ~30 días antes. Si el DNS deja de apuntar a la VM o se cierra el puerto 80, la renovación falla: la alerta de la Fase 7 debe vigilar la fecha de vencimiento.

### ADR-016 — Instagram con Unified login y token de usuario del sistema
- **Fecha:** 2026-12-15
- **Estado:** Aceptado (T-0042)
- **Decisión:** la publicación usa la app de Meta «Le Tiende - SGCD» (del portafolio comercial) con **API Setup with Unified login**: host `graph.facebook.com`, ID y clave secreta de la app de Meta, token de usuario del sistema sin vencimiento y `appsecret_proof` obligatorio («Requerir clave secreta» activado). Token y firma irán juntos en una credencial Custom Auth de n8n.
- **Razón:** la consola solo ofrece esa configuración para la app; además elimina el refresco del token de 60 días que exigía Instagram Login.
- **Consecuencias:** el token trae `instagram_manage_messages` (fijo en la configuración) y ve también `bar23.co`: riesgo aceptado, mitigado por la firma y por el ID de destino fijo (`SGCD_INSTAGRAM_ACCOUNT_ID`). Si se cambia el token hay que recalcular la firma. La alerta A07 pasa a ser «token inválido», no «token por vencer». Detalle en `docs/fase5-diseno-instagram.md`.

### ADR-009 — Eliminación de nodos Merge v3
- **Fecha:** 2026-04-30
- **Estado:** Activo
- **Decisión:** Eliminar todos los nodos Merge v3 y conectar las ramas directamente al destino.
- **Razón:** Merge v3 en n8n 2.12.3 crashea consistentemente tras redeploy vía PUT, en todos los modos probados (`passThrough` → "Cannot read properties of undefined (reading 'execute')", `combine` + `multiplex` → requiere items de ambos inputs, `combine` + `mergeByPosition` → requiere "Fields to Match"). Conectar múltiples fuentes al mismo nodo HTTP funciona correctamente.
- **Consecuencias:** Sin Merge, `$json[0].id` ya no funciona (Supabase devuelve objeto único, no array). Referencias entre workflows deben usar `$('NodeName').first().json.id` en Code nodes, o pasar el UUID explícitamente.
- **Fecha:** Post-diseño inicial (migration-001)
- **Estado:** Temporal — se eliminará cuando exista publicación directa
- **Decisión:** Agregar el estado `ready_to_publish` entre `publishing` y `published`.
- **Razón:** El Workflow 04 empaqueta y entrega el contenido por Telegram, pero no publica directamente. Se necesita un estado que indique "paquete entregado, publicación manual pendiente".
- **Consecuencias:** Cuando se implemente publicación directa en RRSS, este estado puede eliminarse del CHECK constraint.

---

## 4. Dependencias instaladas

| Paquete | Versión en uso | Disponible (2026-10-02) | Entorno | Archivo |
|---|---|---|---|---|
| n8n | 2.41.6 (fijada; antes 2.12.3 con `latest`) | 2.41.6 | Docker VM y dev | `infrastructure/docker-compose.yml`, `infrastructure/docker-compose.dev.yml` |
| postgres | 15-alpine | 18-alpine | Docker VM | `infrastructure/docker-compose.yml` |
| Caddy | 2.11.6-alpine (reemplazó a nginx) | — | Docker VM | `infrastructure/docker-compose.yml`, `infrastructure/Caddyfile` |
| Gemini | `gemini-3-flash-preview` | 3.8/3.5 Flash, 3.5/3.1 Flash-Lite, Gemma 4 | API | `n8n-workflows/02-generacion.json` |
| Lambda runtime | Node 20 (sin soporte desde 2026-04) — nunca desplegada | Node 24 LTS | Lambda | `lambda/video-processor/Dockerfile` |
| @aws-sdk/client-s3 | ^3.0.0 | 3.1145.0 | Lambda | `lambda/video-processor/package.json` |
| jest | ^29 | 30.5.2 | Lambda (dev) | `lambda/video-processor/package.json` |
| FFmpeg | Sistema (dnf install) | — | Lambda Docker | `lambda/video-processor/Dockerfile` |

---

## 5. Configuraciones vigentes

| Servicio | Configuración | Valor |
|---|---|---|
| Oracle VM | IP pública | 150.136.139.189 |
| n8n | Dominio | n8n.letiende.co |
| Supabase | Project ref | iljbfgbndwfaqacxthty |
| Cloudinary | Cloud name | letiende |
| R2 | Endpoint | https://424b011991022bd9f953ebc622e59f4f.r2.cloudflarestorage.com |
| Telegram | Approver chat ID | Ver `credentials.env` (el grupo `-5249716260` pasó a supergrupo `-1003705412788`) |
| Telegram | Admin chat ID | Supergrupo «Gestión de contenidos de Le Tiende», `-1003705412788` (comprobado el 2026-10-14) |
| AWS | Region | us-east-1 |
| n8n | Executions data max age | 336 horas (14 días) |

---

## 6. Patrones de código establecidos

### Llamada a Supabase desde n8n (HTTP node)

```javascript
// GET con filtro
URL: {{ $env.SUPABASE_URL }}/rest/v1/content_items?id=eq.{{ $json.content_item_id }}&select=*
Headers: { "apikey": "{{ $env.SUPABASE_SERVICE_ROLE_KEY }}", "Authorization": "Bearer {{ $env.SUPABASE_SERVICE_ROLE_KEY }}" }

// PATCH (actualizar)
Method: PATCH
URL: {{ $env.SUPABASE_URL }}/rest/v1/content_items?id=eq.{{ $json.content_item_id }}
Headers: + "Content-Type": "application/json", "Prefer": "return=representation"
Body: { "status": "processing", "updated_at": "{{ $now.toISO() }}" }
```

### Llamada a Gemini Flash desde n8n

```javascript
Method: POST
URL: https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent
Headers: { "x-goog-api-key": "{{ $env.GEMINI_API_KEY }}", "Content-Type": "application/json" }
Body: {
  "system_instruction": { "parts": [{ "text": "SYSTEM_PROMPT" }] },
  "contents": [{ "parts": [{ "text": "USER_PROMPT" }] }],
  "generationConfig": { "temperature": 0.7, "maxOutputTokens": 2048 }
}
```

### Notificación de error a Telegram

```javascript
// Siempre incluir en el nodo Error Trigger de cada workflow
Method: POST
URL: https://api.telegram.org/bot{{ $env.TELEGRAM_BOT_TOKEN }}/sendMessage
Body: {
  "chat_id": "{{ $env.TELEGRAM_ADMIN_CHAT_ID }}",
  "text": "❌ Error en {{ $workflow.name }}: {{ $json.error.message }}"
}
```

---

## 7. Gotchas conocidos

| Situación | Causa | Solución |
|---|---|---|
| R2 con AWS CLI da error de "chunked encoding" | La API de R2 no acepta chunked transfer encoding | Usar Python boto3 con `payload_signing_enabled=False` (ver `setup-r2.sh`) |
| "Environment Variables" en n8n es Enterprise | La UI de n8n Enterprise tiene una sección dedicada; en free tier no existe | Inyectar todas las variables en `docker-compose.yml` bajo `n8n.environment` |
| `exec_sql` en Supabase REST no funciona | Supabase no expone RPC de SQL genérico por defecto | Usar `psql` directo o el SQL Editor en `https://iljbfgbndwfaqacxthty.supabase.co` |
| IDs de credenciales hardcodeados en workflows JSON | n8n referencia credenciales por ID interno | Crear las credenciales ANTES de importar los workflows, con los nombres exactos (ver `docs/fase2-setup-n8n.md`) |
| Workflow 04 no publica en RRSS | Diseño actual: entrega manual por Telegram | El estado `ready_to_publish` indica que el paquete fue enviado al aprobador; la publicación directa está en el roadmap |
| Shape A1 de Oracle no siempre disponible al crear | Disponibilidad limitada de instancias ARM gratuitas | Usar `scripts/retry-a1-instance.sh` que reintenta hasta encontrar disponibilidad |
| n8n webhook URL cambia si se recrea el contenedor | n8n genera el webhook ID al crear el nodo | Al importar un workflow nuevo, verificar y actualizar el webhook en @BotFather si cambió |
| **n8n: Merge v3 crashea tras redeploy** | n8n 2.12.3: Merge v3 en `passThrough` crashea con "Cannot read properties of undefined (reading 'execute')" después de PUT | Eliminar Merge v3. Conectar múltiples fuentes directo al nodo destino. n8n acepta múltiples conexiones entrantes a un HTTP Request. |
| **n8n: `body` ignorado en HTTP Request** | n8n 2.12.3 auto-añade `bodyParameters` vacíos cuando `contentType: "json"` sin `specifyBody` | Usar `specifyBody: "json"` + `jsonBody` en todos los nodos HTTP con JSON. |
| **n8n: `httpHeaderAuth` no envía `apikey`** | Tras redeploy, la credencial `httpHeaderAuth` de Supabase no incluye el header `apikey` | Añadir header `apikey` explícito con `={{ $env.SUPABASE_SERVICE_ROLE_KEY }}` en cada nodo Supabase. |
| **n8n: binarios como `filesystem-v2`** | `responseFormat: "file"` guarda referencia `"filesystem-v2"`, no datos accesibles como base64 | No usar inlineData para Gemini. Solución adoptada: pasar URL pública de Cloudinary en el prompt de texto. Gemini 3 Flash Preview analiza la imagen desde la URL. |
| **n8n: `$()` no resuelve en body de HTTP Request** | `$('NodeName')` en expresiones de body (`"={{ ... }}"`) no resuelve correctamente | Usar Code node para preparar el payload, luego HTTP Request con `$json`. |
| **Gemini: 1.5 Flash deprecado** | Modelo `gemini-1.5-flash` ya no existe | Usar `gemini-3-flash-preview` con `maxOutputTokens: 8192`. |
| **Gemini: respuesta JSON truncada** | `maxOutputTokens: 2048` insuficiente para JSON con caption + hashtags + todas las plataformas | Subir a `8192`. Verificar `finishReason` en la respuesta. |
| **Telegram: webhook se reasigna a WF03** | Telegram admite un solo webhook por bot; WF01 y WF03 tienen cada uno su Telegram Trigger | ~~Re-ejecutar `setWebhook` a WF01~~ (dejaba sin destino los botones). Resuelto (T-0033): router único (ADR-012) con el webhook registrado por `scripts/set-telegram-webhook.py`; WF01 y WF03 desactivados porque un Telegram Trigger activo vuelve a registrar su webhook cada vez que n8n arranca. |
| **SSL vencido sin aviso** | Certbot instalado en el host con plugin nginx, pero nginx corre en Docker: la renovación nunca funcionó | Resuelto con Caddy (ADR-015). Vigilar la fecha de vencimiento en el monitor de la Fase 7. |
| **Gemini "ve" una URL escrita en el texto** | Falso: la API no descarga URLs del prompt y el modelo inventa con total seguridad | Enviar la imagen como `inline_data` (ADR-011). |
| **`error_log` rechaza el INSERT** | Los manejadores de error envían `created_at`, que no existe en la tabla | Alinear el payload con el esquema real; probar el manejador de errores forzando un fallo. |
| **n8n-mcp: "SSRF protection: Localhost access is blocked"** | n8n-mcp bloquea localhost por defecto | Solo para la instancia dev: `WEBHOOK_SECURITY_MODE=moderate` (ya en `scripts/n8n-mcp.sh` con `N8N_MCP_TARGET=dev`). |
| **n8n arranca despacio y `/healthz` miente** | En la VM de 1 vCPU, `/healthz` responde 200 mientras n8n aún migra la base; la API devuelve 404 durante ~2 min más y los workflows no han activado | Esperar a `/healthz/readiness` y a que la API de workflows responda (lo hace `scripts/deploy-n8n.sh`) |
| **`sh script.sh` rompe con `syntax error near unexpected token '<'`** | En macOS `sh` es bash en modo POSIX: no admite `< <(...)` | Los scripts llevan un guard que se relanza con bash; evitar sustitución de procesos |
| **zsh: `$VAR:texto` se interpreta como modificador** | `$ORACLE_VM_IP:letiende-sgcd` aplica `:l` (minúsculas) y rompe el destino de `scp` | Siempre `"${VAR}:ruta"` con llaves |
| **El clasificador del modo automático bloquea acciones sobre producción** | `scp`/`ssh` que escriben en la VM y `docker compose up` se tratan como despliegue | Operaciones acotadas en un script revisado y una regla de permiso exacta (`Bash(bash scripts/deploy-n8n.sh --apply:*)` en `.claude/settings.local.json`, ignorado por git) |
| **Contraseñas en `credentials.env`** | El archivo se carga con `source` de bash: los caracteres especiales (`$ & ! # \` espacios) exigen comillas simples | Usar contraseñas alfanuméricas generadas: no necesitan comillas. Si tiene especiales, comillas simples y codificar en `SUPABASE_DB_URL` (`&`→`%26`, `$`→`%24`, `!`→`%21`). |
| **R2: `ListBuckets` da AccessDenied** | El token de R2 está acotado a los buckets del proyecto, no a la cuenta | Normal: verificar con `list-objects-v2 --bucket letiende-raw-assets`. |
| **n8n 2.x: `access to env vars denied`** | n8n 2.x bloquea `$env` en expresiones y Code nodes por defecto; la clave llega vacía y Supabase responde `401 No API key found in request` | `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` en el compose (ya aplicado). Retirar cuando los secretos pasen a credenciales de n8n (Fase 3) |
| **n8n: Switch con más conexiones que reglas** | Con N reglas el Switch v3 solo tiene N salidas; la salida N (respaldo) existe únicamente con `options.fallbackOutput: "extra"`. Sin él las conexiones a esa salida se pierden en silencio | Activar `fallbackOutput: extra` (hecho en WF03 y WF04, T-0020) |
| **n8n: `{{ }}` sin `=` inicial** | Un parámetro con expresión mezclada con texto sin el prefijo `=` se envía literal (alertas de error con `{{ $json.message }}`) | Prefijar `=`; `validate_workflow` (perfil `runtime`) lo detecta |
| **n8n: `webhookId` ausente en un trigger** | Si el JSON no trae `webhookId`, n8n genera uno nuevo en cada despliegue y cambia la URL registrada en Telegram | Guardar el `webhookId` vivo en el JSON del repo (WF03: `f9ce94dd-…`) |
| **Supabase: autenticación en nodos HTTP** | `credentials` dentro de `parameters` n8n las ignora; la credencial `httpHeaderAuth` no envía `apikey` | Patrón único: `authentication: none` + headers `apikey` y `Authorization` con `$env.SUPABASE_SERVICE_ROLE_KEY` (requiere `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`) |
| **`error_log`: columnas reales** | Solo `occurred_at`, `workflow`, `content_item_id`, `error_type`, `error_message`, `stack_trace`, `resolved`. `created_at`, `error_details` y `error_data` dan 400 | Cuerpo único de los 5 manejadores (T-0020) |
| **`N8N_BASIC_AUTH_*` sin efecto** | Desde n8n 1.x la autenticación es la cuenta owner; esas variables se ignoran | Quitar del compose (Fase 1); proteger con owner + 2FA. |
| **Supabase: respuesta como objeto, no array** | Con `return=representation`, Supabase devuelve un objeto único (no `[{...}]`) | Usar `Array.isArray(data) ? data[0] : data` en Code nodes. |
| **Supabase: columnas desconocidas dan 400** | PostgREST rechaza columnas que no existen en la tabla | Verificar el schema de Supabase antes de enviar campos en el body. `asset_provider`, `file_name`, `mime_type`, `file_size`, `telegram_chat_id`, `suggested_time_note` NO existen en `content_items`. |
| **n8n 2.x: `URL is not defined` en un Code node** | El sandbox de task runners (n8n 2.41.6) no expone el global `URL`, aunque la skill `n8n-code-javascript` dice que sí | Analizar con una expresión estricta (ver `Validar entrada` en WF10) |
| **n8n 2.x: `$('Nodo').first()` vacío desde una rama de error** | Desde un nodo alcanzado por la salida de error, `first()` sin argumentos lee la salida 1 del nodo referido (`all()` da `[]`) | Pedir la salida 0: `$('Nodo').first(0, 0)` |
| **Gemini: 503 «high demand» en el nivel gratuito** | `gemini-3.1-flash-lite` devolvió 503 en 3 de 6 llamadas el 2026-10-14, incluso tras 4 intentos (1/2/4 s) | El subworkflow cierra el paso como `failed` (`gemini_http`) y avisa. WF10 y WF11 usan `gemini-3.5-flash-lite` (sin 503 en 80 llamadas) y, si falla de forma persistente, el alterno `gemini-3.1-flash-lite`; el reintento diferido queda para el orquestador (T-0027) |
| **Cloudinary: upload_preset requerido** | Tras redeploy, Cloudinary trata el upload como "unsigned" y exige preset | Crear preset `letiende_sgcd` (unsigned, folder=raw) y añadir `upload_preset` + `api_key` al form. |

---

## 8. Documentos de referencia

| Documento | Ruta | Contenido |
|---|---|---|
| CLAUDE.md | `./CLAUDE.md` | Instrucciones de trabajo para agentes IA, plan de fases |
| PRD.md | `docs/PRD.md` | Requisitos de producto, roadmap, casos de uso |
| tech-specs.md | `docs/tech-specs.md` | Arquitectura, stack, endpoints, contratos de API |
| MEMORY.md | `docs/MEMORY.md` | Este archivo — estado, ADRs, gotchas |
| TODO.md | `docs/TODO.md` | Motor JIT — exactamente 2 tareas atómicas activas |
| Guía de infraestructura | `docs/fase1-guia-replicable.md` | Setup completo desde cero (Fase 1) |
| Setup de n8n | `docs/fase2-setup-n8n.md` | Credenciales y configuración de n8n antes de importar workflows |
| Spec técnica legacy | `docs/especificaciones-tecnicas.md` | Referencia histórica de diseño original |
| Credenciales | `docs/credenciales.md` | Dónde y cómo obtener cada credencial |
| Comandos Telegram | `docs/telegram-commands.md` | Referencia de usuario final del bot |

---

## 9. Contexto de la sesión actual

**2026-10-02 — Reinicio del proyecto (T-0006, T-0007):**
- Repo reorganizado: documentos en `docs/`, tracking de esfuerzo en `metrics/`, rama `master` → `main` protegida, escaneo de secretos (gitleaks y push protection).
- Diagnóstico completo (ver `docs/plan-actualizacion.md` §1): servicio caído por SSL vencido; flujo sin un solo ciclo completo; ADR-007 refutado con pruebas; conflicto de webhooks en Telegram; manejador de errores roto.
- Decisiones del usuario: el equipo es de 3 personas (5 pronto) y todos revisan en un grupo de Telegram con opción de objetar; el paquete manual basta por ahora y la siguiente fase es la publicación automática en Instagram (cuenta Creator vinculada); se acepta la capa gratuita de Gemini; todos los datos de prueba se pueden borrar; el set dorado se arma con publicaciones reales de Instagram.
- **Credenciales rotadas (T-0008, 2026-10-02):** contraseña de la base de Supabase, token de gestión de Supabase y claves de R2 (token acotado a los 3 buckets `letiende-*`). Las viejas fueron rechazadas; las nuevas verificadas (REST, base de datos, API de gestión, lectura/escritura en los 3 buckets) y n8n en la VM recreado con las claves de R2 nuevas. **El token de gestión de Supabase vence ~2026-12-31** (90 días): renovarlo antes de esa fecha.

- **Respaldo (T-0009):** `bash scripts/backup.sh [--verify]` deja en `backups/<fecha>/` (ignorado por git, permisos 700) los workflows vivos, el dump de la base de n8n, la configuración de la VM y el esquema `public` de Supabase, con `SHA256SUMS`. Restauración probada: 5 workflows, 4 credenciales, 1.465 ejecuciones. Los workflows se exportan por túnel SSH a `localhost:5678`, así que funciona con el certificado vencido. **Las credenciales dentro del dump de n8n están cifradas con `N8N_ENCRYPTION_KEY`** (guardada en el `.env` de la VM y en `credentials.env`): sin esa clave el respaldo no las recupera.
- **Hallazgo:** WF04 vivo en n8n tiene 26 nodos y el JSON del repo 25; los demás workflows coinciden en número de nodos. Revisar al reconstruir en la Fase 3: el repo no es la fuente de verdad de WF04.

- **Mantenimiento de la VM (T-0012, 2026-10-02):** `apt upgrade` de 63 paquetes y dos reinicios (el kernel 1013 salió durante la sesión). Kernel 6.17.0-1007 → 7.0.0-1013, Docker 29.3 → 29.8, containerd 2.2 → 2.3. Los 3 contenedores volvieron solos (`restart: always`), `healthz` responde `ok` y la base de n8n conserva sus 5 workflows. n8n se sigue ejecutando en la 2.12.3 (la actualización es la Fase 1). Ubuntu 26.04 no se instala: 24.04 tiene soporte hasta 2029. Memoria libre tras el arranque: ~590 MB disponibles.
- **Log de n8n:** "Failed to start Python task runner… Python 3 is missing". Es esperable: los workflows usan solo Code nodes de JavaScript.

- **HTTPS (T-0013, 2026-10-03):** Caddy emitió el certificado (Let's Encrypt, válido hasta 2027-01-01) y responde `HTTP/2 200` en `/healthz` sin `-k`. Persiste al reiniciar el contenedor. El editor, la API (5 workflows activos) y la redirección HTTP→HTTPS funcionan. El webhook de Telegram mostraba `Connection refused` de las horas de corte; `pending_update_count` en 0.
- **Lección del despliegue:** el primer `compose up` falló porque el puerto 80 aún lo tenía nginx; el contenedor de Caddy quedó creado con el `resolv.conf` del host (`127.0.0.53`) y no resolvía DNS. Se arregló con `docker compose up -d --force-recreate caddy`. Si un contenedor falla al crearse, recrearlo, no solo reiniciarlo.

- **Instancia de desarrollo (T-0014, 2026-10-03):** n8n **2.41.6** (la etiqueta `stable` de Docker Hub, fijada) + PostgreSQL 15 en Docker, solo en `127.0.0.1:5678`. Arranque: `set -a && source credentials.env && set +a && docker compose -f infrastructure/docker-compose.dev.yml up -d` (Docker Desktop con el disco `Auxiliar` montado). Owner `dev@letiende.local`; contraseña, clave de cifrado y contraseña de la base son propias de desarrollo y viven en `credentials.env` (`N8N_DEV_*`). API key de desarrollo (`N8N_DEV_API_KEY`, 106 scopes, sin vencimiento: solo vale para esa instancia). n8n-mcp con `N8N_MCP_TARGET=dev` lista 0 workflows; el script activa `WEBHOOK_SECURITY_MODE=moderate` solo para dev, porque n8n-mcp bloquea localhost por defecto. Contra producción (`prod`, por defecto) lista los 5 workflows ya con HTTPS.
- **Gemini con facturación (2026-10-03):** el usuario indicó que la cuenta de AI Studio ya es de pago. Esto contradice ADR-013; la tarea T-0011 pasa a ser decidir la estrategia de costo.

- **Compatibilidad con n8n 2.41.6 (T-0015, 2026-10-03):** los 5 workflows del respaldo `2026-10-02_1859` (los vivos, no los del repo) se importaron a dev por la API REST, inactivos. n8n 2.41.6 los aceptó y los guardó **idénticos** (mismos nodos, `typeVersion`, parámetros y conexiones): ningún nodo rechazado ni modificado. Validación con `n8n_validate_workflow` (perfil `runtime`, n8n-mcp 2.91.0, `N8N_MCP_TARGET=dev`). IDs en dev: 01 `MqmV7oZTABtzTDD2`, 02 `u2UijuWG2PAGFblR`, 03 `4rH10xcsEIKuw2YD`, 04 `hS0gSKQVT2We6d4J`, 05 `C3vBtqFbBskFnMxH`.

  | Workflow | Nodos | Errores | Advertencias | `typeVersion` obsoleta | Causa de los errores |
  |---|---|---|---|---|---|
  | 01 Ingesta | 22 | 1 | 2 | 14 | Texto con expresión sin prefijo `=` (Telegram de error); 2 nodos de video inalcanzables |
  | 02 Generación | 20 | 1 | 0 | 10 | Texto con expresión sin prefijo `=` (Telegram de error) |
  | 03 Revisión HITL | 32 | 9 | 2 | 27 | 2 Switch con conexiones a salidas inexistentes; 7 nodos con `credentials` dentro de `parameters` |
  | 04 Publicación | 26 | 3 | 3 | 21 | 3 Switch con conexiones a salidas inexistentes |
  | 05 Métricas | 27 | 5 | 1 | 12 | URL con expresión sin `=`; 4 nodos con `credentials` dentro de `parameters`; 1 nodo inalcanzable |

  Versiones obsoletas (vigente en 2.41.6): `httpRequest` 4 → 4.5 (52 nodos), `switch` 3 → 3.4, `if` 2 → 2.3, `telegram` 1/1.2 → 1.2, `webhook` 2 → 2.1, `scheduleTrigger` 1.1/1.2 → 1.4, `telegramTrigger` 1 → 1.5, `respondToWebhook` 1 → 1.5, `wait` 1 → 1.1, `merge` 3 → 3.2. `code` 2 y `splitInBatches` 3 están al día. Las versiones antiguas siguen siendo ejecutables.
  - **Los errores son defectos previos de los JSON, no efecto de la versión.** Los Switch de WF03/WF04 tienen una sola regla y conectan a la salida 1, que solo existe con `options.fallbackOutput: "extra"`: la rama «imagen»/«no» probablemente nunca ejecuta. Es una hipótesis sin probar, pero encaja con que el flujo nunca completó un ciclo. WF03 y WF05 llevan `credentials` en `parameters`, donde n8n las ignora.
  - **Límite de la medición:** solo cubre importación y validación estática. No se ejecutó ningún flujo en 2.41.6 (los nodos Telegram/Supabase/Gemini no se probaron con tráfico).
  - **Decisión: sí actualizar producción a 2.41.x antes de la Fase 3.** (1) Ningún workflow se rompe al importar, y el riesgo de runtime es bajo porque las versiones viejas de los nodos se conservan. (2) La Fase 3 se construye con n8n-mcp, cuya base de nodos es 2.41.4: producción en 2.12.3 impediría validar contra lo que realmente corre. (3) Quedarse en 2.12.3 mantiene una imagen `latest` sin fijar y los gotchas de Merge v3 y `body`. Mitigación: respaldo fresco con `scripts/backup.sh` justo antes, imagen fijada, y comprobar la memoria de la VM (954 MB) tras el arranque. Cuidado con el orden: las migraciones de la base de n8n no se revierten, así que el respaldo es el único retroceso.

- **Producción en n8n 2.41.6 (T-0016, 2026-10-03):** `bash scripts/deploy-n8n.sh --apply` (nuevo) recreó solo el servicio n8n con la imagen fijada. Compose limpio: sin `version` ni `N8N_BASIC_AUTH_*`, puerto 5678 en `127.0.0.1` (Caddy llega por la red interna; el respaldo usa túnel SSH; desde internet el 5678 no responde). Todas las migraciones terminaron; 5 de 5 workflows activos; `healthz` público 200; webhook de Telegram sin pendientes ni errores. **Memoria disponible: 441 MB antes → ~380 MB después** (954 MB de VM): cabe, pero con menos margen. El script exige un respaldo de menos de 1 hora, no revierte solo (las migraciones no se deshacen: la vuelta atrás es restaurar el respaldo) y por defecto solo simula.
  - **Lección:** la primera ejecución dio ✓ aunque la comprobación de workflows falló (n8n seguía arrancando y el script tapaba el error). Corregido: reintenta la API, espera a `/healthz/readiness` y sale con error si alguna comprobación falla.
  - **Pendiente de la Fase 1:** la salida exige 72 h estable con la memoria registrada. Revisar a partir del 2026-10-06 16:30: reinicios del contenedor, memoria y errores (ver backlog).
  - **Avisos de n8n 2.41.6 por atender en la Fase 3:** `WEBHOOK_URL` → `N8N_WEBHOOK_URL`; el modo de runners interno está obsoleto; fijar explícitamente `N8N_RUNNERS_TASK_TIMEOUT` y los límites del nodo Compression.

- **`pipeline_steps` (T-0017, 2026-10-03):** `supabase/migration-002-pipeline-steps.sql` crea la tabla y 3 vistas (`pipeline_step_stats`, `pipeline_stuck_steps`, `pipeline_daily_usage`). Probada en un Postgres 15 desechable con roles tipo Supabase: p50 = 6,00 s y p95 = 20,00 s sobre datos de prueba calculados a mano, 8 restricciones rechazan lo debido, `anon` y `authenticated` no acceden a la tabla, las vistas ni la secuencia, `service_role` inserta y actualiza, la cascada borra los pasos y las consultas usan los dos índices. **Aplicada en producción el 2026-10-03** con `apply_migration` (versión `20261003215755`), después de que el usuario agregara la regla de permiso `mcp__claude_ai_Supabase__apply_migration` (el clasificador la había bloqueado). Verificado en producción: RLS activado, sin privilegios para `anon`/`authenticated` en la tabla ni en las vistas, vistas con `security_invoker`, 4 índices, 0 filas. El asesor solo marca «RLS sin políticas» (INFO), que es lo buscado.
- **⚠️ Hallazgo de seguridad (asesor de Supabase, 2026-10-03):** las 5 tablas de `public` (`content_items`, `publish_log`, `metrics`, `quota_tracker`, `error_log`) tienen **RLS desactivado**: cualquiera con la `anon` key puede leer y modificar todas las filas. n8n no se vería afectado al activarlo, porque usa la service_role key, que ignora RLS. Además `public.update_updated_at` tiene `search_path` mutable. La corrección quedó como **T-0018**, aprobada por el usuario: activar RLS sin políticas, revocar privilegios a `anon`/`authenticated`, fijar `search_path` e indexar las 3 claves foráneas sin índice que marca el asesor de rendimiento. Antes hay que confirmar que ningún workflow usa la `anon` key.

- **RLS en las tablas originales (T-0018, 2026-10-07):** `supabase/migration-003-rls-tablas-existentes.sql` activa RLS sin políticas en `content_items`, `publish_log`, `metrics`, `quota_tracker` y `error_log`, revoca todo a `anon`/`authenticated`, fija `search_path = ''` en `update_updated_at` e indexa las 3 claves foráneas a `content_items`. Antes se confirmó que ningún workflow ni script usa la `anon` key (solo se pasa como variable en el compose, sin uso). Probada en un Postgres 15 desechable: antes `anon` leía; después queda denegado (select e insert, 10 combinaciones), `service_role` lee y escribe y el trigger `updated_at` sigue funcionando. **Aplicada en producción el 2026-10-07** (`apply_migration`, `rls_tablas_existentes`). Verificado por REST: `anon` recibe 401 `permission denied for table content_items`; la service_role recibe 200. Asesor de seguridad: sin `rls_disabled_in_public` ni `function_search_path_mutable`, solo INFO `rls_enabled_no_policy` (buscado). Asesor de rendimiento: INFO `unused_index` en los 3 índices nuevos, normal con tablas casi sin tráfico.

- **Cierre de Fase 1 y fallo de `$env` (T-0019, 2026-10-07):** 72 h de n8n 2.41.6 medidas el 2026-10-07 19:45Z: 0 reinicios y sin OOM en los 3 contenedores, n8n 277 MB, memoria disponible 405 MB (swap 512 MB de 2 GB), CPU ~0 %, `/healthz` 200, Telegram sin pendientes ni errores. **Pero desde el despliegue de T-0016 todas las ejecuciones fallaban** (250 de 250 en `error`; la última exitosa de WF04 fue el 2026-10-03 02:00Z): `access to env vars denied`. T-0016 solo comprobó que los workflows estuvieran activos, no que ejecutaran. Corregido el 2026-10-07 ~21:45Z con `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` (respaldo `2026-10-07_1627`, `deploy-n8n.sh --apply`; no se probó antes en dev). Resultado: WF04 `success` a las 22:00:44, memoria 333 MB tras el arranque, sin `env vars denied` en el log. **Lección:** verificar un despliegue con una ejecución real, no con «workflows activos». El clasificador bloqueó la edición del compose y el despliegue por «relajar una protección»; se resolvió con la línea añadida por el usuario y una regla de permiso en `settings.local.json`.
  - **Sigue fallando WF03** por defectos previos de los JSON (`credentials` dentro de `parameters`, `created_at` en `error_log`) → T-0020.

- **Gemini (T-0011, 2026-10-07):** decisión híbrida (ADR-013). Tabla de límites leída en AI Studio con la extensión de Chrome. Clave gratuita puesta en producción el mismo día (respaldo previo, `deploy-n8n.sh --apply`). Para cambiar un secreto en la VM: pasar el valor por stdin a un script que edita `.env`, nunca en el comando.

- **Workflows corregidos y desplegados (T-0020, 2026-10-07):** los 5 JSON de `n8n-workflows/` ahora son los **vivos** (respaldo `2026-10-07_1821`) con 26 nodos corregidos: autenticación de Supabase unificada (18 nodos HTTP), manejador de errores con columnas reales en los 5, salida de respaldo en 5 Switch (WF03: imagen/video y recordatorio/stall; WF04: 3) y 3 expresiones sin `=` (alertas de error de WF01/WF02 y una URL de WF05). Validación `runtime` con n8n-mcp: **5 de 5 sin errores** (3 avisos de nodos de video inalcanzables, previos). Dev los aceptó. Despliegue con el nuevo `scripts/deploy-workflows.sh --apply` (simula por defecto, exige respaldo de <1 h, reactiva y compara conteo de nodos; WF03 al final): 5 de 5 activos. Verificado: WF04 `success` a las 00:00:44Z; el cuerpo nuevo del manejador da 201 contra `error_log` (el anterior 400; fila de prueba marcada `resolved`). **Sin probar:** el disparo real del Error Trigger y WF03 (cron cada 6 h), que aún no había corrido. El webhook de Telegram cambió de ruta (UUID nuevo, mismo workflow y `callback_query`; sin errores ni pendientes) y su `webhookId` quedó fijado en el JSON.
  - **Aviso:** n8n-mcp de la sesión apuntaba a **producción** (`N8N_MCP_TARGET` se fija al arrancar). Para dev se usó la API REST con la clave de dev; la validación estática se hizo lanzando `scripts/n8n-mcp.sh` con `N8N_MCP_TARGET=dev` por stdio.

- **Script de evaluación (T-0022, 2026-10-09):** `scripts/eval-gemini.mjs` corre los 2 pasos del flujo rediseñado sobre un set de piezas: A) extracción visual y B) redacción con el prompt y las listas de hashtags **leídos de WF02** (sin copias que se desvíen). Usa la API **Interactions** por `fetch` (sin SDK), imagen en `inline_data`, `response_format` con esquema, `store: false`, ≥ 3 s entre llamadas (más según el RPM del modelo) y reintentos 1/2/4 s; 429 persistente marca el modelo como `waiting_quota` y lo salta. Puntuación automática sin LLM como juez (`scripts/lib/eval-score.mjs`, 9 pruebas con `node --test`): esquema, límites, tuteo, emojis, **Le Tiende** en negrita, frases genéricas, «Chapinero», hashtags del tema y especificidad. Formato y uso en `golden-set/README.md`. `--dry-run` calcula el consumo de RPD antes de llamar.
  - **Primera medición (3 piezas sintéticas, `thinking_level: low`):** `gemini-3.1-flash-lite → gemini-3.5-flash-lite` y `gemini-3.5-flash-lite → gemini-3.5-flash-lite` dieron **0,998** ambas. Por pieza: ~2.6K tokens de entrada, ~0,7K de salida; razonamiento ~124 (3.1) y 0 (3.5). Latencia mediana 1,6–2,5 s por llamada, pero con picos de 21–41 s en 1 solo intento (lentitud del nivel gratuito). Cuota usada: 3.1-flash-lite 3 y 3.5-flash-lite 13 de 500 RPD. Las piezas sintéticas son fáciles: **no discriminan entre modelos**; hace falta el set real.
  - **Lo que el puntaje no ve:** una salida de 0,997 incluyó «déjate envolver por los Esteban» (inventado) y «nuestro tornamesa». Faltan una revisión humana de los JSONL y, quizá, un chequeo contra una lista de nombres propios. Un hashtag fuera de la lista (`Teusaquillo`) sí se detectó (`hashtags_tema` 0,95).
  - **Diferencias con WF02:** Interactions no muestra `top_p` en `generation_config` (`temperature` sí se acepta con `--temperature`; WF02 usa 0,7/0,95); el prompt de B recibe la extracción y las notas delimitadas con `"""` (OWASP A03).
  - **Falta:** (1) el set real (T-0021); (2) la línea base «una sola llamada con la imagen inline» para medir cuánto aporta separar en 2 pasos (la línea base del flujo *actual* con la URL en el texto ya está refutada: ADR-007); (3) few-shot con captions reales.
  - **Privacidad:** el set real no va al repositorio público (plan §4): `.gitignore` excluye `golden-set/pieces/`, `images/` y `results/`; solo `golden-set/synthetic/` se versiona.

- **Set dorado real (T-0021, 2026-10-13):** exportación de Instagram (JSON) descomprimida por el usuario en `~/Downloads/instagram-letiende/` (3,6 GB; incluye mensajes e información personal que **no se leyeron**; conviene borrar lo que no sea `media/posts` y `posts_1.json`). Universo: 173 publicaciones, 56 sin caption. Se eligieron **20** (Teatro 6, Conciertos 3, Presentaciones 3, Fiestas 2, Conversatorios 2, Libros 1, Vinilos 1, Licores 1, Café 1), casi todas **afiches de eventos** con fecha, hora y precio impresos. Criterios y formato en `golden-set/README.md`. El set vive en `golden-set/pieces|images|results/`, **fuera de git** (plan §4).
  - **Corrida de comprobación** (`gemini-3.5-flash-lite` en los 2 pasos, `thinking: low`, 40 llamadas = 8 % del RPD): total **0,962** con los datos iniciales y **0,997** tras corregirlos. Lo que bajaba el puntaje era mío, no del modelo: 4 temas ambiguos (un lanzamiento de libro es `Presentaciones` y `Libros`) y un dato esperado con otro formato de fecha que el afiche (`21.08.2026`). Evaluador: `theme_alt`, variantes de un hecho (`["21 de agosto", "21.08.2026"]`) y `--rescore` (re-puntúa sin gastar cuota). 10 pruebas.
  - **Señal real que queda:** `captions.hashtags_tema` 0,95: el modelo agrega hashtags de lugar (`Teusaquillo`, `ParkwayBogota`) y otros fuera de las listas de WF02. Decidir en la Fase 3 si el prompt debe cerrar la lista o el validador debe tolerarlos.
  - **Observaciones de la medición:** por pieza ~2,7 K tokens de entrada y ~0,9 K de salida; latencia p50 2,6 s y p95 3,9 s (sin los picos de 21–41 s de la corrida sintética). Con afiches, leer el texto de la imagen funciona en 20 de 20 (`hechos_visibles` 1,00): la visión por `inline_data` resuelve la causa raíz.
  - **Falta (T-0024):** revisión humana de los hechos esperados (los anotó una IA), línea base de una llamada, comparar modelos y revisar salidas a mano (el puntaje no ve datos inventados).

- **Subworkflow «10 - Extraer visual» (T-0023, 2026-10-14):** construido y probado en dev (`Mk5c87FiPDMnyDR9`), JSON en `n8n-workflows/10-extraer-visual.json`, validación `runtime` con 0 errores y 0 avisos. Contrato: entrada tipada `content_item_id` + `image_url` (llamar con `mode: each`); devuelve `{ ok: true, content_item_id, extraction, model, usage, latency_ms }` o `{ ok: false, status, error_type, error_message }`. Flujo: valida la URL (solo `res.cloudinary.com/letiende/…` y `api.telegram.org/file/bot…`, https, sin usuario, puerto ni `..`; 15 casos de SSRF probados) → abre fila `started` en `pipeline_steps` (intento = último + 1) → descarga sin seguir redirecciones → tipo por bytes mágicos (PNG/JPEG/WebP, ≤ 15 MB) → 3 s → Interactions con `gemini-3.1-flash-lite`, `store: false`, esquema de `scripts/eval-gemini.mjs` y reintentos 1/2/4 s solo ante 429/500/503 (429 persistente → `waiting_quota`) → cierra la fila `succeeded` con modelo y tokens. Cualquier fallo va a una sola ruta: cierra la fila `failed`/`waiting_quota`, escribe `error_log` (columnas reales, token del bot enmascarado) y avisa al grupo de Telegram.
  - **Resultado:** 3 de 3 piezas sintéticas con tema y hechos correctos (Vinilos «Noche de Bogotá» / «Los Tendidos»; Libros «El laberinto de las palabras» / «Marta Quintero»; Teatro «La última función», «Sábado 18 de octubre», «7:00 p. m.»). ~1,2 K tokens de entrada y 126–186 de salida por pieza; 10–14 s por ejecución, 44 s con reintentos por 503. Errores probados: validación (UUID y URL), descarga 404 forzada (`download`) y 503 real de Gemini (`gemini_http`); todos cerraron su fila y dejaron `error_log` y aviso.
  - **Decisiones:** Supabase de **producción** también para dev (decisión del usuario: aún no hay contenido real); el compose de dev recibe `SUPABASE_*`, `GEMINI_API_KEY`, `TELEGRAM_*` y `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`. La llamada a Gemini va en un Code node, no en un HTTP Request, porque `retryOnFail` solo tiene espera fija y no distingue 429. Telegram por HTTP con `$env`, no con la credencial de n8n, cuyo ID cambia entre dev y producción. Las imágenes de prueba salen del repo público por `raw.githubusercontent.com`, host permitido **solo en dev** (`SGCD_EXTRA_IMAGE_HOSTS`); el clasificador bloqueó servirlas con `python3 -m http.server`.
  - **Lecciones:** en n8n 2.x, un `PUT` por la API cambia el borrador; se reactivó (`/activate`) tras cada cambio para publicar la versión que ejecutan los llamadores. Las pruebas enviaron 10 avisos al grupo de Telegram del equipo (uno por fila de `error_log`). Datos de prueba borrados al terminar (3 `content_items` con sus 11 `pipeline_steps` y 10 filas de `error_log`). En dev queda `zz - Prueba T-0023 (solo dev)` (`NP4BVmwTAmukXxEd`, webhook `t0023-prueba`, desactivado) para repetir las pruebas.

- **Comparación de modelos y línea base de una llamada (T-0024, 2026-10-14):** el usuario revisó el set dorado (20 piezas) y lo dio por bueno. `eval-gemini.mjs` ganó `--single <modelo>` (1 llamada: prompt de WF02 + imagen en `inline_data`, sin extracción previa) y `eval-score.mjs` el chequeo `datos_respaldados` (precios, horas, fechas y dominios del caption que no están en el caption publicado, los hechos del afiche ni las notas; 11 pruebas). Piezas: 20, `thinking: low`.

  | Configuración | Piezas con puntaje | Total | Solo captions | Tokens por pieza (ent./sal.) | Latencia p50 / p95 por llamada | Solicitudes de cuota |
  |---|---|---|---|---|---|---|
  | 1 llamada, `3.5-flash-lite` | 20/20 | 0,976 | 0,976 | 2,5 K / 0,6 K | 4,1 s / 6,2 s | 20 |
  | 2 pasos, `3.5-flash-lite → 3.5-flash-lite` | 20/20 | 0,985 | 0,973 | 2,8 K / 0,9 K | 2,5 s / 3,5 s | 40 |
  | 2 pasos, `3.1-flash-lite → 3.5-flash-lite` | **9/20** | 0,988 | 0,982 | 2,9 K / 1,0 K (+120 de razonamiento) | 2,7 s / 5,2 s | 73 (reintentos) |
  | 2 pasos, `3.5-flash-lite → 3-flash-preview` (Flash) | 10/19 | 0,980 | 0,960 | 2,8 K / 1,0 K | 2,7 s / 85 s | 20 de 20 RPD agotados |
  | 2 pasos con `3.5-flash`; 1 llamada con `3.6-flash` | 0 | n/d | n/d | n/d | n/d | 429 desde la primera llamada |

  - **Las configuraciones Flash-Lite no se distinguen:** captions entre 0,973 y 0,982 sobre 20 piezas es ruido. Separar en 2 pasos **no mejora** la calidad de los captions frente a 1 llamada con la imagen; cuesta el doble de cuota (40 vs 20 solicitudes por 20 piezas) y ~1 s más de latencia.
  - **`gemini-3.1-flash-lite` no sirve como paso A hoy:** 503 «high demand» en **11 de 20** extracciones tras 4 intentos cada una (confirma lo que vio T-0023). `gemini-3.5-flash-lite` no falló ninguna vez en 80 llamadas.
  - **Los Flash no caben en el nivel gratuito:** `3.5-flash` y `3.6-flash` devuelven 429 de inmediato; `3-flash-preview` atendió 10 piezas antes de agotar sus 20 RPD (los reintentos también cuentan) y tiene el peor `hashtags_tema` (0,70); `3.7-flash` y `3.8-flash` dieron 503; `2.5-flash` ya no existe para proyectos nuevos (404).
  - **Revisión a mano** (5 peores puntajes + los datos sin respaldo de las 3 configuraciones): ningún dato inventado. Los avisos de `datos_respaldados` fueron formato de mi verdad conocida (`30K`, `7PM`, setembro) o datos que sí están en el afiche (`$300,000` del vinilo lo leyó la extracción; la preventa hasta «5 de septiembre»). Lo que baja el puntaje es estilo: sin **Le Tiende** en negrita (`marca` 0,90 en 2 de cada 20 piezas) y hashtags fuera de la lista (`hashtags_tema` 0,89–0,91: `Parkway`, lugar y formato).
  - **Decisión:** se mantienen los **2 pasos** (ADR-011): no por calidad sino por operación (la extracción queda guardada como dato estructurado, permite rehacer captions al editar sin volver a leer la imagen, y aísla fallos por paso en `pipeline_steps`). Paso A: **`gemini-3.5-flash-lite`** (cambia de `3.1-flash-lite` en WF10). Paso B: **`gemini-3.5-flash-lite`**. Capacidad: 2 solicitudes por pieza → 250 piezas/día en RPD; muy por encima de la necesidad. Si la cuota o la latencia apretaran, 1 llamada es una alternativa de calidad equivalente. Pendiente de la Fase 3: cerrar la lista de hashtags en el prompt y un validador de `marca`.

- **Subworkflow «11 - Redactar captions» (T-0025, 2026-10-21):** en dev (`XZzEGJbQgrAix36s`), JSON en `n8n-workflows/11-redactar-captions.json`, 14 nodos, `runtime` con 0 errores y 0 avisos. Contrato: entrada tipada `content_item_id` + `extraction` (objeto de WF10) + `notes`; devuelve `{ ok: true, content_item_id, captions, model, fallback_used, usage, latency_ms }` o `{ ok: false, status, error_type, error_message }` (mismo de WF10). Flujo igual al de WF10 sin la descarga: valida (la extracción se **reconstruye** solo con las claves del esquema y `notes` ≤ 2.000 caracteres) → fila `write_captions` → prompt de WF02 incrustado (sistema y plantilla) con extracción y notas entre `"""` (se neutraliza un `"""` interno) → 3 s → Interactions con `WRITE_SCHEMA` → cierra la fila. Misma ruta de error que WF10.
  - **Manejo del 503 (decisión):** WF10 y WF11 comparten el bloque de llamada: modelo principal `gemini-3.5-flash-lite` y, si agota sus 4 intentos (1/2/4 s) con 429/500/503 o red, el alterno `gemini-3.1-flash-lite` (cuota propia). 400/401/403/404 no cambian de modelo. 429 en ambos → `waiting_quota`; el resto → `gemini_http`. **El reintento diferido no vive aquí:** lo hará el orquestador (T-0027), que tiene el estado del item. El camino al modelo alterno **no se probó en vivo** (no se pudo forzar un 503 real); el código sí se validó por sintaxis y las rutas de fallo final se probaron.
  - **Resultado:** 3 de 3 sintéticas con `scoreCaptions` 0,995 / 1,000 / 0,989; lo único bajo es `hashtags_tema` (0,90–0,95), que es el validador de T-0026. Errores probados: modelo inexistente (`gemini_http`, fila `failed` en el intento 2) y `notes` demasiado largo (`validation`), ambos con `error_log` y aviso. Datos de prueba borrados (3 `content_items`, 9 `pipeline_steps`, 2 `error_log`). Harness en dev: `zz - Prueba T-0025 (solo dev)` (`R8DGPW7UBE1XYQsh`, webhook `t0025-prueba`).
  - **Deuda:** el prompt de WF02 está copiado dentro de WF11; si WF02 cambia hay que regenerar WF11 (en T-0027 o al retirar WF02, el prompt debería vivir en un solo lugar).
  - **Lección:** al reiniciar Docker Desktop, el contenedor de n8n dev se detuvo por `ENOTFOUND postgres` (arrancó antes que la red); `docker compose ... up -d --force-recreate n8n` lo arregló.

- **Subworkflow «12 - Validar captions» (T-0026, 2026-10-21):** en dev (`KdnMvPmOQgb1BvwI`), JSON en `n8n-workflows/12-validar-captions.json`, 12 nodos, `runtime` con 0 errores y 0 avisos. Contrato: entrada tipada `content_item_id` + `captions` (salida de WF11) + `theme`; devuelve `{ ok: true, content_item_id, valid, captions, violations[], fixes[], retry_feedback }` o el `{ ok: false, ... }` de siempre. Aquí `ok` significa «el validador corrió»; `valid` es «no quedan violaciones». No llama a la API: solo `validate_captions` en `pipeline_steps` (sin modelo ni tokens).
  - **Arreglos mecánicos:** «Le Tiende» sin negrita se pone en negrita; si el caption de Instagram no lo menciona, se agrega el cierre «Te esperamos en **Le Tiende**.»; los hashtags fuera de la lista (genéricos + tema, leídos de WF02) se descartan, se completan hasta el mínimo (10 Instagram, 5 TikTok) y se recortan al máximo (15 / 7); se quitan Teusaquillo/Chapinero de `tags_youtube`.
  - **Piden reintento (`valid: false`):** límites de largo, voseo, más de 3 emojis, frases genéricas, Chapinero/Teusaquillo o «Parkway» sin artículo en los textos. `retry_feedback` trae el texto con la causa; **WF11 aún no acepta ese campo**, se agrega en el orquestador (T-0027). Un solo reintento.
  - **Resultado sobre las 20 salidas guardadas:** `marca` 0,900 → 1,000, `hashtags_tema` 0,907 → 1,000, el resto igual; 1 de 20 requiere reintento (`title_youtube` de 82 caracteres). Sin cuota gastada. Offline y en el workflow vivo dieron lo mismo.
  - **Deuda:** las listas de hashtags de WF02 y las regex de `scoreCaptions` están copiadas en el nodo «Aplicar reglas»; si cambian hay que regenerarlo. Harness en dev: `zz - Prueba T-0026 (solo dev)` (`8Tgc2XmJWbXIHeiP`, webhook `t0026-prueba`).

- **Orquestador y reintento diferido (T-0027, 2026-10-21):** en dev, `20 - Procesar pieza` (`kWf4GBbaNpNaulxY`, 23 nodos) y `21 - Reintentar pendientes` (`KHYUhN8CMaQphP0m`, 5 nodos), JSON en `n8n-workflows/`; `runtime` con 0 errores y 0 avisos. WF11 ganó la entrada opcional `feedback` (≤ 2.000 caracteres, delimitada con `"""` en el prompt).
  - **WF20** (entrada `content_item_id`, `image_url`, `notes`): marca el item `processing` → WF10 → WF11 → WF12; si WF12 devuelve `valid: false`, **un** reintento a WF11 con `retry_feedback` y otra pasada por WF12; guarda captions, hashtags y tags en `content_items` y pasa a `ready_for_review` solo si todo terminó bien. Todo fallo converge en un nodo «Resolver fallo». Gemini que persiste (`gemini_http`, `waiting_quota`) → **diferido**: el item sigue en `processing`. Cualquier otro (validación, descarga, `validation_failed` tras el reintento) → `error`, con los captions guardados si los hay, `error_log` y aviso (los subworkflows ya registran los suyos). Devuelve `{ ok, content_item_id, status, retried, fixes }` o `{ ok: false, status: 'deferred'|'failed', error_type, ... }`.
  - **Decisión: no hay estado `waiting_quota` en `content_items`.** El plan decía dejar el item en `waiting_quota`, pero el `CHECK` de `status` no lo admite y agregarlo exigía migrar producción. Lo diferido se deduce de `pipeline_steps` (último paso `failed`/`waiting_quota` con `error_type` de Gemini) y el item queda en `processing`.
  - **WF21** (cada 30 min, más una entrada manual para pruebas): toma el último paso fallido por Gemini de cada item en las últimas 48 h, con `attempt < 3` y espera cumplida (15 min para `gemini_http`, 240 min para `waiting_quota`), confirma que el item siga en `processing` y llama a WF20 (máx. 5 por corrida). Vuelve a correr el encadenado **completo**: la extracción no se guarda en ninguna parte, así que un fallo en la redacción repite la lectura de la imagen (1 llamada extra). Si falla su búsqueda, avisa a Telegram.
  - **Pruebas (todo con Gemini real, ~20 llamadas):** 3 de 3 sintéticas a `ready_for_review` con 3 filas cada una; fallo persistente forzado → `processing`, el cron no lo tocó antes de la espera y después lo terminó (`ready_for_review`; pasos `extract_visual` 2, `write_captions` 2); un paso con `attempt` 3 no se retoma; regla de validación imposible → reintento (`write_captions` y `validate_captions` intento 2), captions guardados y `error`; host no permitido → `error` sin reintento. Datos de prueba borrados (7 items, 20 `pipeline_steps`, 3 `error_log`).
  - **Para producción (T-0029):** los `Execute Workflow` de WF20/WF21 llevan IDs de **dev**; hay que remapearlos y activar en orden (n8n rechaza activar un workflow que referencia sub-workflows sin publicar). WF21 se desactivó en dev porque su cron corre contra el Supabase de producción. Harness: `zz - Prueba T-0027 (solo dev)` (`7uNcejnymuwSM6l9`, webhooks `t0027-procesar` y `t0027-reintentar`).

- **Despliegue de los subworkflows (T-0029, 2026-10-23):** `scripts/deploy-workflows.sh` crea en producción los workflows nuevos (10, 11, 12, 20, 21) en orden de dependencia; `scripts/lib/remap-ids.py` sustituye en cada `Execute Workflow` el ID de dev por el de producción y falla si queda un ID desconocido o un subworkflow aún no creado. Mapa versionado en `n8n-workflows/id-map.json` (sin secretos). Opción `--solo-nuevos`: no vuelve a escribir WF01–05 (así WF03 no se reactiva ni cambia el webhook de Telegram).
  - **Producción:** WF10 `F26dBcbB29IkWrcZ`, WF11 `XG7JAHigPancj39U`, WF12 `zof01zntju24T929`, WF20 `gbHwBvLlrOqdP4fa` (activos) y WF21 `MVwKBIVdP41fZc0h` (**inactivo**; su cron correría sobre datos reales). Aplicado por el usuario con respaldo `backups/2026-10-23_1703`; webhook de Telegram sin cambios, `healthz` 200.
  - **Prueba en producción:** `scripts/prueba-produccion-t0029.py` crea un item, un workflow temporal con webhook de ruta aleatoria que llama a WF20, lo dispara y lo borra todo en `finally`. Resultado: `ready_for_review`, 3 pasos `succeeded` (~1 min de punta a punta) con Gemini real. La imagen sintética se subió al chat de administración (`sendPhoto`) para obtener una URL de `api.telegram.org`, el único host permitido en producción. La permission del sandbox bloqueó crear el workflow temporal ad hoc; se resolvió versionando el script y permitiendo solo ese comando.
  - **WF21 sigue inactivo:** activarlo es decisión del usuario.

- **Router en producción (T-0030, 2026-10-23):** `00 - Router de Telegram` (`vTgHoCZ65ozAUpM1`), `30 - Recibir pieza` (`ypaelonc8CxFqfSp`) y `31 - Atender revisión` (`DY170Fh9IiMGvEC0`) activos en producción; el webhook de Telegram **no se registró** (sigue el de WF03) hasta que T-0031 deje la ingesta real. Decisión del usuario: mientras no haya publicaciones reales (nada se ha publicado en Instagram, TikTok ni YouTube) se puede experimentar en producción y todo es borrable.
  - **Dónde van los secretos de la VM:** `~/letiende-sgcd/infrastructure/.env` (el compose usa `${VARIABLE}`) más la línea correspondiente en `infrastructure/docker-compose.yml`. `bash scripts/set-vm-env.sh NOMBRE [--apply]` copia una variable de `credentials.env` al `.env` de la VM por stdin (deja `.env.bak-<fecha>`); después `bash scripts/deploy-n8n.sh --apply` reinicia n8n. Hecho para `TELEGRAM_WEBHOOK_SECRET`; `TELEGRAM_APPROVER_CHAT_ID` ya estaba.
  - **Prueba:** `scripts/prueba-router-t0030.py` llama a la URL del router y revisa las ejecuciones por la API; 10 de 10 comprobaciones. **Para registrar el webhook (T-0031):** `setWebhook` con `url=https://n8n.letiende.co/webhook/sgcd-telegram`, `secret_token=$TELEGRAM_WEBHOOK_SECRET`, `allowed_updates=["message","callback_query"]`, y retirar el Telegram Trigger de WF01 y WF03.
  - **Lección de bash:** en `ssh host bash -s <<EOF` el heredoc ocupa el stdin y se pierde el valor que llega por pipe; se pasa el script con `bash -c "$(printf %q ...)"`. Y `read` sin salto de línea final devuelve 1 y mata el script con `set -e`.

- **Ingesta real (T-0031, 2026-10-23):** en dev, `30 - Recibir pieza de Telegram` (`w43dxTBNdG9GuMwC`, 12 nodos) reemplaza al provisional; JSON en `n8n-workflows/30-recibir-pieza.json`, `runtime` con 0 errores y 0 avisos. Flujo: validar entrada → `getFile` → ¿aceptado? → crear item y paso `ingest` → confirmar al remitente → (imagen) WF20 → avisar resultado; las excepciones van a «Resolver fallo» (item en `error`, `error_log`, aviso al administrador y al remitente).
  - **Decisión: la base guarda `raw_asset_url = telegram:<file_id>`, no una URL.** La URL de descarga lleva el token del bot (no debe vivir en Supabase) y caduca (~1 h), y WF21 reintenta hasta 4 h después. La URL se arma al vuelo con `getFile`: en WF30 para la primera pasada y en el nodo «Buscar pendientes» de WF21 para los reintentos. Los valores que no empiezan con `telegram:` (p. ej. las URLs de las pruebas anteriores) pasan tal cual. Cuando llegue la publicación (Fases 5–6) habrá que guardar los archivos en almacenamiento propio (Cloudinary/R2); el Bot API solo deja descargar hasta 20 MB.
  - **Rechazos (no son error del flujo):** formato (imágenes JPG/PNG/WebP, videos MP4/MOV), más de 20 MB o `file_id` que Telegram no reconoce → mensaje al remitente y nada se crea. Un `file_id` con formato inválido sí es error (`validation`). Los videos se guardan como `ingested` y se avisa que por ahora solo se procesan imágenes (Fase 6).
  - **Pruebas (dev, archivos reales de Telegram subidos al chat de administración):** foto → `ready_for_review` con 4 pasos `succeeded`; GIF → rechazo; `file_id` inexistente → rechazo; `file_id` corto → fila `validation` en `error_log`; video MP4 → `ingested`; reintento de WF21 sobre un item con `telegram:<file_id>` → intento 2 `ready_for_review`. Datos de prueba borrados. **Sin probar:** descarga de un archivo de más de 20 MB y el aviso al remitente cuando WF20 devuelve `ok: false`.
  - **`prueba-router-t0030.py` quedó obsoleto** para WF30 real (usaba `file_id` falsos contra el provisional); se adapta en T-0033.

- **Despliegue de ingesta, botones y revisión; webhook registrado (T-0033, 2026-10-23):** en producción están activos `00 - Router de Telegram`, `30`, `31`, `32` (`EzN8Hps2lo5Ali3c`), `20`, `10`, `11` y `12`; `21` sigue **inactivo** por decisión del usuario; WF01 y WF03 quedaron **desactivados** y WF02, WF04 y WF05 viejos siguen activos sin uso. El webhook de Telegram apunta a `https://n8n.letiende.co/webhook/sgcd-telegram` con `secret_token` y `allowed_updates = [message, callback_query]`.
  - **Por qué hubo que desactivar WF01 y WF03:** un Telegram Trigger activo registra su propio webhook cada vez que n8n arranca, así que bastaba un reinicio para quitarle el bot al router. Al desactivar WF03, n8n borró el webhook (la url quedó vacía hasta el `setWebhook`). `deploy-workflows.sh` ya no los despliega.
  - **Scripts:** `deploy-workflows.sh --apply [--solo-nuevos] [--retirar-viejos]` (el orden de creación vive en `NEW_WORKFLOWS`; los IDs de producción en `n8n-workflows/id-map.json`), `set-telegram-webhook.py [--apply]` (simula por defecto), `prueba-router-t0030.py` (11 comprobaciones; sube una imagen sintética al chat, así que aparece una propuesta de prueba que ya queda aprobada y borrada de la base).
  - **Efecto de desactivar WF03:** se apagan sus recordatorios cada 6 h y el estado `stalled` del flujo viejo; la política de recordatorio (24 h) y `stalled` (48 h) se reconstruye en la Fase 4.
  - **Pendiente de confirmar:** una foto enviada desde el celular al bot (Telegram → webhook → propuesta con botones). El Bot API no deja que el propio bot genere updates, así que esa prueba la hace una persona.

- **Envío a revisión (T-0034, 2026-10-26):** en dev, `32 - Enviar a revisión` (`rtmkUR63XxK5RpEE`, 5 nodos), JSON en `n8n-workflows/32-enviar-revision.json`, `runtime` con 0 errores y 0 avisos. Entrada `content_item_id`; solo envía items en `ready_for_review`. Manda a `TELEGRAM_APPROVER_CHAT_ID` la imagen **por `file_id`** (Telegram reutiliza el archivo: nada se descarga y la URL con el token no sale de n8n) con el caption de Instagram, los hashtags y los botones `approve_`/`edit_`/`regenerate_`/`discard_<uuid>`, y un segundo mensaje con YouTube y TikTok.
  - **Formato:** `parse_mode` HTML con todo escapado (`&`, `<`, `>`); los `**…**` de los captions pasan a `<b>`. El pie de foto admite 1.024 caracteres de texto visible: si el caption de Instagram no cabe se corta (sin negrita) y va completo en el segundo mensaje. Se evitó Markdown porque los guiones bajos y asteriscos de los captions rompen el análisis.
  - **Integración:** WF20 llama a WF32 después de guardar los captions (`onError: continueRegularOutput`: un fallo del envío no tumba la pieza) y WF31 lo llama tras `editreply`; al regenerar lo hace WF20. WF32 escribe el paso `review_send` (éxito o fallo, intento = último + 1). Si el envío falla el item sigue en `ready_for_review`, queda fila en `error_log` (`telegram_http`) y aviso al administrador.
  - **Pruebas en dev:** foto por el router → `ready_for_review` y propuesta enviada (5 pasos); editar → reenvío (intento 2); caption de 1.900 caracteres con `**`, `&` y `<b>` → truncado y enviado (intento 3); item con `file_id` inválido → paso `failed`, `telegram_http` en `error_log`, item intacto. Corregí que el fallo de `sendPhoto` se clasificaba como `supabase`. **Sin probar:** envío de video y el aspecto del mensaje en el celular (revisar con los botones reales).
  - **Pendiente de despliegue (T-0033):** WF32 no existe en producción; WF20 y WF31 de producción siguen sin él.

- **Botones de revisión (T-0032, 2026-10-23):** en dev, `31 - Atender botones de revisión` (`a4E49h9QgxECIKIF`, 8 nodos) reemplaza al provisional; JSON en `n8n-workflows/31-atender-revision.json`, `runtime` con 0 errores y 0 avisos. `callback_data` = `<accion>_<uuid>` (máx. 47 de los 64 caracteres permitidos). Flujo: interpretar y validar → `answerCallbackQuery` inmediato → aplicar acción → (regenerar) WF20 → responder.
  - **Acciones:** `approve` (de `ready_for_review`) → `approved` con `approved_by = telegram`; **no llama al webhook de publicación del flujo viejo**, que queda para la Fase 5. `discard` (de `ready_for_review` o `error`) → `discarded`. `regenerate` (de `ready_for_review` o `error`, solo imágenes de Telegram) → `processing` y WF20 con la imagen resuelta por `getFile`. `edit` envía un mensaje con `force_reply` y «Contenido: <uuid>»; la respuesta del aprobador llega al router como `message` con `reply_to_message` de un bot y el router la despacha a WF31 como `editreply_<uuid>` con `reply_text` (≤ 2.000), que reemplaza `caption_instagram`.
  - **Idempotencia:** cada cambio es un PATCH condicional al estado (`status=in.(...)`); si el estado ya no lo permite se responde «ya está en estado X» y no se toca nada. Un botón de un item borrado responde que no lo encuentra. Un `callback_data` mal formado es error de validación (`error_log` + aviso al administrador).
  - **El texto del aprobador** solo se guarda como dato por el cuerpo JSON del PATCH; no se usa en ningún prompt (OWASP A03). Si más adelante alimenta a Gemini hay que delimitarlo con `"""`.
  - **Pruebas (9 comprobaciones, dev, por el router):** aprobar; aprobar repetido; regenerar sobre un aprobado; descartar; descartar desde `error`; editar + respuesta (con etiquetas HTML y comillas) → caption reemplazado; texto suelto sin responder → nada; id inexistente; `foo_bar` → `error_log`; regenerar de verdad con Gemini → captions nuevos y 3 pasos. Datos de prueba borrados.
  - **Hueco detectado:** nada manda la propuesta al aprobador con los botones (lo hacía `sgcd-revision` del flujo viejo). Nueva T-0034 (subworkflow 32). El router de producción aún no tiene el parche de `reply_text`: se despliega en T-0033.

- **Router único de Telegram (T-0028, 2026-10-21):** en dev, `00 - Router de Telegram` (`6KY9aUSeJ8DenFWv`, 12 nodos) más dos subworkflows **provisionales** `30 - Recibir pieza de Telegram` (`w43dxTBNdG9GuMwC`) y `31 - Atender botones de revisión` (`a4E49h9QgxECIKIF`), JSON en `n8n-workflows/00-router-telegram.json`, `30-recibir-pieza.json`, `31-atender-revision.json`; `runtime` con 0 errores y 0 avisos.
  - **Decisión: Webhook y no Telegram Trigger.** El Telegram Trigger de n8n no entrega las cabeceras y genera su propio `secret_token`, así que no puede validar `TELEGRAM_WEBHOOK_SECRET`. El router usa un nodo Webhook (`POST /webhook/sgcd-telegram`, `responseNode`) y el webhook se registra a mano con `setWebhook` (`url`, `secret_token=$TELEGRAM_WEBHOOK_SECRET`, `allowed_updates=["message","callback_query"]`). **Aún no se registró en Telegram ni se desplegó a producción.**
  - **Flujo:** «Validar origen» compara la cabecera `x-telegram-bot-api-secret-token` en tiempo constante y falla cerrado si la variable falta o tiene menos de 16 caracteres → 403 sin ejecutar nada más; si es válida responde 200 de inmediato (Telegram reintenta si no) y «Clasificar y autorizar» decide: `nueva_pieza` (foto, video o documento imagen/video), `revision` (`callback_query` con `data` ≤ 64), `no_autorizado` (chat fuera de la lista) o `ignorado`. Lista permitida: `TELEGRAM_ADMIN_CHAT_ID`, `TELEGRAM_APPROVER_CHAT_ID` y, opcional, `TELEGRAM_ALLOWED_CHAT_IDS` (separados por coma). Los dos últimos casos quedan en `error_log` (`unauthorized_chat`, `unsupported_update`) sin aviso a Telegram, para que un tercero no pueda generar ruido.
  - **Pruebas con updates sintéticos (10):** foto y documento de video llegan a WF30 con `file_id` de la foto más grande, `media_kind` y pie de foto; `callback_query` llega a WF31; token incorrecto y sin cabecera → 403 con 4 nodos ejecutados; chat ajeno (mensaje y botón), `edited_message`, texto sin media y cuerpo que no es objeto → 200 y fila en `error_log`. Filas de prueba borradas. **Sin probar:** la ruta de fallo de un subworkflow (aviso a Telegram) y el registro real del webhook.
  - **Variables:** `TELEGRAM_WEBHOOK_SECRET` no existía; se generó con `openssl rand -hex 32` en `credentials.env` (local) y se agregó a `credentials.env.example` y al compose de dev junto con `TELEGRAM_APPROVER_CHAT_ID`. **Producción:** hay que inyectarla en el compose de la VM antes de activar el router.
  - **Para producción:** WF01 y WF03 siguen con su Telegram Trigger; mientras no se retiren, registrar el webhook del router los deja sin entrada. WF30 y WF31 son provisionales (solo confirman la recepción): la ingesta real y los botones de aprobación llegan en tareas posteriores.

**Próxima sesión:** T-0035 (tabla `review_actions`) y T-0037 (medir la salida de la Fase 3 con 20 corridas). T-0036 (limpieza final) está reservada en el backlog.

<details>
<summary>Sesión 2026-04-30 (histórico)</summary>

Se corrigieron 11 problemas de WF01/WF02/WF03 sobre n8n 2.12.3, se reforzó el system prompt (tuteo bogotano, dirección exacta en Teusaquillo, regla de especificidad) y se dividió el mensaje de revisión en dos. Las pruebas de captions fallaban de forma intermitente; hoy se sabe por qué: Gemini nunca recibió la imagen (ADR-007 refutado).
</details>

- **Registro de revisión (T-0035, 2026-10-26):** `review_actions` (migration-004, aplicada en producción) guarda una fila por botón o respuesta de edición con `actor_telegram_id`, `actor_name` y `outcome` (`applied` o `ignored` por estado viejo); en `editreply` el `detail` es el texto nuevo y en las ignoradas el motivo. Vistas `review_item_stats` (por pieza) y `review_summary` (% aprobado sin edición = aprobada y sin `editreply` aplicada; ediciones y regeneraciones por pieza). El router saca el actor de `callback_query.from` o `message.from`. Si el INSERT falla, WF31 lo deja en `error_log` (`review_actions_insert`) y no bloquea la acción. **Pendiente de desplegar a producción:** WF00 y WF31 (`scripts/deploy-workflows.sh`); hoy solo están en dev. Prueba: `python3 scripts/prueba-review-actions-t0035.py [URL_DEL_ROUTER]`. Gotcha: la tabla guarda ids de Telegram como `bigint`; las acciones de un item inexistente no se registran (clave foránea).

- **Usuarios autorizados (T-0038, 2026-10-26):** el router solo deja pasar a WF31 los botones y respuestas de edición cuyo `from.id` esté en `TELEGRAM_ALLOWED_USER_IDS`; los demás quedan en `error_log` (`unauthorized_user`). Variable vacía = nadie puede revisar. Hoy `credentials.env` tiene un solo id (el de usuario ya conocido): **añadir a los compañeros** antes de abrir la revisión al equipo. **Orden de despliegue a producción:** `bash scripts/set-vm-env.sh TELEGRAM_ALLOWED_USER_IDS --apply` → `bash scripts/deploy-n8n.sh --apply` (reinicia n8n con la variable y el compose) → `bash scripts/deploy-workflows.sh --apply --solo-nuevos`. Si se despliega el router sin la variable, nadie podrá aprobar.

- **Objeciones (T-0039, 2026-10-26):** política del equipo confirmada: cualquier usuario autorizado aprueba (incluso quien envió la pieza); una objeción abierta bloquea la aprobación; cualquiera de los autorizados la resuelve con «Resolver objeción» (cierra todas las abiertas); recordatorio a 24 h y `stalled` a 48 h (T-0040). Sin tabla nueva: `review_actions` con `object` (botón), `objectreply` (el texto, en `detail`) y `resolve`; objeción abierta = la última acción aplicada entre `objectreply` y `resolve` es `objectreply`. `migration-005` aplicada en producción. **Pendiente de desplegar:** WF00, WF31 y WF32 con `bash scripts/deploy-workflows.sh --apply --solo-nuevos` (las propuestas ya enviadas conservan los 4 botones viejos hasta regenerarse). Gotcha: tras cambiar una variable de `credentials.env`, recrear el contenedor de dev (`docker compose -f infrastructure/docker-compose.dev.yml up -d`) o el router de dev usa la lista vieja.


- **Salida de la Fase 3 (T-0037, 2026-10-26):** 20 corridas del set dorado por el router de producción: **20/20 éxitos, p50 18,2 s, p95 26,2 s, máx 41,9 s** de la ingesta al envío a revisión (criterio: ≥ 95 % y p95 < 120 s → **cumple**). Un reintento diferido (`write_captions` y `validate_captions` intento 2, por validación y no por Gemini); 0 respuestas 429/503 con los modelos Flash-Lite del nivel gratuito. Reproducir: `python3 scripts/medir-fase3.py` (simulación) y `--run` (mide; manda 20 propuestas al grupo, avisar antes). Gotcha: las WebP del set se convierten a JPEG con `sips` (solo macOS) antes de `sendPhoto`. Con WF21 inactivo en producción, una pieza que choque con la cuota queda en espera hasta activar ese cron.

- **Plazos de revisión (T-0040, 2026-10-26):** WF22 (`22 - Revisar plazos de revisión`, cron cada hora) recuerda a las 24 h y detiene (`stalled`) a las 48 h las piezas en `ready_for_review`, contando desde su último `review_send` exitoso: editar, regenerar o reabrir reenvía la propuesta y reinicia el plazo. El recordatorio se reclama con una fila `review_reminder` en `pipeline_steps` (única por pieza e intento); el aviso de detención lleva 🔓 Reabrir (acción `reopen` en WF31, `migration-006` aplicada). **WF22 está en dev inactivo y sin desplegar en producción**; al desplegar, el script lo crea y lo activa (a diferencia del WF21): su primera vuelta actuará sobre cualquier pieza real que ya lleve días en revisión. Gotchas: n8n exige que el subworkflow esté activo para activar un workflow que lo llama (la prueba lo activa y lo devuelve a su estado), y `DELETE` de un workflow recién desactivado da 409 unos segundos. En dev el WF22 debe quedar inactivo: comparte base y chats con producción y mandaría los recordatorios dos veces. Hay 11 piezas viejas en `stalled` (del WF03 antiguo, 8 de octubre) que nadie ha reabierto.

- **Primera prueba del equipo y WF04 retirado (T-0041, 2026-11-04):** 5 piezas reales revisadas por Oliver, Luis y César (3 aprobadas, 1 aprobada tras editar, 1 descartada). Hallazgos y arreglos:
  - **WF04 viejo atrapaba las aprobadas:** su cron (cada 15 min) pasaba cada pieza `approved` a `publishing` y fallaba en «Construir paquete cron» (`Cannot read properties of undefined (reading 'hashtags_instagram')`), sin enviar nada. Quedaron 4 piezas en `publishing`. WF04 pasa a `RETIRADOS` en `deploy-workflows.sh` (se desactiva con `--retirar-viejos`); antes estaba en la lista que se reactiva en cada despliegue completo. La publicación vuelve en la Fase 5.
  - **Objetar no bloqueaba hasta llegar el texto:** César pulsó Objetar y aprobó 23 s después; su objeción llegó con la pieza ya aprobada. Ahora el bloqueo cuenta desde el botón (`object`) y solo lo levanta `resolve`.
  - **Sin forma de deshacer una aprobación:** Luis intentó descartar una pieza ya aprobada. Ahora `discard` acepta `approved` (todavía no se publica nada).
  - **Doble toque:** el segundo toque quedaba como ignorado con un motivo engañoso («estado actual: ready_for_review»); ahora el motivo es «acción simultánea».
  - **Imagen enviada como archivo:** su `file_id` es de documento y `sendPhoto` lo rechaza con 400; WF32 reintenta con `sendDocument`. **`ECONNRESET` pasajero** en `getFile` de WF30: el nodo reintenta 3 veces.
  - Los botones de propuestas de prueba borradas siguen vivos en el grupo y responden «No encontré ese contenido» (pasó con Luis el 2026-11-04).
  - `prueba-objeciones-t0039.py` falló 1 de 3 corridas en dev (aprobación a los 9 s de resolver, antes de registrarse el `resolve`); las otras 2 pasaron completas.
- **Solo captions de Instagram para imágenes (2026-11-04, decisión del usuario):** WF11 ya no pide a Gemini YouTube ni TikTok (prompt, esquema y comprobación), WF12 valida solo Instagram, WF20 guarda solo `caption_instagram` y `hashtags_instagram` (las columnas de YouTube/TikTok quedan en `null`) y WF32 manda un solo mensaje cuando no hay más que mostrar. Se usarán cuando el contenido sea video (Fase 6). La plantilla de WF11 ya no coincide con la de `scripts/eval-gemini.mjs`. Probado en dev: 2 piezas del set dorado, p50 18,8 s.
- **Ediciones del caption con «Le Tiende» sin negrita (2026-11-04):** al copiar el caption desde Telegram la negrita se pierde; WF31 (`editreply`) ahora pone `**Le Tiende**` igual que WF12. Caso nuevo en `prueba-objeciones-t0039.py`.
- **Propuestas de prueba sin botones vivos (2026-11-04):** WF31 quita los botones de una propuesta cuya pieza ya no existe y responde «Esta propuesta era de prueba o ya no existe». WF32 devuelve `chat_id` y `message_ids` en la salida de «Enviar propuesta»; `scripts/limpiar_propuestas.py` los lee de la ejecución (vía `pipeline_steps.n8n_execution_id`) y todos los scripts de prueba borran sus propuestas del grupo antes de borrar los items. Telegram solo deja borrar mensajes de menos de 48 h.
- **Tres hallazgos de la prueba del 2026-12-03 (T-0041):** (1) las ediciones perdían la negrita y la cursiva porque Telegram manda el formato aparte (`entities`): el router lo convierte a `**…**` y `__…__` y WF32 lo pinta; Instagram no tiene formato real, así que en la Fase 5 hay que decidir si pasa a Unicode o se quita. (2) Gemini bloqueaba con HTTP 400 «copyright/recitation» portadas con reseñas, porque el prompt pedía «todo el texto legible»: WF10 pide el texto relevante y no copiar reseñas, reintenta con un prompt estricto (mismo modelo y luego el alterno) y, si sigue bloqueando, falla como `gemini_blocked` (no se reintenta con WF21; ver `docs/operations.md`). (3) Regenerar o editar mandaba una propuesta nueva y la anterior seguía con botones vivos, de modo que «Aprobar» de la vieja aprobaba el texto nuevo: migración 007 (`content_items.review_message_ids`) y WF32 quita los botones de la propuesta anterior. Pruebas: `prueba-reemplazo-propuesta.py` y un caso nuevo en `prueba-objeciones-t0039.py`.
- **Docker Desktop y el disco «Auxiliar» (2026-12-03):** con `Docker.raw` de 80 GiB en un volumen HFS+ por USB, Docker se quedó 28 min en «still waiting for disk to be ready» con su proceso en E/S bloqueada, tras un cierre sucio y un *Clean Data* (HFS+ no admite archivos dispersos y el archivo se reserva entero). Solución temporal: `DataFolder` en `~/DockerDesktopTemp` con 32 GiB (copia de la configuración original en `settings-store.json.bak-auxiliar-20261203`). La instancia de dev quedó vacía y se reconstruyó con `scripts/bootstrap-dev.py`: **los IDs de dev cambiaron** (`id-map.json`) y la `N8N_DEV_API_KEY` es nueva.
- **Docker en «Auxiliar» otra vez (2026-12-05):** el segundo intento (ya en APFS) se atascó porque Docker Desktop no tenía permiso de escritura sobre el volumen (Privacidad y seguridad → Volúmenes extraíbles); con el permiso, cable y puerto nuevos arrancó bien. La causa del primer atasco, en HFS+, no se confirmó. «Auxiliar» se reformateó en APFS/GUID y `Docker.raw` (32 GiB, disperso) vive en `/Volumes/Auxiliar/docker/DockerDesktop`; arranca en ~20 s. Quedan copias de ollama, pinokio y entreMacs en «Auxiliar» (verificadas contra «Respaldo» con `rsync -n`) y se borraron de «Respaldo». Copia de seguridad interna en `~/DockerDesktopTemp`.
- **Verificación OWASP, línea base (2026-12-07, T-0041):** primera corrida de `owasp-security-verification` (v1.1.0, ASVS L2): 9 fallas, 98 % de cobertura con evidencia. Se retiró WF02 (su webhook `sgcd-generacion` no tenía autenticación y seguía activo en producción; ahora está en `RETIRADOS` de `deploy-workflows.sh`), se delimitaron las notas del usuario en el prompt de WF11 (`<notas_del_usuario>`), se añadió HSTS al Caddyfile (**pendiente de copiar a la VM y recargar Caddy**) y nació `docs/security.md` (datos personales, política de dependencias, estado). Abiertos: bot token en la URL de descarga de Telegram dentro de los datos de ejecución, lockfile y `USER` de la Lambda de video, acción de CI por SHA. Repetir con la skill 2.0 antes de la Fase 5. Los resultados viven en `.owasp/` (ignorado por git).
- **Bot token fuera de los datos de ejecución (2026-12-07, BASE-25):** una búsqueda en 60 ejecuciones de dev halló el token en 18 (WF10, WF20 y WF30): WF30, WF31 (regenerar) y WF21 armaban `https://api.telegram.org/file/bot<TOKEN>/…` y la pasaban por `image_url` a WF20 y WF10. Ahora pasan `telegram:<file_id>` (la misma referencia que ya guardaba la base) y WF10 acepta esa forma en «Validar entrada» y arma la URL dentro de «Descargar imagen», que dejó de ser un HTTP Request y es un nodo Code: pide `getFile`, descarga con el host fijo `api.telegram.org`, sin seguir redirecciones, y devuelve solo el binario; sus errores no incluyen `e.message` (puede traer la URL). `getFile` sigue en WF30, WF31 y WF21 solo como comprobación previa. Prueba: `python3 scripts/prueba-token-fuera-de-datos.py` (dev; ingesta de punta a punta, «Regenerar», un fallo de descarga forzado en WF10 con un workflow temporal —file_id inexistente: paso `failed`/`download` y `error_log` sin el token— y búsqueda del token en todas las ejecuciones nuevas: 0 de 15). **Desplegado a producción el 2026-12-07** (`deploy-workflows.sh --apply --solo-nuevos`, con respaldo verificado; `prueba-router-t0030.py` 11 de 11; 0 de 13 ejecuciones nuevas con el token y 3 de 20 anteriores sí lo tenían, así que el detector funciona). Tras repetir `verify`: 0 fallas, 60 cumplen, 3 no aplican. Gotchas: WF30, WF31 y WF21 comprueban con `getFile` antes de llamar a WF10, así que el fallo de descarga solo se alcanza llamando a WF10 directamente (la prueba lo hace con un workflow temporal; n8n da 409 al borrarlo recién desactivado, por eso reintenta); quedan otras llamadas a la API de Telegram con el token en la URL dentro de nodos Code, pero no se guardan salvo que el error las incluya (no apareció ninguna en 42 ejecuciones); Telegram obliga a poner el token en la ruta, así que la URL no puede cambiar. Las ejecuciones anteriores conservan el token hasta que caduquen a los 14 días.
- **Lambda de video: lockfile, usuario no root, FFmpeg y Node 24 (2026-12-07, BASE-04/05, CTR-03):** `package-lock.json`, `npm ci --omit=dev`, `USER 1000` y `npm audit --omit=dev` = 0 (las 18 moderadas son de `jest`). `dnf install ffmpeg` fallaba en Amazon Linux 2023, así que el Dockerfile nunca había podido construirse: ahora tiene dos etapas, la primera descarga FFmpeg 7.0.2 estático de johnvansickle.com (URL «release», móvil: el SHA-256 de amd64 y arm64 está fijado y el build falla si cambia; para actualizar, verificar el `.md5` del sitio) y la final solo copia el binario. Base `nodejs:24` y `engines.node >= 24` (el SDK de AWS v3 pedirá Node ≥ 22 desde enero de 2027). Probado: se construye en arm64 y amd64, corre como UID 1000, el handler carga y `resize_9_16` (libx264 + aac) genera un MP4. `npm test` fallaba de fábrica (`require is not defined`: `jest.mock` no se eleva en ESM); ahora usa `jest.unstable_mockModule` con `import()` dinámico y 4 pruebas pasan, dos de ellas ejercitan el handler completo con S3 y FFmpeg simulados. **Gotcha:** en ESM hay que declarar los mocks antes del `import()` del módulo. La Lambda no se ha desplegado ni probado en AWS (Fase 6). El workflow de CI con `npm test` y `npm audit` de la Lambda se añadirá cuando se implemente en la Fase 6 (decisión del 2026-12-07).
- **Retención de datos personales (2026-12-07, BASE-24):** 12 meses sin anonimizar para `review_actions` y `content_items.notes`; Gemini sigue en nivel gratuito (SGCD-Gratis) con la regla de no enviar datos personales de terceros (`docs/security.md` §1). `migration-008-retencion-12-meses.sql` crea `purge_personal_data()` y el job de `pg_cron` (08:00 UTC); probada la función en un Postgres 15 desechable (borra lo viejo, deja lo reciente, `anon` sin permiso); **aplicada en producción el 2026-12-07** (`retencion_12_meses`; `select * from cron.job` muestra `purge-personal-data`, activo, `0 8 * * *`; `anon` y `authenticated` sin permiso de ejecución; asesores de seguridad solo con los INFO `rls_enabled_no_policy` esperados). El cron en sí no se probó con datos viejos: se confirma el 2026-12-08 en `cron.job_run_details`. Gotcha: no se borran piezas porque `metrics`, `publish_log` y `error_log` apuntan a `content_items` sin cascada.
- **Segunda ronda de T-0041: 5 piezas del set dorado (2026-11-04):** Oliver las revisó para documentar Editar y Objetar/Resolver (manual para Luis y César). Las 5 aprobadas: 2 con objeción → edición → resolver → aprobar (Otelo, Beauvoir), 2 editadas (Palestina tras regenerar, Jane's Addiction) y 1 regenerada (Dracuila). Trazabilidad completa con actor en cada fila; el bloqueo por objeción abierta funcionó 2 veces en Beauvoir («objeción abierta») y las pulsaciones tardías de César sobre piezas ya aprobadas quedaron `ignored` («estado actual: approved»). Editar no cierra la objeción: hay que pulsar Resolver aparte (anotar en el manual). Acumulado `review_summary` (10 piezas): 9 aprobadas, 1 descartada, aprobadas sin edición 33 %, 0,70 ediciones, 0,30 regeneraciones y 0,20 objeciones por pieza.
- **Cierre de la Fase 4 (2026-12-07, T-0041):** 25 piezas con decisión del 2026-11-04 al 2026-12-07 (23 aprobadas, 2 descartadas; excluidas 2 sobras de prueba que cerré por SQL con una fila `discard` de actor «Claude (a petición de Oliver Castelblanco)»). `review_summary` con esas 2 incluidas (27 piezas): 56,5 % aprobado sin edición (13 de 23), 0,52 ediciones, 0,30 regeneraciones y 0,15 objeciones por pieza. Trazabilidad: 84 filas en `review_actions`, 0 sin actor, 7 `ignored` (botones viejos o dobles toques); 0 `unauthorized_user`. **Lectura honesta:** de las 75 acciones aplicadas por personas, 66 son de Oliver (23 piezas), 5 de César (2) y 4 de Luis (3): el criterio numérico se cumple, pero el equipo participó poco; el manual `docs/manual-revision.md` busca cambiar eso. `reopen` no se ha usado en producción (solo probado en dev). Prueba del 2026-12-07 en producción: 2 eventos, vinilos, café, cóctel y varios libros; 100 de 100 ejecuciones en `success`, 0 filas en `error_log`, 11 captions completos, aprobar, editar, objetar, resolver y regenerar sin fallos. Problemas de uso reportados: ninguno. Quedan para la Fase 5: decidir cómo se publican negrita y cursiva (Instagram no las tiene).
- **Diseño de la Fase 5 y app de Meta (2026-12-15, T-0042):** `docs/fase5-diseno-instagram.md`. La consola de Meta no ofrece Instagram Login sino **Unified login** (ADR-016). Gotchas: el panel no muestra un ID ni una clave secreta «de Instagram» (se usan los de la app de Meta); el «token» de 32 caracteres hexadecimales de Configuración › Avanzada es el token de cliente, no sirve para la API; el token real (`EAA…`) se muestra una sola vez; sin `appsecret_proof` Meta responde «API calls from the server require an appsecret_proof argument»; `/me` devuelve el usuario del sistema, el ID de la cuenta sale de `/me/assigned_instagram_accounts`. Límite real: 100 publicaciones/24 h. Cuenta `letiende_parkway` = `17841400295373580`. Decisiones del usuario: sin negrita ni cursiva en todo el sistema (sin Unicode) y recorte al centro visible en la propuesta. Siguiente: T-0044 (texto plano).
- **CSP obligatoria en n8n (2026-12-15, T-0043):** `N8N_CONTENT_SECURITY_POLICY` acepta `default` (la política de n8n), `{}` (ninguna), JSON de directivas o una cadena de política; el marcador `<nonce>` se reemplaza en cada respuesta. La política de reporte (`..._REPORT_ONLY`) sigue enviándose aparte. Se aplica solo a respuestas HTML sin política propia (no toca webhooks ni formularios). `default` no trae `frame-ancestors`, y el chequeo LIVE-02 lo exige: por eso el compose fija la política escrita completa. Gotcha: al actualizar n8n, compararla con `DEFAULT_CONTENT_SECURITY_POLICY` de `@n8n/config`, porque ya no se actualiza sola. `'unsafe-eval'` se queda mientras el editor use el evaluador `legacy`.
- **Captions en texto plano (2026-12-15, T-0044):** se acabaron la negrita y la cursiva en todo el sistema (diseño de la Fase 5, §5.1). Esto reemplaza lo de «Le Tiende» en negrita de WF12 y WF31 y la conversión de `entities` del router de la entrada del 2026-12-03. WF12 quita `**` y `__` y solo exige la mención; WF32 las quita al mostrar los captions viejos; WF40 tendrá que quitarlas al publicar. Gotcha: el MCP `n8n-mcp` de esta máquina apuntaba a **producción** (sus IDs son los de `prod` en `id-map.json`); los cambios en dev se hicieron por la API local con `N8N_DEV_API_KEY`. Revisar `N8N_MCP_TARGET` antes de usar el MCP para editar.
- **Imagen recortada con Cloudinary (2026-12-15, T-0045):** WF13 sube la foto con una transformación al subir, y Cloudinary acepta condicionales en ella (`if_ar_lt_0.8/…/if_end`; la documentación no lo dice, se probó con 6 casos). `b_white,c_pad,w_1.0` deja en blanco lo transparente al pasar a JPG. La subida y `destroy` aceptan Basic auth, sin firma. La imagen va como data URI en un cuerpo `x-www-form-urlencoded` armado a mano (el sandbox no tiene `URLSearchParams` ni `URL`). Gotchas: (1) Telegram convierte un `.webp` enviado como documento en **sticker**, que el router no acepta: en la práctica no entra WebP por Telegram, y la prueba lo sube con nombre `.png`. (2) Dev y producción comparten la cuenta de Cloudinary: `SGCD_CLOUDINARY_FOLDER` separa `sgcd-dev` de `sgcd`. (3) Los scripts de prueba que pasan por WF20 dejan imágenes en Cloudinary si borran la pieza por SQL; `prueba-imagen-recortada-t0045.py` las borra.
- **Publicar en Instagram, WF40 (2026-12-16, T-0046):** probado en dev; publicación real desde dev el 2026-12-18 (el usuario la borró de Instagram) y desplegado a producción en `dry_run` el mismo día. El bot real apunta a producción: probar la aprobación por Telegram exige desplegar allí (las pruebas por el router de dev no pasan por el webhook real). Gotchas: (1) `INSTAGRAM_USER_ID` de `credentials.env` tiene 9 caracteres y no es el ID de `letiende_parkway` (`17841400295373580`, 17 dígitos): con él Meta responde «nonexisting field (content_publishing_limit)»; WF40 usa `SGCD_INSTAGRAM_ACCOUNT_ID`, fijo en el compose. (2) La credencial Custom Auth se actualiza con PATCH `/credentials/{id}` (conserva el ID); en dev se probó que n8n la niega a dominios fuera de `allowedDomains`. (3) Un nodo HTTP con salida de error que falla sin respuesta (dominio no permitido, red) entrega `error` **sin texto** a la rama de error: «Resolver fallo» dice en qué nodo falló y la ejecución. (4) `media_publish` jamás se reintenta solo: si Meta no responde, la pieza se queda en `publishing` y la alerta pide revisar la cuenta. (5) Un token mal formado da HTTP 401 con código 190 («Malformed access token»), que WF40 clasifica como `meta_auth`. (6) `GET /{IG_ID}?fields=username` falla con este token (pide permisos de Página); la lista de cuentas sale de `/me/assigned_instagram_accounts`. (7) `prueba-token-fuera-de-datos.py` esperaba la lista de pasos anterior a T-0045 (sin `prepare_image`); corregido. Dev y producción comparten la cuenta de Instagram: una publicación «live» desde dev también sale en `letiende_parkway`. Detalle en `docs/tech-specs.md` («Publicación en Instagram»).
- **WF05 con la credencial y token fuera del entorno (2026-12-18, T-0050):** desplegado en producción el mismo día (respaldo `backups/2026-12-18_1321`). Verificado por el usuario en la VM: `docker inspect infrastructure-n8n-1` solo muestra `SGCD_INSTAGRAM_*` y el `.env` de la VM ya no tiene `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_ACCESS_TOKEN` ni `INSTAGRAM_USER_ID`. Gotchas: (1) **No se puede borrar el `.env` de la VM entero**: compose lo usa para resolver las demás variables (base de datos, clave de cifrado, Telegram, Gemini, Supabase); solo se quitan las líneas de Instagram, con una copia previa que se destruye al validar `docker compose config`. (2) `grep -c` imprime `0` y sale con código 1: por eso el shell lo muestra en stderr aunque el borrado funcionó. (3) Los respaldos locales `backups/*/vm/.env` conservan los valores anteriores: están fuera de git y el usuario decidió dejarlos en su equipo. (4) Meta responde con error de objeto (`(#100) nonexisting field (insights)`) a un ID inexistente, no de autenticación; la lista de métricas de WF05 sigue sin validar con datos reales (T-0051).
- **Chequeo diario del acceso, WF42 (2026-12-18, T-0048):** probado en dev y desplegado en producción el mismo día (`8hVaS1eK29xjHXGH`, activo; primera ejecución 2026-12-19 8:00; verificar que termine en `success`). Gotchas: (1) en n8n 2.x un workflow que llama a otro por Execute Workflow **no se puede activar si el llamado no está publicado** («Cannot publish workflow… references workflow … which is not published»): las pruebas con webhook temporal deben activar antes el subworkflow (y su copia, si es una copia) y desactivarlo al terminar. (2) La zona del cron va en los ajustes del workflow (`settings.timezone`): el compose de producción no define `GENERIC_TIMEZONE`. (3) Una prueba que se cae a medias deja filas en `error_log`; buscar y borrar restos tras cada corrida fallida. (4) **No nombrar un workflow con `token`, `key`, `secret` o `password`**: la clave de `id-map.json` (`"nombre": "<ID de 16 caracteres>"`) dispara `generic-api-key` de gitleaks y «Generic High Entropy Secret» de GitGuardian aunque sea un ID público; como el hallazgo queda en el commit y no se reescribe el historial, hubo que rehacer el PR en una rama nueva con el nombre `42-comprobar-acceso-instagram`. Un `.gitleaks.toml` con `[[allowlists]]` y `targetRules` no sirve en gitleaks 8.24.3 (es de 8.25) y GitGuardian no lo lee. Detalle en `docs/tech-specs.md`.
- **Errores y reintentos de la publicación, WF40 y WF41 (2026-12-18, T-0047):** (1) Un fallo pasajero devuelve la pieza a `approved` (paso `failed`) y el cron WF41 la retoma tras 15 min, con tope de 3 intentos fallidos; `meta_limit` deja el paso `waiting_quota` y espera 60 min sin gastar intentos; token inválido y rechazos van directo a `error`. (2) El cron solo toca piezas aprobadas desde el 2026-12-19 0:00 UTC-05:00 (decisión del usuario). (3) **El cron de dev y el de producción compiten por las mismas piezas** (Supabase compartido): un paso `skipped` escrito por el modo de prueba de dev deja la pieza fuera del cron de producción. Por eso WF41 va **inactivo en dev** y solo se activa durante la prueba. (4) Una validación fallida (antes de reclamar) ahora pasa la pieza a `error`: si no, el cron la repetiría cada 15 min. (5) En zsh `for x in $VARIABLE` no separa por espacios: usar Python o `${=VARIABLE}` para recorrer listas. (6) Armar un script copiando un encabezado de otro puede dejar fuera funciones (aquí `limpiar`): la prueba pasó y no borró nada; revisar el final de cada corrida y buscar restos. Detalle en `docs/tech-specs.md`.
