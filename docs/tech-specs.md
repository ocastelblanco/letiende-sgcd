# tech-specs.md — Especificaciones Técnicas SGCD Le Tiende

> Ver PRD §2 para el contexto de negocio. Este documento es la referencia técnica para retomar el proyecto sin contexto previo.
>
> **Estado (2026-10-02):** describe el sistema **actual**, que está en rediseño. La arquitectura objetivo y sus razones están en `docs/plan-actualizacion.md` y en los ADR-011 a ADR-013 de `docs/MEMORY.md`. Las secciones marcadas ⚠️ cambian en la Fase 3.

---

## 1. Diagrama de arquitectura

```
┌──────────────────────────────────────────────────────────────────┐
│  ENTRADA                                                          │
│  Telegram Bot (@le_tiende_contenidos_bot)                         │
│  Operador envía imagen o video                                    │
└─────────────────────────┬────────────────────────────────────────┘
                          │ webhook HTTPS
                          ▼
┌──────────────────────────────────────────────────────────────────┐
│  ORQUESTACIÓN — Oracle Cloud VM (150.136.139.189)                │
│  https://n8n.letiende.co                                          │
│                                                                   │
│  n8n v2.12.3  ←→  PostgreSQL 15  ←  Caddy (HTTPS automático)   │
│  ┌──────────┐   ┌──────────────┐   ┌──────────────┐  ┌────────┐ │
│  │WF1       │──►│WF2           │──►│WF3           │─►│WF4     │ │
│  │Ingesta   │   │Generación IA │   │Revisión HITL │  │Publ.   │ │
│  └────┬─────┘   └──────┬───────┘   └──────┬───────┘  └───┬────┘ │
└───────┼────────────────┼──────────────────┼──────────────┼──────┘
        │                │                  │              │
        ▼                ▼                  ▼              ▼
   Cloudinary       Google Gemini      Telegram        Telegram
   (imágenes)       3 Flash Preview    (aprobador)     (paquete
   Cloudflare R2    (captions)                          entrega)
   (videos)
        │
        ▼
   AWS Lambda
   + FFmpeg
   (procesamiento
    de video)
        │
   ┌────▼────────────────────────────────────────────┐
   │  SUPABASE (iljbfgbndwfaqacxthty.supabase.co)   │
   │  content_items  publish_log  metrics            │
   │  quota_tracker  error_log                       │
   └─────────────────────────────────────────────────┘

  [FUTURO]
   ├──► Instagram Graph API (publicación directa)
   ├──► YouTube Data API v3 (publicación directa)
   └──► TikTok Content Posting API (si se aprueba)
```

---

## 2. Stack tecnológico

