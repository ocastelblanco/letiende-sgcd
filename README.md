<div align="center">

<h1 align="center">SGCD — Le Tiende</h1>

<pre align="center">A Telegram-driven content pipeline that turns a team member's photo into a reviewed, ready-to-post Instagram caption, using n8n, Supabase and Gemini at close to USD 0 per month.</pre>

</div>

🌐 **English** · [Español](README.es.md)

[![AI-assisted: written by a human with help from AI tools](https://img.shields.io/static/v1?label=&message=AI-assisted&color=gold)](https://nasa-ammos.github.io/slim/?search=Badges)
[![Best Practices from SLIM: this project follows SLIM best practices](https://img.shields.io/badge/Best%20Practices%20from-SLIM-blue)](https://nasa-ammos.github.io/slim/)
![n8n 2.41.6](https://img.shields.io/badge/n8n-2.41.6-EA4B71)
![Supabase](https://img.shields.io/badge/Supabase-PostgreSQL-3ECF8E)
![Gemini free tier](https://img.shields.io/badge/Gemini-free%20tier-4285F4)
![Phase 4 of 7](https://img.shields.io/badge/phase-4%20of%207-orange)

**SGCD** (*Sistema de Gestión de Contenidos Digitales*) is the content system of **Le Tiende**, a Colombian cultural center that combines a bookstore, café, bar, theater and (soon) a vinyl shop. Before SGCD, every post meant 30–60 minutes of manual work: write the text, adapt it to each platform, chase approvals, publish.

Now a team member sends a photo to a Telegram bot. The system looks at the image, writes a caption in Colombian Spanish, validates it, and posts a proposal with action buttons in the team's Telegram group. Nothing goes out without a human decision.

[Documentation](docs/) · [Architecture](docs/architecture.md) · [Review flow](docs/review-flow.md) · [Operations](docs/operations.md) · [Security](docs/security.md) · [Contributing](docs/CONTRIBUTING.md) · [Issues](https://github.com/ocastelblanco/letiende-sgcd/issues)

> **Language note:** the system, its prompts and the project documentation in `docs/` are in Spanish, because the team and the audience are Colombian. This README is available in both languages.

## Features

* **Photo in, proposal out** — send an image (as a photo or as a file) with an optional note such as `Libro: title, author`; the proposal arrives in the group, typically within a minute.
* **Real vision** — the image travels to Gemini as data (`inline_data`), never as a URL in the prompt, which would make the model invent the content.
* **Two-step generation** — structured visual extraction first, then caption writing, followed by deterministic validators (length, no *voseo*, allowed hashtag list, required facts).
* **Team review in Telegram** — ✅ Approve · ✏️ Edit · 🔄 Regenerate · 💬 Object / Resolve · ❌ Discard · reopen, with every action recorded in `review_actions` (who, what, when, outcome).
* **Safe by design** — only allow-listed Telegram users can act, an open objection blocks approval, stale or double clicks are ignored, and the webhook is protected by a secret token.
* **Deadlines** — a reminder after 24 h and a `stalled` state after 48 h without a decision.
* **Quality indicators out of the box** — % approved without edits, edits, regenerations and objections per piece (`review_summary`, `review_item_stats`).
* **Near-zero cost** — Gemini runs on a project **without billing**; at quota exhaustion the API answers 429 and the pipeline queues and retries after the daily reset.

## Status

| Phase | Scope | State |
|---|---|---|
| 0–1 | Backups, HTTPS (Caddy), n8n 2.41.x pinned, dev instance | ✅ Done |
| 2 | Instrumentation (`pipeline_steps`) and golden-set evaluation | ✅ Done |
| 3 | Image pipeline redesign (router, subworkflows, validators) | ✅ Done |
| 4 | Team review, objections, deadlines, traceability | ✅ Done (25 pieces reviewed) |
| 5 | Automatic publishing to Instagram | 🟡 In progress: publishing, retries, error handling and a daily access check are deployed in `dry_run`; the exit test (10 real posts) is pending |
| 6 | Video | ⏳ Postponed (YouTube and TikTok captions return with it) |
| 7 | Metrics and quota monitor | ⏳ Planned |

Today the pipeline produces **Instagram captions only**. Approving a piece publishes it to Instagram (workflow 40) with automatic retries for transient failures (workflow 41); production still runs in a safe `dry_run` mode that creates the media container but does not publish, until the exit test of Phase 5. See [`docs/plan-actualizacion.md`](docs/plan-actualizacion.md) for the full plan and exit criteria.

## Contents

* [Architecture at a glance](#architecture-at-a-glance)
* [Quick Start](#quick-start)
* [Testing](#testing)
* [Repository layout](#repository-layout)
* [Security](#security)
* [Frequently Asked Questions (FAQ)](#frequently-asked-questions-faq)
* [Contributing](#contributing)
* [License](#license)
* [Support](#support)

## Architecture at a glance

```
Telegram group ──► 00 Router ──► 30 Receive piece ──► 20 Process piece ──► 32 Send for review
                       │                                 ├─ 10 Extract visual (Gemini)        │
                       │                                 ├─ 11 Write captions (Gemini)        ▼
                       │                                 └─ 12 Validate captions       Proposal + buttons
                       │                                                                       │
                       └──► 31 Handle review buttons and replies ◄─────────────────────────────┘

        21 Retry quota failures (cron)        22 Review deadlines (cron)

        State and audit trail: Supabase (content_items, review_actions, pipeline_steps, error_log)
```

| Component | Role |
|---|---|
| **n8n 2.41.6** (self-hosted, Docker, behind Caddy with automatic HTTPS) | Orchestration, on an Oracle Cloud Always Free VM |
| **Supabase** (PostgreSQL) | Business data, state machine and audit trail |
| **Gemini** (free tier, no billing) | Visual extraction and caption writing |
| **Telegram Bot API** | Intake, review proposals, buttons |

More detail, including the state machine and the decisions behind it, in [`docs/architecture.md`](docs/architecture.md).

## Quick Start

This is the developer setup. To use the system as a team member, you only need the Telegram group; see the [review flow](docs/review-flow.md).

### Requirements

* Docker with Docker Compose (for the local n8n development instance)
* Node.js 20+ and Python 3.10+ (scripts and tests)
* `bash`, `curl`, `gh` (GitHub CLI) and `ssh`
* Accounts: Supabase, Telegram (a bot from BotFather), Google AI Studio (Gemini API key **without billing**), and an Oracle Cloud VM if you deploy your own production
* The n8n-mcp server is optional but recommended to build workflows (see [`docs/skills.md`](docs/skills.md))

### Setup Instructions

1. Clone the repository:

   ```bash
   git clone https://github.com/ocastelblanco/letiende-sgcd.git
   cd letiende-sgcd
   ```

2. Create your credentials file. It is git-ignored and must never be committed, mounted in Docker or pasted into a command:

   ```bash
   cp credentials.env.example credentials.env
   # fill in the values, then load them when needed:
   set -a && source credentials.env && set +a
   ```

3. Create the database schema in your Supabase project by applying `supabase/schema.sql` and then the `supabase/migration-00*.sql` files in order.

4. Start the local development instance of n8n (same pinned version as production, with its own encryption key and database, no production secrets):

   ```bash
   docker compose -f infrastructure/docker-compose.dev.yml up -d
   # n8n is now at http://127.0.0.1:5678
   ```

5. Import the workflows into the dev instance and activate them. Production IDs are mapped in `n8n-workflows/id-map.json`, and `scripts/lib/remap-ids.py` rewrites the subworkflow references at deploy time.

> ⚠️ The development instance shares the Supabase project and the Telegram chats with production unless you point `credentials.env` at separate ones. Use separate projects and a separate bot for a fork.

### Run Instructions

1. Register the Telegram webhook (one webhook per bot, always the router; it requires the secret token):

   ```bash
   python3 scripts/set-telegram-webhook.py           # dry run: shows what it would do
   python3 scripts/set-telegram-webhook.py --apply   # registers it
   ```

2. Make sure the bot can read group messages: in BotFather run `/setprivacy` → *Disable*, or make the bot an administrator.
3. Add the Telegram user IDs of your team to `TELEGRAM_ALLOWED_USER_IDS` (comma-separated). Everyone else is ignored and logged.
4. Send a photo to the group with a note, e.g. `Evento: Fiesta con Santiago Rivas`. The bot replies "✅ Recibí tu imagen…" and, shortly after, posts the proposal with its buttons.

### Usage Examples

* **Approve** a proposal that reads well → the item moves to `approved`.
* **Edit** a caption: press ✏️ Edit, reply to the bot's prompt with the new text (the brand name is automatically bolded as **Le Tiende**).
* **Object**: press 💬 Object and reply with your concern. Approval stays blocked until someone presses **Resolve**.
* **Regenerate** to ask for a new version, **Discard** to drop the piece.

The full behavior of each button is in [`docs/review-flow.md`](docs/review-flow.md).

### Deploy to production

Production is never edited directly by AI or by hand: workflows are built and validated on the dev instance and then deployed with scripts that refuse to run without a fresh, verified backup.

```bash
bash scripts/backup.sh --verify
bash scripts/deploy-workflows.sh            # dry run: compares and validates, changes nothing
bash scripts/deploy-workflows.sh --apply --solo-nuevos --retirar-viejos
```

See [`docs/operations.md`](docs/operations.md) for the complete runbook.

## Testing

The integration tests send synthetic Telegram updates to the router and check the database. They always delete what they create, including their proposals in the group, but **proposals do arrive in the review chat while they run**.

```bash
set -a && source credentials.env && set +a

python3 scripts/prueba-objeciones-t0039.py      # objections block approval until resolved
python3 scripts/prueba-plazos-t0040.py          # 24 h reminder, 48 h stalled, reopen
python3 scripts/prueba-usuarios-t0038.py        # allow-listed users only
python3 scripts/prueba-review-actions-t0035.py  # traceability in review_actions
python3 scripts/prueba-router-t0030.py          # router security + end-to-end flow (production URL)
node --test scripts/lib/                        # unit tests of the caption scoring
```

All of them except `prueba-router-t0030.py` target the dev router (`http://127.0.0.1:5678`) by default; `prueba-router-t0030.py` always calls the production router, so run it only after a deploy (`prueba-plazos-t0040.py` takes `--prod`, the others a URL argument). Caption quality is measured against a golden set with `node scripts/eval-gemini.mjs --dry-run` (shows the quota it would use without calling the API). The real golden set stays out of the public repository; `golden-set/synthetic/` holds synthetic pieces for tests.

## Repository layout

| Path | Contents |
|---|---|
| `n8n-workflows/` | Workflow JSON files (`00` router, `10–12` generation, `20` orchestrator, `21`/`22` crons, `30–32` intake and review) and `id-map.json` |
| `supabase/` | Schema and numbered migrations |
| `scripts/` | Backup, deploy, webhook, evaluation and integration-test scripts |
| `infrastructure/` | Docker Compose files (production and dev) and the Caddyfile |
| `golden-set/` | Evaluation set (only the synthetic part is versioned) |
| `metrics/` | Effort and cost ledger of the AI-assisted work (JSONL per session) |
| `lambda/` | Video processor, planned for Phase 6 |
| `docs/` | Project documentation (Spanish) |

`n8n-workflows/01`–`05` are the legacy workflows kept for history; `01`, `03` and `04` are retired and inactive.

## Security

The design follows the OWASP Top 10:2025 and the Top 10 for LLM Applications 2026; the rules live in [`CLAUDE.md`](CLAUDE.md) and the data and dependency policy in [`docs/security.md`](docs/security.md). The ones that matter most day to day:

* Never commit `credentials.env`, `*.pem` or `*.key`; never write a secret into a command (use `$VARIABLE`).
* The Telegram webhook validates `x-telegram-bot-api-secret-token` on every request.
* Only hosts in an allow-list (`api.telegram.org`) are downloaded from.
* User text is delimited in prompts, never concatenated.
* HTTP nodes never use *Continue on Fail*, and a `401` from a social API is always logged and alerted.
* Gemini billing is never enabled.

To report a vulnerability, contact the maintainers privately (see [Support](#support)) instead of opening a public issue.

## Frequently Asked Questions (FAQ)

1. **Can it publish to Instagram by itself?**
   - Built and tested, but not switched on in production yet. Approving a piece publishes it to the Instagram account; only `SGCD_INSTAGRAM_PUBLISH_MODE=live` publishes, any other value is a dry run. Transient failures retry up to 3 times, and a bad token or a rejection stops with an alert to the administrator.
2. **Why only Instagram captions?**
   - YouTube and TikTok captions were suspended while the system handles images only; they return with video (Phase 6).
3. **What happens if Gemini's daily quota runs out?**
   - The API answers 429, the pipeline step is marked `waiting_quota` and a cron retries after the daily reset (02:00–03:00 in Bogotá).
4. **Why is the documentation in Spanish?**
   - Because the team, the prompts and the audience are Colombian. The README is bilingual; deeper docs are in Spanish.
5. **Can I use my own bot or Supabase project?**
   - Yes. Use separate ones for development, since the dev instance shares chats and data with whatever `credentials.env` points to.

## Contributing

Contributions follow a strict Git Flow, summarized here and detailed in [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md):

1. Branch from an up-to-date `main` with a prefix (`feature/`, `fix/`, `docs/`, `refactor/`, `chore/`). `main` is protected: no direct commits.
2. Add specific files (never `git add .`) and write commit messages in Spanish as `type(scope): description`.
3. Open a pull request with `gh pr create`; only humans merge.

AI agents working in this repository must also read [`CLAUDE.md`](CLAUDE.md) and `docs/MEMORY.md` first.

## License

Licensed under the [Apache License 2.0](LICENSE). The project's own skills (`.claude/skills/ai-effort-tracking/` and `.claude/skills/project-docs-bootstrap/`, from [ia-orchestration-skills](https://github.com/ocastelblanco/ia-orchestration-skills)) are also Apache 2.0; third-party skills are not redistributed (see [`docs/skills.md`](docs/skills.md)).

## Support

Maintained by **Oliver Castelblanco** ([@ocastelblanco](https://github.com/ocastelblanco)) for [Le Tiende](https://letiende.co). Open an [issue](https://github.com/ocastelblanco/letiende-sgcd/issues) for questions and bugs.
