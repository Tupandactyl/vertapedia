# 공룡·익룡 문서 번역 지침

Vertapedia(세계 척추동물 온라인 사전)의 공룡·익룡 속 문서에 실을 번역이다. 영문 위키백과 문단을 한국어로 옮긴다. 먼저 `scripts/wiki_ko_brief.md`를 읽고 입출력 형식, 번역 규칙, 주석, 마무리, 지질 시대 이름을 그대로 따르되, 아래가 다르면 아래를 따른다.

## 입출력
- 입력 `translation_review/fossil_in/<이름>.json`, 출력 `translation_review/fossil_out/<이름>.json`. 이름은 작업 목록 그대로다.
- 출력의 `sci`는 속 이름이다. 8천 자가 넘는 문서는 `<이름>.part1.json`처럼 나누어 저장한다.
- `site_facts`: 무리, 과, 연대(백만 년), 시대, 유효한 종과 명명자, 이명·의문명 여부(`status`). IUCN 등급과 현생 분포 자료는 없다.

## 이름
- 속·종·과 이름은 `ko`와 glossary의 한글 표기를 글자 그대로 쓰고, 문서에서 처음 나올 때만 학명을 괄호로 함께 적는다. 첫머리는 `한글 표기(*학명*)` 꼴이다. 영어 이름을 따로 만들지 않는다.
- 줄여 쓴 종명(*T. rex*)은 처음에 `한글 표기(*T. rex*)`로 적고 그 뒤로는 한글 표기만 쓴다. 분류·이명을 따지는 대목에서 학명 자체를 말할 때는 학명을 그대로 둔다.
- glossary에 없는 학명(속·종·과·상위 분류군)은 한글로 음역하지 말고 학명 그대로 쓴다. 널리 쓰는 무리 이름만 한국어로 쓴다: 공룡, 익룡, 수각류, 용각류, 용각형류, 조반류, 용반류, 조각류, 각룡류, 검룡류, 곡룡류, 후두류, 코일루로사우루스류, 악어류, 조류.
- 형용사꼴(tyrannosaurid)은 glossary의 과 이름을 써서 '티라노사우루스과의 공룡'처럼 옮긴다.
- 속 이름에서 온 느슨한 무리 말(tyrannosaurs, hadrosaurs, titanosaurs)은 '티라노사우루스류', '하드로사우루스류', '티타노사우루스류'처럼 속의 한글 표기에 '류'를 붙인다. 학명으로 적힌 상위 분류군(Tyrannosauroidea, Alioramini)은 학명 그대로 쓰고 '상과', '족' 같은 말을 덧붙이지 않는다.
- 지층 이름은 음역하고 층·층군을 붙이며 처음에 원어를 괄호로 적는다(헬크리크층(Hell Creek Formation)). 표본 번호와 기관 약자는 그대로 둔다.
- 지질 시대는 `wiki_ko_brief.md`의 '지질 시대 이름' 표만 따른다. Early/Lower는 전기, Middle은 중기, Late/Upper는 후기다. 절을 다시 나눈 말(early Maastrichtian)은 '마스트리히트절 초', middle은 '중엽', late는 '말'로 쓴다. `million years ago`는 'N만 년 전' 꼴로 쓴다(66 million → 6,600만).

## 해부 용어
holotype 완모식표본, paratype 부모식표본, lectotype 선정모식표본, neotype 신모식표본, type species 모식종, nomen dubium 의문명, synonym 이명, clade 분기군, sister taxon 자매군, phylogenetic analysis 계통분석, cladogram 분기도, premaxilla 전상악골, maxilla 상악골, dentary 치골(齒骨), braincase 뇌실, frill 프릴, crest 볏, cervical/dorsal/sacral/caudal vertebrae 경추/배추/천추/미추, neural spine 신경극, scapula 견갑골, coracoid 오훼골, humerus 상완골, ulna 척골, radius 요골, ilium 장골, ischium 좌골, pubis 치골(恥骨), femur 대퇴골, tibia 경골, fibula 비골, metatarsal 중족골, osteoderm 골편, skull 머리뼈, trackway 보행렬, juvenile 어린 개체('유체'라 쓰지 않는다), subadult 아성체, ontogeny 성장 과정. '치골'은 처음에 원어를 괄호로 적어 두 뼈를 구분한다.

## 싣지 않는 것
분기도, 그림, 표를 가리키기만 하는 문장("Below is a cladogram...")은 뺀다. 문단이 그런 문장뿐이면 그 키를 `omit`에 넣는다. 주석은 달지 않는다. 'So et al. (2024)'는 'So 등(2024)'으로 쓴다.

## 사실 확인
원문이 `site_facts`와 다르면(유효한 종 수, 연대, 과) 원문대로 옮기고 `확인 필요` 주석을 단다. 웹 검색은 하지 않는다. 기억으로 고치지 않는다.
