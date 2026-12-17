# EPICS Tech-talk Daily Digest

A public daily digest of the [EPICS Tech-talk](https://mailman.aps.anl.gov/mailman/listinfo/tech-talk)
mailing list: new mail is grouped into threads, summarised by AI, and
published as a static site — no server, no paid hosting.

**Live site:** https://ra9fael.github.io/epics-tech-talk-digest/
**Digest RSS:** https://ra9fael.github.io/epics-tech-talk-digest/feed.xml

> EPICS Tech-talk 每日简报：把邮件列表按主题整理成带前后关系的讨论链，
> AI 摘要 + 多语言翻译，静态站托管，零服务器成本。

Summaries are AI-generated from the public EPICS Tech-talk archive and
may contain errors; original messages © their authors and are linked
from every card. This is a community digest, not an official EPICS site.

© 2026 IMP-CAS Beam Feedback and Machine Protection Group · Ren Fei · Muse

## Authors

- **Ren Fei** (Beam Feedback and Machine Protection Group, IMP-CAS) —
  project owner: requirements, design decisions, provider configuration,
  review and testing on the live site.
- **Muse** (Meta's personal AI agent) — co-author: implementation of the
  fetch/AI pipeline and the frontend, tests, deployment, and day-to-day
  iteration with Ren.

## Features

- **Thread view, not a link list** — each topic is a card showing who
  started it, the latest reply, all participants, and the full message
  chain in order with per-message summaries and reply intervals.
  Long chains (>6 messages) fold to the newest 2 + oldest 2.
- **AI summaries with provider fallback** — one call per new/changed
  thread returns title, summary, outcome, category, tags, status and
  per-message chain summaries. Multiple OpenAI-compatible providers
  can be configured with priorities; if one fails, the next is tried.
  With no provider available the site still works, showing excerpts.
- **7 languages** — English (default) and Chinese are first-class;
  Japanese, Korean, French, German and Russian are machine-translated
  and labelled as such. Titles are translated, originals shown below.
- **Finding mail** — month archive, date quick-jump with per-day
  thread-title previews, expand/fold all day groups (older than 7 days
  fold by default), status/tag filtering, and fuzzy search with
  per-field matching, ranking and match highlighting.
- **Reading** — reading mode per thread, light/dark theme, narrow /
  medium / wide column, NEW-since-last-visit and updated-today markers,
  deep links per thread (`#thread/msgNNNNN`) with copy-link buttons.
- **Keyboard** — `/` search, `j`/`k` move between rendered cards
  (never changes fold state), `gg`/`G` first/last, `u`/`d` page,
  `m`/`o` fold/open all day groups, `Enter` read, `b` theme,
  `1`–`7` language, `Esc` back.
- **Outbound RSS** — `feed.xml` carries the 50 most recent threads;
  a thread reappears when it gets a new reply.

## How it works

```
EPICS full-text RSS ──► scripts/fetch_digest.py ──► data/ (state, committed)
                              │                            │
                              ├─ AI provider chain         ▼
                              │   (summaries, cached)   site/ (Vite + Vue 3 + TS)
                              ▼                            │
                        deploy JSON + feed.xml ──► GitHub Pages
```

- A GitHub Actions workflow (`.github/workflows/daily.yml`) runs daily
  at 00:30 UTC, and on pushes that touch `site/` or `scripts/`.
  Note GitHub's scheduler is often hours late; the digest still
  updates the same day.
- The script fetches the official full-text RSS, strips quoted text
  and signatures, merges new mail into the accumulated store, regroups
  everything into threads (by normalised subject — the RSS carries no
  `In-Reply-To`, so threading is heuristic), and summarises only
  new/changed threads.
- Only state is committed back: `data/messages/YYYY-MM.json` (mail
  store) and `data/ai/YYYY-MM.json` (summary cache), sharded by month.
  State files are written deterministically, so a run with no new mail
  produces no diff and skips commit + deploy. Deploy JSON and
  `feed.xml` are generated at build time and gitignored.
- State must live in the repo because Actions runners are ephemeral
  and the RSS only retains ~20 recent messages; without the store,
  rolled-out mail and the AI cache would be lost every run.
- The frontend loads `data/index.json`, then one month at a time;
  search and filtering load the remaining months on demand.

## AI provider configuration

Providers are configured in **one** repository secret,
`EPICS_DIGEST_AI_PROVIDERS`, holding a JSON array. Changing providers
never requires editing the workflow:

```json
[
  {
    "name": "sandbase",
    "base_url": "https://api.sandbase.ai/v1",
    "model": "deepseek/deepseek-v4.1-flash:free",
    "api_key": "sk-...",
    "priority": 10,
    "timeout": 60,
    "total_timeout": 180,
    "max_attempts": 1
  },
  {
    "name": "openrouter/example",
    "base_url": "https://openrouter.ai/api/v1",
    "model": "some/model:free",
    "api_key": "sk-or-...",
    "priority": 5
  }
]
```

- Any OpenAI-compatible `POST {base_url}/chat/completions` endpoint works.
- Higher `priority` is tried first (default 0, negative allowed);
  equal priorities keep JSON order. Providers are tried sequentially
  per thread; a provider that hits its daily limit is skipped for the
  rest of the run. Transient errors retry with backoff; key/balance
  errors fail over immediately.
- `api_key` can be replaced by `key_env` naming another environment
  variable / secret. Optional per-provider fields: `timeout`
  (socket inactivity seconds per attempt, default 120),
  `total_timeout` (wall-clock cap per attempt, default 180),
  `max_attempts` (default 3; bad-content and transient failures
  retry, config errors do not), `delay_seconds` (spacing between
  calls to the same provider), `headers` (extra HTTP headers).
- The summary cache is provider-independent: switching providers does
  not regenerate unchanged threads.
- With no secret set, the script falls back to a single SandBase
  provider using `SANDBASE_API_KEY` (and optional `SANDBASE_MODEL`);
  with no key at all, threads show excerpts and an
  "AI summary unavailable" notice.
- Keys live only in repository Secrets — never commit them.

### Testing the configuration

After editing the secret, verify it without waiting for new mail:
**Actions → ai-provider-test → Run workflow**
(`.github/workflows/ai-test.yml`, manual only). It pings every
configured provider in parallel with a miniature of the real task
(summarise a fixed snippet into en/zh/ja JSON, validated
structurally) and reports `OK / FAIL / SKIP`, failure kind
(config / rate_limit / transient / deadline / bad_content), latency
and the provider's error body per line. The daily digest runs the
same probe before generating when new summaries are needed: healthy
providers keep priority order, config errors are skipped for the
run, and the rest remain as fallback.
Locally the same check is:

```bash
EPICS_DIGEST_AI_PROVIDERS='[...]' python3 scripts/fetch_digest.py --test-ai
```

## Repository structure

```
scripts/
  fetch_digest.py        RSS ingestion, threading, AI chain, feed,
                         offline tests (--test), provider ping (--test-ai)
site/                    Vite + Vue 3 + TypeScript frontend
  index.html             entry, OG meta, RSS autodiscovery
  src/
    App.vue              page state: months, days, search, shortcuts
    components/          Toolbar, FilterBar, ThreadCard, MessageChain,
                         LinkNav, HighlightText, AuthorAvatar, VisitorCount
    i18n/index.ts        UI strings, 7 languages
    lib/                 digest loading, fuzzy search (+ spec/tests),
                         filter, deep links, shortcuts, theme, time
  package.json           npm test (Vitest), npm run build → dist/
data/
  messages/YYYY-MM.json  accumulated mail store (committed state)
  ai/YYYY-MM.json        AI summary cache (committed state)
.github/workflows/
  daily.yml              scheduled digest + Pages deploy
  ai-test.yml            manual AI provider ping
```

## Local development

```bash
# Backend: offline tests (no network, no key)
python3 scripts/fetch_digest.py --test

# Frontend
cd site
npm ci
npm test
npm run build        # outputs dist/; deploy JSON is copied in by Actions
```

The fetch script uses only the Python standard library.

## Notes and limits

- History starts from when the digest first ran; earlier archive mail
  is not backfilled.
- Thread grouping and reply order are reconstructed from subject,
  time and quoting, not from message headers — occasionally imperfect.
- The visitor counter in the footer is a third-party script
  (Vercount); if it fails to load, the row simply stays hidden.
- Forking: set `EPICS_DIGEST_SITE_URL` to your own site URL so RSS
  links point at your deployment, and add your own provider secret.
