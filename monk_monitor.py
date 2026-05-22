#!/usr/bin/env python3
"""
One-shot Monk reservation monitor — sends a push notification via ntfy.sh.

Usage:
    python3 monk_monitor.py

Sends a LOUD alert to ntfy.sh/check-monk-reservation if any slot is open,
otherwise a quiet heartbeat so you know the monitor ran.
"""

import json
import subprocess
from datetime import datetime

BASE_URL   = "https://www.tablecheck.com/en/shops/monk/available"
BOOK_URL   = "https://www.tablecheck.com/en/shops/monk/reserve"
NTFY_TOPIC = "https://ntfy.sh/check-monk-reservation"

DATES = ["2026-05-26", "2026-05-27", "2026-05-28", "2026-05-29"]
CATEGORIES = {
    "1F Counter":     "62566a5d276006002a17ffa9",
    "1F Table":       "62566aeaead78e71d0799457",
    "2F Share Table": "62566a62096e37000f9ee816",
}
NUM_ADULTS = 4


def fetch(date: str, cat_id: str) -> dict:
    url = (
        f"{BASE_URL}"
        f"?reservation[start_date]={date}"
        f"&reservation[num_people_adult]={NUM_ADULTS}"
        f"&reservation[service_category]={cat_id}"
    )
    result = subprocess.run(
        ["curl", "-s", "-g", url,
         "-H", "X-Requested-With: XMLHttpRequest",
         "-H", "Accept: application/json"],
        capture_output=True, text=True, timeout=20
    )
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"status": "parse_error", "data": None, "raw": result.stdout}


def is_available(payload: dict) -> bool:
    """Return True only when data is NOT null (per spec)."""
    return payload.get("data") is not None


def send_notification(available_slots: list[str]) -> None:
    if available_slots:
        slot_list = "; ".join(available_slots)
        subprocess.run(
            ["curl", "-s",
             "-H", "Title: \U0001f37d️ MONK SLOT OPEN",
             "-H", "Priority: urgent",
             "-H", "Tags: fork_and_knife",
             "-d", f"Open: {slot_list}. Book: {BOOK_URL}",
             NTFY_TOPIC],
            timeout=15
        )
    else:
        subprocess.run(
            ["curl", "-s",
             "-H", "Title: Monk check — nothing yet",
             "-H", "Priority: min",
             "-H", "Tags: hourglass",
             "-d", "Checked 5/26–5/29 (4 ppl), all categories: no openings. Monitor is running.",
             NTFY_TOPIC],
            timeout=15
        )


def main():
    print(f"Monk monitor — {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    print(f"Checking {len(DATES) * len(CATEGORIES)} combinations …\n")

    available_slots = []

    for date in DATES:
        for cat_name, cat_id in CATEGORIES.items():
            payload = fetch(date, cat_id)
            if is_available(payload):
                slot_desc = f"{date} / {cat_name} (data={payload['data']})"
                available_slots.append(slot_desc)
                print(f"  AVAILABLE  {date} | {cat_name}")
            else:
                status = payload.get("status", "unknown")
                print(f"  {status:<10} {date} | {cat_name}")

    print()
    if available_slots:
        print(f"RESULT: {len(available_slots)} slot(s) open — sending LOUD alert.")
    else:
        print("RESULT: nothing available — sending quiet heartbeat.")

    send_notification(available_slots)
    print("Notification sent.")


if __name__ == "__main__":
    main()
