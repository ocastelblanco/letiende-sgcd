# Arquitectura vigente

> Vista de conjunto del sistema **tal como corre hoy** (Fase 4, imágenes e Instagram). El detalle de cada decisión está en los ADR de `docs/MEMORY.md`; el plan por fases, en `docs/plan-actualizacion.md`. `docs/tech-specs.md` conserva la descripción de partida (2026-10-02) y está parcialmente desactualizada: ante una diferencia, manda este documento.

## Flujo de punta a punta

```
Grupo de Telegram
      │  webhook HTTPS con secret_token
      ▼
00 Router ──► 30 Recibir pieza ──► 20 Procesar pieza ──► 32 Enviar a revisión ──► propuesta con botones
   │                                  ├─ 10 Extraer visual   (Gemini, imagen como inline_data)
   │                                  ├─ 11 Redactar captions (Gemini, salida estructurada)
   │                                  └─ 12 Validar captions  (reglas deterministas)
   │
   └──► 31 Atender revisión (botones y respuestas) ──► Supabase
                                         ▲
21 Reintentar pendientes (cron) ─────────┤  reprocesa piezas diferidas por cuota de Gemini
22 Revisar plazos (cron) ────────────────┘  recordatorio a las 24 h, stalled a las 48 h

31 (Aprobar) ──► 40 Publicar en Instagram ──► Meta (contenedor → media_publish) ──► aviso al grupo
41 Reintentar publicaciones (cron) ──► 40   retoma piezas aprobadas tras un fallo pasajero
42 Comprobar acceso a Instagram (cron diario) ──► Meta   alerta al administrador si el token deja de ser válido
```

| Workflow | Función |
|---|---|
| `00 - Router Telegram` | Única entrada: valida `secret_token`, el chat y el usuario autorizado, y despacha mensajes y botones. |
| `30 - Recibir pieza` | Descarga la imagen desde `api.telegram.org` (host validado), crea el item y lanza WF20. Reintenta `getFile` 3 veces. |
| `20 - Procesar pieza` | Orquesta WF10 → WF11 → WF12, con un reintento si la validación falla; guarda captions y deja la pieza en `ready_for_review`. |
| `10 - Extraer visual` | Qué hay en la imagen, texto legible y entidades, como JSON con esquema. |
| `11 - Redactar captions` | Caption y hashtags de Instagram a partir de la extracción, la nota de quien envió la pieza y ejemplos de estilo. |
| `12 - Validar captions` | Longitudes, voseo, lista de hashtags, hechos obligatorios y «**Le Tiende**» en negrita. |
| `32 - Enviar a revisión` | Publica la propuesta y sus botones; si `sendPhoto` falla con 400 (archivo enviado como documento) usa `sendDocument`. |
| `31 - Atender revisión` | Aplica Aprobar, Editar, Regenerar, Objetar, Resolver, Reabrir y Descartar. Ver [`review-flow.md`](review-flow.md). |
| `21 - Reintentar pendientes` | Cron: reprocesa piezas en `processing` cuyo paso quedó en `waiting_quota`. |
| `22 - Revisar plazos` | Cron: recordatorios y estado `stalled`. |
| `40 - Publicar en Instagram` | Lo llama WF31 al aprobar: valida la pieza, la reclama (`approved` → `publishing`), crea el contenedor, espera a Meta, publica, guarda `instagram_post_id` y avisa al grupo. Solo `SGCD_INSTAGRAM_PUBLISH_MODE=live` publica. Detalle en [`tech-specs.md`](tech-specs.md). |
| `42 - Comprobar acceso a Instagram` | Cron diario a las 8:00 (Bogotá): lectura de solo lectura con la credencial de Instagram; si Meta la rechaza, `error_log` y alerta 🔑 al administrador. |
| `41 - Reintentar publicaciones` | Cron cada 15 min: retoma las piezas aprobadas que WF40 dejó para reintentar (fallo pasajero o límite diario), con tope de 3 intentos y solo desde el 2026-12-19. |

Los workflows `01`, `03` y `04` son heredados, están **inactivos** y figuran en `RETIRADOS` de `scripts/deploy-workflows.sh`. `02` (generación) y `05` (métricas) son anteriores al rediseño de la Fase 3 y siguen en la lista de despliegue; `05` cobrará sentido con la Fase 5.

## Datos (Supabase)

| Tabla / vista | Para qué |
|---|---|
| `content_items` | La pieza y su estado (`ingested`, `processing`, `ready_for_review`, `approved`, `stalled`, `discarded`, `publishing`, `ready_to_publish`, `published`, `error`) |
| `content_items.review_message_ids` | `message_id` de la propuesta vigente: WF32 los usa para quitar los botones de la anterior al enviar otra |
| `review_actions` | Quién hizo qué, cuándo, con qué resultado (`applied`/`ignored`) y el detalle (texto de la edición u objeción) |
| `pipeline_steps` | Cada paso del flujo con inicio, fin, estado (`started`, `succeeded`, `failed`, `skipped`, `waiting_quota`), modelo, tokens, intento y `n8n_execution_id` |
| `error_log` | Errores de todos los workflows, con el token del bot enmascarado |
| `review_summary`, `review_item_stats` | Indicadores de calidad de la revisión |
| `quota_tracker`, `publish_log`, `metrics` | Heredadas; se usarán en las Fases 5 y 7 |

Los cambios de estado son **PATCH condicionales** (`status=in.(…)`): un botón repetido o viejo no pisa una decisión ya tomada, y queda registrado como `ignored`.

## Infraestructura

| Pieza | Detalle |
|---|---|
| Producción | VM Oracle Cloud Always Free E2.1.Micro (2 vCPU, ~1 GB de RAM más swap), Docker Compose: n8n 2.41.6 (versión fijada, nunca `latest`) + PostgreSQL 15 + Caddy 2.11.6 |
| HTTPS | Caddy emite y renueva el certificado de Let's Encrypt; n8n solo escucha en `127.0.0.1:5678` |
| Desarrollo | `infrastructure/docker-compose.dev.yml` en el Mac: misma versión de n8n, clave de cifrado y base propias. **Comparte** Supabase y los chats de Telegram con producción |
| Telegram | Un solo webhook por bot, siempre el del router (por eso WF01 y WF03, que traían su propio Telegram Trigger, están retirados) |
| Gemini | Proyecto sin facturación (ADR-013); modelo principal `gemini-3.5-flash-lite` y alterno `gemini-3.1-flash-lite`, con cuotas propias |

## Decisiones que explican el diseño

- **La imagen viaja como datos, no como URL** (ADR-007 refutado): con la URL en el texto, el modelo describía objetos que no estaban en la foto.
- **Costo cercano a USD 0 por diseño** (ADR-013): el proyecto de Gemini no tiene facturación, así que agotar la cuota produce un 429, no un cobro.
- **Un solo router de Telegram** (ADR-012): Telegram admite un webhook por bot.
- **Caddy en lugar de nginx + certbot** (ADR-015): la renovación manual fue lo que dejó caído el sistema hasta octubre de 2026.
- **Workflows construidos y validados en desarrollo** (ADR-014): nunca se edita producción directamente con IA.
- **Solo Instagram mientras se procesan imágenes** (2026-11-04): YouTube y TikTok vuelven con el video.

## Fuera de alcance hoy

Publicación automática en Instagram (Fase 5), video con Lambda/FFmpeg (Fase 6), TikTok y YouTube, y métricas y monitor de cuotas (Fase 7).
