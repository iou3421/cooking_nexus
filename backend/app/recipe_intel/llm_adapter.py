"""Step 2 of discovery: ask a LOCAL Ollama model for a one-line reason per recipe.

Rules this file enforces (from the SDD, sections 4.4, 6.5 and 7):
  * The model only receives recipe titles, ingredient names and the chosen
    filters. Never emails, passwords, cookies, ids of users, or other private data.
  * The model does not choose or order recipes. It only explains recipes the
    backend already picked.
  * Anything the model returns is validated. A recipe id that was not in the
    list we sent is thrown away (grounding check).
  * If the model is off, slow, down, or returns junk, explain() returns no
    reasons and the app still shows the normal ranked results.
"""
import json
import logging
import re
import urllib.error
import urllib.request
from urllib.parse import urlparse

from app import config

log = logging.getLogger(__name__)

MAX_REASON_CHARS = 140
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

# Ollama enforces this shape, so the model can only answer in it.
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "explanations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"recipe_id": {"type": "integer"}, "reason": {"type": "string"}},
                "required": ["recipe_id", "reason"],
            },
        }
    },
    "required": ["explanations"],
}


def is_local_url(url: str) -> bool:
    """The SDD says the model service must be localhost-only."""
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


def build_prompt(candidates: list[dict], filters: list[str]) -> str:
    """candidates: [{"id": 1, "title": "...", "have": [...], "missing": [...]}]"""
    lines = []
    for c in candidates:
        have = ", ".join(c["have"]) or "nothing"
        missing = ", ".join(c["missing"]) or "nothing"
        lines.append(f'{c["id"]} | {c["title"]} | have: {have} | missing: {missing}')
    chosen = ", ".join(filters) if filters else "none"
    return (
        "You write short explanations for recipe suggestions. The recipes are already chosen and ranked; "
        "do not change them.\n"
        "For EACH recipe below, write one reason of at most 14 words that says what the cook already has "
        "and what is missing. Use only the ingredients listed. Do not invent ingredients, steps or recipes.\n"
        'Reply with one JSON object only: {"explanations": [{"recipe_id": <number>, "reason": "<text>"}]}\n'
        f"Filters the cook chose: {chosen}\n"
        "Recipes:\n" + "\n".join(lines)
    )


def parse_reasons(raw_text: str, allowed_ids: set[int]) -> dict[int, str]:
    """Turn the model's text into {recipe_id: reason}. Drops anything that is not valid or not grounded."""
    try:
        data = json.loads(raw_text)
        items = data["explanations"]
    except (ValueError, KeyError, TypeError):
        return {}
    reasons: dict[int, str] = {}
    if not isinstance(items, list):
        return {}
    for item in items:
        if not isinstance(item, dict):
            continue
        recipe_id, reason = item.get("recipe_id"), item.get("reason")
        if isinstance(recipe_id, bool) or not isinstance(recipe_id, int):
            continue
        if recipe_id not in allowed_ids:      # grounding check: not a recipe we sent
            continue
        if not isinstance(reason, str):
            continue
        reason = re.sub(r"\s+", " ", reason).strip()[:MAX_REASON_CHARS]
        if reason and recipe_id not in reasons:
            reasons[recipe_id] = reason
    return reasons


def _call_ollama(prompt: str, count: int) -> str:
    """Send one request to the local Ollama server and return the model's text. Raises on any failure."""
    body = {
        "model": config.LLM_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "format": RESPONSE_SCHEMA,
        "keep_alive": config.LLM_KEEP_ALIVE,
        "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 45 * count + 40},
    }
    request = urllib.request.Request(
        f"{config.LLM_URL}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=config.LLM_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))["message"]["content"]


def explain(candidates: list[dict], filters: list[str]) -> tuple[dict[int, str], str]:
    """Returns (reasons, status). status is one of:
    off          LLM_ENABLED is false
    skipped      nothing to explain
    ok           every candidate got a reason
    partial      some candidates got a reason
    invalid      the model answered but nothing usable
    unavailable  the model could not be reached, timed out, or errored
    """
    if not config.LLM_ENABLED:
        return {}, "off"
    if not candidates:
        return {}, "skipped"
    if not is_local_url(config.LLM_URL):
        log.warning("LLM_URL must point at localhost; ignoring the model.")
        return {}, "unavailable"
    try:
        raw = _call_ollama(build_prompt(candidates, filters), len(candidates))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, TypeError) as error:
        log.warning("Local model unavailable: %s", error)
        return {}, "unavailable"
    reasons = parse_reasons(raw, {c["id"] for c in candidates})
    if not reasons:
        return {}, "invalid"
    return reasons, "ok" if len(reasons) == len(candidates) else "partial"
