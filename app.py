"""Donation Matcher — Flask entry point (S1 · Router).

Only this file knows HTTP exists. It validates the request, hands off to the
interpreter → matcher → explainer chain, and maps failures to status codes.
"""

from __future__ import annotations

import logging

import catalog
import config
import explainer
import interpreter
import matcher
from flask import Flask, jsonify, render_template, request

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

app = Flask(__name__)

# Boot: load and validate the catalog once. A bad CSV stops us here, with a
# message naming the row and column — not an empty page three clicks later.
ORGS = catalog.load()

print(f"[boot] catalog loaded: {len(ORGS)} organizations")
print(f"[boot] {config.describe()}")

MAX_TEXT = 1000


@app.get("/")
def index():
    return render_template(
        "index.html",
        org_count=len(ORGS),
        llm=config.llm_enabled(),
    )


@app.post("/match")
def match_endpoint():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text") or "").strip()
    logistics = payload.get("logistics")

    if not text:
        return jsonify({"error": "Tell us what you want to donate."}), 400
    if len(text) > MAX_TEXT:
        return jsonify(
            {"error": f"That is a lot of detail — please keep it under {MAX_TEXT} characters."}
        ), 400
    if logistics not in ("pickup", "dropoff"):
        return jsonify(
            {"error": "Choose whether you can drop it off or need pickup."}
        ), 400

    try:
        intent = interpreter.interpret(text)
        matches, rejections = matcher.match(ORGS, intent, logistics)
        result = explainer.explain(
            matches, rejections, intent.category, logistics, text
        )
    except Exception:
        app.logger.exception("match failed")
        return jsonify(
            {"error": "Something went wrong on our side. Please try again."}
        ), 500

    # Shown in the UI so the interpretation step is visible, not magic.
    result["interpreted"] = {
        "item": intent.item,
        "category": intent.category,
        "category_label": explainer.label(intent.category),
        "condition": intent.condition,
        "quantity": intent.quantity,
        "source": intent.source,
    }
    return jsonify(result)


if __name__ == "__main__":
    # Port 5050, not 5000: on macOS the AirPlay Receiver listens on 5000 and
    # answers non-AirPlay requests with 403, which looks like an app bug.
    app.run(debug=True, port=5050)
