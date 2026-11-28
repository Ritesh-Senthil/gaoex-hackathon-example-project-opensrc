// Renders whatever /match returns. No business logic lives here — the server
// already decided the matches and wrote the sentences.

const form = document.getElementById("donation-form");
const textarea = document.getElementById("item-text");
const results = document.getElementById("results");
const submit = document.getElementById("submit");

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

function renderUnderstood(info) {
  if (!info) return null;

  const row = el("p", "understood");
  row.append(el("span", "understood-label", "Understood as"));

  row.append(el("span", "chip", info.item));
  if (info.category && info.category !== "unknown") {
    row.append(el("span", "chip", info.category_label));
  }
  if (info.condition && info.condition !== "unknown") {
    row.append(el("span", "chip", info.condition));
  }
  if (info.quantity > 1) {
    row.append(el("span", "chip", "× " + info.quantity));
  }
  if (info.source) {
    row.append(
      el("span", "understood-source", "via " + (info.source === "llm" ? "AI" : "keywords"))
    );
  }
  return row;
}

function renderCards(data) {
  const wrap = el("div", "cards");

  data.cards.forEach((card) => {
    const article = el("article", "card");

    const head = el("div", "card-head");
    head.append(el("h2", "card-name", card.name));
    if (card.badge) head.append(el("span", "badge", card.badge));
    article.append(head);

    article.append(el("p", "section-label", "Why it fits"));
    const why = el("ul", "why");
    card.why.forEach((line) => why.append(el("li", null, line)));
    article.append(why);

    if (card.how && card.how.length) {
      article.append(el("p", "section-label", "How to donate"));
      const how = el("ul", "how");
      const lines = Array.isArray(card.how) ? card.how : [card.how];
      lines.forEach((line) => how.append(el("li", null, line)));
      article.append(how);
    }

    const meta = el("p", "meta");
    meta.append(el("span", null, card.address));
    meta.append(el("span", "dot", "·"));
    meta.append(el("span", null, card.contact));
    article.append(meta);

    wrap.append(article);
  });

  return wrap;
}

function renderEmpty(empty) {
  const box = el("div", "empty");
  box.append(el("h2", "empty-title", empty.title));
  if (empty.lines && empty.lines.length) {
    const list = el("ul", "empty-lines");
    empty.lines.forEach((line) => list.append(el("li", null, line)));
    box.append(list);
  }
  return box;
}

function renderError(message) {
  const box = el("div", "error");
  box.append(el("p", null, message));
  return box;
}

function show(node) {
  clear(results);
  results.append(node);
  results.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function setBusy(busy) {
  submit.disabled = busy;
  submit.textContent = busy ? "Finding…" : "Find a match";
}

async function onSubmit(event) {
  event.preventDefault();

  const text = textarea.value.trim();
  const logistics = form.querySelector('input[name="logistics"]:checked').value;

  if (!text) {
    show(renderError("Tell us what you want to donate."));
    textarea.focus();
    return;
  }

  setBusy(true);
  results.setAttribute("aria-busy", "true");

  try {
    const response = await fetch("/match", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text, logistics }),
    });

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || "Something went wrong. Please try again.");
    }

    const understood = renderUnderstood(data.interpreted);
    if (data.cards && data.cards.length) {
      clear(results);
      if (understood) results.append(understood);
      results.append(renderCards(data));
      results.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } else {
      clear(results);
      if (understood) results.append(understood);
      results.append(renderEmpty(data.empty || { title: "No match found.", lines: [] }));
      results.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  } catch (error) {
    show(renderError(error.message));
  } finally {
    setBusy(false);
    results.removeAttribute("aria-busy");
  }
}

form.addEventListener("submit", onSubmit);

document.querySelectorAll(".example").forEach((button) => {
  button.addEventListener("click", () => {
    textarea.value = button.dataset.text;
    const radio = form.querySelector(
      'input[name="logistics"][value="' + button.dataset.logistics + '"]'
    );
    if (radio) radio.checked = true;
    textarea.focus();
  });
});
