#!/bin/bash
# Scheduled entry point; runs in the dedicated publisher clone (see README).
cd "$(dirname "$0")/.." || exit 1

# Bound failed connections and never wait for an interactive login.
export GIT_TERMINAL_PROMPT=0
export GIT_HTTP_LOW_SPEED_LIMIT=1000
export GIT_HTTP_LOW_SPEED_TIME=30
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=15 -o ConnectionAttempts=1 -o ServerAliveInterval=15 -o ServerAliveCountMax=2'

fail() {
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') FAILED: $1"
  osascript -e "display notification \"$1\" with title \"Inbox Cleaner: daily blog\"" >/dev/null 2>&1
  exit 1
}

# This script resets the tree, so it must never run in a working checkout.
[ -f .git/publisher-clone ] || fail "not the dedicated publisher clone"
git fetch -q origin main || { sleep "${FETCH_RETRY_WAIT:-30}"; git fetch -q origin main; } || fail "git fetch failed"
git reset -q --hard origin/main || fail "git reset failed"

# caffeinate: this Mac idle-sleeps after a minute and would cut the run short.
exec caffeinate -i python3 scripts/daily_publish.py
