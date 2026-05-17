# PixelWorks Triage Agent

> Classify, estimate, and route inbound website-maintenance requests so the team stops wasting 6–8 hours a week on triage.

[![CI](https://github.com/your-org/pixelworks-triage-agent/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Mock-friendly](https://img.shields.io/badge/MOCK__MODE-supported-22C55E)

---

## What it does

PixelWorks runs 40+ client retainers and gets 60–100 maintenance requests a week across email, Slack, and the contact form. This agent receives every request, figures out which client it belongs to, classifies it (content update / bug fix / design change / plugin issue / urgent outage), scores urgency, retrieves the most-similar past tickets to ground an effort estimate, picks the best-matched developer, drafts a ticket in ClickUp/Trello, and drafts (never sends) a client acknowledgement. Emergencies fire a Slack alert in under a second via a dedicated priority-queue worker — they never wait on Claude, RAG, or any batch step.

---

## Workflow

```mermaid
flowchart LR
    classDef intake    fill:#FF6D5A,stroke:#222,color:#fff,stroke-width:2px
    classDef identify  fill:#FFB454,stroke:#222,color:#222,stroke-width:2px
    classDef ai        fill:#22C55E,stroke:#222,color:#fff,stroke-width:2px
    classDef rag       fill:#A78BFA,stroke:#222,color:#fff,stroke-width:2px
    classDef route     fill:#0EA5E9,stroke:#222,color:#fff,stroke-width:2px
    classDef output    fill:#FACC15,stroke:#222,color:#222,stroke-width:2px
    classDef emergency fill:#EF4444,stroke:#222,color:#fff,stroke-width:2px

    E[Gmail Poller]:::intake --> ID[Client Identifier]:::identify
    S[Slack Handler]:::intake --> ID
    F[Form Webhook]:::intake --> ID
    ID --> CL[Claude: classify type + urgency + ambiguity]:::ai
    CL -->|ambiguous| Q[Draft clarifying email]:::output
    CL -->|emergency| EMG[Slack alert under 60s]:::emergency
    CL -->|clear| RAG[RAG: past similar tickets]:::rag
    RAG --> EST[Claude: effort estimate with citations]:::ai
    EST --> RT[Developer Router]:::route
    RT --> TK[Create ClickUp/Trello ticket]:::output
    RT --> AK[Draft client acknowledgement]:::output
```

---

## Safety guarantees

| Guarantee | Where it's enforced |
|---|---|
| **Emergency Slack alert dispatched in well under 60s** | Dedicated daemon thread + `PriorityQueue` ([`src/emergency/alerter.py`](src/emergency/alerter.py)). Regression-tested in [`tests/test_emergency_sla.py`](tests/test_emergency_sla.py). |
| **Client acknowledgements are drafts, never auto-sent** | `AckEmailDraft.is_draft = True` is set unconditionally in [`src/outputs/ack.py`](src/outputs/ack.py). Tests assert it on every path. |
| **Effort estimates cite ≥2 retrieved past tickets** | Pydantic `min_length=2` on `Estimate.cited_tickets` ([`src/models.py`](src/models.py)) **plus** runtime grounding check in [`src/estimator/claude_estimator.py`](src/estimator/claude_estimator.py) that rejects any cited id not in the retrieved set. |
| **Cold-start estimates never invent numbers** | `ColdStartEstimate` returned when RAG produces fewer than 2 hits above the similarity floor. |
| **Vague requests get clarifying questions, not guesses** | Classifier sets `is_ambiguous=True` and the pipeline short-circuits to `draft_clarifying_email` before any estimate/route/ticket call. |
| **Acknowledgement SLA windows are constrained** | Only values from `config.SLA` are accepted; any other urgency raises. |
| **Raw email bodies never reach shared logs** | `log_intake` hashes senders; `safe_extra` redacts body fields. |

---

## Tech stack

| Layer | Tool |
|---|---|
| Language | Python 3.10+ |
| LLM | Anthropic Claude (`claude-opus-4-7`) with prompt caching |
| Validation | Pydantic v2 |
| RAG | scikit-learn TF-IDF + cosine (swap-in interface for Pinecone) |
| Intake server | FastAPI + Uvicorn |
| Scheduler | APScheduler |
| Ticketing | ClickUp / Trello (or `mock` provider) |
| Comms | Gmail API (drafts only), Slack Web API |
| Testing | pytest + pytest-cov |
| Lint | ruff |
| CI | GitHub Actions (Ubuntu + Windows × Python 3.10/3.11/3.12) |

---

## Folder structure

```
.
├── src/
│   ├── intake/          # gmail.py, slack.py, webhook.py (+ HMAC verify)
│   ├── identifier/      # client resolution (domain / channel / name)
│   ├── classifier/      # Claude wrapper + mock heuristic
│   ├── rag/             # TF-IDF index over past tickets
│   ├── estimator/       # Claude wrapper with citation validator
│   ├── router/          # workload + specialty scoring
│   ├── outputs/         # ticket.py (ClickUp/Trello), ack.py (drafts)
│   ├── emergency/       # priority queue + Slack worker thread
│   ├── scheduler/       # APScheduler intake polling
│   ├── clients/         # Anthropic SDK wrapper
│   ├── models.py        # Pydantic schemas
│   ├── config.py        # env + JSON fixtures
│   ├── pipeline.py      # end-to-end orchestrator
│   └── app.py           # FastAPI server
├── tests/
│   ├── fixtures/        # clients.json, developers.json, past_tickets.json
│   └── test_*.py
├── scripts/
│   └── generate_past_tickets.py
├── .github/workflows/ci.yml
├── main.py              # one-shot CLI demo
├── requirements.txt
├── requirements-dev.txt
├── pyproject.toml
├── .env.example
└── CLAUDE.md            # spec
```

---

## Setup

```bash
git clone <repo> pixelworks-triage-agent
cd pixelworks-triage-agent
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements-dev.txt
cp .env.example .env   # leave MOCK_MODE=true for a no-key local run
```

**OAuth / webhooks (when MOCK_MODE=false):**

1. **Gmail** — create a Google Cloud project, enable the Gmail API, generate an OAuth client and refresh token for `support@pixelworks.example`, paste into `.env`.
2. **Slack** — install a Slack app with `chat:write` and `app_mentions:read`, point Events API at `https://<your-host>/intake/slack`, paste the bot token into `.env`.
3. **Contact form** — point your form processor at `https://<your-host>/intake/webhook` and HMAC-sign the body with `WEBHOOK_SHARED_SECRET`.
4. **Webhook tunnel for local dev** — `ngrok http 8000` (or `cloudflared tunnel`).

---

## Environment variables

| Var | Required when | Notes |
|---|---|---|
| `MOCK_MODE` | always | `true` to run without any external APIs (default). |
| `ANTHROPIC_API_KEY` | `MOCK_MODE=false` | Claude API key. |
| `CLAUDE_MODEL` | optional | Defaults to `claude-opus-4-7`. |
| `SLACK_BOT_TOKEN` | `MOCK_MODE=false` | `xoxb-…` token for emergency alerts. |
| `SLACK_EMERGENCY_CHANNEL` | optional | Default `#emergencies`. |
| `SLACK_DEFAULT_CHANNEL` | optional | Default `#triage`. |
| `GMAIL_CLIENT_ID` / `GMAIL_CLIENT_SECRET` / `GMAIL_REFRESH_TOKEN` | Gmail intake | OAuth credentials. |
| `GMAIL_USER` | Gmail intake | Mailbox to poll. |
| `TICKET_PROVIDER` | optional | `mock` / `clickup` / `trello`. |
| `CLICKUP_API_TOKEN` / `CLICKUP_LIST_ID` | ClickUp | API token + target list id. |
| `TRELLO_API_KEY` / `TRELLO_API_TOKEN` / `TRELLO_LIST_ID` | Trello | API credentials + list id. |
| `WEBHOOK_SHARED_SECRET` | always | HMAC secret for contact-form webhook. |
| `GMAIL_POLL_SECONDS` | optional | Default `60`. |
| `LOG_LEVEL` | optional | Default `INFO`. |

---

## Configuration

| File | What lives there |
|---|---|
| [`tests/fixtures/clients.json`](tests/fixtures/clients.json) | Domain → client_id mapping + Slack-channel → client_id mapping. |
| [`tests/fixtures/developers.json`](tests/fixtures/developers.json) | Dev id, name, specialties, current workload, max weekly hours. |
| [`tests/fixtures/past_tickets.json`](tests/fixtures/past_tickets.json) | 150 anonymised past tickets seeding the RAG index. |
| [`src/config.py::SLA`](src/config.py) | The **only** acknowledgement SLA wording the agent will use. |

**Urgency rules** (in [`src/classifier/claude_classifier.py`](src/classifier/claude_classifier.py)):

- `emergency` — site down, payment broken, checkout broken, 500 sitewide, blank white page, SSL expired.
- `high` — explicit "urgent" / "asap" / "today" language on non-outage requests.
- `medium` — typical bug fix / plugin issue.
- `low` — content updates and copy tweaks.

---

## Running locally

**One-shot demo (no keys needed):**

```bash
python main.py --demo
```

Three sample requests stream through the full pipeline — an emergency, a content update, and an ambiguous one.

**Pipe a single request:**

```bash
echo '{"channel":"webhook","sender":"hi@acmecoffee.com","subject":"Site down","body":"500 errors sitewide, customers can't checkout"}' | python main.py
```

**Production server:**

```bash
uvicorn src.app:app --host 0.0.0.0 --port 8000
```

Endpoints:
- `GET  /healthz` — health probe
- `POST /intake/webhook` — HMAC-signed contact-form submissions
- `POST /intake/slack` — Slack Events API target

---

## Scheduling

| Job | Trigger | Where |
|---|---|---|
| Gmail polling | every `GMAIL_POLL_SECONDS` (default 60s), batched | [`src/scheduler/poller.py`](src/scheduler/poller.py) |
| Slack / webhook | push-driven via FastAPI | [`src/app.py`](src/app.py) |
| Emergency dispatch | dedicated daemon thread on the priority queue — bypasses both of the above | [`src/emergency/alerter.py`](src/emergency/alerter.py) |

---

## Testing

```bash
pytest                       # full suite
pytest tests/test_emergency_sla.py     # the SLA regression test
pytest --cov=src --cov-report=term-missing
```

The CI matrix runs on Ubuntu + Windows × Python 3.10/3.11/3.12, requires 80% coverage, and ends with a live `python main.py --demo` sanity run.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `ClaudeError: ANTHROPIC_API_KEY is not set` | `MOCK_MODE=false` without a key | Set the key, or flip `MOCK_MODE=true` for local dev. |
| `ValueError: Estimator citations did not match retrieved tickets` | Claude hallucinated a ticket id | Defence-in-depth check working as intended — re-prompt with the system prompt's "draw ONLY from the provided list" line emphasised, or fall back to the cold-start path. |
| Emergency test fails over 60s | Worker thread starvation under load | Check that the alerter is started once at app boot; verify nothing is calling `time.sleep` inside the worker. |
| `401 invalid signature` on `/intake/webhook` | HMAC body / secret mismatch | Confirm the form processor hashes the **raw** body with `WEBHOOK_SHARED_SECRET`. |
| Unknown client flagged for every Gmail message | Sender domain not in `clients.json::by_domain` | Add the domain → client_id mapping. |

For deeper debugging, see [`CLAUDE.md`](CLAUDE.md) §7 "Error Log".
