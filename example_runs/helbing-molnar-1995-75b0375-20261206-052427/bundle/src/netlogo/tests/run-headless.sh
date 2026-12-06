#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODEL_FILE="$ROOT_DIR/helbing_social_force.nlogox"
NETLOGO_CONSOLE="${NETLOGO_CONSOLE:-/opt/netlogo/NetLogo_Console}"

tmpdir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmpdir"
}
trap cleanup EXIT

table_file="$tmpdir/table.csv"
log_file="$tmpdir/netlogo.log"

print_diagnostics() {
  printf '%s\n' '--- netlogo table ---' >&2
  if [ -f "$table_file" ]; then
    cat "$table_file" >&2
  else
    printf '%s\n' '(missing)' >&2
  fi
  printf '%s\n' '--- netlogo log ---' >&2
  if [ -f "$log_file" ]; then
    cat "$log_file" >&2
  else
    printf '%s\n' '(missing)' >&2
  fi
}

if ! "$NETLOGO_CONSOLE" --headless \
  --model "$MODEL_FILE" \
  --experiment "helbing-social-force-self-tests" \
  --table "$table_file" \
  --threads 1 \
  >"$log_file" 2>&1; then
  print_diagnostics
  exit 1
fi

if ! test -s "$table_file"; then
  print_diagnostics
  exit 1
fi

summary_file="$tmpdir/summary.txt"
if ! awk -F',' '
function trim(value) {
  gsub(/^[ \t\r\n]+/, "", value)
  gsub(/[ \t\r\n]+$/, "", value)
  if (value ~ /^".*"$/) {
    value = substr(value, 2, length(value) - 2)
  }
  return value
}
!header_found {
  self_col = 0
  ticks_col = 0
  count_col = 0
  for (i = 1; i <= NF; i++) {
    header = trim($i)
    if (header == "self-tests-passed?") self_col = i
    if (header == "ticks") ticks_col = i
    if (header == "count pedestrians") count_col = i
  }
  if (self_col && ticks_col && count_col) {
    header_found = 1
  }
  next
}
{
  data_rows++
  if (self_col <= NF) {
    value = tolower(trim($self_col))
    last_self = value
    if (value == "true") {
      true_rows++
    }
  }
  if (ticks_col <= NF) {
    last_ticks = trim($ticks_col)
  }
  if (count_col <= NF) {
    last_count = trim($count_col)
  }
}
END {
  if (!header_found) {
    print "missing-required-metrics" > "/dev/stderr"
    exit 2
  }
  if (!data_rows) {
    print "missing-data-rows" > "/dev/stderr"
    exit 3
  }
  if (!true_rows) {
    print "missing-true-self-tests-passed" > "/dev/stderr"
    exit 4
  }
  if (last_ticks == "" || last_count == "" || last_self == "") {
    print "missing-final-metrics" > "/dev/stderr"
    exit 5
  }
  if ((last_ticks + 0) <= 0) {
    print "invalid-final-ticks" > "/dev/stderr"
    exit 6
  }
  if (last_self != "true") {
    print "final-self-tests-not-passed" > "/dev/stderr"
    exit 7
  }
  if ((last_count + 0) != 40) {
    print "final-default-count-not-restored" > "/dev/stderr"
    exit 8
  }
  print data_rows, true_rows, last_self, last_ticks, last_count
}
' "$table_file" >"$summary_file" 2>"$tmpdir/awk.log"; then
  print_diagnostics
  cat "$tmpdir/awk.log" >&2
  exit 1
fi

read -r table_rows self_tests_true_rows final_self_tests_passed final_ticks final_count < "$summary_file"

printf '{"status":"ok","model":"%s","experiment":"%s","table_rows":%s,"self_tests_true_rows":%s,"final_self_tests_passed":"%s","final_ticks":%s,"final_count":%s}\n' \
  "$MODEL_FILE" "helbing-social-force-self-tests" "$table_rows" "$self_tests_true_rows" "$final_self_tests_passed" "$final_ticks" "$final_count"
