#!/usr/bin/env bash
# check_monk.sh
# Monitors Monk (Kyoto) on TableCheck for open reservations.
# Sends a loud ntfy.sh alert if any slot is open, quiet heartbeat otherwise.
# Must be run from a residential/non-datacenter IP — TableCheck blocks cloud IPs.
#
# Cron example (every 10 min on Tue/Wed/Thu/Fri, the days Monk is open):
#   */10 * * * 2,3,4,5 /path/to/check_monk.sh >> /tmp/monk.log 2>&1

set -euo pipefail

DATES=(
  "2026-05-26"
  "2026-05-27"
  "2026-05-28"
  "2026-05-29"
)

# Parallel arrays (works in bash 3 on macOS too)
CAT_NAMES=("1F Counter" "1F Table" "2F Share Table")
CAT_IDS=(
  "62566a5d276006002a17ffa9"
  "62566aeaead78e71d0799457"
  "62566a62096e37000f9ee816"
)

NTFY_URL="https://ntfy.sh/check-monk-reservation"
BOOK_URL="https://www.tablecheck.com/en/shops/monk/reserve"

available=()

for date in "${DATES[@]}"; do
  for i in "${!CAT_NAMES[@]}"; do
    cat_name="${CAT_NAMES[$i]}"
    cat_id="${CAT_IDS[$i]}"

    resp=$(curl -s -g \
      "https://www.tablecheck.com/en/shops/monk/available?reservation[start_date]=${date}&reservation[num_people_adult]=4&reservation[service_category]=${cat_id}" \
      -H "X-Requested-With: XMLHttpRequest" \
      -H "Accept: application/json")

    printf '%s | %-15s | %s\n' "$date" "$cat_name" "$resp"

    # Available = "data" field exists and is NOT null
    if python3 -c "
import sys, json
try:
    d = json.loads(sys.stdin.read())
    sys.exit(0 if d.get('data') is not None else 1)
except Exception:
    sys.exit(1)
" <<< "$resp" 2>/dev/null; then
      # Try to surface time slots from the data payload
      slot_detail=$(python3 -c "
import sys, json
try:
    d = json.loads(sys.stdin.read())
    data = d.get('data', [])
    if isinstance(data, list):
        times = []
        for s in data[:4]:
            t = s.get('start_time') or s.get('time') or s.get('datetime') or ''
            if t:
                times.append(str(t))
        print(', '.join(times))
    else:
        print(str(data)[:100])
except Exception:
    pass
" <<< "$resp" 2>/dev/null || true)

      if [ -n "$slot_detail" ]; then
        available+=("${date} · ${cat_name} (${slot_detail})")
      else
        available+=("${date} · ${cat_name}")
      fi
    fi
  done
done

# Always send exactly one notification
if [ "${#available[@]}" -gt 0 ]; then
  slot_list=$(printf '%s; ' "${available[@]}")
  curl -s \
    -H "Title: 🍽️ MONK SLOT OPEN" \
    -H "Priority: urgent" \
    -H "Tags: fork_and_knife" \
    -d "Open: ${slot_list}Book: ${BOOK_URL}" \
    "${NTFY_URL}"
else
  curl -s \
    -H "Title: Monk check — nothing yet" \
    -H "Priority: min" \
    -H "Tags: hourglass" \
    -d "Checked 5/26–5/29 (4 ppl), all categories: no openings. Monitor is running." \
    "${NTFY_URL}"
fi
