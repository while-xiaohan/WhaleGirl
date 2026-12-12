#!/bin/sh
cd /e/AI
for c in $(git rev-list HEAD); do
  n=$(git ls-tree -r $c --name-only | grep -c 'whale-cover')
  m=$(git ls-tree -r $c --name-only | grep -c 'dsh-pet')
  echo "$c whale-cover=$n dsh-pet=$m"
done
