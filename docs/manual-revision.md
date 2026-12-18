# Manual de revisión de piezas — equipo Le Tiende

> Para quienes revisan las propuestas en el grupo de Telegram (Luis, César y Oliver). No necesitas saber de programación. Si buscas el detalle técnico, está en [`telegram-commands.md`](telegram-commands.md) y [`review-flow.md`](review-flow.md).

## En una frase

Alguien manda una imagen al grupo, el bot prepara un texto para Instagram y **tú decides**: aprobarlo, corregirlo, pedir otro, objetarlo o descartarlo.

## 1. Mandar una pieza

1. Escribe en el grupo, **con la imagen**, una nota en el pie de foto. Entre más claro sea el tema, mejor sale el texto:
   - `Libro: Título, Autor`
   - `Evento: nombre, fecha y lugar`
   - `Café: nombre de la bebida` · `Vinilo: disco y artista`
2. El bot responde «✅ Recibí tu imagen…». En menos de un minuto llega la **propuesta**: la imagen, el texto para Instagram, los hashtags y los botones. La imagen ya viene **recortada como se publicará**: si la foto es muy alta o muy ancha para Instagram, se recorta al centro. Si el recorte daña la foto, descártala y mándala de nuevo encuadrada.

La imagen debe ser JPG, PNG o WebP de hasta 20 MB. Los videos todavía no se procesan.

## 2. Los botones

| Botón | Cuándo usarlo |
|---|---|
| ✅ **Aprobar** | El texto está bien como está. El bot lo publica en Instagram y te manda el enlace. |
| ✏️ **Editar** | Quieres cambiar el texto tú mismo. |
| 🔄 **Regenerar** | El texto no sirve y quieres que la IA escriba otro. |
| 💬 **Objetar** | Tienes un reparo y quieres que nadie apruebe hasta resolverlo. |
| ✔️ **Resolver objeción** | El reparo ya se atendió. |
| ❌ **Descartar** | La pieza no se va a usar. |

Cualquiera de los tres puede pulsar cualquier botón. No hace falta que otra persona apruebe lo que tú enviaste.

## 3. Cómo editar

1. Pulsa **✏️ Editar**.
2. El bot manda un mensaje pidiendo el nuevo texto. **Responde a ese mensaje** (mantén pulsado → *Responder*). Si escribes suelto en el grupo, el bot no sabe a qué pieza te refieres.
3. Escribe el caption **completo**, no solo lo que cambia.
4. El bot contesta «✅ Caption de Instagram actualizado.» y manda la propuesta de nuevo, con botones nuevos.

Escribe en texto plano. Instagram no muestra negrita ni cursiva, así que el bot guarda el texto sin formato aunque se lo des en Telegram. Lo que ves en la propuesta es exactamente lo que se publicará.

Si no quieres cambiar nada, no pulses Editar.

## 4. Cómo objetar y resolver

1. Pulsa **💬 Objetar**. **Desde ese momento** la pieza queda bloqueada para aprobar, aunque todavía no hayas escrito nada.
2. **Responde al mensaje del bot** con tu objeción. El bot la guarda con tu nombre.
3. Corrijan la pieza con **✏️ Editar** o **🔄 Regenerar**, o lleguen a un acuerdo.
4. Cualquiera pulsa **✔️ Resolver objeción**.
5. Ahora sí se puede **✅ Aprobar**.

Lo que más confunde:

- **Editar no cierra la objeción.** Después de editar hay que pulsar Resolver y recién ahí Aprobar.
- **La objeción bloquea a todos**, también a quien la escribió. Si pulsas Aprobar, el bot te dice quién objetó y qué dijo. Si dice «aún sin texto», esa persona pulsó Objetar y todavía no escribió.
- Solo hay **una objeción abierta a la vez**. Después de resolverla se puede objetar de nuevo.

## 5. Cosas que verás y no son un error

| Qué ves | Qué significa |
|---|---|
| «Este contenido ya está en estado …: no hice cambios» | Pulsaste un botón de una propuesta vieja, o dos personas pulsaron a la vez. No pasó nada malo. |
| La propuesta anterior ya no tiene botones | Al editar, regenerar o reabrir llega una propuesta nueva y la vieja se desactiva. Usa siempre la última. |
| «Esta propuesta era de prueba o ya no existe» | La pieza se borró. Ignórala. |
| ⏰ Recordatorio a las 24 horas | La pieza lleva un día sin decisión. |
| ⏸️ Pieza detenida a las 48 horas | Nadie decidió. Pulsa **🔓 Reabrir** (vuelve a revisión) o **❌ Descartar**. |
| «✅ Contenido aprobado. Lo envío a Instagram…» y unos segundos después «📸 Publicado en Instagram» | Todo bien: la publicación tarda un poco porque Instagram debe preparar la imagen. El mensaje trae el enlace. |
| «⏳ Hay otra publicación en curso» | Instagram recibe una pieza a la vez, con 30 segundos entre una y otra. Tu pieza espera su turno y se publica sola. |
| Aprobaste y no llega el «📸 Publicado» | Si falló algo pasajero, el sistema lo reintenta solo hasta 3 veces (cada 15 minutos). Espera un rato antes de avisar. |

Aprobar, editar o descartar es **seguro de repetir**: si algo se ve raro, mira el estado que te indica el bot antes de volver a pulsar.

## 6. Si algo falla

- El bot no responde después de unos minutos, o la propuesta nunca llega: avisa a Oliver. El sistema vuelve a intentar solo cuando el problema es la cuota de la IA, pero no siempre.
- El texto salió en el idioma equivocado, inventó un dato o se equivocó de tema: **🔄 Regenerar**; si insiste, **✏️ Editar** y escríbelo tú.
- Pulsaste Aprobar por error: **aprobar publica en Instagram**. Si el mensaje «📸 Publicado en Instagram» ya llegó, el bot no puede borrarla; elimínala tú desde la app de Instagram. Si aún no llegó, avisa a Oliver cuanto antes. Un Editar se corrige con otro Editar.
- Recibes «⚠️ No pude publicar este contenido en Instagram»: el administrador ya está avisado; no vuelvas a aprobar. Si la pieza queda en error, Oliver decide cómo seguir.

Todo queda registrado: quién pulsó qué y cuándo. No es para vigilar a nadie, sirve para entender qué tan bien escribe la IA y qué hay que mejorar.
