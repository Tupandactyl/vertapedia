# 공룡·익룡 문서 번역: 한 회차 절차

`scripts/wiki_ko_daily.md`와 같은 방식이다. 다른 작업의 사용량을 잡아먹지 않는 것이 최우선이다.

1. **사용량**: 5시간 한도 40% 이상이거나 주간 한도가 허용치(25 + 8 × 이번 주 경과 일수, 최대 75) 이상이면 건너뛴다. `translation_review/LOCK`이 있고 3시간이 안 됐으면 건너뛴다. 3시간이 넘은 LOCK은 지우고 진행한다.
2. **준비**: LOCK에 현재 시각을 쓴다. `git pull --rebase --autostash` → `python scripts/fetch_sheets.py` → `python -X utf8 scripts/build_fossil.py`(이름표를 최신 시트로) → `python -X utf8 scripts/fossil_ko.py next --chars 300000`. 묶음은 `translation_review/fossil_batches.json`. 남은 양이 0이면 LOCK을 지우고 끝낸다.
3. **번역**: 묶음마다 서브에이전트(model: sonnet) 하나, 동시에 최대 4개. 지침은 `scripts/fossil_ko_brief.md`. 새 에이전트를 띄우기 전마다 사용량을 다시 보고, 5시간 55% 이상이거나 주간 허용치를 넘으면 더 띄우지 않는다.
4. **합치기와 배포**: `python -X utf8 scripts/fossil_ko.py check | grep -v "^확인"`. 오류 난 문서는 다음 회차의 `next`가 빠진 문단만 다시 준비한다. `data/fossil_ko`만 커밋해 `git pull --rebase --autostash` 후 push 하면 배포된다. LOCK을 지운다.
