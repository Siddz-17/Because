#!/usr/bin/env bash
# End-to-end demo: an agent "simplifies" code that encodes an incident's lessons,
# and Because catches it. Runs on a throwaway copy of examples/payments-api.
#
#   bash scripts/demo.sh            (needs: pip install -e .   and git)
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEMO="$(mktemp -d)/payments-api"
cp -r "$REPO/examples/payments-api" "$DEMO"
cd "$DEMO"
step() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }

git init -q -b main && git config user.email demo@example.com && git config user.name "Dev"
git add -A && git commit -qm "payments-api with decision vault"

step "1. Every decision re-verified against the code"
because check

step "2. An agent plans a change. Has this been tried before?"
because intent "retry with a fixed 1 second sleep, it's simpler" src/payments/retry.py

step "3. The Claude Code hook: first edit of a governed file pauses and shows the why"
echo '{"session_id":"demo","cwd":"'"$DEMO"'","tool_name":"Edit","tool_input":{"file_path":"'"$DEMO"'/src/payments/retry.py"}}' \
  | because hook || echo "(exit $? -> edit paused, decisions sent to the agent)"

step "4. Someone ignores it and 'simplifies' the retry loop anyway"
python3 - <<'PY'
p = "src/payments/retry.py"
s = open(p).read()
s = s.replace("delay = backoff_delay(attempt)", "delay = 1")
s = s.replace("time.sleep(delay)", "time.sleep(1)")
s = s.replace("idempotency_key=idempotency_key)", "idempotency_key=None)")
open(p, "w").write(s)
PY
git commit -qam "simplify retry loop"

step "5. because check: the violated constraint, the commit that did it, and what depends on it"
because check || true
because report -o "$DEMO/report-broken.html" > /dev/null
[ -n "${DEMO_SNAPSHOT:-}" ] && cp "$DEMO/report-broken.html" "$DEMO_SNAPSHOT"

step "6. CI gate fails the build on broken hard decisions"
because check --ci > /dev/null && echo "CI passed" || echo "CI failed (exit 1), as intended"
git checkout -q HEAD~1 -- src/payments/retry.py && git commit -qm "revert" && echo "(reverted)"

step "7. A legitimate change: supersede, don't overwrite"
sed -i.bak 's/timeout=10.0/timeout=15.0/' src/payments/gateway.py && rm -f src/payments/gateway.py.bak
because check | grep -A2 "Gateway timeouts" || true
OLD=$(because --json list | python3 -c "import json,sys;print([d['id'] for d in json.load(sys.stdin) if d['title'].startswith('Gateway timeouts') and d['state']=='active'][0])")
because supersede "$OLD" --title "Gateway read timeout raised to 15s" \
  --choice "GatewayClient defaults to timeout=15.0, connect_timeout=3.0" \
  --why "Gateway moved to a new region; p99.9 is now 11s and 10s cut off good charges" \
  --reject "keep 10s -- 0.4% of successful charges were being retried" \
  --anchor "src/payments/gateway.py#GatewayClient" --check "present: timeout=15 in src/payments/gateway.py" \
  --topic payments --severity soft --source "INC-104"
because why src/payments/gateway.py

step "8. Capture from a commit message, no tool needed"
cat >> src/payments/idempotency.py <<'PY'


def is_expired(age_seconds: int) -> bool:
    return age_seconds > KEY_TTL_SECONDS
PY
git add -A && git commit -qm "Expire idempotency keys explicitly

Decision: Idempotency expiry is checked in application code
Why: the sweeper runs hourly, so a key could live 25h; the gateway only guarantees 24h
Rejected: rely on the sweeper alone -- up to an hour of stale keys
Anchor: src/payments/idempotency.py#is_expired
Topic: payments"
because mine

step "9. One generated, verified block for AGENTS.md and CLAUDE.md"
because export && sed -n '/because:start/,/because:end/p' AGENTS.md

step "10. Graph report"
because report -o "$DEMO/because-report.html"
echo
echo "Decision notes:  $DEMO/.because/Decision/"
echo "Report:          $DEMO/because-report.html"
