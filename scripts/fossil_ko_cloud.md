# 공룡·익룡 문서 번역: 클라우드 한 회차

`scripts/fossil_ko_daily.md`의 클라우드판이다. 사용량을 볼 수 없으므로 분량을 고정한다: 한 회차 30만 자, 3시간마다(조류·파충류 때와 같은 양). LOCK은 쓰지 않는다. 저장소는 공개다.

1. **준비**(저장소 맨 위에서)
   - `git checkout main && git pull --rebase`, `pip install -q -r requirements.txt`, `mkdir -p translation_review`
   - 시트: `python scripts/fetch_sheets.py`. 구글에 닿지 못하면 `git fetch --depth=1 origin sheets && git show FETCH_HEAD:reptiles.xlsx > data/reptiles.xlsx`
   - `python scripts/build_fossil.py --names` → `python scripts/fossil_ko.py next --chars 300000`. 묶음은 `translation_review/fossil_batches.json`. 남은 양이 0속이면 "번역 완료, 이 예약은 꺼도 된다"고 보고하고 끝낸다.
2. **번역**: 묶음마다 서브에이전트(model: sonnet) 하나, 동시에 최대 4개. 지침은 `scripts/fossil_ko_brief.md`(그 안에서 가리키는 `wiki_ko_brief.md`도 읽는다). 입력은 `translation_review/fossil_in/<이름>.json`, 출력은 `translation_review/fossil_out/<이름>.json`(긴 문서는 part로 나눈다).
3. **합치기**: `python scripts/fossil_ko.py check | grep -v "^확인"`. 클라우드 작업 폴더는 회차마다 비워지므로, 오류 난 문서는 이번 회차 안에 오류 내용을 알려 주고 한 번 더 고치게 한 뒤 다시 `check`한다. 그래도 남으면 두고 보고한다.
4. **올리기**: `git add data/fossil_ko`만 커밋한다. `git pull --rebase` 후 `git push origin main`이면 배포된다. 강제 푸시는 하지 않는다. 거절되면 다른 방법을 찾지 말고 오류를 그대로 보고한다.