| Tecnología | Versión | Propósito | Docs |
|---|---|---|---|
| n8n | 2.12.3 (objetivo: 2.41.x fijada) | Motor de orquestación de workflows | https://docs.n8n.io |
| PostgreSQL | 15-alpine | Base de datos interna de n8n | https://www.postgresql.org/docs/15/ |
| Caddy | 2.11.6-alpine | Reverse proxy con HTTPS automático (emite y renueva el certificado de Let's Encrypt) | https://caddyserver.com/docs/ |
| Node.js (Lambda) | 20 (sin soporte; objetivo: 24 LTS) | Runtime de la función AWS Lambda | https://nodejs.org/en/docs |
| Docker / Docker Compose | latest | Contenerización en Oracle VM | https://docs.docker.com |
| Supabase | Free tier | Base de datos de negocio (PostgreSQL managed) | https://supabase.com/docs |
| Cloudflare R2 | — | Almacenamiento de videos (API S3-compatible) | https://developers.cloudflare.com/r2/ |
| Cloudinary | Free (25 créditos/mes) | Almacenamiento y transformación de imágenes | https://cloudinary.com/documentation |
| AWS Lambda | — | Procesamiento de video con FFmpeg | https://docs.aws.amazon.com/lambda/ |
| Google Gemini | `gemini-3-flash-preview` (objetivo: elegido con el set dorado) | Generación de captions y metadata | https://ai.google.dev/api |
| FFmpeg | Sistema | Transcodificación y resize de videos | https://ffmpeg.org/documentation.html |
| Let's Encrypt | — | Certificado gratuito para n8n.letiende.co, gestionado por Caddy | https://letsencrypt.org/docs/ |

---

## 3. Estructura del repositorio

```
letiende-sgcd/
├── CLAUDE.md                      ← Instrucciones para agentes IA (este repo)
├── docs/
│   ├── PRD.md                     ← Requisitos de producto (ver PRD §2–10)
│   ├── tech-specs.md              ← Este archivo
│   ├── MEMORY.md                  ← Estado de sesiones + ADRs + gotchas
│   └── TODO.md                    ← Motor JIT (exactamente 2 tareas atómicas)
├── metrics/                       ← Registro de esfuerzo y costo (ai-effort-tracking)
├── credentials.env                ← Secrets (en .gitignore, NUNCA commitear)
├── credentials.env.example        ← Plantilla sin valores (sí commitear)
│
├── infrastructure/
│   ├── docker-compose.yml         ← Stack: n8n + PostgreSQL + Caddy
│   ├── Caddyfile                  ← HTTPS automático, proxy a n8n:5678, subida máx. 200 MB
│   └── init-db.sql                ← Init de PostgreSQL (placeholder vacío)
│
├── supabase/
│   ├── schema.sql                 ← 5 tablas + trigger updated_at (aplicar en setup inicial)
│   ├── migration-001-ready-to-publish.sql ← Agrega estado ready_to_publish al CHECK
│   ├── migration-002-pipeline-steps.sql   ← Tabla pipeline_steps + 3 vistas del tablero (T-0017)
│   ├── migration-004-review-actions.sql   ← Tabla review_actions + vistas de indicadores de revisión (T-0035)
│   └── migrations/                ← Gestionado por Supabase CLI (en .gitignore)
│
├── lambda/
│   └── video-processor/
│       ├── index.js               ← Handler: descarga R2 → FFmpeg (paralelo) → sube R2
│       ├── package.json           ← @aws-sdk/client-s3, Node 20 ESM
│       ├── Dockerfile             ← public.ecr.aws/lambda/nodejs:24 + FFmpeg estático (SHA-256 fijado)
│       └── tests/
│           └── index.test.js      ← Tests unitarios (Jest)
│
├── n8n-workflows/
│   ├── 01-ingesta.json            ← Telegram → validación → Cloudinary/R2 → Supabase
│   ├── 02-generacion.json         ← Gemini Flash → captions JSON → Supabase → trigger WF3
│   ├── 03-revision.json           ← Telegram inline buttons + cron timeouts
│   ├── 04-publicacion.json        ← Empaqueta y entrega por Telegram (manual hoy)
│   └── 05-metricas.json           ← [PENDIENTE] Cron domingos 23:00 UTC, reporte semanal
│
├── scripts/
│   ├── deploy-lambda.sh           ← Build Docker → ECR → crear/actualizar Lambda function
│   ├── setup-r2.sh                ← Crear 3 buckets R2 con lifecycle via boto3
│   ├── setup-supabase.sh          ← Aplicar schema.sql (psql o instrucción manual)
│   ├── import-workflows.sh        ← POST + PATCH active:true para cada workflow via n8n API
│   └── retry-a1-instance.sh       ← Reintento de VM Oracle A1 (shape ARM spot)
│
└── docs/
    ├── telegram-commands.md        ← Referencia para usuarios del bot
    ├── fase1-guia-replicable.md   ← Setup de infraestructura paso a paso desde cero
    ├── fase2-setup-n8n.md         ← Crear credenciales en n8n antes de importar workflows
    ├── especificaciones-tecnicas.md ← Spec técnica legacy (referencia de contexto histórico)
    └── credenciales.md            ← Guía de obtención de cada credencial
```

---

## 4. Infraestructura

### 4.1 Oracle Cloud VM

| Parámetro | Valor |
|---|---|
| IP pública | 150.136.139.189 |
| Dominio | n8n.letiende.co |
| Shape | VM.Standard.A1.Flex (ARM) o E2.1.Micro |
| OS | Ubuntu Server |
| Acceso SSH | `ssh -i $ORACLE_SSH_KEY_PATH ubuntu@$ORACLE_VM_IP` |
| Costo | $0 (Oracle Always Free Tier) |
| Path del proyecto en VM | `~/letiende-sgcd/infrastructure/` |

**Servicios Docker en VM:**

| Servicio | Imagen | Puerto | Red |
|---|---|---|---|
| postgres | postgres:15-alpine | Interno | internal |
| n8n | n8nio/n8n:latest ⚠️ sin fijar (2.12.3) | 5678 ⚠️ publicado en todas las interfaces | internal + external |
| caddy | caddy:2.11.6-alpine | 80, 443 | external |

### 4.2 Caddy

- Certificado de Let's Encrypt emitido y **renovado automáticamente** por Caddy (desafío HTTP en el puerto 80). El certificado y la cuenta ACME viven en el volumen `caddy_data`: sobreviven a reinicios y recreaciones del contenedor.
- Redirección automática de HTTP a HTTPS; TLS 1.2 y 1.3 por defecto.
- `request_body max_size 200MB` — para uploads de video.
- WebSocket (editor de n8n) sin configuración adicional; `read_timeout 300s` hacia n8n.
- Comprobar emisión y renovación: `docker logs infrastructure-caddy-1 | grep -i certificate`.

### 4.3 Multi-entorno

| Entorno | URL | Descripción |
|---|---|---|
| Producción | https://n8n.letiende.co | VM Oracle Cloud, Docker stack |
| Desarrollo local | http://localhost:5678 | Docker local (misma imagen) |

---

## 5. Base de datos (Supabase)

**URL:** `https://iljbfgbndwfaqacxthty.supabase.co`

### 5.1 Tablas

| Tabla | Propósito |
|---|---|
| `content_items` | Registro central de cada activo — fuente de verdad del sistema |
| `publish_log` | Log detallado de cada intento de publicación por plataforma |
| `metrics` | Snapshots diarios de engagement por plataforma |
| `quota_tracker` | Uso diario de cuotas de APIs externas |
| `error_log` | Errores del sistema con stack trace y estado de resolución |
| `pipeline_steps` | Un intento de cada paso del flujo: duración, resultado, modelo, tokens y costo (migration-002) |
| `review_actions` | Quién pulsó cada botón de revisión y con qué texto; vistas `review_item_stats` y `review_summary` (migration-004) |

> Las 6 tablas tienen RLS activado sin políticas y sin privilegios para `anon` ni `authenticated` (migration-003, T-0018, 2026-10-07). n8n accede con la service_role key, que ignora RLS. Cualquier tabla nueva debe nacer con RLS y sin privilegios para esos roles.

**`pipeline_steps`** (migration-002, T-0017). Cada subworkflow inserta una fila `started` y la actualiza al terminar (la restricción `unique (content_item_id, step, attempt)` hace la escritura idempotente).

| Columna | Notas |
|---|---|
| `id` | `bigint` identity |
| `content_item_id` | FK a `content_items`, `on delete cascade` |
| `step` | snake_case (`extract_visual`, `write_captions`…), validado por regex |
| `attempt` | `smallint` ≥ 1; reintentos del mismo paso |
| `status` | `started`, `succeeded`, `failed`, `skipped`, `waiting_quota`. Es `started` si y solo si `finished_at` es nulo |
| `started_at`, `finished_at` | `timestamptz`; `finished_at` ≥ `started_at` |
| `error_type`, `error_message` | Solo en `failed` y `waiting_quota` |
| `model`, `tokens_input`, `tokens_output`, `cost_usd` | Solo pasos que llaman a un modelo; `cost_usd` lo calcula el workflow |
| `n8n_execution_id` | Para saltar de la fila a la ejecución en n8n |

Seguridad: RLS activado sin políticas y privilegios revocados a `anon` y `authenticated`; escribe n8n con la service_role key, que ignora RLS. Vistas (`security_invoker`):

| Vista | Contenido |
|---|---|
| `pipeline_step_stats` | Por paso, últimos 7 días: ejecuciones, fallos, tasa de fallo, p50 y p95 de duración en segundos (solo `succeeded` y `failed`) |
| `pipeline_stuck_steps` | Pasos en `started` hace más de 30 min, con el estado del item |
| `pipeline_daily_usage` | Por día de cuota (fecha en `America/Los_Angeles`, reinicio de Gemini) y modelo: llamadas, fallos, 429, tokens y costo |

### 5.2 Máquina de estados de content_item

```
ingested ──► processing ──► ready_for_review
                                 │         │
                            ┌────┘         └────┐
                            ▼                   ▼
                          stalled           discarded
                            │
                         approved ──► publishing ──► ready_to_publish ──► published
                                             │
                                         [error] (cualquier estado puede transicionar a error)
```

**Nota sobre `ready_to_publish`:** Estado intermedio añadido en migration-001. Representa "paquete listo para publicar manualmente" antes de que exista integración directa con las APIs de RRSS. Cuando se implemente publicación directa, este estado quedará obsoleto.

### 5.3 Cuotas en quota_tracker

| Servicio | Límite | Costo por operación | Alerta al |
|---|---|---|---|
| youtube | 10,000 unidades/día | upload: 1,600 + thumbnail: 50 = 1,650 total | 80% = 8,000 unidades |
| cloudinary | 25 créditos/mes | Variable por transformación | 80% = 20 créditos |
| gemini (por modelo) | Según AI Studio del proyecto (Google ya no publica los límites) | 2 por pieza en el diseño objetivo (plan §3) | 80% del RPD |

---

## 6. Endpoints internos de n8n

| Path | Workflow | Método | Caller | Descripción |
|---|---|---|---|---|
| `/webhook/[telegram-id]` | WF1 ⚠️ | POST | Telegram API | Recibe mensajes y archivos del bot. ⚠️ WF03 tiene otro Telegram Trigger y le quita el webhook (ADR-012) |
| `/webhook/sgcd-generacion` | WF2 | POST | WF1 (HTTP node) | **Retirado el 2026-12-07** (WF02 desactivado; no tenía autenticación). Dispara generación con `{ content_item_id }` |
| `/webhook/sgcd-revision` | WF3 | POST | WF2 (HTTP node) | Dispara revisión con `{ content_item_id }` |
| `/webhook/sgcd-publicacion` | WF4 | POST | WF3 (callback Telegram) | Dispara publicación con `{ content_item_id }` |
| `/api/v1/workflows` | — | GET/POST | Scripts locales | API de gestión de n8n |
| `/healthz` | — | GET | Monitoreo | Estado del servidor |

---

## 7. Servicios externos

| Servicio | Estado | Uso actual | Variables requeridas |
|---|---|---|---|
| Telegram Bot API | ✅ Activo | Ingesta + revisión + entrega de paquetes | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_APPROVER_CHAT_ID`, `TELEGRAM_ADMIN_CHAT_ID` |
| Google Gemini | ✅ Activo (capa gratuita, sin facturación) | Generación de captions (WF2) | `GEMINI_API_KEY` |
| Cloudinary | ✅ Activo | Storage + transformación de imágenes (cloud: `letiende`) | `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` |
| Cloudflare R2 | ✅ Activo | Storage de videos (3 buckets con lifecycle) | `CF_ACCOUNT_ID`, `CF_R2_ACCESS_KEY_ID`, `CF_R2_SECRET_ACCESS_KEY`, `CF_R2_ENDPOINT` |
| Supabase | ✅ Activo | Base de datos de negocio | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` |
| AWS Lambda | ⚠️ Código listo, sin deploy | Procesamiento de video con FFmpeg | `AWS_REGION` (AWS CLI configurado localmente) |
| Instagram Graph API | ✅ Construido en dev (T-0046, WF40); en producción solo en modo de prueba | Publicación directa de imágenes (los reels vuelven con el video, Fase 6) | Credencial de n8n «Instagram Meta SGCD»; `SGCD_INSTAGRAM_ACCOUNT_ID`, `SGCD_INSTAGRAM_PUBLISH_MODE` (ver «Publicación en Instagram») |
| YouTube Data API v3 | ❌ Futuro | Subida de videos y thumbnails | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` |
| TikTok Content Posting API | ⏳ Esperando aprobación | Publicación directa (Plan B: Telegram manual) | `TIKTOK_API_APPROVED=false`, `TIKTOK_ACCESS_TOKEN` |
| Canva Connect API | ⏳ Esperando acceso beta | Autofill de plantillas de marca | `CANVA_API_KEY`, `CANVA_BRAND_TEMPLATE_IDS` |
| Google Gemini Imagen 3 | ❌ Futuro | Generación de imágenes por IA | `GEMINI_API_KEY` (misma key) |
| AWS Route 53 | ✅ Configurado | DNS de letiende.co | AWS CLI local configurado |

### Publicación en Instagram (WF40, T-0046)

`40 - Publicar en Instagram` (21 nodos) lo llama WF31 al aprobar (después de avisar «✅ Contenido aprobado. Lo envío a Instagram…»). Diseño y fuentes de Meta: `docs/fase5-diseno-instagram.md`.

- **Cuenta y firma:** la cuenta destino es fija (`SGCD_INSTAGRAM_ACCOUNT_ID` en el compose: `letiende_parkway`), nunca sale de los datos de la pieza. El token y el `appsecret_proof` viven en una sola credencial **Custom Auth** («Instagram Meta SGCD», limitada al dominio `graph.facebook.com`) que `scripts/instagram-credencial.py dev|prod` crea o actualiza desde `credentials.env` (la firma es fija mientras no cambie el token). Los nodos HTTP la usan; ningún Code node toca el token ni la clave secreta, y no aparecen en los datos de ejecución.
- **Flujo:** valida la pieza (`approved`, imagen recortada de Cloudinary, caption sin `**` ni `__`, ≤ 2.200 caracteres, ≤ 30 hashtags, ≤ 20 menciones) → reclama con un UPDATE condicional `approved → publishing` → espera lo que falte de 30 s desde la última publicación → `POST /{cuenta}/media` → consulta `status_code` cada 10 s (hasta 12 veces) → `POST /{cuenta}/media_publish` → guarda `instagram_post_id` y `published_at` (`published`) → `GET /{id}?fields=permalink` → avisa al grupo con el enlace.
- **Idempotencia:** una pieza con `instagram_post_id` o ya `published` se omite sin llamar a Meta; dos ejecuciones simultáneas no la publican dos veces (solo una reclama); `media_publish` nunca se reintenta solo.
- **Modo de prueba:** `SGCD_INSTAGRAM_PUBLISH_MODE`. Solo el valor exacto `live` publica; cualquier otro, o ninguno, es `dry_run` (crea el contenedor, espera `FINISHED`, no publica y devuelve la pieza a `approved`). Está en `dry_run` en dev y en producción.
- **Un publicador a la vez:** si otra pieza está en `publishing` (con menos de 10 min), la nueva queda `approved` en cola y se avisa. Quien la recoge es el cron de T-0047.
- **Fallos y reintentos (T-0047):** cada fallo deja fila en `error_log` (`workflow` = `40-publicar-instagram`; `error_type` = `meta_auth`, `meta_limit`, `meta_rejected`, `meta_http`, `meta_container_error`/`expired`/`timeout`, `validation`, `supabase`) y alerta al administrador. Qué pasa con la pieza:

  | Tipo | Pieza | Paso | Reintento |
  |---|---|---|---|
  | `meta_http`, `meta_container_error`, `meta_container_expired`, `meta_container_timeout` (pasajeros) | vuelve a `approved` | `failed` | sí, hasta 3 intentos fallidos; al tercero pasa a `error` con alerta |
  | `meta_limit` (límite diario o de llamadas) | vuelve a `approved` | `waiting_quota` | sí, tras 60 min; no gasta intentos |
  | `meta_auth` (401 o token inválido), `meta_rejected` (otro 4xx) | `error` | `failed` | no |
  | `validation` (sin caption, imagen ajena, caption largo) | `error` | sin paso (no se reclamó) | no |
  | Meta no respondió al publicar, o falló el guardado tras publicar | se queda en `publishing` | `failed` (`publish_ambiguous` si es el caso) | **nunca**: solo una persona, tras revisar la cuenta |

  Cada intento crea un contenedor nuevo; un contenedor `ERROR`, `EXPIRED` o en tiempo agotado jamás se reutiliza.
- **Paso:** `pipeline_steps.step = publish_instagram` (`started` → `succeeded`, `failed` o `skipped` en modo de prueba). Sin migración: los estados `publishing`, `published` y `error` y las columnas `instagram_post_id` y `published_at` ya existían.

### Reintentos de publicación (WF41, T-0047)

`41 - Reintentar publicaciones` (cron cada 15 min, 5 nodos) retoma las piezas `approved` que WF40 dejó para reintentar y llama a WF40 para cada una (máximo 2 por vuelta; WF40 espacia las publicaciones 30 s).

- **Fecha de corte:** solo retoma piezas aprobadas (`updated_at`) desde el **2026-12-19 0:00 UTC-05:00**, por decisión del usuario; las anteriores nunca se publican solas. Es la constante `DESDE_POR_DEFECTO` del nodo «Buscar pendientes»; la entrada manual acepta `desde` y `max` (solo para pruebas).
- **Qué retoma:** último paso `failed` con más de 15 min y menos de 3 fallidos; último paso `waiting_quota` con más de 60 min; y una aprobada **sin paso** (el llamado inmediato de WF31 no llegó a reclamarla) con entre 2 y 60 min.
- **Qué nunca toca:** piezas `publishing` (si Meta no respondió, decide una persona), pasos `skipped` (modo de prueba: en `dry_run` no hay bucle), `started` y `succeeded`. Si hay una pieza `publishing` con menos de 10 min, la vuelta no hace nada.
- **Dev y producción comparten Supabase y la cuenta de Instagram:** WF41 queda **inactivo en dev** (solo se activa durante `prueba-reintentos-t0047.py`); si no, el cron de dev retomaría las piezas de producción y su modo de prueba escribiría un paso `skipped` que las dejaría fuera.

### Métricas de Instagram en WF05 (T-0050)

El nodo «GET Instagram Insights» de `05 - Métricas y Reporte Semanal` ya no lleva `access_token` en la URL ni lee `INSTAGRAM_ACCESS_TOKEN` del entorno: usa la credencial Custom Auth «Instagram Meta SGCD» (`graph.facebook.com` v27.0), igual que WF40 y WF42. «Normalizar métricas Instagram» corta con `meta_auth` si Meta rechaza el token (el Error Trigger de WF05 lo registra); los demás errores de Meta siguen dando ceros. Con esto el compose de producción (desplegado el 2026-12-18) **ya no inyecta** `INSTAGRAM_APP_ID`, `INSTAGRAM_APP_SECRET`, `INSTAGRAM_ACCESS_TOKEN` ni `INSTAGRAM_USER_ID`: viven solo en `credentials.env` (para `scripts/instagram-credencial.py`) y dentro de la credencial cifrada de n8n.

**Pendiente de la Fase 7 (T-0051):** la lista de métricas (`impressions`, `reach`, `likes`, `comments`, `shares`, `saved`) nunca se probó con una publicación real y `impressions` puede estar retirada en v27; hay que validarla con datos reales y decidir qué hacer con los errores de objeto, que hoy se convierten en ceros.

### Chequeo diario del acceso (WF42, T-0048)

`42 - Comprobar acceso a Instagram` (5 nodos, cron todos los días a las 8:00 en la zona de Bogotá, fijada en los ajustes del workflow) hace una lectura barata y de solo lectura con la misma credencial que publica: `GET /{cuenta}/content_publishing_limit?fields=quota_usage,config`. Si Meta la acepta, el token y la firma siguen válidos y el workflow termina sin ruido (devuelve `quota_usage` y `quota_total`).

- **Por qué no `debug_token`:** pide la clave secreta de la app dentro de n8n. Esta lectura usa solo la credencial Custom Auth, así que ni el token ni la clave pasan por un Code node ni por los datos de ejecución.
- **Fallos:** cualquier respuesta que no sea 2xx deja fila en `error_log` (`workflow` = `42-comprobar-acceso-instagram`) y alerta al administrador; nunca se silencia (regla A07). `meta_auth` (HTTP 401 o códigos 10, 102, 190, 200–299) lleva la alerta 🔑 «Meta lo rechazó y no se podrá publicar hasta cambiarlo»; `meta_limit` y los demás (`meta_http`, red) llevan una alerta suave, porque pueden ser pasajeros. La consulta se reintenta 3 veces antes de dar el fallo. Si el fallo persiste, la alerta se repite cada día.
- **Qué no hace:** no cambia el estado de ninguna pieza ni reemplaza a WF40, que sigue alertando en cada publicación que Meta rechace por el token.
- **Producción:** desplegado y activo desde el 2026-12-18 (WF42 `8hVaS1eK29xjHXGH`, con la credencial de producción); su primera ejecución es el 2026-12-19 a las 8:00 de Bogotá.
- **Dev:** WF42 va **inactivo en dev** (sus alertas llegarían al mismo chat de administración). n8n exige que un subworkflow esté publicado para activar quien lo llama, así que la prueba lo activa y lo desactiva.

---

## 8. AWS Lambda — Procesador de video

### 8.1 Contrato de entrada/salida

**Input (event de Lambda):**
```json
{
  "content_item_id": "uuid",
  "r2_key": "letiende-raw-assets/raw/uuid.mp4",
  "operations": ["resize_9_16", "compress_youtube"],
  "target_bucket": "letiende-processed-assets"
}
```

**Output:**
```json
{
  "success": true,
  "outputs": {
    "instagram_reel": "letiende-processed-assets/processed/uuid/instagram_reel.mp4",
    "youtube": "letiende-processed-assets/processed/uuid/youtube.mp4"
  },
  "duration_seconds": 45,
  "error": null
}
```

### 8.2 Operaciones FFmpeg disponibles

| Operación | Plataforma | Resolución | Duración máx | Codec |
|---|---|---|---|---|
| `resize_9_16` | Instagram Reel / TikTok | 1080×1920 | 60 seg | libx264 fast crf23, aac 128k |
| `compress_youtube` | YouTube | 1920×1080 | Sin límite | libx264 medium crf20, aac 192k |
| `resize_1_1` | Instagram Feed video | 1080×1080 | 60 seg | libx264 fast crf23, aac 128k |

### 8.3 Configuración de la función

| Parámetro | Valor |
|---|---|
| Nombre | `letiende-video-processor` |
| RAM | 512 MB |
| Timeout | 900 segundos (15 minutos) |
| Package type | Image (Docker en ECR) |
| Runtime base | `public.ecr.aws/lambda/nodejs:24`; FFmpeg 7.0.2 estático de johnvansickle.com, verificado por SHA-256 (amd64 y arm64) |
| Variables de entorno Lambda | `CF_R2_ENDPOINT`, `CF_R2_ACCESS_KEY_ID`, `CF_R2_SECRET_ACCESS_KEY`, `CF_R2_BUCKET_PROCESSED` |

**Para desplegar:**
```bash
source credentials.env
bash scripts/deploy-lambda.sh
```

---

## 9. Cloudflare R2 — Buckets

| Bucket | Uso | Lifecycle |
|---|---|---|
| `letiende-raw-assets` | Videos crudos enviados por Telegram | Eliminar después de 30 días |
| `letiende-processed-assets` | Videos procesados por Lambda (Reel, YouTube, TikTok) | Eliminar después de 90 días |
| `letiende-templates-backup` | Respaldo de plantillas de Canva | Sin expiración |

**Endpoint R2:** `https://424b011991022bd9f953ebc622e59f4f.r2.cloudflarestorage.com`

**Estructura de keys:**
- Crudos: `letiende-raw-assets/raw/{uuid}.{ext}`
- Procesados: `letiende-processed-assets/processed/{uuid}/{platform}.{ext}`

---

## 10. Cloudinary — Convenciones de URL

**Vigente desde la Fase 5 (T-0045).** «13 - Preparar imagen» (WF13, lo llama WF20 antes de la extracción) descarga la foto de Telegram y la sube con una transformación al subir, así que Cloudinary guarda solo el resultado, nunca la original:

- `if_ar_lt_0.8/c_fill,ar_4:5,g_center/if_end/if_ar_gt_1.91/c_fill,ar_1.91,g_center/if_end/c_limit,w_1440,h_1440/b_white,c_pad,w_1.0/q_auto`, con `format=jpg`: si es más alta que 4:5 se recorta al centro a 4:5; si es más ancha que 1,91:1, a 1,91:1; el resto no se recorta. Lado mayor de 1.440 px como máximo, y lo transparente queda en blanco.
- `public_id` = `<SGCD_CLOUDINARY_FOLDER>/<content_item_id>` (`sgcd` en producción, `sgcd-dev` en dev), con `overwrite`: un reintento sobrescribe y no deja huérfanas.
- Basic auth (`CLOUDINARY_API_KEY:CLOUDINARY_API_SECRET`) y el archivo como data URI: a Cloudinary no le llega la URL de Telegram con el token (BASE-25).
- La URL, el `public_id`, el tamaño y la versión quedan en `content_items.processed_urls.instagram`. WF32 manda esa imagen en la propuesta, regenerar no la vuelve a subir y descartar (WF31) la borra con `destroy` e `invalidate=true`.

La tabla siguiente es del diseño original (transformaciones por URL); no la usa el flujo actual.

| Destino | Transformación URL |
|---|---|
| Instagram feed (1:1) | `upload/w_1080,h_1080,c_fill,f_jpg,q_auto/{public_id}` |
| Instagram Story / Reel (9:16) | `upload/w_1080,h_1920,c_fill,f_jpg,q_auto/{public_id}` |
| YouTube thumbnail (16:9) | `upload/w_1280,h_720,c_fill,f_jpg,q_90/{public_id}` |
| Preview Telegram | `upload/w_400,h_300,c_fill,f_jpg,q_70/{public_id}` |

**Estructura de folders:**
- Imágenes crudas: `raw/{uuid}`
- Imágenes por plataforma: `{platform}/{uuid}` (ej: `instagram/{uuid}`)
- Imágenes generadas por IA: `ai-generated/{uuid}`

---

## 11. Credenciales en n8n

Las credenciales deben existir en la instancia n8n **antes** de importar los workflows. Los JSON de workflows referencian los IDs internos de las credenciales — si se migra la instancia, deben recrearse con los mismos nombres.

| Nombre de credencial | Tipo n8n | Campo | Valor |
|---|---|---|---|
| `Telegram Bot SGCD` | Telegram API | Access Token | `$TELEGRAM_BOT_TOKEN` |
| `Supabase SGCD` | Header Auth | Name: `apikey` / Value: key | `$SUPABASE_SERVICE_ROLE_KEY` |
| `Gemini SGCD` | Header Auth | Name: `x-goog-api-key` / Value: key | `$GEMINI_API_KEY` |
| `Cloudinary SGCD` | HTTP Basic Auth | User: api_key / Password: api_secret | `$CLOUDINARY_API_KEY` / `$CLOUDINARY_API_SECRET` |
| `Instagram Meta SGCD` | Custom Auth | `{"headers": {"Authorization": "Bearer <token>"}, "qs": {"appsecret_proof": "<firma>"}}`, solo `graph.facebook.com` | `$INSTAGRAM_ACCESS_TOKEN` y su firma con `$INSTAGRAM_APP_SECRET`; se crea con `scripts/instagram-credencial.py` |

**Para crear:** `https://n8n.letiende.co/home/credentials` → "Add credential" → hacer clic en el **título** para editar el nombre (no en la pestaña Details).

---

## 12. Gestión de secretos

| Variable | Propósito | Cómo se usa |
|---|---|---|
| `ORACLE_VM_IP` | IP pública VM (150.136.139.189) | Scripts locales de deploy |
| `ORACLE_SSH_KEY_PATH` | Ruta a llave SSH | Scripts locales de SSH/SCP |
| `AWS_ROUTE53_HOSTED_ZONE_ID` | Zona DNS de letiende.co | Scripts de setup de DNS |
| `N8N_BASIC_AUTH_USER/PASSWORD` | Acceso al panel n8n | Docker Compose en VM |
| `N8N_ENCRYPTION_KEY` | Cifrado de credenciales n8n | Docker Compose en VM |
| `N8N_API_KEY` | API programática de n8n | Scripts de import de workflows |
| `POSTGRES_PASSWORD` | Base de datos interna n8n | Docker Compose en VM |
| `TELEGRAM_BOT_TOKEN` | Autenticar el bot | Docker Compose + n8n |
| `TELEGRAM_APPROVER_CHAT_ID` | Chat del aprobador (-5249716260) | Docker Compose + n8n |
| `TELEGRAM_ADMIN_CHAT_ID` | Canal del equipo (-5249716260) | Docker Compose + n8n |
| `GEMINI_API_KEY` | Google AI Studio | Docker Compose + n8n |
| `SUPABASE_URL` | https://iljbfgbndwfaqacxthty.supabase.co | Docker Compose + scripts |
| `SUPABASE_SERVICE_ROLE_KEY` | Admin de Supabase (bypass RLS) | Docker Compose + n8n |
| `CLOUDINARY_CLOUD_NAME` | `letiende` | Docker Compose + n8n |
| `CF_R2_ENDPOINT` | https://424b011991022bd9f953ebc622e59f4f.r2.cloudflarestorage.com | Docker Compose + n8n |
| `INSTAGRAM_ACCESS_TOKEN` | Token de Instagram (usuario del sistema) | Solo `credentials.env` local y la credencial cifrada «Instagram Meta SGCD»; **no** se inyecta en el contenedor (T-0050) |
| `YOUTUBE_REFRESH_TOKEN` | Publicar en YouTube (futuro) | Docker Compose (cuando se implemente) |
| `TIKTOK_API_APPROVED` | Habilitar API TikTok | `false` por defecto |

**Regla:** Nunca hardcodear valores de `credentials.env` en el código. Siempre `process.env.NOMBRE_VARIABLE` en JS o `$NOMBRE_VARIABLE` en bash.

---

## 13. Convenciones de código

### JavaScript (Lambda + Code nodes n8n)
- ES2022: `async/await`, optional chaining (`?.`), nullish coalescing (`??`)
- Variables: `camelCase` en código, `SCREAMING_SNAKE_CASE` en env vars
- Comentarios en español; código en inglés
- Imports ESM (`import/export`), no CommonJS en Lambda

### SQL (Supabase)
- Nombres de tablas: `snake_case` plural
- Siempre incluir: `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`, `created_at TIMESTAMPTZ NOT NULL DEFAULT now()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`
- Foreign keys: `{tabla_singular}_id` (ej: `content_item_id`)

### n8n
- Nombres de workflows: prefijo numérico `01-ingesta`, `02-generacion`, etc.
- Todos los workflows incluyen un nodo **Error Trigger** para captura global de errores
- HTTP nodes: "Continue on Fail" **DESACTIVADO** (los errores deben detenerse, no silenciarse)
- Ante cualquier error: insertar en `error_log` + notificar `TELEGRAM_ADMIN_CHAT_ID` + actualizar `content_items.status = 'error'`
- Delays entre llamadas a Gemini: 3 segundos (nodo Wait)
- Reintentos: máximo 3, con backoff exponencial (1s, 2s, 4s)

---

## 14. Prompts de Gemini

### System prompt (todas las llamadas de WF2)
```
Eres el redactor de contenidos digitales de Le Tiende, un centro cultural colombiano que reúne librería, café, bar y teatro.
Escribe siempre en español colombiano. Tono: cercano, moderno, aspiracional pero auténtico.
Nunca uses frases genéricas como "¡No te lo pierdas!" o "Haz clic aquí".
Usa emojis con moderación (máximo 3 por texto).
```

### Prompt de generación (WF2)
Retorna JSON estricto (sin markdown) con: `caption_instagram`, `hashtags_instagram`, `caption_tiktok`, `hashtags_tiktok`, `title_youtube`, `caption_youtube`, `tags_youtube`, `suggested_time_note`.

Config actual de Gemini en WF02: `gemini-3-flash-preview`, `maxOutputTokens: 8192`. ⚠️ La imagen va como URL en el texto, y el modelo **no** la ve (ADR-007 refutado). Diseño objetivo: `inline_data` + `responseSchema` en dos pasos (ADR-011).

### Prompt de resumen semanal (WF5 — futuro)
Análisis de los últimos 7 días: top 3 publicaciones, tipo de contenido con mejor engagement, recomendación para la siguiente semana, alcance total combinado. Máximo 300 palabras, en español colombiano.

---

## 15. Roadmap técnico

| Feature | Archivos a crear/modificar | Dependencias |
|---|---|---|
| Deploy Lambda | Ejecutar `scripts/deploy-lambda.sh` | AWS CLI configurado, ECR disponible |
| Workflow 5 métricas | `n8n-workflows/05-metricas.json` | Workflows 1-4 activos, `quota_tracker` con datos |
| Publicación directa Instagram | `n8n-workflows/04-publicacion.json` | Instagram App en producción, access token de larga duración |
| Publicación directa YouTube | `n8n-workflows/04-publicacion.json` | YouTube OAuth con refresh token válido |
| Monitor de cuotas diario | Nuevo workflow en n8n (cron 09:00) | `quota_tracker` activo |
| Canva Autofill | `n8n-workflows/02-generacion.json` | Acceso beta Canva API |
| Carruseles Instagram | `n8n-workflows/04-publicacion.json` | Instagram Graph API v19+ |
