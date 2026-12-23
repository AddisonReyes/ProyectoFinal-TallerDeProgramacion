#!/bin/sh
set -eu

lock_hash=$(sha256sum package-lock.json | cut -d ' ' -f 1)
installed_hash=$(cat node_modules/.package-lock.sha256 2>/dev/null || true)
if [ "$lock_hash" != "$installed_hash" ]; then
  npm ci
  printf '%s\n' "$lock_hash" > node_modules/.package-lock.sha256
fi

exec npm run dev -- --hostname 0.0.0.0
