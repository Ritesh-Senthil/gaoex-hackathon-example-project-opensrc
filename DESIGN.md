# Donation Matcher — Design Doc

**What this is:** the stable "what and why." Architecture, data model, rules, and the decisions behind them.
**What this is not:** the build order. That is tracked separately and kept out of this repository.

> Rule of thumb: if it changes while you're typing code, it belongs in the build log. If it changes only when you change your mind about the design, it belongs here.

| Doc | Purpose |
|---|---|
| **DESIGN.md** (this) | Architecture, schemas, rules, rationale, decisions log |
| [README.md](README.md) | Entry point, stack, how to run |

---

## 1. What we're building

A one-page app. A donor describes an item in plain language and says whether they can drop it off or need pickup. The app searches a local CSV of six sample organizations and returns **up to two matches**, each with a short explanation of *why* it's accepted and *how* to donate. If nothing fits, it says so specifically.

**Success =** all three demo cases behave correctly, including one where no organization accepts the item.

**Constraints:** 2–3 hours, one laptop, one driver, free/open-source tools only, no deployment.

---

## 2. The one architectural decision that matters

> **The AI interprets. The code matches.**

The model never sees `orgs.csv`. It never picks an organization. It turns prose into a small JSON object; plain Python does the filtering, ranking, and explanation.

This buys us three things: no hallucinated nonprofits, deterministic demo output, and a working app even if the LLM API is down.

### Who decides what

| Decision | Owner | Why |
|---|---|---|
| **What does the user mean?** — item, category, condition | **AI** | Language, not logic. "The little fridge from my dorm" isn't in any keyword list. |
| **Who is eligible?** — logistics, accepts, excludes, working-required | **Code** | Set membership over six rows. Deterministic, inspectable, testable. |
| **What do we tell them?** — why it fits, how to donate, no-match reason | **Code (templates)** | Every claim must trace back to a CSV field. |

### The honest caveat

Two AI output fields are load-bearing because they feed hard filters:

- `category` → decides whether `accepts` / `excludes` match
- `condition` → decides whether `requires_working` passes

A misclassification changes the outcome without the AI "deciding" anything. If it labels a mattress as `furniture`, Second Home's `excludes: mattresses` never fires and we return a wrong match.

**Three containments, all cheap:**

1. **Coarse, unambiguous taxonomy** — eleven categories, no overlap. `mattresses` is its own category, not a subtype of `furniture`.
2. **Check `excludes` against `item` + `keywords`, not just `category`** — belt and suspenders. If the item string contains "mattress," reject even if the category came back `furniture`.
3. **`unknown` is a legal answer** — low confidence returns `unknown`, and the matcher falls back to keyword matching instead of guessing.

### What it would look like if the AI decided

Paste the CSV into the prompt, ask "which two orgs fit?" → it invents a seventh org, ignores `pickup: no` because the description "sounds helpful," can't explain a rejection because it never enumerated them, and produces different answers on each rehearsal. All demo-killers. The architecture makes these structurally impossible rather than merely unlikely.

---

## 3. Scope

**In:** one page · one textarea · one logistics radio · up to two result cards · honest empty state · six-row CSV · offline fallback.

**Out:** database, auth, maps/distance, image upload, embeddings/RAG, scraping real nonprofits, deployment, multi-user. `localhost:5050` is the target.

**Why no RAG:** six rows fit in memory. Retrieval would add a vector store to solve a problem we don't have.

---

## 4. One-page design

Single column, mobile-first, three stacked zones. No nav, no routing.

