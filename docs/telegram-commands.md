# Uso del bot de Telegram — SGCD Le Tiende

> Referencia de lo que se puede hacer en el grupo de contenidos y de cómo responde el bot. Describe el comportamiento **vigente** (Fase 4). Se mantiene sincronizada con los workflows `30 - Recibir pieza`, `32 - Enviar a revisión`, `31 - Atender revisión` y `22 - Revisar plazos`; si cambias uno de ellos, actualiza este documento. La tabla de verdad técnica (estados desde los que funciona cada botón) está en [`review-flow.md`](review-flow.md); la guía corta para quien revisa, en [`manual-revision.md`](manual-revision.md).

El bot **no tiene comandos con barra** (`/algo`): se usa enviando archivos al grupo y tocando los botones de las propuestas.

## 1. Enviar una pieza

Envía al grupo una imagen, con o sin nota en el pie de foto.

| Qué envías | Qué pasa |
|---|---|
| **Foto** (comprimida por Telegram) | Se procesa. |
| **Archivo de imagen** (sin compresión) | Se procesa igual. |
| **Video** (MP4 o MOV) | Se guarda, pero **no se procesa**: el video llega en la Fase 6. El bot responde «Por ahora solo proceso imágenes». |

**Formatos y tamaño de imagen:** JPG, PNG o WebP, de hasta **20 MB** (límite de Telegram para que el bot descargue el archivo). Un formato distinto o un archivo más pesado se rechaza con un mensaje que explica por qué y no se crea nada.

**El pie de foto es la nota para la IA** (hasta 1.024 caracteres). Si indicas de qué se trata, el texto sale mucho mejor:

- `Libro: título, autor`
- `Evento: nombre y fecha`
- `Teatro`, `Conciertos`, `Vinilos`… (el tema general también sirve)

Los datos que escribas ahí (fechas, horas, nombres) son los que la IA debe respetar.

### Mensajes que verás

| Mensaje del bot | Significa |
|---|---|
| ✅ Recibí tu imagen. La estoy procesando… | El archivo llegó y se creó la pieza |
| ✅ Tu pieza quedó lista para revisión. | Pasó la generación y la validación; la propuesta se publica en el grupo |
| ⚠️ No terminé de procesar tu pieza… | Hubo un fallo; el administrador ya recibió el aviso y se reintenta solo si fue temporal |
| ⚠️ La IA no pudo leer esta imagen: bloqueó el análisis por derechos de autor… | Pasa con portadas con muchas reseñas o textos largos. Prueba con otra foto o escribe en el pie de foto el título, el autor y los datos que necesites |
| ❌ Formato no soportado… / El archivo supera 20 MB… | Revisa el formato o el peso y vuelve a enviarlo |
| ⚠️ No pude recibir tu archivo. Ya avisé al administrador. | Fallo al recibirlo; envíalo de nuevo si no avanza |

Solo se atienden los chats autorizados; en cualquier otro chat el bot no hace nada.

## 2. La propuesta de revisión

Cuando la pieza está lista, el bot publica en el grupo la imagen **ya recortada como se publicará en Instagram** (JPEG, entre 4:5 y 1,91:1; si la foto es más alta o más ancha se recorta al centro) con el caption de Instagram y sus hashtags, bajo el título «📋 Nuevo contenido para revisar». Si el caption no cabe en el pie de foto (1.024 caracteres visibles), el bot manda el texto completo en un segundo mensaje.

Hoy solo se genera el caption de **Instagram**. Los de YouTube y TikTok están suspendidos y vuelven con el video.

Debajo van seis botones. **Solo la propuesta más reciente de cada pieza conserva los botones:** al regenerar, editar o reabrir llega una propuesta nueva y el bot quita los botones de la anterior.

Los botones son:

| Fila | Botones |
|---|---|
| 1 | ✅ Aprobar · ✏️ Editar |
| 2 | 🔄 Regenerar · ❌ Descartar |
| 3 | 💬 Objetar · ✔️ Resolver objeción |

**Solo pueden pulsarlos las personas autorizadas** (`TELEGRAM_ALLOWED_USER_IDS`). Si otra persona los toca, no pasa nada y queda registrado.

## 3. Qué hace cada botón

