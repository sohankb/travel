#!/usr/bin/env python3
"""
One-shot Monk reservation monitor.
Checks all date × seat-category combos via TableCheck and sends a phone
notification via ntfy.sh — loud if a slot is open, quiet if not.

Usage:
    python3 monk_monitor.py
"""

import json
import subprocess
import sys
from datetime import datetime

# ── config ─────────────────────────────────────────────────────────────────────
BASE_URL   = "https://www.tablecheck.com/en/shops/monk/available"
NTFY_TOPIC = "https://ntfy.sh/check-monk-reservation"

# Monk is open Tue–Fri; update these to future open dates as needed.
DATES = [
    "2026-06-02",
    "2026-06-03",
    "2026-06-04",
    "2026-06-05",
]

CATEGORIES = {
    "1F Counter":     "62566a5d276006002a17ffa9",
    "1F Table":       "62566aeaead78e71d0799457",
    "2F Share Table": "62566a62096e37000f9ee816",
}

NUM_ADULTS = 4
# ───────────────────────────────────────────────────────────────────────────────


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
        return {"status": "parse_error", "data": result.stdout}


def is_available(response: dict) -> bool:
    """
    Normal non-available states: status=closed or status=failure with data=null.
    Validation errors (status=invalid) are also non-available.
    Available only when status is none of the above AND data is not None/null.
    """
    status = response.get("status", "")
    data   = response.get("data")
    if status in ("closed", "failure", "invalid", "parse_error"):
        return False
    return data is not None


def ntfy_send(title: str, priority: str, tags: str, body: str) -> None:
    subprocess.run(
        [
            "curl", "-s",
            "-H", f"Title: {title}",
            "-H", f"Priority: {priority}",
            "-H", f"Tags: {tags}",
            "-d", body,
            NTFY_TOPIC,
        ],
        capture_output=True, timeout=20,
    )


def main():
    print(f"Monk monitor — {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"Checking {len(DATES)} dates × {len(CATEGORIES)} categories …\n")

    available_slots: list[str] = []

    for date in DATES:
        for cat_name, cat_id in CATEGORIES.items():
            print(f"  {date} | {cat_name} … ", end="", flush=True)
            resp = fetch(date, cat_id)
            status = resp.get("status", "?")
            if is_available(resp):
                data_preview = json.dumps(resp.get("data"), ensure_ascii=False)[:120]
                available_slots.append(f"{date} | {cat_name}: {data_preview}")
                print(f"AVAILABLE ← {data_preview}")
            else:
                print(status)

    print()

    if available_slots:
        slot_list = "\n".join(f"• {s}" for s in available_slots)
        body = (
            f"Open slots found:\n{slot_list}\n\n"
            f"Book: https://www.tablecheck.com/en/shops/monk/reserve"
        )
        ntfy_send(
            title="🍽️ MONK SLOT OPEN",
            priority="urgent",
            tags="fork_and_knife",
            body=body,
        )
        print("LOUD alert sent via ntfy.sh")
    else:
        date_range = f"{DATES[0][5:]} – {DATES[-1][5:]}"
        body = (
            f"Checked {date_range} (4 ppl), all categories: no openings. "
            f"Monitor is running."
        )
        ntfy_send(
            title="Monk check — nothing yet",
            priority="min",
            tags="hourglass",
            body=body,
        )
        print("Quiet heartbeat sent via ntfy.sh")


if __name__ == "__main__":
    main()
