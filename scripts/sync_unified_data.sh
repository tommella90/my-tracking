#!/bin/sh
# Regenerate data/unified from the raw sources when they are newer than the
# last generated output. Called by the git hooks in hooks/ (pre-push and
# post-merge) so the unified data converges automatically whenever data is
# pushed or pulled. Never blocks the git operation: exits 0 in all cases.
set -u

REPO_ROOT=$(git rev-parse --show-toplevel 2>/dev/null) || exit 0
cd "$REPO_ROOT" || exit 0

DAILY=data/unified/daily.csv
[ -f "$DAILY" ] || exit 0  # nothing generated yet; the app has its own fallback

# Skip fast when nothing relevant changed since the last generation
if ! find data/otherData data/rawPolarData scripts/unify_polar_data.py \
        -newer "$DAILY" -print -quit 2>/dev/null | grep -q .; then
    exit 0
fi

PY=.venv/bin/python
[ -x "$PY" ] || PY=python3

echo "sync_unified_data: source data is newer than $DAILY, regenerating data/unified ..."
if "$PY" scripts/unify_polar_data.py; then
    echo "sync_unified_data: data/unified is up to date"
else
    echo "sync_unified_data: WARNING - regeneration failed, keeping existing data/unified" >&2
fi
exit 0
