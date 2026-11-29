#!/usr/bin/env bash
# PreToolUse hook: runs guard.py. Without python3, asks the user for anything
# that looks like it touches GitHub automation.

input=$(cat)
dir=$(cd "$(dirname "$0")" && pwd)

if command -v python3 >/dev/null 2>&1; then
  printf '%s' "$input" | python3 "$dir/guard.py"
  exit 0
fi

if printf '%s' "$input" | grep -Eq '\.github|github-automation\.json|gh +(workflow|run|api)|ck-github'; then
  printf '%s\n' '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"ask","permissionDecisionReason":"ck-github: python3 not found, so any change that may touch GitHub automation needs your approval."}}'
fi
exit 0
