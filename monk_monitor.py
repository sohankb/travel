#!/usr/bin/env python3
"""
One-shot Monk reservation monitor.
Fetches all 12 date × seat-category combinations and sends an ntfy.sh notification.

Usage:
    python3 monk_monitor.py

Notification channel: https://ntfy.sh/check-monk-reservation
Must be run from a residential/non-datacenter IP — TableCheck blocks cloud IPs.
"""

import json
import urllib.request
import urllib.parse
from datetime import datetime

# ── config ────────────────────────────────────────────────────────────────────
BASE_URL    = "https://www.tablecheck.com/en/shops/monk/available"
DATES       = ["2026-05-26", "2026-05-27", "2026-05-28", "2026-05-29"]
CATEGORIES  = {
    "1F Counter":     "62566a5d276006002a17ffa9",
    "1F Table":       "62566aeaead78e71d0799457",
    "2F Share Table": "62566a62096e37000f9ee816",
}
NUM_ADULTS  = 4
NTFY_URL    = "https://ntfy.sh/check-monk-reservation"
BOOK_URL    = "https://www.tablecheck.com/en/shops/monk/reserve"
# ─────────────────────────────────────────────────────────────────────────────


def fetch(date: str, cat_name: str, cat_id: str) -> str:
    params = urllib.parse.urlencode({
        "reservation[start_date]":    date,
        "reservation[num_people_adult]": str(NUM_ADULTS),
        "reservation[service_category]": cat_id,
    })
    url = f"{BASE_URL}?{params}"
    req = urllib.request.Request(url, headers={
        "X-Requested-With": "XMLHttpRequest",
        "Accept":           "application/json",
        "User-Agent":       "Mozilla/5.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = resp.read().decode("utf-8")
            # pretty-print if valid JSON
            try:
                return json.dumps(json.loads(body), indent=2, ensure_ascii=False)
            except json.JSONDecodeError:
                return body
    except Exception as exc:
        return f"ERROR: {exc}"


def classify(raw: str) -> str:
    try:
        d = json.loads(raw)
        # {"status":"closed","data":null} → closed
        # {"status":"failure","data":null} → nothing right now (treat as not available)
        # data is NOT null → available
        if isinstance(d, dict) and d.get("data") is not None:
            return "available"
        return "not_available"
    except Exception:
        return "error"


def send_ntfy(title: str, priority: str, tags: str, body: str) -> None:
    data = body.encode("utf-8")
    req = urllib.request.Request(
        NTFY_URL,
        data=data,
        headers={
            "Title":    title,
            "Priority": priority,
            "Tags":     tags,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10):
        pass


def main():
    print(f"Fetching {len(DATES) * len(CATEGORIES)} combinations …")

    results = []
    for date in DATES:
        for cat_name, cat_id in CATEGORIES.items():
            print(f"  {date} | {cat_name} …", end=" ", flush=True)
            raw    = fetch(date, cat_name, cat_id)
            status = classify(raw)
            print(status)
            results.append({"date": date, "cat_name": cat_name,
                             "cat_id": cat_id, "raw": raw, "status": status})

    available = [r for r in results if r["status"] == "available"]

    if available:
        slots = "; ".join(f"{r['date']} · {r['cat_name']}" for r in available)
        msg   = f"Open: {slots}. Book: {BOOK_URL}"
        print(f"\nAVAILABLE — sending loud alert: {msg}")
        send_ntfy("🍽️ MONK SLOT OPEN", "urgent", "fork_and_knife", msg)
    else:
        msg = "Checked 5/26–5/29 (4 ppl), all categories: no openings. Monitor is running."
        print(f"\nNothing available — sending heartbeat.")
        send_ntfy("Monk check — nothing yet", "min", "hourglass", msg)

    print("Done — notification sent.")


if __name__ == "__main__":
    main()
