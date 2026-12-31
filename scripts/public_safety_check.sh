#!/usr/bin/env bash
# Fails (exit 1) if any committed or about-to-be-committed text contains
# private or internal details. Run with --history to scan every commit too.
set -u
cd "$(git rev-parse --show-toplevel)" || exit 2

SELF="scripts/public_safety_check.sh"
PATTERNS=(
  '/Users/'
  'arn:aws'
  '(^|[^0-9])[0-9]{12}([^0-9]|$)'
)
# Private names (logins, internal tool names) are kept out of the public repo.
# Put one extended regex per line in this untracked, gitignored file.
PRIVATE="scripts/private_patterns.txt"
if [ -f "$PRIVATE" ]; then
  while IFS= read -r line; do
    [ -n "$line" ] && PATTERNS+=("$line")
  done < "$PRIVATE"
fi

hits=0
if [ "${1:-}" = "--history" ]; then
  log="$(git log -p --all -- . ":(exclude)$SELF" 2>/dev/null)"
  for pat in "${PATTERNS[@]}"; do
    out="$(printf '%s\n' "$log" | grep -nE -- "$pat" | grep -vE '^[0-9]+:(commit [0-9a-f]{40}|index [0-9a-f]+\.\.[0-9a-f]+)' )"
    if [ -n "$out" ]; then
      echo "history hit for pattern: $pat"
      printf '%s\n' "$out" | head -20
      hits=1
    fi
  done
else
  while IFS= read -r -d '' f; do
    [ "$f" = "$SELF" ] && continue
    [ -f "$f" ] || continue
    for pat in "${PATTERNS[@]}"; do
      out="$(grep -InE -- "$pat" "$f")"
      if [ -n "$out" ]; then
        printf '%s\n' "$out" | sed "s|^|$f:|" | head -20
        hits=1
      fi
    done
  done < <(git ls-files -co --exclude-standard -z)
fi

if [ "$hits" -ne 0 ]; then
  echo "public safety check FAILED"
  exit 1
fi
echo "public safety check passed"
exit 0