| Botón | Qué hace | Respuesta del bot |
|---|---|---|
| ✅ **Aprobar** | La pieza pasa a `approved` y se envía a Instagram (WF40). Se bloquea si hay una objeción abierta | «✅ Contenido aprobado. Lo envío a Instagram…» y después «📸 Publicado en Instagram» con el enlace, o «🚫 No se puede aprobar: hay una objeción abierta…». Con la publicación en modo de prueba: «🧪 Modo de prueba: … no publiqué» |
| ✏️ **Editar** | Pide el nuevo caption de Instagram | «✏️ Escribe el nuevo caption para Instagram respondiendo a este mensaje.» |
| 🔄 **Regenerar** | Pide a la IA una versión nueva y reenvía la propuesta | La nueva propuesta, con botones nuevos |
| 💬 **Objetar** | Abre una objeción y pide su texto | «💬 Escribe tu objeción respondiendo a este mensaje.» |
| ✔️ **Resolver objeción** | Cierra la objeción abierta | «✔️ Objeción resuelta por … Ya se puede aprobar.» |
| ❌ **Descartar** | La pieza pasa a `discarded`, también si ya estaba aprobada, y se borra su imagen recortada de Cloudinary | «❌ Contenido descartado.» (si el borrado falla, lo dice y queda en `error_log`) |

### Si la publicación falla

Al aprobar, el bot responde «✅ Contenido aprobado. Lo envío a Instagram…». Si Instagram no la recibe a la primera:

- **Fallo pasajero** (red, contenedor vencido, límite diario): no hay mensaje en el grupo; la pieza sigue `approved` y se reintenta sola a los 15 minutos (a la hora si fue el límite diario), hasta 3 veces. El administrador recibe «🔁» o «⏳». Si todo sale bien, el aviso «📸 Publicado en Instagram» llega después.
- **Fallo definitivo** (token rechazado, Instagram rechaza la pieza, 3 intentos agotados): el grupo recibe «⚠️ No pude publicar este contenido en Instagram. Ya avisé al administrador.» y la pieza queda en `error`.
- **Dudoso** (Instagram no respondió al publicar): no se reintenta; el administrador revisa la cuenta antes de decidir.

### Cómo editar

1. Toca **✏️ Editar**.
2. El bot manda un mensaje con respuesta forzada: **responde a ese mensaje** (no escribas suelto en el grupo) con el caption completo nuevo. No existe `/saltar`: si no quieres cambiar nada, simplemente no pulses Editar.
3. El bot guarda el texto, responde «✅ Caption de Instagram actualizado.» y **reenvía la propuesta** con el caption nuevo.

El caption se guarda en **texto plano**, porque Instagram no muestra negrita ni cursiva. El formato que le des en Telegram se ignora, y si escribes `**` o `__` a mano, el bot los quita. La propuesta muestra el texto tal como se publicará.

### Cómo objetar y resolver

1. Toca **💬 Objetar**. Desde ese momento la pieza queda bloqueada para aprobar, aunque todavía no hayas escrito nada.
2. **Responde al mensaje del bot** con tu objeción. El bot confirma «💬 Objeción registrada de …» y la guarda con tu nombre.
3. Corrijan la pieza (con **✏️ Editar** o **🔄 Regenerar**) o lleguen a un acuerdo.
4. Cualquier persona autorizada toca **✔️ Resolver objeción**.
5. Ahora sí se puede **✅ Aprobar**.

> Editar o regenerar **no** cierran la objeción: hay que pulsar Resolver aparte. Una objeción abierta bloquea a todos, también a quien la escribió.

### Botones viejos o repetidos

Los botones nunca hacen daño: si la pieza ya cambió de estado, el bot responde «Este contenido ya está en estado «…»: no hice cambios» y registra la pulsación como ignorada. Pasa igual con un doble toque simultáneo. Si la pieza ya no existe (por ejemplo, era de prueba), el bot quita los botones y avisa.

## 4. Recordatorios y piezas detenidas

El plazo cuenta desde el último envío de la propuesta (editar, regenerar o reabrir lo reinician).

| Tiempo sin decisión | Qué hace el bot |
|---|---|
| **24 h** | Manda «⏰ Recordatorio: esta pieza lleva N h esperando revisión» con un extracto del texto. Una sola vez por propuesta |
| **48 h** | La pieza pasa a `stalled` y el bot manda «⏸️ Pieza detenida…» con dos botones: **🔓 Reabrir** y **❌ Descartar** |

**🔓 Reabrir** devuelve la pieza a revisión y reenvía la propuesta con sus botones.

## 5. Quién hizo qué

Cada pulsación y cada respuesta, aplicada o ignorada, queda en la tabla `review_actions` con la persona, la hora, el resultado y el detalle (el texto de la edición o de la objeción). De ahí salen los indicadores de calidad: % aprobado sin edición, y ediciones, regeneraciones y objeciones por pieza.