```
┌──────────────────────────────────────────────┐
│  Donation Matcher                            │
│  Tell us what you have. We'll find a home.   │
├──────────────────────────────────────────────┤
│  What do you want to donate?                 │
│  ┌────────────────────────────────────────┐  │
│  │ e.g. working mini-fridge, a bit scuffed│  │
│  └────────────────────────────────────────┘  │
│                                              │
│  How can you get it there?                   │
│  ( • ) I can drop it off   (   ) I need pickup│
│                                              │
│              [ Find a match ]                │
├──────────────────────────────────────────────┤
│  RESULTS (max 2 cards, or one empty state)   │
│                                              │
│  ┌────────────────────────────────────────┐  │
│  │ Second Home Furniture Bank   Best match│  │
│  │ Why: accepts working appliances and    │  │
│  │ small fridges; you need pickup and     │  │
│  │ they pick up in-city on Tue/Thu.       │  │
│  │ How: call 555-0142, 2+ days ahead.     │  │
│  │ 118 Mill St · Tue–Sat 9–4              │  │
│  └────────────────────────────────────────┘  │
└──────────────────────────────────────────────┘
```

**Why logistics is a radio button:** "need pickup" is the most common reason a match fails. It must be a hard filter the human controls, never something the model infers.

**Three UI states only:** results (≤2 cards) · empty state · error. No third result state.

**Empty state** (the important one):

> **No match for a stained mattress.** Furniture Bank takes furniture but excludes mattresses for hygiene reasons. Nothing in our list accepts soiled bedding.

Cheap to build, because the matcher already knows *why* each row was rejected.

---

## 5. CSV schema — `orgs.csv`

