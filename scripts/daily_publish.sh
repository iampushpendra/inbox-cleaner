#!/bin/bash
cd "$(dirname "$0")/.." || exit 1

# Bound failed connections, including Git commands run by the publishing agent.
export GIT_TERMINAL_PROMPT=0
export GIT_HTTP_LOW_SPEED_LIMIT=1000
export GIT_HTTP_LOW_SPEED_TIME=30
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=15 -o ConnectionAttempts=1 -o ServerAliveInterval=15 -o ServerAliveCountMax=2'

notify_failure() {
  local reason="$1"
  osascript -e "display notification \"$reason — see scripts/daily_publish.log\" with title \"Inbox Cleaner: daily blog publish failed\" sound name \"Basso\"" >/dev/null 2>&1
  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) daily_publish.sh FAILED: $reason ===" >> scripts/daily_publish.log
}

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) daily_publish.sh starting ===" >> scripts/daily_publish.log

if ! git fetch origin main >> scripts/daily_publish.log 2>&1; then
  notify_failure "git fetch failed"
  exit 1
fi

if ! git merge --ff-only origin/main >> scripts/daily_publish.log 2>&1; then
  notify_failure "git merge failed"
  exit 1
fi

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  notify_failure "tracked working tree has edits; commit or resolve them before publishing"
  exit 1
fi

# Process up to 5 blogs per day, prioritized by priority level
published=0
max_blogs=5

for ((i=1; i<=max_blogs; i++)); do
  # Select topic: prioritize by priority level (1 first, then 2), using original publish_blog.py logic
  if ! selection=$(python3 scripts/publish_blog.py --select); then
    notify_failure "could not read topic queue or evidence records"
    break
  fi
  if [ "$selection" = "empty" ]; then
    echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) Queue empty - no pending topics ===" >> scripts/daily_publish.log
    break
  fi
  export BLOG_JOB_ACTION="${selection%% *}"
  export BLOG_JOB_SLUG="${selection#* }"
  slug="$BLOG_JOB_SLUG"

  # Free OpenCode models, tried in order until one completes the run.
  agent_ok=0
  for model in opencode/deepseek-v4.1-flash-free \
               opencode/seaglass-alpha-free \
               opencode/mimo-v2.6-flash-free; do
    if opencode run --standalone -m "$model" --auto \
      "$(cat scripts/daily_publish_prompt.md)" \
      >> scripts/daily_publish.log 2>&1; then
      agent_ok=1
      break
    fi
    echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) $model failed; trying next free model ===" >> scripts/daily_publish.log
  done
  if [ "$agent_ok" -ne 1 ]; then
    notify_failure "every free model failed for $slug"
    break
  fi

  # Drafting is useful unattended work, but is never publication approval.
  if [ "$BLOG_JOB_ACTION" = "draft" ]; then
    if [ ! -f "internal/blog-drafts/$slug.html" ] || [ ! -f "internal/blog-drafts/$slug.evidence.json" ]; then
      notify_failure "draft or evidence sidecar was not created: $slug"
      break
    fi
    echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) Draft saved: $slug; evidence review required before publication ===" >> scripts/daily_publish.log
    # Continue to next iteration to publish another blog
    continue
  fi

  # The agent may defer an overlapping draft instead of publishing it; that is
  # a successful outcome, not a missing post.
  status=$(python3 -c "
import json
topics = json.loads(open('scripts/blog-topics.json').read())
print(next((t['status'] for t in topics if t['slug'] == '$slug'), 'unknown'))
")
  if [ "$status" = "deferred" ]; then
    echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) Deferred as overlap: $slug ===" >> scripts/daily_publish.log
    continue
  fi

  # A zero CLI exit status can still be a refusal or incomplete generation.
  # Confirm the selected article is committed on the remote before reporting success.
  if ! git fetch origin main >> scripts/daily_publish.log 2>&1 ||
     ! git cat-file -e "origin/main:docs/blog/$slug.html" 2>> scripts/daily_publish.log ||
     ! git merge-base --is-ancestor HEAD origin/main; then
    notify_failure "post not verified on origin/main: $slug"
    break
  fi

  echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) Blog $i published: $slug ===" >> scripts/daily_publish.log
  published=$((published + 1))
done

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) daily_publish.sh finished (published=$published) ===" >> scripts/daily_publish.log