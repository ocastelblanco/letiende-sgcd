<div align="center">

<h1 align="center">SGCD — Le Tiende</h1>

<pre align="center">Un flujo de contenidos guiado por Telegram que convierte la foto de un integrante del equipo en un caption de Instagram revisado y listo para publicar, con n8n, Supabase y Gemini a un costo cercano a USD 0 al mes.</pre>

</div>

🌐 [English](README.md) · **Español**

[![AI-assisted: escrito por una persona con ayuda de herramientas de IA](https://img.shields.io/static/v1?label=&message=AI-assisted&color=gold)](https://nasa-ammos.github.io/slim/?search=Badges)
[![Best Practices from SLIM: este proyecto sigue las buenas prácticas de SLIM](https://img.shields.io/badge/Best%20Practices%20from-SLIM-blue)](https://nasa-ammos.github.io/slim/)
![n8n 2.41.6](https://img.shields.io/badge/n8n-2.41.6-EA4B71)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E)
![Gemini capa gratuita](https://img.shields.io/badge/Gemini-capa%20gratuita-4285F4)
![Fase 4 de 7](https://img.shields.io/badge/fase-4%20de%207-orange)

**SGCD** (*Sistema de Gestión de Contenidos Digitales*) es el sistema de contenidos de **Le Tiende**, un centro cultural colombiano que reúne librería, café, bar, teatro y, pronto, una tienda de vinilos. Antes del SGCD, cada publicación costaba entre 30 y 60 minutos de trabajo manual: redactar el texto, adaptarlo a cada plataforma, perseguir aprobaciones y publicar.

Ahora una persona del equipo envía una foto a un bot de Telegram. El sistema mira la imagen, redacta un caption en español colombiano, lo valida y publica una propuesta con botones en el grupo de Telegram del equipo. Nada sale sin una decisión humana.

[Documentación](docs/) · [Arquitectura](docs/architecture.md) · [Flujo de revisión](docs/review-flow.md) · [Operación](docs/operations.md) · [Seguridad](docs/security.md) · [Cómo contribuir](docs/CONTRIBUTING.md) · [Issues](https://github.com/ocastelblanco/letiende-sgcd/issues)

> **Nota de idioma:** el sistema, sus prompts y la documentación de `docs/` están en español, porque el equipo y el público son colombianos. Este README existe en los dos idiomas.

## Funcionalidades

* **Foto de entrada, propuesta de salida:** envía una imagen (como foto o como archivo) con una nota opcional, por ejemplo `Libro: título, autor`; la propuesta llega al grupo, por lo general en menos de un minuto.
* **Visión real:** la imagen viaja a Gemini como datos (`inline_data`), nunca como URL dentro del prompt, porque así el modelo inventa el contenido.
* **Generación en dos pasos:** primero una extracción visual estructurada, luego la redacción del caption y, al final, validadores deterministas (longitud, sin voseo, lista de hashtags permitida, datos obligatorios).
* **Revisión del equipo en Telegram:** ✅ Aprobar · ✏️ Editar · 🔄 Regenerar · 💬 Objetar / Resolver · ❌ Descartar · reabrir, y cada acción queda en `review_actions` (quién, qué, cuándo y con qué resultado).
* **Seguro por diseño:** solo actúan los usuarios de Telegram autorizados, una objeción abierta bloquea la aprobación, los clics viejos o repetidos se ignoran y el webhook está protegido con un `secret_token`.
* **Plazos:** recordatorio a las 24 h y estado `stalled` a las 48 h sin decisión.
* **Indicadores de calidad que salen solos:** % aprobado sin edición, ediciones, regeneraciones y objeciones por pieza (`review_summary`, `review_item_stats`).
* **Costo cercano a cero:** Gemini corre en un proyecto **sin facturación**; al agotar la cuota la API responde 429 y el flujo encola y reintenta después del reinicio diario.

## Estado

| Fase | Alcance | Estado |
|---|---|---|
| 0–1 | Respaldos, HTTPS (Caddy), n8n 2.41.x fijado, instancia de desarrollo | ✅ Lista |
| 2 | Instrumentación (`pipeline_steps`) y evaluación con el set dorado | ✅ Lista |
| 3 | Rediseño del flujo de imagen (router, subworkflows, validadores) | ✅ Lista |
| 4 | Revisión en equipo, objeciones, plazos y trazabilidad | ✅ Hecha (25 piezas revisadas) |
| 5 | Publicación automática en Instagram | 🟡 En curso: publicación, reintentos, manejo de errores y chequeo diario del acceso desplegados en `dry_run`; falta la prueba de salida (10 publicaciones reales) |
| 6 | Video | ⏳ Aplazada (los captions de YouTube y TikTok vuelven con ella) |
| 7 | Métricas y monitor de cuotas | ⏳ Prevista |

Hoy el flujo genera **solo captions de Instagram**. Aprobar una pieza la publica en Instagram (workflow 40), con reintentos automáticos ante fallos pasajeros (workflow 41); producción sigue en modo de prueba (`dry_run`), que crea el contenedor pero no publica, hasta la prueba de salida de la Fase 5. El plan completo y sus criterios de salida están en [`docs/plan-actualizacion.md`](docs/plan-actualizacion.md).

## Contenido

* [Arquitectura en breve](#arquitectura-en-breve)
* [Inicio rápido](#inicio-rápido)
* [Pruebas](#pruebas)
* [Estructura del repositorio](#estructura-del-repositorio)
* [Seguridad](#seguridad)
* [Preguntas frecuentes](#preguntas-frecuentes)
* [Cómo contribuir](#cómo-contribuir)
* [Licencia](#licencia)
* [Soporte](#soporte)

## Arquitectura en breve

```
Grupo de Telegram ──► 00 Router ──► 30 Recibir pieza ──► 20 Procesar pieza ──► 32 Enviar a revisión
                         │                                 ├─ 10 Extraer visual (Gemini)    │
                         │                                 ├─ 11 Redactar captions (Gemini) ▼
                         │                                 └─ 12 Validar captions     Propuesta + botones
                         │                                                                   │
                         └──► 31 Atender botones y respuestas de la revisión ◄───────────────┘

        21 Reintentar fallos de cuota (cron)        22 Revisar plazos (cron)

        Estado y trazabilidad: Supabase (content_items, review_actions, pipeline_steps, error_log)
```

| Componente | Función |
|---|---|
| **n8n 2.41.6** (autoalojado, Docker, detrás de Caddy con HTTPS automático) | Orquestación, en una VM Always Free de Oracle Cloud |
| **Supabase** (PostgreSQL) | Datos de negocio, máquina de estados y trazabilidad |
| **Gemini** (capa gratuita, sin facturación) | Extracción visual y redacción de captions |
| **API de bots de Telegram** | Recepción, propuestas de revisión y botones |

El detalle, con la máquina de estados y las decisiones que la explican, está en [`docs/architecture.md`](docs/architecture.md).

## Inicio rápido

Esta es la configuración para desarrollo. Para usar el sistema como integrante del equipo solo necesitas el grupo de Telegram; mira el [flujo de revisión](docs/review-flow.md).

### Requisitos

* Docker con Docker Compose (para la instancia local de n8n)
* Node.js 20+ y Python 3.10+ (scripts y pruebas)
* `bash`, `curl`, `gh` (GitHub CLI) y `ssh`
* Cuentas de Supabase, Telegram (un bot de BotFather), Google AI Studio (clave de Gemini **sin facturación**) y, si despliegas tu propia producción, una VM de Oracle Cloud
* El servidor n8n-mcp es opcional pero recomendado para construir workflows (ver [`docs/skills.md`](docs/skills.md))

### Instrucciones de instalación

1. Clona el repositorio:

   ```bash
   git clone https://github.com/ocastelblanco/letiende-sgcd.git
   cd letiende-sgcd
   ```

2. Crea tu archivo de credenciales. Git lo ignora y nunca se debe versionar, montar en Docker ni pegar en un comando:

   ```bash
   cp credentials.env.example credentials.env
   # completa los valores y cárgalos cuando haga falta:
   set -a && source credentials.env && set +a
   ```

3. Crea el esquema en tu proyecto de Supabase aplicando `supabase/schema.sql` y luego los archivos `supabase/migration-00*.sql` en orden.

4. Levanta la instancia local de n8n (la misma versión fijada que producción, con su propia clave de cifrado y base de datos, sin secretos de producción):

   ```bash
   docker compose -f infrastructure/docker-compose.dev.yml up -d
   # n8n queda en http://127.0.0.1:5678
   ```

5. Importa los workflows a la instancia de desarrollo y actívalos. Los IDs de producción están en `n8n-workflows/id-map.json` y `scripts/lib/remap-ids.py` reescribe las referencias entre subworkflows al desplegar.

> ⚠️ La instancia de desarrollo comparte el proyecto de Supabase y los chats de Telegram con producción, salvo que `credentials.env` apunte a otros. En un fork, usa proyectos y un bot aparte.

### Instrucciones de ejecución

1. Registra el webhook de Telegram (un solo webhook por bot, siempre el del router; exige el secret token):

   ```bash
   python3 scripts/set-telegram-webhook.py           # simulación: muestra qué haría
   python3 scripts/set-telegram-webhook.py --apply   # lo registra
   ```

2. Asegúrate de que el bot lea los mensajes del grupo: en BotFather ejecuta `/setprivacy` → *Disable*, o hazlo administrador.
3. Pon los IDs de Telegram de tu equipo en `TELEGRAM_ALLOWED_USER_IDS` (separados por coma). Los demás se ignoran y quedan registrados.
4. Envía una foto al grupo con una nota, por ejemplo `Evento: Fiesta con Santiago Rivas`. El bot responde «✅ Recibí tu imagen…» y, poco después, publica la propuesta con sus botones.

### Ejemplos de uso

* **Aprobar** una propuesta que se lee bien: la pieza pasa a `approved`.
* **Editar** un caption: pulsa ✏️ Editar y responde al mensaje del bot con el texto nuevo (el nombre de la marca queda en negrita automáticamente: **Le Tiende**).
* **Objetar:** pulsa 💬 Objetar y responde con tu reparo. La aprobación queda bloqueada hasta que alguien pulse **Resolver**.
* **Regenerar** para pedir otra versión y **Descartar** para dejar la pieza fuera.

El comportamiento completo de cada botón está en [`docs/review-flow.md`](docs/review-flow.md).

### Despliegue a producción

Producción nunca se edita directamente, ni con IA ni a mano: los workflows se construyen y validan en la instancia de desarrollo y se despliegan con scripts que se niegan a correr sin un respaldo reciente y verificado.

```bash
bash scripts/backup.sh --verify
bash scripts/deploy-workflows.sh            # simulación: compara y valida, no cambia nada
bash scripts/deploy-workflows.sh --apply --solo-nuevos --retirar-viejos
```

El procedimiento completo está en [`docs/operations.md`](docs/operations.md).

## Pruebas

Las pruebas de integración mandan updates sintéticos de Telegram al router y revisan la base de datos. Siempre borran lo que crean, incluidas sus propuestas en el grupo, pero **mientras corren sí llegan propuestas al chat de revisión**.

```bash
set -a && source credentials.env && set +a

python3 scripts/prueba-objeciones-t0039.py      # las objeciones bloquean la aprobación hasta resolverse
python3 scripts/prueba-plazos-t0040.py          # recordatorio a las 24 h, stalled a las 48 h, reabrir
python3 scripts/prueba-usuarios-t0038.py        # solo usuarios autorizados
python3 scripts/prueba-review-actions-t0035.py  # trazabilidad en review_actions
python3 scripts/prueba-router-t0030.py          # seguridad del router + flujo completo (URL de producción)
node --test scripts/lib/                        # pruebas unitarias de la puntuación de captions
```

Todas, salvo `prueba-router-t0030.py`, apuntan por defecto al router de desarrollo (`http://127.0.0.1:5678`); `prueba-router-t0030.py` siempre llama al router de producción, así que corre solo después de un despliegue (`prueba-plazos-t0040.py` acepta `--prod` y las demás, una URL como argumento). La calidad de los captions se mide contra un set dorado con `node scripts/eval-gemini.mjs --dry-run` (muestra la cuota que gastaría sin llamar a la API). El set dorado real queda fuera del repositorio público; `golden-set/synthetic/` trae piezas sintéticas para las pruebas.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `n8n-workflows/` | JSON de los workflows (`00` router, `10–12` generación, `20` orquestador, `21`/`22` crons, `30–32` recepción y revisión) e `id-map.json` |
| `supabase/` | Esquema y migraciones numeradas |
| `scripts/` | Scripts de respaldo, despliegue, webhook, evaluación y pruebas de integración |
| `infrastructure/` | Docker Compose (producción y desarrollo) y Caddyfile |
| `golden-set/` | Set de evaluación (solo la parte sintética está versionada) |
| `metrics/` | Registro de esfuerzo y costo del trabajo asistido por IA (JSONL por sesión) |
| `lambda/` | Procesador de video, previsto para la Fase 6 |
| `docs/` | Documentación del proyecto (en español) |

`n8n-workflows/01`–`05` son los workflows heredados que se conservan por historia; `01`, `03` y `04` están retirados e inactivos.

## Seguridad

El diseño sigue el OWASP Top 10:2025 y el Top 10 for LLM Applications 2026; las reglas están en [`CLAUDE.md`](CLAUDE.md) y la política de datos y dependencias en [`docs/security.md`](docs/security.md). Las que más pesan en el día a día:

* Nunca versionar `credentials.env`, `*.pem` ni `*.key`; nunca escribir un secreto en un comando (usa `$VARIABLE`).
* El webhook de Telegram valida `x-telegram-bot-api-secret-token` en cada petición.
* Solo se descarga desde hosts de una lista permitida (`api.telegram.org`).
* El texto de las personas va delimitado en los prompts, nunca concatenado.
* Los nodos HTTP no usan *Continue on Fail* y un `401` de una API social siempre se registra y se alerta.
* La facturación de Gemini nunca se habilita.

Para reportar una vulnerabilidad, escribe en privado a las personas mantenedoras (ver [Soporte](#soporte)) en lugar de abrir un issue público.

## Preguntas frecuentes

1. **¿Ya publica solo en Instagram?**
   - Está construido y probado, pero aún no se activa en producción. Aprobar una pieza la publica en la cuenta de Instagram; solo `SGCD_INSTAGRAM_PUBLISH_MODE=live` publica, cualquier otro valor es una prueba. Los fallos pasajeros se reintentan hasta 3 veces, y un token inválido o un rechazo se detienen con alerta al administrador.
2. **¿Por qué solo captions de Instagram?**
   - Los de YouTube y TikTok se suspendieron mientras el sistema procesa solo imágenes; vuelven con el video (Fase 6).
3. **¿Qué pasa si se acaba la cuota diaria de Gemini?**
   - La API responde 429, el paso queda en `waiting_quota` y un cron reintenta después del reinicio diario (02:00–03:00 en Bogotá).
4. **¿Por qué la documentación está en español?**
   - Porque el equipo, los prompts y el público son colombianos. El README es bilingüe; la documentación de fondo está en español.
5. **¿Puedo usar mi propio bot o proyecto de Supabase?**
   - Sí. Usa unos aparte para desarrollo, porque la instancia de desarrollo comparte chats y datos con lo que apunte `credentials.env`.

## Cómo contribuir

Las contribuciones siguen un Git Flow estricto, resumido aquí y detallado en [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md):

1. Crea una rama desde `main` actualizada con un prefijo (`feature/`, `fix/`, `docs/`, `refactor/`, `chore/`). `main` está protegida: no hay commits directos.
2. Agrega archivos específicos (nunca `git add .`) y escribe los commits en español como `tipo(alcance): descripción`.
3. Abre el pull request con `gh pr create`; solo las personas fusionan.

Los agentes de IA que trabajen en este repositorio deben leer antes [`CLAUDE.md`](CLAUDE.md) y `docs/MEMORY.md`.

## Licencia

Licenciado bajo la [Apache License 2.0](LICENSE). Las skills propias del proyecto (`.claude/skills/ai-effort-tracking/` y `.claude/skills/project-docs-bootstrap/`, de [ia-orchestration-skills](https://github.com/ocastelblanco/ia-orchestration-skills)) también son Apache 2.0; las skills de terceros no se redistribuyen (ver [`docs/skills.md`](docs/skills.md)).

## Soporte

Lo mantiene **Oliver Castelblanco** ([@ocastelblanco](https://github.com/ocastelblanco)) para [Le Tiende](https://letiende.co). Para preguntas y errores, abre un [issue](https://github.com/ocastelblanco/letiende-sgcd/issues).
