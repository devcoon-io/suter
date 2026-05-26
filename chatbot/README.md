# Suter Chatbot

AI chatbot for the Suter Technologies webapp. Answers user questions grounded in a markdown knowledge base (test-case flows, page docs, resolved/open support tickets).

## Architecture

```
chatbot/
├── knowledge/              Markdown knowledge base (edit freely)
│   ├── flows/              Step-by-step user flows
│   ├── pages/              Per-page docs
│   └── tickets/
│       ├── resolved/       Problem + solution pairs
│       └── open/           Known issues (no fix yet)
├── worker/                 Cloudflare Worker — API proxy
│   ├── build-knowledge.mjs Bundles knowledge/ into a JS string
│   └── src/
│       ├── index.js        Main fetch handler
│       └── providers/      Pluggable Claude / OpenAI clients
└── web/                    Static chat widget (drop into any site)
    ├── chat.html           Standalone demo
    ├── chat.css
    └── chat.js
```

Static site → Cloudflare Worker → Claude or OpenAI. The API key never touches the browser.

## Setup

### 1. Install Wrangler and configure

```bash
cd worker
npm install
npx wrangler login
```

### 2. Set secrets

```bash
# Pick whichever provider(s) you want. PROVIDER var in wrangler.jsonc decides which is used.
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler secret put OPENAI_API_KEY
```

### 3. Edit `wrangler.jsonc`

- `PROVIDER` — `"claude"` or `"openai"`
- `ALLOWED_ORIGINS` — comma-separated list of origins (your GitHub Pages URL + localhost)

### 4. Run locally

```bash
npm run dev
# Worker on http://localhost:8787
```

In another terminal, serve the web/ folder:

```bash
cd web
python3 -m http.server 8000
# Open http://localhost:8000/chat.html
```

Edit `web/chat.js` and set `WORKER_URL = "http://localhost:8787"` for local testing.

### 5. Deploy

```bash
cd worker
npm run deploy
# → https://suter-chatbot.<your-subdomain>.workers.dev
```

Update `WORKER_URL` in `web/chat.js` to the deployed URL, then drop the `web/` files into your GitHub Pages site (e.g. copy into `docs/` and link from `index.html`).

## Knowledge base format

Each file is markdown with optional YAML-ish frontmatter. Example:

```markdown
---
page_url: https://st.sutertechnologies.com/projects/new
feature: project_creation
last_updated: 2026-05-19
---

# Creating a project

1. Click "New Project" in the sidebar
2. ...
```

**Adding content**: drop a new `.md` file anywhere under `knowledge/`. Next `npm run dev` / `npm run deploy` re-bundles it.

**Resolved tickets** go in `tickets/resolved/` — include the problem AND the solution.
**Open tickets** go in `tickets/open/` — these get flagged to users as known issues, not answered.

## Updating the system prompt

Edit the `SYSTEM_PROMPT` constant at the top of [`worker/src/index.js`](worker/src/index.js). Key rules to keep:

- "Answer ONLY from the knowledge base" — prevents hallucination
- "Cite the source file" — builds user trust, helps you spot retrieval problems
- "Open tickets = known issues" — bot doesn't pretend to solve unsolved problems

## Cost notes

Claude Haiku 4.5 + prompt caching on a ~50k-token knowledge base:
- First request: ~5¢
- Subsequent (within 5min cache window): ~0.5¢
- After cache expiry: rebuilt automatically

OpenAI gpt-4o-mini is similar. Cloudflare Workers free tier covers 100k req/day.

## Generating knowledge from existing test files (optional)

Your Playwright tests in `tests/` describe real user flows. You can auto-extract them into the knowledge base — see [`scripts/extract-from-tests.md`](scripts/extract-from-tests.md) for a sketch (not implemented yet).
