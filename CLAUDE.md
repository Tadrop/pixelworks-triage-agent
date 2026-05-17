# CLAUDE.md — Website Maintenance Request Agent

> **Language:** Python (3.10+)
> **Client:** Daniel R., Founder — PixelWorks Web Agency
> **Budget:** $2,500–4,500 | **Timeline:** 2–3 weeks

---

## 1. Project Overview

PixelWorks manages **40+ client websites on retainer** and receives **60–100 maintenance requests per week** — content updates, plugin issues, small design tweaks, broken links, urgent fixes. Requests come in via **email, Slack, and the contact form**, and the team triages everything manually before assigning. They waste **6–8 hours a week on triage alone**.

We are building an agent that:

- Receives every incoming request
- **Classifies** it by type and urgency
- **Estimates effort** based on past similar tickets
- **Routes it to the right developer** with all the context they need to start work

---

## 2. Required Features

| # | Feature | Notes |
|---|---------|-------|
| 1 | Accepts requests from email, Slack, and contact form | Three intake channels |
| 2 | Classifies request type | content update, bug fix, design change, plugin issue, urgent outage |
| 3 | Scores urgency | low / medium / high / emergency |
| 4 | Identifies which client's site the request is about | Even if not stated explicitly |
| 5 | Estimates effort in hours | Based on past similar tickets (RAG) |
| 6 | Routes to the right developer | Based on workload + specialty |
| 7 | Drafts acknowledgement email to the client | With realistic timeframe |
| 8 | Creates a ticket in ClickUp or Trello | In the existing project tool |

---

## 3. Important Constraints

- **Emergency tickets** (site down, payment broken) must alert via **Slack within 60 seconds**.
- **Client acknowledgements are drafted, never auto-sent.**
- **Effort estimates must reference historical data — not invented numbers.** Tie every estimate back to a specific past ticket via RAG.
- **Must handle vague client emails** — politely ask follow-up questions when needed.
- **Never commit to a deadline outside our SLA terms.**

---

## 4. Tech Stack

```
Python 3.10+    |   Gmail API           |   Slack API
Webhooks (form submissions)             |   Claude API
ClickUp / Trello API                    |   RAG over past tickets (Pinecone)
```

---

## 5. Architecture

```
   ┌──────────────────────────────────────────────────────────┐
   │                INTAKE LAYER                              │
   │  ┌────────────┬───────────────┬──────────────────────┐   │
   │  │ Gmail poll │ Slack handler │ Contact-form webhook │   │
   │  └────────────┴───────────────┴──────────────────────┘   │
   └──────────────────────────────────────────────────────────┘
                              │
                              ▼
   ┌──────────────────────────────────────────────────────────┐
   │             CLIENT IDENTIFIER                            │
   │  - Match sender domain / email signature → client_id     │
   │  - Match Slack channel mapping → client_id               │
   │  - If unclear → flag for human resolution                │
   └──────────────────────────────────────────────────────────┘
                              │
                              ▼
   ┌──────────────────────────────────────────────────────────┐
   │             CLAUDE CLASSIFIER                            │
   │  Output (Pydantic):                                      │
   │    - request_type ∈ {content_update, bug_fix,            │
   │                      design_change, plugin_issue,        │
   │                      urgent_outage}                      │
   │    - urgency ∈ {low, medium, high, emergency}            │
   │    - is_ambiguous: bool                                  │
   │    - clarifying_questions[] (if is_ambiguous)            │
   │    - extracted_problem_description                       │
   └──────────────────────────────────────────────────────────┘
                              │
              ┌───────────────┴────────────────┐
              │                                │
       is_ambiguous=true               is_ambiguous=false
              │                                │
              ▼                                ▼
   ┌──────────────────────┐    ┌─────────────────────────────┐
   │ Draft clarifying     │    │  EFFORT ESTIMATOR (RAG)     │
   │ follow-up to client  │    │  - Retrieve top-5 similar   │
   │ (human approves)     │    │    past tickets             │
   └──────────────────────┘    │  - Claude: hours estimate   │
                               │    citing the source        │
                               │    tickets explicitly       │
                               └─────────────────────────────┘
                                          │
                                          ▼
                               ┌─────────────────────────────┐
                               │   DEVELOPER ROUTER          │
                               │  - Load workload + skills    │
                               │  - Pick best match          │
                               └─────────────────────────────┘
                                          │
                                          ▼
                               ┌─────────────────────────────┐
                               │   OUTPUT FAN-OUT             │
                               │   ┌──────────┬───────────┐  │
                               │   │ ClickUp/ │ Drafted   │  │
                               │   │ Trello   │ ack email │  │
                               │   │ ticket   │ to client │  │
                               │   └──────────┴───────────┘  │
                               └─────────────────────────────┘
                                          │
                                          ▼
                            ┌─────────────────────────────┐
                            │  EMERGENCY FAST PATH         │
                            │  urgency=emergency:          │
                            │   - Slack alert <60s         │
                            │   - Bypass batch queue       │
                            └─────────────────────────────┘
```

