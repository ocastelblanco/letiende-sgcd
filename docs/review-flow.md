# Flujo de revisión — referencia

> Referencia técnica del comportamiento de los botones de revisión (WF31, Fase 4). No es el manual para el equipo (ese es [`manual-revision.md`](manual-revision.md)): es la tabla de verdad que ese manual debe respetar. Fuente: `n8n-workflows/31-atender-revision.json`, nodo «Aplicar acción».

## Cómo llega una propuesta

1. Alguien del equipo manda una imagen al grupo (como foto o como archivo) con una nota opcional, por ejemplo `Libro: título, autor` o `Evento: nombre y fecha`. Entre más claro el tema, mejor sale el texto.
2. El bot responde «✅ Recibí tu imagen…» y procesa la pieza (extracción visual → redacción → validación).
3. WF32 publica la propuesta en el grupo: la imagen con el caption de Instagram, los hashtags y los botones. Si el caption no cabe en el pie de foto (1.024 caracteres visibles), va completo en un segundo mensaje.

Hoy solo se generan los captions de **Instagram**. Los de YouTube y TikTok se suspendieron hasta que el sistema procese video (Fase 6).

## Quién puede actuar

Solo los usuarios de `TELEGRAM_ALLOWED_USER_IDS`. Las acciones de cualquier otra persona se ignoran y quedan en `error_log` como `unauthorized_user`. Cada acción, aplicada o ignorada, deja una fila en `review_actions` con quién la hizo, cuándo, el resultado (`applied` o `ignored`) y el detalle.

## Botones

| Botón | Estados desde los que funciona | Qué hace |
|---|---|---|
| ✅ **Aprobar** | `ready_for_review` | Pasa a `approved` y WF40 la publica en Instagram (`publishing` → `published`). **Se bloquea si hay una objeción abierta.** Aprobar dos veces no publica dos veces. |
| ✏️ **Editar** | `ready_for_review` | El bot pide el nuevo caption con un mensaje de respuesta forzada. Tu respuesta reemplaza `caption_instagram` en texto plano: el formato de Telegram (`entities`) se ignora y se quitan las marcas `**` y `__` escritas a mano. Después reenvía la propuesta. |
| 🔄 **Regenerar** | `ready_for_review`, `error` | Vuelve a generar el texto con IA. |
| 💬 **Objetar** | `ready_for_review` | El bot pide el texto de la objeción. La objeción queda abierta **desde que se pulsa el botón**, no desde que se escribe el texto. |
| ✔️ **Resolver objeción** | `ready_for_review` | Cierra la objeción abierta. Si no hay ninguna, responde que no hay objeciones abiertas. |
| ❌ **Descartar** | `ready_for_review`, `error`, `stalled`, `approved` | Pasa a `discarded` y borra la imagen recortada de Cloudinary (`processed_urls` queda vacío; si el borrado falla, `error_log` `cloudinary_destroy`). Una pieza ya aprobada también se puede descartar. |
| 🔓 **Reabrir** | `stalled` | Devuelve la pieza a `ready_for_review` y reenvía la propuesta, con lo que se reinician los plazos. |

### Reglas que conviene conocer

- **Editar no cierra una objeción.** Después de editar hay que pulsar **Resolver objeción** y luego **Aprobar**.
- **Una objeción abierta bloquea a todos**, también a quien objetó. El mensaje de bloqueo cita quién objetó y qué dijo («aún sin texto» si la persona pulsó Objetar y todavía no escribió).
- **Hay una sola objeción abierta a la vez:** vale la última acción aplicada entre Objetar, la respuesta de objeción y Resolver. Se puede objetar de nuevo después de resolver.
- **Solo la propuesta vigente tiene botones.** Al regenerar, editar o reabrir llega una propuesta nueva y el bot quita los botones de la anterior (`content_items.review_message_ids`). Antes quedaban vivos y aprobar la vieja aprobaba el texto nuevo.
- **Los botones viejos no hacen daño.** Si la pieza ya cambió de estado, el bot responde «Este contenido ya está en estado …: no hice cambios» y registra la acción como `ignored`. Lo mismo ocurre con un doble toque simultáneo («Otra acción ya cambió este contenido al mismo tiempo»).
- **Propuestas de piezas que ya no existen** (pruebas borradas): al pulsar cualquier botón, el bot los quita y avisa «Esta propuesta era de prueba o ya no existe».
- Para responder a Editar u Objetar hay que **responder al mensaje del bot** (no escribir suelto en el grupo): el sistema asocia la respuesta con la pieza por la línea `Contenido: <id>` de ese mensaje.

## Plazos

WF22 (cron) revisa las piezas en `ready_for_review`. El plazo cuenta desde el último envío exitoso de la propuesta, así que editar, regenerar o reabrir (que reenvían la propuesta) lo reinicia:

| Tiempo sin decisión | Qué pasa |
|---|---|
| 24 h | Recordatorio en el grupo |
| 48 h | La pieza pasa a `stalled` y se avisa; cualquiera puede **Reabrir** o **Descartar** |

## Estados de una pieza

```
ingested ─► processing ─► ready_for_review ─► approved ─► publishing ─► published   (WF40, T-0046)
                                                   ▲            │
                                                   └────────────┤ fallo pasajero o límite diario: vuelve a approved y WF41 la retoma (T-0047, hasta 3 intentos)
                                                                ├─► error   token inválido, rechazo de Meta, validación o 3 intentos agotados
                                                                └─► (se queda en publishing) Meta no respondió al publicar: solo una persona decide
                │               │  ▲   │                      │
                │               │  │   └─ 48 h ─► stalled ─ Reabrir ─┘
                ▼               ▼  │
              error         discarded ◄── Descartar (desde review, error, stalled o approved)
```

`waiting_quota` no es un estado de la pieza: es el resultado de un paso en `pipeline_steps` cuando Gemini responde 429. La pieza se queda en `processing` y WF21 la reintenta tras el reinicio diario de la cuota.

## Indicadores

Salen de dos vistas de Supabase:

| Vista | Qué responde |
|---|---|
| `review_summary` | Piezas revisadas, aprobadas y descartadas, % aprobado sin edición, y ediciones, regeneraciones y objeciones por pieza |
| `review_item_stats` | Lo mismo, pieza por pieza |

```sql
select * from review_summary;
select * from review_item_stats order by content_item_id;
```
