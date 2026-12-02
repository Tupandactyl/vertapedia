#!/usr/bin/env bash
# 편집진 시트 xlsx 두 개를 sheets 브랜치(커밋 하나만 유지)에 올린다.
# 번역 회차처럼 구글 시트에 직접 닿지 못하는 곳에서 최신 시트를 받아 쓰기 위한 사본이다.
#   받기: git fetch --depth=1 origin sheets && git show FETCH_HEAD:birds.xlsx > data/birds.xlsx (reptiles.xlsx 도 같게)
set -euo pipefail
old=""
if git fetch -q --depth=1 origin sheets 2>/dev/null; then
  old=$(git show FETCH_HEAD:digest.txt 2>/dev/null || true)
fi
if [ "$old" = "$DIGEST" ]; then echo "시트 사본 그대로"; exit 0; fi
tmp=$(mktemp -d)
cp data/birds.xlsx data/reptiles.xlsx "$tmp/"
echo "$DIGEST" > "$tmp/digest.txt"
cd "$tmp"
git init -q -b sheets
git add .
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit -q -m "편집진 시트 사본 $(date -u +%FT%TZ)"
git push -q -f "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" sheets
echo "시트 사본 올림"