---

## 6. Development Workflow

```
┌──────────────────────────────────────────────────────────────┐
│                  DEVELOPMENT WORKFLOW                        │
└──────────────────────────────────────────────────────────────┘

  STEP 1 — PLAN
    • Read this CLAUDE.md fully before writing code
    • Pick ONE intake channel to build first (suggest: contact-form
      webhook — fastest to test deterministically)
    • Seed past-ticket RAG with 100+ anonymized historical tickets

  STEP 2 — IMPLEMENT (Python)
    • All secrets via environment variables (.env + dotenv)
    • Pydantic schemas for the classifier + estimator
    • Estimator MUST cite at least 2 source tickets in the output
      — reject any estimate that doesn't
    • Log every intake event with channel, sender hash, timestamp
    • Wrap every API call in try/except with specific exceptions

  STEP 3 — RUN THE SCRIPT
    • Test against synthetic requests across all three channels
    • Verify: emergency requests trigger Slack alert in under 60s
    • Verify: ambiguous requests draft a clarifying email instead
      of guessing
    • Verify: all client acknowledgements are DRAFTS, never sent
    • Verify: every effort estimate references real past tickets

  STEP 4 — IF YOU HIT AN ERROR ────────────────────────────────
    │
    │  4a. READ THE FULL ERROR MESSAGE AND TRACEBACK
    │      ─ Do NOT skip lines
    │      ─ Read every line of the traceback, top to bottom
    │      ─ Identify:
    │           • Exact file and line number
    │           • Exception type
    │           • The actual value that caused the failure
    │      ─ For Gmail/Slack/ClickUp errors: log the response
    │        JSON and the operation type
    │      ─ For Claude errors: log the full prompt and raw
    │        response before parsing
    │      ─ For RAG errors: log the query, retrieved count,
    │        and ticket IDs returned
    │
    │  4b. FIX THE SCRIPT
    │      ─ Find the root cause — do NOT guess
    │      ─ Re-read the function being edited end to end
    │      ─ Make the smallest possible targeted fix
    │      ─ Critical: if the fix touches the emergency fast
    │        path, add a regression test that measures alert
    │        latency
    │      ─ Critical: if the fix touches estimator output,
    │        confirm the "cite at least 2 past tickets" rule
    │        still holds
    │
    │  4c. RETEST
    │      ─ Re-run the full pipeline, not just the failing step
    │      ─ Confirm the original error is gone
    │      ─ Run edge cases:
    │           • Request from an unknown domain (client_id
    │             resolution must flag for human)
    │           • Vague one-line email ("the site is broken")
    │             → must produce clarifying questions
    │           • Emergency request at 2am → Slack alert fires
    │             within 60s regardless
    │           • Ticket with no prior similar history (cold
    │             start) → estimator must say "no comparable
    │             history" rather than invent
    │      ─ Verify NO acknowledgement actually sent — only drafts
    │
    │  4d. DOCUMENT WHAT YOU LEARNED
    │      ─ Append an entry to the "## Error Log" section below
    │      ─ Use the template provided
    │      ─ One sentence "Lesson learned" — make it concrete
    │      ─ Mark [SLA] for emergency-alert issues, [ESTIMATE]
    │        for estimator-citation issues, [SAFETY] for any
    │        auto-send risk
    │
    └─────────────────────────────────────────────────────────

  STEP 5 — VALIDATE OUTPUT
    • Emergency Slack alerts fire within 60 seconds
    • Every estimate cites at least 2 past tickets
    • Ambiguous requests produce clarifying questions, not guesses
    • Tickets created in ClickUp/Trello with full context
    • Client acknowledgements drafted only — never sent
    • No deadline commitments outside SLA terms

  STEP 6 — GENERATE README.md
    • See section "## 8. README.md Requirements" below
```

---

## 7. Error Log

> Every bug encountered MUST be logged here. This is non-negotiable.

### [2026-05-17] — Vague requests not flagged as ambiguous (classifier mock)

**Error Type:** `AssertionError` (pytest)

**Full Error Message:**
```
tests/test_ambiguous.py::test_vague_request_produces_clarifying_email FAILED
>       assert result.classification.is_ambiguous is True
E       AssertionError: assert False is True
E        +  where False = Classification(
              request_type=<RequestType.BUG_FIX: 'bug_fix'>,
              urgency=<Urgency.MEDIUM: 'medium'>,
              is_ambiguous=False,
              clarifying_questions=[],
              extracted_problem_description='the site is broken'
          ).is_ambiguous
```