One flat file, six rows. Semicolon-separated lists inside cells (commas remain the delimiter; Python's `csv` module handles quoting).

| Column | Example | Used by |
|---|---|---|
| `org_id` | `second_home` | key |
| `name` | `Second Home Furniture Bank` | display |
| `accepts` | `furniture;appliances;housewares` | **hard filter + score** |
| `excludes` | `mattresses;car_seats;paint;chemicals;hazardous` | **hard filter** |
| `requires_working` | `yes` | condition check |
| `condition_note` | `Clean, no tears, all parts included` | explanation |
| `pickup` | `yes` | **hard filter** |
| `dropoff` | `yes` | **hard filter** |
| `pickup_note` | `In-city only, Tue/Thu, book 2 days ahead` | explanation |
| `dropoff_note` | `Loading dock, Tue–Sat 9–4` | explanation |
| `address` | `118 Mill St` | explanation |
| `contact` | `555-0142` | explanation |
| `process` | `Call to book; leave at dock, staff will help` | explanation |

`requires_working` is a boolean, not prose — "must be in working order" as free text can't be checked.

### Fixed taxonomy (11 values)

`furniture` · `appliances` · `clothing` · `books_media` · `electronics` · `housewares` · `bedding` · `food` · `pet_supplies` · `baby_gear` · `mattresses`

The model maps into this list and may answer `unknown`. It may never invent a value. Defined once in `taxonomy.py`, imported everywhere — no duplicated lists.

### The six sample organizations

Chosen so the demo cases actually exercise the logic.

| # | Org | Accepts | Logistics | Notes |
|---|---|---|---|---|
| 1 | **Harbor Light Thrift** | clothing, housewares, books_media, appliances | drop-off only | excludes mattresses |
| 2 | **Second Home Furniture Bank** | furniture, appliances | pickup **and** drop-off | excludes mattresses, car_seats; `requires_working` |
| 3 | **ReNew Electronics** | electronics | drop-off only | CRT fee |
| 4 | **Community Food Pantry** | food | drop-off only | shelf-stable only |
| 5 | **Paws & Care Shelter** | pet_supplies, bedding | drop-off only | |
| 6 | **Bridgeport School Collective** | books_media, housewares | drop-off; pickup for 5+ boxes | |

**Deliberate tension:** Harbor Light accepts small appliances but is drop-off only, so a mini-fridge needing pickup correctly falls through to Second Home. That's the hard filter earning its keep in the demo.

---

## 6. Configuration (no hardcoded keys)

Nothing about the provider is baked into code. `config.py` reads from environment / `.env`, and the app runs with **any** OpenAI-compatible endpoint by swapping values.

```bash
# .env  (gitignored — never commit)
LLM_API_KEY=            # empty → app runs in fallback-only mode
LLM_MODEL=              # e.g. llama-3.3-70b-versatile, gemini-2.0-flash, a free OpenRouter model
LLM_BASE_URL=           # e.g. https://api.groq.com/openai/v1
LLM_TIMEOUT=12          # seconds
```

```bash
# .env.example  (committed — documents the shape, holds no secrets)
LLM_API_KEY=
LLM_MODEL=
LLM_BASE_URL=
LLM_TIMEOUT=12
```

**Why one OpenAI-compatible client instead of per-provider SDKs:** Groq, OpenRouter, and Gemini's compatibility endpoint all speak the same chat-completions shape. Switching providers becomes an env edit, not a code change, and we avoid installing three SDKs for a 3-hour build. No key, model, or URL appears anywhere outside `.env`.

**Behavior with no key:** boot prints `LLM disabled — keyword fallback only`, and every request uses the synonym map. This is a supported mode, not an error state.

---

## 7. AI layer

**Input:** free text. The logistics radio is *not* sent to the model as a question.
**Output:** strict JSON, temperature 0, JSON mode on.

```json
{
  "item": "mini-fridge",
  "category": "appliances",
  "condition": "working",
  "keywords": ["fridge", "mini", "compact", "dorm"],
  "quantity": 1
}
```

**Prompt rules**

- `category` ∈ taxonomy, else `"unknown"`.
- `condition` ∈ `working | broken | unknown`; "a bit scuffed but runs" → `working`.
- Two few-shot examples, one of them messy real-world phrasing.
- ~200 tokens of instructions, no more. Short prompts behave better at this size.

**Validate before use:** unknown category → keyword fallback · missing condition → `unknown` · invalid condition or missing `item` → reject the whole response and fall back. **Reject, never repair.**

**Provider quirks we handle for real:** fenced JSON (```` ```json ````) is unwrapped before parsing, and an HTTP `400` to `response_format` is retried once without it. Both are ordinary behaviour on free tiers, not hypotheticals.

**Enrichment, not repair:** the keyword path's tokens are merged into the model's `keywords`, so the exclusion check always sees the donor's own words even if the model returns a thin list. It never overrides the model's `category` or `condition`.

**Fallback path:** a ~15-entry synonym map — `fridge/freezer → appliances`, `couch/sofa/table → furniture`, `coat/jacket/shoes → clothing`. On API error, timeout, junk JSON, or no key, use it silently. Live demos die on Wi-Fi; this is the insurance.

**Explanations:** templates from CSV fields first. If time remains, the model may *reword* a sentence built from the already-chosen row, with instructions to add no new facts. Optional and cuttable.

---

## 8. Matching logic

```
1. Parse text → {category, condition, keywords}
2. HARD FILTER (no scoring, just drop rows):
     - if user needs pickup  → keep only pickup == yes
     - if user can drop off  → keep only dropoff == yes
     - drop rows where category ∈ excludes
     - drop rows where excludes ∩ (item + keywords) ≠ ∅      ← hardening
     - drop rows where category ∉ accepts
     - if requires_working == yes and condition == broken → drop
3. SCORE survivors:
     +3 primary category accepted
     +1 condition known and compatible
   Tie-break: fewer categories accepted (more specialised), then org_id.
4. Sort desc, take top 2.
5. If zero survivors → build "closest miss" message from the first rejection reason.
```

Step 2 is pure set logic — fully unit-testable, and all three demo cases can be verified in ten minutes. Every rejection carries a reason enum, which is what makes the empty state specific instead of vague.

---

## 9. Functional architecture (end to end)

What happens to a request, as a pipeline of transformations. Each arrow is a data contract; each box is one job.

```
┌────────────────────────────────────────────────────────────────────┐
│ DONOR                                                              │
│  "working mini-fridge, clean but scuffed — need someone to grab it"│
│  logistics: [ ] drop-off   [x] need pickup                        │
└───────────────────────────────┬────────────────────────────────────┘
                                │ (1) raw text + explicit logistics
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│ STAGE 1 · CAPTURE                                     [UI]         │
│  one textarea · one radio group · one submit button                │
│  logistics is chosen by the human, never inferred                  │
└───────────────────────────────┬────────────────────────────────────┘
                                │ (2) DonationRequest
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│ STAGE 2 · INTERPRET                              [AI + fallback]   │
│  free text → structured intent, constrained to a fixed taxonomy    │
│                                                                    │
│   ┌──────────────┐   timeout / error /    ┌─────────────────────┐  │
│   │ LLM extract  │──invalid JSON /───────►│ synonym fallback    │  │
│   │ (temp 0,     │   unknown category     │ fridge→appliances   │  │
│   │  JSON mode)  │                        │ couch →furniture    │  │
│   └──────┬───────┘                        └──────────┬──────────┘  │
│          └──────────────┬────────────────────────────┘             │
│                         ▼                                          │
│              schema validation (reject, don't repair)              │
└───────────────────────────────┬────────────────────────────────────┘
                                │ (3) Intent
                                ▼
┌────────────────────────────────────────────────────────────────────┐
│ STAGE 3 · FILTER                                   [deterministic] │
│  no AI, no scoring — pure set logic over the six rows              │
│                                                                    │
│   logistics ok?  ∧  category ∈ accepts?  ∧  category ∉ excludes?   │
│   ∧  (requires_working = no  ∨  condition ≠ broken)?               │
│                                                                    │
│  emits BOTH survivors and rejections-with-reasons                  │
└───────────────────────────────┬────────────────────────────────────┘
                                │ (4) survivors[], rejections[]
                                ▼
                        ┌───────────────┐
                        │ survivors = 0 │
                        └───┬───────┬───┘
                       yes  │       │  no
                            ▼       ▼
        ┌───────────────────────┐  ┌──────────────────────────────────┐
        │ STAGE 5b · EXPLAIN    │  │ STAGE 4 · RANK                   │
        │ ABSENCE               │  │  +3 category · +2 keyword · +1   │
        │ name the closest miss │  │  sort desc, slice top 2          │
        │ + why it failed       │  └──────────────┬───────────────────┘
        └───────────┬───────────┘                 │ (5) matches[≤2]
                    │                             ▼
                    │            ┌──────────────────────────────────┐
                    │            │ STAGE 5a · EXPLAIN PRESENCE      │
                    │            │  template filled ONLY from the   │
                    │            │  matched CSV row's own fields    │
                    │            └──────────────┬───────────────────┘
                    │                           │ (6) MatchCard[]
                    └─────────────┬─────────────┘
                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│ STAGE 6 · RENDER                                                   │
│  ≤2 cards, or one honest empty state. No third state.              │
└────────────────────────────────────────────────────────────────────┘
```

**Load-bearing property:** stages 3–6 are pure functions of `Intent × orgs.csv`. The entire app runs with stage 2 replaced by a hardcoded dict.

### Data contracts at each boundary

| # | Payload | Shape | Produced by | Consumed by |
|---|---|---|---|---|
| 1 | `DonationRequest` | `{ text: str, logistics: "pickup" \| "dropoff" }` | UI | Interpreter |
| 2 | `Intent` | `{ item, category, condition, keywords[], quantity, source }` | Interpreter | Matcher |
| 3 | `survivors[]` | org row + `score` | Matcher | Ranker |
| 4 | `rejections[]` | org row + `reason` enum | Matcher | Empty-state builder |
| 5 | `matches[≤2]` | org row + `score` | Ranker | Explainer |
| 6 | `MatchCard` | `{ name, badge, why[], how[], address, contact }` | Explainer | UI |

`category` is always one of the ten enum values. Anything else is a validation failure, not a new category.

---

## 10. Services architecture (end to end)

Six logical services, **one process, one port**. The boundaries are real; the deployment is not distributed.

```
┌──────────────────────────────────────────────────────────────────────┐
│ BROWSER                                            (untrusted)       │
│                                                                      │
│   index.html · style.css · app.js                                    │
│   ─ renders form + results      ─ owns zero business logic           │
│   ─ no API key, no CSV, no taxonomy                                  │
└──────────────────────────────┬───────────────────────────────────────┘
                               │  GET  /            → page
                               │  POST /match       → MatchCard[]
                               │  (JSON over HTTP, localhost)
┌──────────────────────────────▼───────────────────────────────────────┐
│ FLASK PROCESS · :5050                              (trust boundary)   │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ S1 · ROUTER / API GATEWAY                                      │  │
│  │   validates request shape · maps errors → HTTP codes           │  │
│  │   only component that knows HTTP exists                        │  │
│  └───────────┬────────────────────────────────┬───────────────────┘  │
│              │                                │                      │
│              ▼                                ▼                      │
│  ┌───────────────────────┐        ┌──────────────────────────────┐   │
│  │ S2 · INTERPRETER      │        │ S3 · CATALOG                 │   │
│  │  owns: language →     │        │  owns: orgs.csv              │   │
│  │        structured     │        │  load once at boot           │   │
│  │        intent         │        │  validate 6 rows, fail loud  │   │
│  │  + taxonomy enum      │        │  read-only                   │   │
│  │  + synonym fallback   │        │                              │   │
│  └───────────┬───────────┘        └──────────────┬───────────────┘   │
│              │ Intent                            │ Org[]             │
│              └──────────────┬────────────────────┘                   │
│                             ▼                                        │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ S4 · MATCHER              (pure, no I/O, unit-testable)        │  │
│  │   hard filter → rejections with reasons → score → top 2        │  │
│  └───────────┬────────────────────────────────────────────────────┘  │
│              │ matches[] + rejections[]                             │
│              ▼                                                       │
│  ┌────────────────────────────────────────────────────────────────┐  │
│  │ S5 · EXPLAINER            (pure, template-driven)              │  │
│  │   presence: fill from matched row fields only                  │  │
│  │   absence:  name closest miss + its rejection reason           │  │
│  └───────────┬────────────────────────────────────────────────────┘  │
│              │ MatchCard[]                                           │
└──────────────┼───────────────────────────────────────────────────────┘
               │
               │ HTTPS · JSON-mode completion (S2 only, outbound)
               ▼
┌──────────────────────────────────────────────────────────────────────┐
│ S6 · LLM PROVIDER (external, stateless, free tier)                   │
│   input: prompt + taxonomy enum + 2 few-shot examples                │
│   output: strict JSON, or an error the app must survive              │
│   holds no state, knows nothing about the six orgs                   │
└──────────────────────────────────────────────────────────────────────┘

                    ┌─────────────────────────┐
                    │ orgs.csv  (S3-owned)    │
                    │ 6 rows · read-only ·    │
                    │ versioned in the repo   │
                    └─────────────────────────┘
```

**Trust boundary is the Flask process.** The API key lives in `.env` server-side and never reaches the browser. That single constraint is why this isn't a static site.

**S6 is deliberately blind.** It never sees `orgs.csv`. It cannot name an organization, invent a pickup policy, or invent a category.

### Service interfaces

| Service | Interface | Owns | Depends on |
|---|---|---|---|
| S1 Router | `POST /match` → `200 {cards[]}`, `400`, `422` | HTTP semantics | S2, S4, S5 |
| S2 Interpreter | `interpret(text) -> Intent` | taxonomy mapping, fallback map | S6 (optional) |
| S3 Catalog | `load() -> Org[]`, `all() -> Org[]` | CSV parsing, row validation | — |
| S4 Matcher | `match(Intent, Org[]) -> (matches, rejections)` | filter + score rules | — |
| S5 Explainer | `explain(matches, rejections) -> MatchCard[]` | wording, empty state | — |
| S6 Provider | `complete(prompt) -> str` | transport only | — |

S2 is the only service with a network dependency, and the only one with a documented degraded mode. Everything else is deterministic and offline-capable.

### Request trace (mini-fridge, needs pickup)

1. **S1** receives `{text, logistics:"pickup"}`, validates both fields present.
2. **S2** calls S6 → `{item:"mini-fridge", category:"appliances", condition:"working", …}` → validates category against the enum.
3. **S3** already holds 6 rows in memory from boot.
4. **S4** filters: Harbor Light drops (accepts appliances, but `dropoff` only); ReNew, Pantry, Paws, Bridgeport drop (category not accepted); **Second Home survives** (pickup yes, accepts appliances, working ok).
5. **S4** scores and slices → 1 match.
6. **S5** fills: accepts working appliances + `pickup_note` + `process` + `address`.
7. **S1** returns `200 {cards:[…]}`.
8. **Browser** renders one card.

If step 2 fails, **S2** returns the synonym-map `Intent` and the trace continues identically from step 3.

### Failure map

| Failure | Blast radius | Behavior |
|---|---|---|
| LLM timeout / 429 / 5xx | S2 only | synonym fallback, no user-visible error |
| Malformed or off-taxonomy JSON | S2 only | reject response → fallback |
| CSV row missing a required column | boot | refuse to start, name the row and column |
| Zero survivors | S4 | valid path → empty state, not an error |
| Key missing from `.env` | boot | warn, run in fallback-only mode |

### Deployment view

```
open-source/
├── app.py            # S1 router + boot
├── config.py         # env loading, no secrets in code
├── taxonomy.py       # the 11 categories, single source of truth
├── interpreter.py    # S2 + S6 client
├── catalog.py        # S3
├── matcher.py        # S4   ← pure, has tests
├── explainer.py      # S5
├── orgs.csv          # data
├── templates/index.html
├── static/app.js
├── static/style.css
├── tests/            # 5 plain-Python suites, no pytest needed
├── .env              # secrets (gitignored)
├── .env.example      # committed template
└── requirements.txt
```

One process, `python app.py`, one port. Four of the six services are single files with no I/O — which is what makes the 2–3 hour estimate hold.

### Why these are services, not microservices

The boundaries exist so each file has one job and can be read in isolation. Separate processes would add ports, CORS, orchestration, and health checks for an app with six rows of data and one user. Draw the boundaries, keep the single process.

**Stage → service mapping:** stages 1/6 → S1 + browser · stage 2 → S2 + S6 · stages 3/4 → S4 · stages 5a/5b → S5 · `orgs.csv` → S3. Every stage has exactly one owner.

---

## 11. Demo cases

| # | Input | Expect | What it proves |
|---|---|---|---|
| 1 | "Working mini-fridge, clean but scuffed. I need someone to pick it up." | **Second Home Furniture Bank**, 1 result. Explains: accepts working appliances, pickup Tue/Thu, book 2 days ahead. | Category mapping, `requires_working`, and pickup as a hard filter (Harbor Light accepts fridges but is drop-off only). |
| 2 | "Two bags of winter coats and some paperback novels. I can drop them off." | **Harbor Light Thrift**, possibly a second result. | Multi-item text, drop-off path, synonyms (`coats → clothing`, `novels → books_media`). |
| 3 | "Stained king mattress, springs are shot." | **No match**, naming the three orgs that exclude mattresses, plus "nothing on our list takes mattresses". | Exclusion list, condition handling, useful empty state. |

**Stretch (only if there's time left):** "5 boxes of schoolbooks, need pickup" → Bridgeport, exercising the bulk-pickup nuance.

---

## 12. Risks

| Risk | Mitigation |
|---|---|
| API quota or dead Wi-Fi mid-demo | Keyword fallback; rehearse once offline |
| Model invents a category | Enum + server-side validation; reject and fall back |
| Commas inside CSV fields | Semicolons within cells; `csv` module; never `split(",")` |
| Styling overrun | Matcher + UI work before any AI is written |
| Scope creep toward real data | The six fictional orgs are the spec |
| AI leaks a decision | Stub test in the test suite must pass |

---

## 13. Decisions log

| # | Decision | Rationale | Reversible? |
|---|---|---|---|
| D1 | AI interprets, code matches | Prevents hallucinated orgs, keeps demo deterministic | No — core |
| D2 | Logistics is a UI radio, not inferred | Most common failure cause; human must control it | No |
| D3 | Fixed 11-value taxonomy | Kills most hallucination with one rule | Yes, but keep it coarse |
| D4 | Flat CSV, semicolons in cells | No DB, no schema migration, no ORM | Yes |
| D5 | Flask single process | API key must stay server-side; static site can't hide it | Yes (any small server) |
| D6 | Template explanations first | Every claim traces to a CSV field | AI rewording optional |
| D7 | Hosted free-tier LLM, not local | Saves ~30 min setup, avoids laptop-spec risk | Yes |
| D8 | `excludes` matched against item + keywords too | Closes the misclassification hole | No |
| D9 | Logical services, one process | One job per file, readable in isolation | Yes |
| D10 | Single laptop, strictly sequential build | No merge overhead; one person driving | Yes |
| D11 | One OpenAI-compatible client, provider via env | Key/model/URL never hardcoded; switching is an env edit. Validated in practice: Groq retired the model this was written against mid-build, and the fix was one line in `.env` — no code touched. | Yes |
| D12 | `excludes` is a free token list, not validated against the taxonomy | It's matched against item text + keywords (D8), so tokens like `car_seats` and `hazardous` are useful rejections that no donor would type as a category. `accepts` *is* validated, so CSV typos still fail loudly. | Yes |
| D13 | App runs on port 5050 | macOS AirPlay Receiver binds 5000 and returns 403 for non-AirPlay requests, which looks like an application bug | Yes |
| D14 | No numeric fit score in the UI | "92% fit" is invented precision; ranking is internal, and the user gets `Best match` / `Also accepts this` only when there are two results | Yes |
| D15 | Scoring is category + condition only | The planned "+2 keyword overlap" could never fire with a fixed taxonomy — it looked for `books_media` in donor prose. Shipping an unmeasurable rule is worse than a smaller honest one. Tie-break is "more specialised org first", then `org_id`. | Yes |
| D16 | Keyword tokens are merged into the model's keywords | The exclusion check (D8) depends on the donor's words being present. If the model returns a thin keyword list, the haystack shrinks and a mattress could slip past an exclusion. Merging is enrichment; it never overrides the model's category or condition. | No |
| D17 | Retry once without `response_format` on HTTP 400 | Free-tier endpoints vary in JSON-mode support. Losing the whole AI path to a compatibility quirk is worse than one extra request. | Yes |
| D18 | `Intent.source` is surfaced in the UI | The footer can say "AI" while a specific request silently used the fallback. Showing `via AI` / `via keywords` per result keeps the demo honest. | Yes |
| D19 | Hazardous tokens (`paint`, `chemicals`) live in every org's `excludes` | A live probe matched half-used paint cans to a thrift store. Fixing it in the data keeps every claim traceable to a CSV field (D6) rather than adding a code-level special case. When every org excludes a token, the empty state says "None of our organizations accept paint" instead of listing six names. | Yes |
| D20 | The prompt forbids arrays and picks the first item | A real model returned a JSON array for "coats and novels". The contract is one item per request, so the prompt now says so explicitly and includes a two-item example. The array was rejected and fell back — proof the validation works, but the AI path should still succeed. | Yes |

---

_Last updated: 2026-11-28 · changes here should be rare; day-to-day churn belongs in the build log_
