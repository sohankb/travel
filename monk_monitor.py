#!/usr/bin/env python3
"""
Monk (Kyoto) reservation monitor — ntfy.sh edition.

Checks all date × seat-category combinations on TableCheck and sends
exactly one phone notification via ntfy.sh:
  - LOUD  (urgent priority) if any slot is available
  - QUIET (min priority)    heartbeat if nothing is open

Usage:
    python3 monk_monitor.py

Run on a schedule (e.g. every 15 min via cron):
    */15 * * * * cd /path/to/repo && python3 monk_monitor.py >> monk_monitor.log 2>&1
"""

import json
import subprocess
import sys
from datetime import datetime

# ── config ────────────────────────────────────────────────────────────────────
BASE_URL   = "https://www.tablecheck.com/en/shops/monk/available"
NTFY_TOPIC = "https://ntfy.sh/check-monk-reservation"
BOOK_URL   = "https://www.tablecheck.com/en/shops/monk/reserve"

DATES = [
    "2026-05-26",  # Tue
    "2026-05-27",  # Wed
    "2026-05-28",  # Thu
    "2026-05-29",  # Fri
]

CATEGORIES = {
    "1F Counter":     "62566a5d276006002a17ffa9",
    "1F Table":       "62566aeaead78e71d0799457",
    "2F Share Table": "62566a62096e37000f9ee816",
}

NUM_ADULTS = 4
# ─────────────────────────────────────────────────────────────────────────────


def fetch(date: str, cat_id: str) -> dict:
    url = (
        f"{BASE_URL}"
        f"?reservation[start_date]={date}"
        f"&reservation[num_people_adult]={NUM_ADULTS}"
        f"&reservation[service_category]={cat_id}"
    )
    result = subprocess.run(
        [
            "curl", "-s", "-g", url,
            "-H", "X-Requested-With: XMLHttpRequest",
            "-H", "Accept: application/json",
        ],
        capture_output=True, text=True, timeout=20,
    )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"_raw": result.stdout, "status": "_parse_error", "data": None}


def is_available(response: dict) -> bool:
    """
    {"status":"closed","data":null}   → closed day          → not available
    {"status":"failure","data":null}  → open day, no slots  → not available
    anything where data is NOT null   → AVAILABLE
    """
    return response.get("data") is not None


def describe_slot(date: str, cat_name: str, response: dict) -> str:
    data = response.get("data")
    if isinstance(data, list):
        times = ", ".join(
            s.get("start_at", "") or s.get("time", "") or str(s)
            for s in data[:5]
        )
        return f"{date} {cat_name}: {times}" if times else f"{date} {cat_name}"
    return f"{date} {cat_name}: {json.dumps(data)[:120]}"


def ntfy_send(title: str, body: str, priority: str, tags: str) -> None:
    subprocess.run(
        [
            "curl", "-s",
            "-H", f"Title: {title}",
            "-H", f"Priority: {priority}",
            "-H", f"Tags: {tags}",
            "-d", body,
            NTFY_TOPIC,
        ],
        capture_output=True, text=True, timeout=20,
    )


def main() -> None:
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
    print(f"[{now}] Checking {len(DATES) * len(CATEGORIES)} combinations …")

    available_slots: list[str] = []

    for date in DATES:
        for cat_name, cat_id in CATEGORIES.items():
            print(f"  {date} | {cat_name} … ", end="", flush=True)
            resp = fetch(date, cat_id)
            if is_available(resp):
                slot = describe_slot(date, cat_name, resp)
                available_slots.append(slot)
                print(f"AVAILABLE  ← {resp}")
            else:
                print(resp.get("status", "?"))

    if available_slots:
        slots_text = "; ".join(available_slots)
        body = f"Open: {slots_text}. Book: {BOOK_URL}"
        ntfy_send(
            title="🍽️ MONK SLOT OPEN",
            body=body,
            priority="urgent",
            tags="fork_and_knife",
        )
        print(f"\n*** AVAILABLE — loud notification sent ***")
        print(f"    {slots_text}")
    else:
        ntfy_send(
            title="Monk check — nothing yet",
            body="Checked 5/26–5/29 (4 ppl), all categories: no openings. Monitor is running.",
            priority="min",
            tags="hourglass",
        )
        print("\nNo openings — quiet heartbeat sent.")


if __name__ == "__main__":
    main()
