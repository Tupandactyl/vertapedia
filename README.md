# Vertapedia

조류·파충류의 학명과 한국어 국명을 한곳에서 찾는 사전. 편집진이 구글 시트에 적은 국명 합의본·제안·명칭 근거를 공식 목록과 합쳐 보여 준다.

사이트: https://vertapedia.org/ · 국명 부여 기준: https://vertapedia.org/review.html

## 이름을 정하는 순서

| | 학명 | 국명 |
|---|---|---|
| 조류 | 조류 시트(AviList) | 한국조류목록 2025 → 시트 합의본 → 개인 제안(모두 같을 때) |
| 파충류 | Reptile Database 웹사이트의 현재 종 목록(`data/rdb_live.json`)이 기준, 과·아종은 checklist(`data/rdb_checklist.xlsx`). 둘 다 `scripts/fetch_rdb.py`로 갱신. 시트 종은 이 목록에 맞춰 학명 변경·아종 통합 | 한국양서파충류학회 파충류 종 목록 2025 → 시트 합의본 |

- 국명이 없으면 영명을 표시한다.
- 개인 제안 국명이 다른 종과 겹치면 쓰지 않는다.
- 종이 나뉘어 공식 목록과 시트의 학명이 다르면, 공식 국명을 시트가 한국 개체군으로 본 학명에 붙인다.
- 자동으로 풀리지 않는 대응은 `data/overrides.json`에 손으로 적는다.

## 자료

| 파일 | 내용 |
|---|---|
| `data/nibr.json` | 국가생물종목록 Ⅱ(2019)에서 뽑은 자료. 2026-10-21부터 국명 출처로 쓰지 않음(`USE_NIBR`) |
| `data/kos2025.xlsx` | 한국조류학회 한국조류목록 개정판 v2.1(2025) |
| `data/overrides.json` | 편집자가 직접 정한 학명 대응 |
| `data/references.json` | 참고문헌 |

편집진 시트 두 개는 저장소에 두지 않고, 배포할 때마다 내려받는다. 시트는 "링크가 있는 모든 사용자 보기"로 공유되어 있어야 한다.

## 자동 갱신

GitHub Actions(`.github/workflows/build.yml`)가 약 15분마다 시트를 확인한다. 사이트에 반영할 변경을 처음 감지하면 별도 GitHub Actions 실행이 45분 뒤 최신 시트를 다시 확인해 배포하므로, 감지 후 1시간 안에 사이트에 반영된다. 대기 중에도 수동 배포와 정기 점검은 계속된다. 그사이 추가로 편집해도 대기 시간은 늘어나지 않는다. main 푸시와 수동 실행은 바로 배포한다. 바로 반영하려면 저장소의 Actions 탭 → "시트 반영과 배포" → Run workflow.

## 문서

- 첫 화면(`index.html`)은 국명과 사진이 있는 종 가운데 하나를 무작위로 연다.
- 종 문서 `sp/학명.html`(링크를 공유하면 종 이름과 사진이 미리보기로 뜬다. 옛 주소 `sp.html#학명`은 새 주소로 넘어간다), 과 문서 `fam.html#과학명`(명칭 근거 + 포함 속·종). 둘 다 시트 순서로 이전·다음 이동(← → 키).
- 이름 찾기 `find.html`: 검색어가 없으면 분류군(목 > 아목 > 과 > 속 > 종)을 접고 펴서 본다. 종·과 문서 왼쪽의 분류군 창은 기본으로 접혀 있다.
- 파충류 유린목: 뱀은 뱀아목(Serpentes) 아래, 도마뱀 과들은 유린목 바로 아래에 둔다. 도마뱀아목은 측계통군이라 쓰지 않는다(`data/overrides.json`).

## 사진·설명

- 종 페이지(`sp/학명.html`)는 iNaturalist 연구등급 관찰 사진 가운데 재사용이 허락된 것(CC0, CC BY, CC BY-SA, CC BY-NC, CC BY-NC-SA)만 싣고 촬영자를 밝힌다.
- 설명은 영문 위키백과 본문을 한국어로 옮겨 싣고(CC BY-SA, `data/wiki_ko/`), 아직 번역하지 않은 종은 영문 요약을 그대로 싣는다. 번역 절차는 `scripts/wiki_ko_daily.md`, 번역 지침은 `scripts/wiki_ko_brief.md`. 2026-12-02부터 조류와 파충류를 두 계정이 나눠 번역한다.
- eBird·Macaulay Library·Birds of the World는 링크로만 잇는다(재게시 불가).
- `.github/workflows/media.yml`: 매주 국명이 있는 종의 사진·본문을 갱신하고, 매일 국명이 없는 종을 2,500종씩 채워 `data/media/`에 커밋한다. Actions 탭에서 범위(`named`/`unnamed`/`korean`/`all`)를 골라 바로 돌릴 수도 있다.

## 손으로 돌리기

```
pip install -r requirements.txt
python scripts/fetch_sheets.py
python scripts/import_names.py            # 국가생물종목록 PDF 경로를 주면 nibr.json 도 다시 만든다
python scripts/fetch_ebird.py
python scripts/fetch_media.py --scope korean --limit 20   # 사진·본문 (1초에 한 번씩 부르므로 느리다)
python scripts/build_site.py
python scripts/build_review.py
python -m http.server 8123 --directory site
```

`design/species-mockup.html`은 종 페이지 디자인 시안이다.
