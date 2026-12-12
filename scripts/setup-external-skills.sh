#!/usr/bin/env bash
# Run from the consumer project to add one explicitly selected upstream skill.
set -eu

usage() {
  echo "Usage: setup-external-skills.sh OWNER/REPO SKILL claude-code|codex"
  echo "Example: setup-external-skills.sh vercel-labs/agent-skills web-design-guidelines claude-code"
}

if [[ $# -eq 0 || ${1:-} == --help ]]; then
  usage
  exit 0
fi
if [[ $# -ne 3 || ! $1 =~ ^[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+$ || $1 == -* ||
      ! $2 =~ ^[a-z0-9][a-z0-9-]*$ || ! $3 =~ ^(claude-code|codex)$ ]]; then
  usage >&2
  exit 64
fi
exec npx skills add "$1" --skill "$2" -a "$3"
