#!/usr/bin/env bash
# Compatibility notice for the retired network installer.
set -eu

guidance() {
  echo "Automatic external skill installation is disabled. Nothing was downloaded."
  echo "Verify the repository from the publisher's official documentation."
  echo "Review the skill and scripts at an immutable revision before using your host's installer."
}

if [[ $# -eq 0 || ${1:-} == --help ]]; then
  guidance
  exit 0
fi
guidance >&2
exit 64
