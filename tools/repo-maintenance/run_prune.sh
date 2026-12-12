#!/bin/sh
cd /e/AI || exit 1
git filter-branch --force --index-filter 'sh /e/AI/WhaleGirl/tools/repo-maintenance/prune_history.sh' --prune-empty -- --all 2>&1
echo "FILTER_EXIT=$?"
