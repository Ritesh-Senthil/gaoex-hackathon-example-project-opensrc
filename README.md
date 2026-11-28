# Donation Matcher

Tell us what you want to donate and how you can get it there. We'll find up to two local organizations that accept it — or tell you honestly that nobody does.

Built for a 2–3 hour student hackathon using free/open-source tools only.

## Docs

**[DESIGN.md](DESIGN.md)** — architecture, CSV schema, matching rules, AI layer, both diagrams, and the decisions log. This is the document to read if you want to understand *why* the app is built this way.

**Status:** build complete and validated live. Five test suites green. All three demo cases verified with the AI on and off, including against a real Groq endpoint (`openai/gpt-oss-120b`).

## How it works, in one line

The AI turns your sentence into a small JSON object; plain Python decides which organizations qualify. The model never sees the organization list, so it cannot invent one.

## Stack

Python · Flask · one CSV of six sample organizations · optional free-tier LLM, with a keyword fallback so the app works with no key and no network.

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py          # → http://localhost:5050
```

Works with no configuration. Every result is labelled `via keywords` until you add a key.

> Port **5050**, not 5000 — macOS AirPlay owns 5000 and answers with `403`, which looks like an app bug.

## Test

```bash
python tests/run_all.py
```

Five plain-Python suites, no pytest dependency: data invariants, catalog + page, interpreter + matcher + API, LLM path + fallback, polish + stub + offline.

## Enable the AI interpreter

```bash
cp .env.example .env
```

Then fill in `LLM_API_KEY`, `LLM_MODEL`, and `LLM_BASE_URL`. Any OpenAI-compatible endpoint works — Groq, OpenRouter, and Gemini's compatibility endpoint all do. This build was validated on Groq with `openai/gpt-oss-120b`; `.env.example` ships that model and URL, so only the key needs filling in. The footer switches to `interpreter: AI` and results are labelled `via AI`.

> Model names change. If calls start failing with a `404`, list what your provider offers (`GET $LLM_BASE_URL/models`) and update `LLM_MODEL` — no code change needed.

No key, a dead network, a rate limit, or a malformed model response all degrade to the keyword path silently. The app never shows an error for it.

## Demo cases

| Say this | Get |
|---|---|
| Working mini-fridge, clean but scuffed. I need someone to pick it up. | Second Home Furniture Bank — pickup Tue/Thu |
| Two bags of winter coats and some paperback novels. I can drop them off. | Harbor Light Thrift |
| Stained king mattress, springs are shot. | No match, naming the three orgs that exclude mattresses |

There are matching "Try" chips under the form, so you can click through all three without typing.

## Known limits

- **One item type per request.** "Two couches and a mattress" collapses to the first recognised item. Mixed loads are out of scope.
- **Six fictional organizations.** The data is shaped to exercise the rules, not to be accurate to any real charity.
- **No persistence.** Nothing is stored between requests.
