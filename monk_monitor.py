#!/usr/bin/env python3
"""
Monk (Kyoto) reservation monitor — ntfy.sh edition.

Checks every date × seat-category for 4-adult availability on TableCheck and
sends exactly one ntfy.sh push notification per run:
  • LOUD  (priority urgent) if any slot is open
  • QUIET (priority min)    if nothing is available

Usage:
    python3 monk_monitor.py
"""

import json
import subprocess
import time
from datetime import datetime

# ── config ────────────────────────────────────────────────────────────────────
DATES = ["2026-05-26", "2026-05-27", "2026-05-28", "2026-05-29"]
CATEGORIES = {
    "1F Counter":     "62566a5d276006002a17ffa9",
    "1F Table":       "62566aeaead78e71d0799457",
    "2F Share Table": "62566a62096e37000f9ee816",
}
NUM_ADULTS    = 4
NTFY_TOPIC    = "https://ntfy.sh/check-monk-reservation"
BOOK_URL      = "https://www.tablecheck.com/en/shops/monk/reserve"
DELAY_BETWEEN = 3   # seconds between requests to avoid rate-limiting
MAX_RETRIES   = 3
# ─────────────────────────────────────────────────────────────────────────────


def fetch(date: str, cat_id: str) -> str:
    url = (
        f"https://www.tablecheck.com/en/shops/monk/available"
        f"?reservation[start_date]={date}"
        f"&reservation[num_people_adult]={NUM_ADULTS}"
        f"&reservation[service_category]={cat_id}"
    )
    cmd = [
        "curl", "-s", "-g", url,
        "-H", "X-Requested-With: XMLHttpRequest",
        "-H", "Accept: application/json",
    ]
    for attempt in range(1, MAX_RETRIES + 1):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        body = result.stdout.strip()
        if body and not body.startswith("<"):
            return body          # got JSON
        if attempt < MAX_RETRIES:
            time.sleep(DELAY_BETWEEN * attempt)   # back-off: 3s, 6s
    return body  # return whatever we got after retries


def is_available(raw: str) -> bool:
    """True only if data is NOT null — i.e., a slot is actually open."""
    try:
        parsed = json.loads(raw)
        return isinstance(parsed, dict) and parsed.get("data") is not None
    except Exception:
        return False


def send_ntfy(title: str, priority: str, tags: str, body: str) -> None:
    subprocess.run(
        [
            "curl", "-s",
            "-H", f"Title: {title}",
            "-H", f"Priority: {priority}",
            "-H", f"Tags: {tags}",
            "-d", body,
            NTFY_TOPIC,
        ],
        capture_output=True,
    )


def main():
    run_time = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    print(f"[{run_time}] Starting Monk monitor — {len(DATES) * len(CATEGORIES)} checks")

    available_slots = []
    results_log = []

    for date in DATES:
        for cat_name, cat_id in CATEGORIES.items():
            print(f"  Checking {date} | {cat_name} … ", end="", flush=True)
            raw = fetch(date, cat_id)
            slot_open = is_available(raw)
            status = "AVAILABLE" if slot_open else "no opening"
            print(status, f"  [{raw[:60]}]")
            results_log.append((date, cat_name, status, raw))
            if slot_open:
                available_slots.append((date, cat_name, raw))
            time.sleep(DELAY_BETWEEN)

    print()
    if available_slots:
        detail = "; ".join(
            f"{date} {cat}" for date, cat, _ in available_slots
        )
        send_ntfy(
            title="🍽️ MONK SLOT OPEN",
            priority="urgent",
            tags="fork_and_knife",
            body=f"Open: {detail}. Book: {BOOK_URL}",
        )
        print(f"LOUD alert sent — {len(available_slots)} slot(s) found.")
    else:
        send_ntfy(
            title="Monk check — nothing yet",
            priority="min",
            tags="hourglass",
            body=(
                f"Checked 5/26–5/29 (4 ppl), all categories: no openings. "
                f"Monitor is running. ({run_time})"
            ),
        )
        print("Quiet heartbeat sent — no openings.")


if __name__ == "__main__":
    main()
