# Fase 5 — Diseño de la publicación automática en Instagram (T-0042)

> Borrador del 2026-12-08, revisado el 2026-12-15 al crear la app de Meta. Las cifras salen de la documentación oficial de Meta (v27.0; ninguna página muestra fecha) y de consultas de solo lectura con el token real. Cada dato lleva su fuente. Lo que Meta no dice figura como «no aparece» y se resuelve probando, no suponiendo.

## 1. Lo que dice Meta y lo que confirmamos

Fuentes:
- **Documentación:**
  - [Content Publishing](https://developers.facebook.com/documentation/instagram-platform/content-publishing.md) (CP)
  - [IG User Media](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media.md) (M)
  - [IG User Media Publish](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media_publish.md) (MP)
  - [Content Publishing Limit](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/content_publishing_limit) (CL)
  - [Instagram API with Unified Login](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-unified-login.md), con sus páginas Get started, Authentication y Permissions (UL)
- **Prueba:** consulta de solo lectura con el token real, el 2026-12-15.

| Tema | Dato | Fuente |
|---|---|---|
| Configuración | La consola de Meta para apps nuevas ofrece **«API Setup with Unified login»**, no Instagram Login. La propia documentación la llama «the recommended setup for new integrations». No hace falta Página de Facebook; sí hace falta que la app pertenezca a un portafolio comercial | UL, consola |
| ID y clave secreta | Los de la **app de Meta** (Configuración › Básica). Según UL: «Use your Meta app ID and app secret, not your Instagram app ID and secret» | UL |
| Host | `graph.facebook.com` | UL |
| Token | Token de usuario del sistema («System-user access token»). **Confirmado: `type: SYSTEM_USER`, `expires_at: 0` (no expira)**. Meta lo muestra una sola vez al generarlo | UL, prueba |
| Firma | **Confirmado:** sin `appsecret_proof` Meta responde «API calls from the server require an appsecret_proof argument», porque la app tiene activado «Requerir clave secreta». La firma es HMAC-SHA256 del token con la clave secreta | Prueba |
| Permisos | `instagram_basic` + `instagram_content_publish`. **El token también trae `instagram_manage_messages`**: la configuración lo incluye siempre y la consola no deja quitarlo («Se incluye siempre con esta configuración y no se puede eliminar») | UL, prueba |
| Cuentas | `/me/assigned_instagram_accounts` devuelve **dos**: `letiende_parkway` (Le Tiende, ID `17841400295373580`) y `bar23.co` (posible uso en este ciclo para podcasts en vivo) | Prueba |
| Acceso | En modo desarrollo, Standard Access basta para cuentas con rol en la app; la cuenta se invita como «Instagram Tester». App Review y modo live solo hacen falta para cuentas de terceros | UL |
| Imagen | Solo **JPEG** (MPO y JPS no); máx. **8 MB**; relación **4:5 a 1,91:1**; ancho de 320 a 1.440 px (se reescala); sRGB | CP, M |
| Origen de la imagen | URL **pública** en el momento del intento; Meta la descarga con cURL | CP |
| Caption | Máx. **2.200 caracteres, 30 hashtags y 20 menciones** | M |
| Formato de caption | Negrita y cursiva: **no aparece** (Instagram no las tiene) | — |
| Flujo | `POST /{IG_ID}/media` (`image_url`, `caption`) → `{id}` del contenedor → `GET /{contenedor}?fields=status_code` (`IN_PROGRESS`, `FINISHED`, `ERROR`, `EXPIRED`; consultar una vez por minuto, máximo 5 min) → `POST /{IG_ID}/media_publish` (`creation_id`) → `{id}` de la publicación | CP, MP |
| Contenedor | Expira si no se publica en **24 h** | CP |
| Límite diario | **Confirmado: `quota_total` 100 en 86.400 s** para la cuenta de Le Tiende (la documentación decía 50 en unos lugares y 100 en otros). `GET /{IG_ID}/content_publishing_limit` da el uso real | CL, prueba |

## 2. Diferencias con lo que construimos

1. **La imagen no está en ningún sitio público.** `content_items.raw_asset_url` guarda `telegram:<file_id>` desde BASE-25 (el token del bot no puede viajar en una URL pública). Hay que subir la imagen a un almacén público antes de crear el contenedor. Cloudinary ya está en la arquitectura (cloud `letiende`, 25 créditos al mes): convierte a JPEG, limita el ancho a 1.440 px y recorta a una relación válida en la misma URL.
2. **Formatos.** El bot acepta JPG, PNG y WebP; Instagram solo JPEG. La conversión es obligatoria.
3. **Relación de aspecto.** Una foto muy alargada (por ejemplo, 9:16) no cabe entre 4:5 y 1,91:1. Se recorta al centro (§5.2).
4. **Largo del texto.** WF12 limita el caption a 2.000 caracteres y deja entre 10 y 15 hashtags. Cada uno cabe por separado, pero juntos pueden pasar de 2.200: el paso de publicar debe comprobar la suma.
5. **Negrita y cursiva.** El texto guardado lleva `**…**` y `__…__`; Instagram mostraría los asteriscos. Se quitan (§5.1).
6. **WF04 viejo** (retirado) no sirve: la publicación es un workflow nuevo.

## 3. Flujo propuesto

```
approved ─► (WF40) crear contenedor ─► esperar FINISHED ─► media_publish ─► published
                    │                       │                   │
                    ▼                       ▼                   ▼
            error_log + alerta       EXPIRED/ERROR        instagram_post_id,
            (nunca silencioso)       → error + alerta     published_at, aviso al grupo
```

La imagen ya está en Cloudinary, recortada, desde la propuesta (§5.2).

- **Disparo:** al aprobar (WF31 llama a WF40) y con un cron que recoge las piezas `approved` pendientes, como hace WF21 con los reintentos. Un solo publicador a la vez y 30 s entre publicaciones (CLAUDE.md).
- **Idempotencia:** el paso a `publishing` se hace con un UPDATE condicional (`approved` → `publishing`), para que dos ejecuciones no publiquen dos veces. Antes de reintentar un `media_publish` se revisa si la pieza ya tiene `instagram_post_id`.
- **Fallos:** cualquier `401` o error de token va a `error_log`, genera una alerta al administrador y deja la pieza en `error` (OWASP A07, nunca silenciar). Un contenedor `EXPIRED` o `ERROR` no se reutiliza: se crea otro.
- **Aviso al grupo:** al publicar, el bot responde con el enlace de la publicación.
- **Token y firma:** el token no expira, así que la firma `appsecret_proof` también es fija mientras no cambie el token. Los dos viven en **una sola credencial «Custom Auth» de n8n**, `{"headers": {"Authorization": "Bearer …"}, "qs": {"appsecret_proof": "…"}}`. Así no hay que calcular nada en un nodo Code, ni el token ni la clave secreta pasan por los datos de ejecución, y el ID y el secreto de la app no se necesitan en n8n. Un script local calcula la firma desde `credentials.env` cuando se cambie el token. **Se comprueba en la tarea 4** que la credencial envía el `qs` y que no aparece en los datos de ejecución.
- **Cuenta de destino:** el ID de Instagram sale de una variable fija (`SGCD_INSTAGRAM_ACCOUNT_ID`, literal en el compose, como `SGCD_CLOUDINARY_FOLDER`; `INSTAGRAM_USER_ID` de `credentials.env` no se usa porque en esta máquina trae otro valor), nunca de los datos de la pieza. El token también puede publicar en `bar23.co`. Si esa cuenta entra al flujo, será con una lista permitida de IDs y una columna de cuenta destino; es una decisión aparte.
- **Seguridad:** siguen vigentes las reglas de BASE-25: ningún token en datos de ejecución, siempre por cabecera o credencial, y errores sin `e.message` crudo. Al terminar se repite `verify` con la skill.

**Riesgo aceptado:** el token puede leer y enviar mensajes directos (`instagram_manage_messages`) y publicar en `bar23.co`. Ninguna de las dos cosas se puede quitar sin cambiar de configuración: la primera viene fija y la segunda se va a usar. Lo mitigan la firma obligatoria (el token solo no sirve sin la clave secreta), que el token viva solo en `credentials.env` y en la credencial de n8n, y la posibilidad de revocarlo desde el portafolio. Se registra en `docs/security.md`.

## 4. Tareas (cada una cabe en un PR)

| # | Tarea | Salida |
|---|---|---|
| 1 | **Meta:** app, configuración Unified login, token del usuario del sistema | ✅ **Hecha el 2026-12-15.** `debug_token` válido y sin vencimiento; cuenta `letiende_parkway`; límite de 100 al día, 0 usado |
| 2 | **Texto plano:** quitar negrita y cursiva de WF12, el router y WF32, y de los documentos del equipo (§5.1) | ✅ **Hecha el 2026-12-15 (T-0044)**, en producción: 12 de 12 por el router de producción |
| 3 | **Imagen recortada en la propuesta:** WF20 sube a Cloudinary (JPEG, ≤ 1.440 px, recorte al centro a 4:5 o 1,91:1) y WF32 envía esa imagen; descartar la borra (§5.2) | ✅ **Hecha en dev el 2026-12-15 (T-0045):** WF13 «Preparar imagen» y `processed_urls.instagram`; 6 de 6 casos, regenerar sin volver a subir y descartar borra |
| 4 | **Publicar:** credencial Custom Auth, contenedor → estado → `media_publish`, `instagram_post_id`, aviso al grupo; idempotente | ✅ **Hecha el 2026-12-18 (T-0046):** WF40 y credencial «Instagram Meta SGCD»; publicación real en `letiende_parkway` probada desde dev y desplegado a producción en `dry_run` |
| 5 | **Errores y reintentos:** `401`, `ERROR`, `EXPIRED`, límite diario; reintento con espera | ✅ **Hecha el 2026-12-18 (T-0047):** fallos pasajeros vuelven a `approved` y WF41 (cron de 15 min, desde el 2026-12-19) los retoma hasta 3 intentos; límite diario espera 60 min sin gastar intentos; token inválido y rechazos van a `error`; los dudosos nunca se reintentan solos. En producción en `dry_run` |
| 6 | **Token revocado:** chequeo diario de `debug_token` (o de una lectura barata) con alerta si deja de ser válido. Reemplaza al refresco, que ya no hace falta | ✅ **Hecha el 2026-12-18 (T-0048):** WF42 «Comprobar acceso a Instagram», cron diario a las 8:00 (Bogotá), lectura de `content_publishing_limit` por la credencial (sin `debug_token`, para no meter la clave secreta en n8n); alerta probada con un token inválido. Desplegado en producción; su primera ejecución es el 2026-12-19 a las 8:00 |
| 7 | **Salida de la fase:** 10 publicaciones reales sin intervención, 0 tokens inválidos sin alerta; `verify` OWASP | Criterio del plan §4, Fase 5 |

## 5. Decisiones tomadas

1. **Sin negrita ni cursiva en ninguna parte del sistema (2026-12-08).** Instagram no las tiene y no se usará Unicode «matemático». Lo que el equipo revisa en Telegram debe ser lo que se publica, así que el formato sale de toda la cadena:
   - WF12 deja de poner «Le Tiende» en negrita (solo exige la mención).
   - El router deja de convertir las `entities` de Telegram a `**…**` y `__…__`; guarda el texto plano.
   - WF32 deja de pintar formato.
   - Al publicar se quitan `**` y `__` de los captions ya guardados con formato.
   - Se actualizan `manual-revision.md`, `telegram-commands.md` y `review-flow.md`.
2. **Recorte al centro, visible en la propuesta (2026-12-08).** La imagen se sube a Cloudinary y se recorta **antes** de enviar la propuesta, no al aprobar. Así el grupo «Gestión de contenidos de Le Tiende» ve exactamente la imagen que se publicará, y puede descartarla y repetir la foto si el recorte la daña. Consecuencias:
   - La subida a Cloudinary pasa a WF20 (antes de WF32) y su URL se guarda en `processed_asset_url` u otra columna nueva; se decide en la tarea.
   - Si la foto ya está entre 4:5 y 1,91:1 no se recorta; si es más alta se lleva a 4:5, y si es más ancha, a 1,91:1.
   - Una pieza descartada borra su imagen de Cloudinary: la URL es pública aunque no esté enlazada.
   - Regenerar no vuelve a subir la imagen.
3. **Unified login en lugar de Instagram Login (2026-12-15).** Es la única opción que ofrece la consola para la app «Le Tiende - SGCD». El token del usuario del sistema no expira, lo que elimina el refresco de cada 60 días. A cambio, cada llamada exige `appsecret_proof` y el token trae permisos de mensajes que no usamos (riesgo aceptado, §3).
4. **`bar23.co` queda asignada a la app (2026-12-15).** Puede usarse en este ciclo para promocionar los podcasts en vivo. Mientras no se diseñe ese uso, el flujo publica solo en el ID fijo de Le Tiende.

## 6. Cómo se creó la app (2026-12-15)

Pasos seguidos en la consola de Meta; están en UL y coinciden con lo que se vio en pantalla:

1. App «Le Tiende - SGCD», perteneciente al portafolio comercial, con el caso de uso **«Administrar mensajes y contenido en Instagram»**. En Configuración › Avanzada: **«Requerir clave secreta de la app»** activado.
2. **Casos de uso › Administrar mensajes y contenido en Instagram › Personalizar › API Setup with Unified login.** La consola no ofrece elegir entre Instagram Login y Facebook Login.
3. **Create new configuration:** `instagram_basic` e `instagram_content_publish`; `instagram_manage_messages` viene fijo. La URL de redirección es obligatoria pero no se usa para el token propio.
4. **Generate access tokens › Add account:** se invita a la cuenta como «Instagram Tester», se acepta la invitación desde Instagram en la web y se pulsa **Generate token**. El token se muestra una sola vez.
5. En `credentials.env`: `INSTAGRAM_APP_ID` y `INSTAGRAM_APP_SECRET` (los de la app de Meta), `INSTAGRAM_ACCESS_TOKEN` e `INSTAGRAM_USER_ID` (`17841400295373580`). Nunca en el chat ni en un comando.

Comprobación (solo lectura, con `appsecret_proof`):
- `GET /me` → el usuario del sistema.
- `/me/assigned_instagram_accounts` → las dos cuentas.
- `debug_token` con el token de app → `SYSTEM_USER`, válido, sin vencimiento.
- `content_publishing_limit` → 0 de 100.

**Pendiente de probar en la tarea 4:** si una cuenta Creator puede publicar (la documentación no lo dice explícitamente) y si la primera publicación en modo desarrollo funciona sin App Review, como indica UL.
