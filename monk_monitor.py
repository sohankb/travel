#!/usr/bin/env python3
"""
One-shot Monk reservation monitor.
Fetches all 12 date × seat-category combinations and emails results to sohanb@gmail.com.

Usage:
    python3 monk_monitor.py

Gmail setup (one-time):
    1. Enable 2-Step Verification on your Google account.
    2. Go to https://myaccount.google.com/apppasswords and create an App Password
       for "Mail" / "Other (custom name)" → call it "monk-monitor".
    3. Set the env var:  export GMAIL_APP_PASSWORD="xxxx xxxx xxxx xxxx"
       (or paste it at the prompt when the script asks).
"""

import os
import json
import smtplib
import getpass
import urllib.request
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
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
TO_EMAIL    = "sohanb@gmail.com"
FROM_EMAIL  = "sohanb@gmail.com"
SUBJECT     = "✅ MONK MONITOR TEST"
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
    lower = raw.lower()
    if "error" in lower and raw.startswith("ERROR:"):
        return "failure"
    try:
        data = json.loads(raw)
        # TableCheck typically returns {"closed": true} or an availability array
        if isinstance(data, dict):
            if data.get("closed") or data.get("status") == "closed":
                return "closed"
        if isinstance(data, list) and len(data) == 0:
            return "closed"
        return "available"
    except Exception:
        if "closed" in lower:
            return "closed"
        return "failure"


def build_body(results: list[dict]) -> str:
    lines = []
    lines.append(f"Monk Reservation Monitor — run at {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    lines.append(f"4 adults · endpoint: {BASE_URL}")
    lines.append("=" * 70)

    for r in results:
        lines.append(f"\n📅 {r['date']}  |  🪑 {r['cat_name']}")
        lines.append(f"Status classification: {r['status'].upper()}")
        lines.append("Raw response:")
        lines.append(r["raw"])
        lines.append("-" * 70)

    # summary
    closed    = sum(1 for r in results if r["status"] == "closed")
    failures  = sum(1 for r in results if r["status"] == "failure")
    available = sum(1 for r in results if r["status"] == "available")
    lines.append(f"\nSUMMARY: {closed} closed · {failures} failure · {available} available (out of {len(results)})")
    return "\n".join(lines)


def send_email(body: str, password: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = SUBJECT
    msg["From"]    = FROM_EMAIL
    msg["To"]      = TO_EMAIL
    msg.attach(MIMEText(body, "plain", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(FROM_EMAIL, password)
        server.sendmail(FROM_EMAIL, [TO_EMAIL], msg.as_string())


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

    body = build_body(results)
    print("\n" + "=" * 70)
    print(body)
    print("=" * 70 + "\n")

    password = os.environ.get("GMAIL_APP_PASSWORD") or getpass.getpass(
        "Gmail App Password (https://myaccount.google.com/apppasswords): "
    )

    print(f"Sending email to {TO_EMAIL} …")
    send_email(body, password.strip())
    print("Done — email sent.")


if __name__ == "__main__":
    main()