**What I Was Doing:**
First run of the test suite after the initial build. The pipeline classified
the body `"the site is broken"` as `bug_fix` instead of routing it to the
clarifying-email path.

**Root Cause:**
The mock heuristic in `_mock_classification` checked the ambiguity gate AFTER
keyword scoring against `TYPE_KEYWORDS`. The word `"broken"` is in the
`bug_fix` keyword list (length > 4), so the original guard
`not any(kw in text for kws in TYPE_KEYWORDS.values() for kw in kws if len(kw) > 4)`
short-circuited the ambiguity path even when the message had no concrete
referent (no page, button, plugin, etc.).

**Fix Applied:**
Replaced the brittle keyword-length guard with an explicit concrete-noun
check in `src/classifier/claude_classifier.py` (`SPECIFIC_NOUNS` set +
`_has_specific_noun(text)`). A short message (≤8 words) without a specific
noun is now flagged ambiguous regardless of whether it incidentally contains
a generic word like "broken" or "not working".

**Lesson Learned:**
[ESTIMATE-ADJACENT] Disambiguation must be anchored to concrete referents in
the user's message, not the presence/absence of keywords from the request-type
vocabulary — generic words like "broken" overlap with bug_fix vocabulary and
must not block the clarifying-question path.

---

### Entry Template

```
### [YYYY-MM-DD] — [short title]

**Error Type:** e.g. `pydantic.ValidationError`

**Full Error Message:**
\```
Paste the LAST 5–10 lines of the traceback verbatim.
For intake errors include channel + sender hash.
For Claude errors include the raw response.
For RAG errors include query + retrieved ticket IDs.
\```

**What I Was Doing:**
The action being performed when the error fired.

**Root Cause:**
The actual underlying cause. Not the symptom.

**Fix Applied:**
The exact code change. Reference the function and file.

**Lesson Learned:**
One concrete sentence. Mark [SLA] / [ESTIMATE] / [SAFETY].
```

---

## 8. README.md Requirements

After the project is functional, generate a `README.md` file in the project root. The README must include an **n8n-style workflow / architecture graphic** so Daniel and his devs can see how a request flows from intake to ticket.

### Required README sections

1. **Project title + 1-line tagline**
2. **What it does** (3–5 sentences, non-technical)
3. **Workflow diagram** — render as an **n8n-style node graph** using Mermaid `flowchart LR`. Each step is a discrete tile. Color-code by node type: intake, identify, AI, RAG, route, output, emergency.
4. **Safety guarantees** — emergency SLA, draft-only acknowledgements, RAG-grounded estimates
5. **Tech stack table**
6. **Folder structure**
7. **Setup instructions** — clone, venv, install, OAuth setup, webhook tunnel
8. **Environment variables** — table of every var
9. **Configuration** — client→domain mapping, dev workload model, SLA terms, urgency rules
10. **Running locally** — single command for a one-shot pass
11. **Scheduling** — intake polling cadence + emergency fast-path
12. **Troubleshooting** — common errors and fixes (sourced from the Error Log)

### Mermaid template for the workflow graphic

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

> **Important:** The README should render correctly on GitHub. Preview before final commit.

---

## 9. Python Project Conventions

- **Folder structure:**
  ```
  /src
    /intake
      gmail.py
      slack.py
      webhook.py
    /identifier      # client resolution
    /classifier      # Claude wrapper + Pydantic
    /rag             # past tickets index
    /estimator       # Claude wrapper with citation validator
    /router          # workload + skill matching
    /outputs
      ticket.py      # ClickUp/Trello
      ack.py         # client ack email draft
    /emergency       # fast-path alerter
    /scheduler       # APScheduler
  /tests
    /fixtures        # sample tickets, past history
  .env.example
  requirements.txt
  README.md
  CLAUDE.md
  ```
- **Pydantic schemas:**
  - `Classification`: request_type, urgency, is_ambiguous, clarifying_questions
  - `Estimate`: hours, cited_tickets[] (min length 2), reasoning
  - Validator rejects estimates without enough citations
- **Emergency SLA enforcement:** Emergency-flagged events go through a dedicated, in-memory priority queue handled by a separate worker — never blocked by batch processing
- **Logging:** Channel + sender hash + timestamp. Never log raw email body in shared logs
- **Type hints:** Required
- **Tests:** `pytest`. Required tests:
  - "emergency alert dispatched within 60s"
  - "estimate rejected if fewer than 2 cited tickets"
  - "ambiguous request produces clarifying questions, not a guess"
