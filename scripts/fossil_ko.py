"""공룡·익룡 속 문서(영문 위키백과)의 한국어 번역 작업 도구. 결과는 data/fossil_ko/<속>.json.

    python scripts/build_fossil.py                   # 이름표(translation_review/fossil_names.json)를 최신 시트로 만든다
    python scripts/fossil_ko.py status               # 남은 양
    python scripts/fossil_ko.py next --chars 300000  # 다음 작업 준비(translation_review/fossil_in/, fossil_batches.json)
    python scripts/fossil_ko.py check                # 검사 후 합치기(translation_review/fossil_out/ → data/fossil_ko/)

검사·합치기·조각 합산은 종 문서와 같은 scripts/wiki_ko.py 를 쓴다. 순서: 일부만 옮긴 속 → 관용명이 있는 속(국립국어원·한국 산) → 사진이 있는 속 → 나머지, 각각 시트 순서.
일부만 옮긴 옛 번역(partial)은 전문으로 다시 옮긴다.
"""
import json
import re
import sys

import wiki_ko as W

WORK = W.ROOT / "translation_review"
W.IN, W.OUT, W.FINAL = WORK / "fossil_in", WORK / "fossil_out", W.DATA / "fossil_ko"
MEDIA = W.DATA / "fossil_media"
W.wiki_of = lambda g: (W.load(MEDIA / W.fname(g), {}) or {}).get("wiki") or {}
NAMES = W.load(WORK / "fossil_names.json", {})  # {"order": [[속, 관용명 여부, 유효 여부]], "ko": {학명: 이름}, "info": {속: 사이트 자료}}
size = lambda w: sum(len(p) for s in w.get("sections") or [] for p in s["paras"])


def queue():
    out = []
    titles = {}
    for g, *_ in NAMES["order"]:
        titles.setdefault(W.wiki_of(g).get("title"), []).append(g)
    for g, trade, ok in NAMES["order"]:
        m = W.load(MEDIA / W.fname(g), {}) or {}
        w = m.get("wiki") or {}
        title = re.sub(r" \(.*\)$", "", w.get("title") or "")
        if not w.get("sections") or (title != g and len(titles[w.get("title")]) > 1):
            continue  # 여러 속이 함께 쓰는 문서는 제목과 같은 속만 옮긴다
        done = W.load(W.FINAL / W.fname(g))
        if done and not done.get("partial"):
            continue
        out.append((-1 if done else 0 if trade else 1 if m.get("photos") else 2, g, size(w)))
    return [(g, c) for _, g, c in sorted(out, key=lambda x: x[0])]


def glossary(text):
    """본문에 나온 공룡·익룡 학명 → 사이트 한글 표기. 줄여 쓴 종명(T. rex)도 이 문서에 전체 이름이 나온 속이면 찾는다."""
    ko, out, gen = NAMES["ko"], {}, set()
    for m in re.finditer(r"\b[A-Z][a-z]{3,}(?: [a-z]{3,})?\b", text):
        g = m[0].split()[0]
        if m[0] in ko:
            out[m[0]] = f"{ko[m[0]]} ({m[0]})"
        if g in ko:
            gen.add(g)
            out[g] = f"{ko[g]} ({g})"
    for m in re.finditer(r"\b([A-Z])\. ([a-z]{3,})\b", text):
        c = [f"{g} {m[2]}" for g in gen if g[0] == m[1] and f"{g} {m[2]}" in ko]
        if len(c) == 1:
            out[m[0]] = f"{ko[c[0]]} ({c[0]})"
    for m in re.finditer(r"\b([a-z]+)(id|ids|ine|ines)\b", text):  # tyrannosaurid → 티라노사우루스과
        f = m[1].capitalize() + ("idae" if m[2].startswith("id") else "inae")
        if f in ko:
            out[m[0]] = f"{ko[f]} ({f})"
    return out


def prep(picked):
    for d in (W.IN, W.OUT):
        d.mkdir(parents=True, exist_ok=True)
    bins = []
    for g, _ in picked:
        w = W.wiki_of(g)
        paras = {f"{i}.{j}": p for i, s in enumerate(w["sections"]) for j, p in enumerate(s["paras"])}
        heads = {str(i): s["h"] for i, s in enumerate(w["sections"]) if s.get("h")}
        rec = dict(sci=g, ko=NAMES["ko"][g], group="FOSSIL", title=w["title"], url=w["url"], revision=w["revision"], site_facts=NAMES["info"][g],
                   glossary=glossary(" ".join([*paras.values(), g])), heads=heads, paras=paras, skipped=[])
        (W.IN / W.fname(g)).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        have = W.merged(g)
        stem, todo = g, {k: v for k, v in paras.items() if k not in have["ko"] and k not in have["omit"]}
        if have["ko"]:
            hd = {k: v for k, v in heads.items() if k not in have["heads"]}
            if not todo and not hd:
                continue
            stem += ".add"
            (W.IN / f"{stem}.json").write_text(json.dumps(dict(rec, paras=todo, heads=hd), ensure_ascii=False, indent=1), encoding="utf-8")
        c = sum(map(len, todo.values()))
        b = next((x for x in bins if x[0] + c <= W.BATCH), None)
        if not b:
            b = [0, []]
            bins.append(b)
        b[0] += c
        b[1].append(stem)
    (WORK / "fossil_batches.json").write_text(json.dumps([dict(chars=c, items=L) for c, L in bins], ensure_ascii=False, indent=0), encoding="utf-8")
    print("묶음", len(bins), [(c, len(L)) for c, L in bins])


if __name__ == "__main__":
    if not NAMES:
        sys.exit("이름표가 없다. 먼저 python scripts/build_fossil.py 를 돌린다.")
    if sys.argv[1] == "check":
        W.check()
    else:
        q = queue()
        if sys.argv[1] == "next":
            n, c = W.take(q, int(sys.argv[sys.argv.index("--chars") + 1]))
            prep(q[:n])
            print(f"이번 {n}속 {c:,}자", end=" · ")
        print(f"남은 전체 {len(q):,}속 {sum(c for _, c in q):,}자 · 다음: {[g for g, _ in q[:5]]}")
