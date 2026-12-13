"""Ask a model to write the trip plan in its own words.

The model is handed the facts the trip builder already worked out — where the
guest goes, the dates, the days on the ground, the price, the deposit — and told
to put them into plain English. It is not asked to price anything: every figure
it may use is given to it, and its reply is read back before it is shown. If it
writes a number we did not give it, the page keeps our own wording instead.

Nothing here runs without a key, and nothing here blocks the page: a slow or
broken model leaves the plan exactly as the builder wrote it.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

BASE_URL = os.environ.get(
    "ARK_BASE_URL", "https://ark.ap-southeast.bytepluses.com/api/v3"
).rstrip("/")
MODEL = os.environ.get("ARK_MODEL", "seed-2-0-lite-260428")
KEY = os.environ.get("ARK_API_KEY", "").strip()
TIMEOUT = 20
MAX_WORDS = 220

SYSTEM = (
    "You write trip plans for XpressTours, a travel company in Nairobi, Kenya. "
    "You are given the facts of one trip. Write it up warmly and plainly for the "
    "guest, in British English, in 120 to 180 words. "
    "Use only the facts you are given. Never invent a price, a hotel name, a "
    "flight, a date, a discount, a phone number or a promise. If a fact is not in "
    "the list, leave it out. Do not change any figure, and do not add a figure of "
    "your own. Do not use bullet points or headings: write short paragraphs."
)


def enabled() -> bool:
    """True when a key is configured."""
    return bool(KEY)


def _facts(view: dict) -> str:
    chosen = view["chosen"]
    package = chosen["package"]
    lines = [
        f"Trip: {package.get('name', '')}",
        f"Region: {package.get('region', '')}",
        f"Length: {package.get('duration', '')}",
        f"Start date: {view['day'].strftime('%d %B %Y')}",
        f"Travellers: {view['adults']}",
        f"Guest's budget: {view['asked']:,.0f} KES",
        f"Price of the trip, all in: {chosen['total']:,.0f} KES",
        f"Per person: {chosen['per_person']:,.0f} KES",
        f"Deposit to confirm ({view['deposit_share']}%): {chosen['deposit']:,.0f} KES",
        f"Balance before travel: {chosen['balance']:,.0f} KES",
        "The day by day plan:",
    ]
    for day in view["itinerary"]:
        lines.append(f"  {day['label']} ({day['date'].strftime('%d %b')}): {day['title']} — {day['detail']}")
    if view.get("highlights"):
        lines.append("What the trip includes: " + "; ".join(view["highlights"]))
    return "\n".join(lines)


def _allowed_numbers(view: dict) -> set[str]:
    """Every figure the model is allowed to print, without commas."""
    chosen = view["chosen"]
    figures = {
        view["asked"],
        chosen["total"],
        chosen["per_person"],
        chosen["deposit"],
        chosen["balance"],
        view["adults"],
        chosen["nights"],
        view["deposit_share"],
    }
    out = set()
    for figure in figures:
        try:
            out.add(str(int(round(float(figure)))))
        except (TypeError, ValueError):
            continue
    return out


def _clean(text: str) -> str:
    text = re.sub(r"^[#*\s-]+", "", text.strip(), flags=re.MULTILINE)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    words = text.split()
    if len(words) > MAX_WORDS:
        text = " ".join(words[:MAX_WORDS]).rstrip(",;:") + "."
    return text.strip()


def _check(text: str, view: dict) -> str:
    """Drop the wording when it carries a figure we did not give it."""
    allowed = _allowed_numbers(view)
    for found in re.findall(r"\d[\d,]{2,}", text):
        bare = found.replace(",", "")
        if bare not in allowed:
            return ""
    return text


def write_plan(view: dict) -> str:
    """The plan in the model's own words, or "" when that is not possible."""
    if not (enabled() and view and view.get("chosen")):
        return ""
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": _facts(view)},
        ],
        "temperature": 0.6,
        "max_tokens": 600,
    }
    request = urllib.request.Request(
        BASE_URL + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8"))
        text = payload["choices"][0]["message"]["content"]
    except (urllib.error.URLError, urllib.error.HTTPError, KeyError, IndexError, ValueError, TimeoutError):
        return ""
    return _check(_clean(text or ""), view)
