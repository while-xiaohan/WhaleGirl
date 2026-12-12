#!/bin/sh
cd /e/AI
for c in $(git rev-list HEAD); do
  echo "== $c $(git log -1 --format=%s $c)"
  git ls-tree -r -l $c | awk '{print $4"  "$5}' | sort -rn | head -3
done
