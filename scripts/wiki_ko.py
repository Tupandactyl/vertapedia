"""영문 위키백과 본문의 한국어 번역 작업 도구. 결과는 data/wiki_ko/<학명>.json (사이트 생성 때 종 문서에 들어간다).

    python scripts/wiki_ko.py prep 학명1 학명2 ...   # 번역할 입력 만들기(translation_review/in/)
    python scripts/wiki_ko.py prep --korea           # 한국 기록종 가운데 아직 번역하지 않은 모든 종
    python scripts/wiki_ko.py next --chars 150000    # 합의 국명 종을 시트 순서대로, 원문 글자 수만큼 다음 작업으로 준비(batches.json)
                                                     # 글자 수의 30%는 파충류(--reptiles 0.3 으로 바꿀 수 있다)
    python scripts/wiki_ko.py status                 # 남은 양
    python scripts/wiki_ko.py check [--all]          # 새 번역본 검사 후 합치기(translation_review/out/ → data/wiki_ko/). --all 은 전부 다시

- 전문을 옮긴다. 일부만 번역된 문서는 빠진 문단만 <학명>.add 입력으로 만든다.
- 긴 문서는 나눠 <이름>.part1.json 처럼 저장해도 check 가 한 문서로 합친다.
- 번역본은 원문 판과 함께 따로 두므로, 위키 원문이 갱신되어도 그대로 보여 줄 수 있다.
- 번역본에 그때 쓴 국명 목록(names)을 함께 적는다. 시트의 국명이 바뀌면 사이트를 만들 때 scripts/ko_names.py 가 본문을 고친다.
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
IN, OUT, FINAL = ROOT / "translation_review" / "in", ROOT / "translation_review" / "out", DATA / "wiki_ko"
BATCH = 75000  # 한 묶음 원문 글자 수
REPTILE_SHARE = 0.3  # next: 한 회차 글자 수 가운데 파충류 몫(조류가 훨씬 많이 남아 있어도 파충류를 함께 진행)
# 숫자 대조에서 빼는 야드파운드 병기
IMPERIAL = re.compile(r"\([^()]*\b(?:in|ft|lb|mi|oz|yd|sq mi|mph|acres?|°F)\b[^()]*\)")
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
AGREED = ("consensus", "kos", "kshr")
LATER = ("proposal", "kos_held")  # 합의 국명 종이 다 끝나면 번역: 사이트에 실린 제안 국명  # 합의된 국명: 시트 합의본, 한국조류목록, 한국양서파충류학회
PUBLIC = ("수정", "확인 필요")
TYPES = PUBLIC + ("번역 메모",)


def load(p, default=None):
    p = Path(p)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def fname(sci):
    return sci.replace(" ", "_") + ".json"


def wiki_of(sci):
    return (load(DATA / "media" / fname(sci), {}) or {}).get("wiki") or {}


def seclen(s):
    return sum(len(p) for p in s.get("paras", []))


def merged(stem):
    """out/<학명>.json 과 조각(<학명>.part1.json, <학명>.add.part1.json ...)을 하나로"""
    tr = dict(ko={}, heads={}, notes=[], omit=[])
    for f in sorted(OUT.glob(stem + "*.json")):
        if f.stem != stem and not f.stem.startswith(stem + "."):
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        tr["ko"].update(d.get("ko", {}))
        tr["heads"].update(d.get("heads", {}))
        tr["notes"] += d.get("notes", [])
        tr["omit"] += d.get("omit", [])
        tr["date"] = d.get("date") or tr.get("date")
        tr["translator"] = d.get("translator") or tr.get("translator")
    return tr


def prep(names, again=()):
    sys.path.insert(0, str(ROOT / "scripts"))
    from ko_link import Linker

    IN.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    all_names = json.loads((DATA / "names.json").read_text(encoding="utf-8"))
    by = {t["sci"]: t for t in all_names}
    linker = Linker(all_names, groups=True)
    dist, bird_iucn, rng, auth = load(DATA / "distribution.json", {}), load(DATA / "bird_iucn.json", {}), load(DATA / "bird_range.json", {}), load(DATA / "bird_authority.json", {})
    famadj = {f[:-4].lower() + "id": f for f, t in by.items() if t["rank"] == "family" and t.get("name") and f.endswith("idae")}
    report = []
    for sci in names:
        t, w = by[sci], wiki_of(sci)
        secs = w.get("sections") or []
        keep = set(range(len(secs)))
        gloss, seen, paras, heads = {}, set(), {}, {}
        for i, s in enumerate(secs):
            if i not in keep:
                continue
            if s.get("h"):
                heads[str(i)] = s["h"]
            for j, p in enumerate(s["paras"]):
                paras[f"{i}.{j}"] = p
                linked = linker.paragraph(p, seen)
                for x in [] if isinstance(linked, str) else linked:
                    if isinstance(x, list) and x[2] == "c":  # 무리 이름: 괄호 꼴이 아니어야 names 기록(국명 대체)에 안 들어간다
                        gloss[x[1]] = f"{x[0]} [무리 이름. 과 국명 {by[x[3]]['name']} {x[3]}]"
                    elif isinstance(x, list):
                        gloss[x[1]] = f"{x[0]} ({x[3]})"
                # 과 형용사(estrildid, fringillids): 과 국명을 짐작하지 않도록 사이트 과 이름을 넣는다(2026-11-24)
                for a in re.findall(r"\b([a-z]{3,}id)s?\b", p):
                    f = famadj.get(a)
                    if f and a not in gloss:
                        gloss[a] = f"{by[f]['name']} ({f})"
        rec = dict(sci=sci, ko=t.get("name"), group=t["group"], title=w.get("title"), url=w.get("url"), revision=w.get("revision"),
                   site_facts=dict(iucn=bird_iucn.get(sci) if t["group"] == "AVES" else (dist.get(sci) or {}).get("iucn"),
                                   avilist_range=rng.get(sci), authority=auth.get(sci), kos=t.get("kos"),
                                   family=dict(sci=t.get("family"), ko=(by.get(t.get("family")) or {}).get("name")),
                                   order=dict(sci=t.get("order"), ko=(by.get(t.get("order")) or {}).get("name")),
                                   subspecies=[s.get("sci") for s in t.get("subspecies") or []],
                                   gbif_korea_records=((dist.get(sci) or {}).get("c") or {}).get("KR")),
                   glossary=gloss, heads=heads, paras=paras,
                   skipped=[s.get("h") for i, s in enumerate(secs) if i not in keep and s.get("h")])
        (IN / fname(sci)).write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
        stem = sci.replace(" ", "_")
        if sci in again:  # 원문이 늘어난 문서: 옛 번역 조각은 translation_review/old/ 로 옮기고 처음부터
            (ROOT / "translation_review" / "old").mkdir(exist_ok=True)
            for x in OUT.glob(stem + "*.json"):
                if x.stem == stem or x.stem.startswith(stem + "."):
                    x.replace(ROOT / "translation_review" / "old" / x.name)
        have = merged(stem)
        if have["ko"]:  # 일부만 번역된 문서: 빠진 문단만 따로
            todo = {k: v for k, v in paras.items() if k not in have["ko"] and k not in have["omit"]}
            hd = {k: v for k, v in heads.items() if k not in have["heads"]}
            if not todo and not hd:
                continue
            (IN / f"{stem}.add.json").write_text(json.dumps(dict(rec, paras=todo, heads=hd), ensure_ascii=False, indent=1), encoding="utf-8")
            stem += ".add"
            paras = todo
        report.append((stem, sum(len(p) for p in paras.values())))
    # 묶음 나누기: 분량이 고르도록
    bins = []
    for stem, c in sorted(report, key=lambda r: -r[1]):
        b = next((x for x in bins if x[0] + c <= BATCH), None)
        if not b:
            b = [0, []]
            bins.append(b)
        b[0] += c
        b[1].append(stem)
    (ROOT / "translation_review" / "batches.json").write_text(json.dumps([dict(chars=c, items=L) for c, L in bins], ensure_ascii=False, indent=0), encoding="utf-8")
    print("묶음", len(bins), "· 문서", len(report), "· 합계", sum(c for _, c in report), "· 가장 큰 묶음", max((c for c, _ in bins), default=0))


def names_used(src):
    """번역 입력에 있던 국명: {학명: [국명]}"""
    used = {src["sci"]: [src["ko"]]} if src.get("ko") else {}
    for v in src.get("glossary", {}).values():
        m = re.fullmatch(r"(.+) \((.+)\)", v)
        if m and m[1] not in used.setdefault(m[2], []):
            used[m[2]].append(m[1])
    return used


def queue():
    """번역할 차례: 위키 본문이 있고 번역본이 없는 종. 합의 국명 종을 먼저(시트 순서), 그다음 사이트에 실린 제안·보류 국명 종,
    그다음 국명과 상관없이 사진이 있는 종, 마지막으로 사진이 없는 종.
    제안 국명이 나중에 바뀌어도 번역본의 names 기록으로 새 국명이 들어간다(ko_names.py)."""
    names = [t for t in load(DATA / "names.json", []) if t.get("rank") == "species" and not (FINAL / fname(t["sci"])).exists()]
    out, seen = [], set()
    per_genus, species = {}, {t["sci"] for t in load(DATA / "names.json", []) if t.get("rank") == "species"}
    for t in load(DATA / "names.json", []):
        if t.get("rank") == "species":
            per_genus[t["sci"].split()[0]] = per_genus.get(t["sci"].split()[0], 0) + 1
    shared = shared_bird_docs()
    # 3순위(2026-11-24): 국명이 없거나 미확정이어도 사진과 위키 문서가 있는 종
    # 4순위(2026-12-11): 사진이 없어도 위키 문서가 있는 종
    for ok in (lambda t: t.get("status") in AGREED, lambda t: t.get("status") in LATER and t.get("name"), has_photo,
               lambda t: True):
        for t in names:
            if t["sci"] in seen or not ok(t):
                continue
            m = load(DATA / "media" / fname(t["sci"]), {}) or {}
            w = m.get("wiki") or {}
            # 종 문서가 없어 속 문서로 넘어간 경우(예: Draco taeniopterus → Draco (lizard)): 여러 종이 있는 속이면 번역하지 않는다
            # 사이트의 다른 종 문서로 넘어간 경우(예: Draco reticulatus → Draco guentheri)도 번역하지 않는다
            genus, title = t["sci"].split()[0], re.sub(r" \(.*\)$", "", w.get("title") or "")
            if (title == genus and per_genus.get(genus, 0) > 1) or (title != t["sci"] and title in species):
                continue
            # 조류: 영명 제목 문서 하나를 여러 종이 함께 쓰면(분리 전 종 문서, 예: Halcyon gularis → White-throated kingfisher)
            # 사이트 영명이 문서 제목과 같은 종만 번역한다
            if t["sci"] in shared:
                continue
            if w.get("sections"):
                seen.add(t["sci"])
                out.append((t["sci"], sum(len(p) for s in w["sections"] for p in s["paras"])))
    # 5순위(2026-12-29): 번역한 뒤 원문이 크게 늘어난 문서. 문단 번호가 바뀌었을 수 있어 처음부터 다시 번역한다
    out += [(s, c) for s, c in grown() if s not in seen]
    return out


def grown():
    """번역본과 같은 위키 문서이고 그 뒤 원문 판이 바뀌었는데, 지금 원문 문단이 번역본보다 2개 이상 많고 번역본이 원문 문단의 70%에 못 미치는 종"""
    out = []
    for t in load(DATA / "names.json", []):
        if t.get("rank") != "species":
            continue
        tr = load(FINAL / fname(t["sci"]))
        if not tr:
            continue
        w = wiki_of(t["sci"])
        # 지금 원문 판을 이미 번역했으면 넘어간다(번역하며 문단을 일부러 합치거나 뺀 문서가 다시 잡히지 않게)
        if not w.get("sections") or tr.get("title") != w.get("title") or tr.get("revision") == w.get("revision"):
            continue
        n_src = sum(len(s["paras"]) for s in w["sections"])
        n_tr = sum(len(s.get("paras", [])) for s in tr.get("sections", []))
        if n_src >= n_tr + 2 and n_tr < n_src * 0.7:
            out.append((t["sci"], sum(len(p) for s in w["sections"] for p in s["paras"])))
    return out


def shared_bird_docs():
    """여러 조류 종이 같은 위키 문서를 가리킬 때, 사이트 영명이 문서 제목과 다른 종(그 문서의 주인이 아닌 종)"""
    birds = [t for t in load(DATA / "names.json", []) if t.get("rank") == "species" and t.get("group") == "AVES"]
    by = {}
    for t in birds:
        title = ((load(DATA / "media" / fname(t["sci"]), {}) or {}).get("wiki") or {}).get("title")
        if title:
            by.setdefault(re.sub(r" \(.*\)$", "", title).lower(), []).append(t)
    return {t["sci"] for title, ts in by.items() if len(ts) > 1 for t in ts if (t.get("en") or "").lower() != title}


def has_photo(t):
    m = load(DATA / "media" / fname(t["sci"]), {}) or {}
    return bool(m.get("photos") or m.get("curated") or m.get("commons"))


def by_group(q):
    grp = {t["sci"]: t["group"] for t in load(DATA / "names.json", []) if t.get("rank") == "species"}
    out = {"AVES": [], "REPTILIA": []}
    for sci, c in q:
        out.setdefault(grp.get(sci), []).append((sci, c))
    return out


def take(lst, budget, start=0):
    """lst[start:]에서 시트 순서대로 budget 글자까지(첫 종은 길어도 넣는다). (고른 수, 글자 수)"""
    n, total = 0, 0
    if budget <= 0:  # --reptiles 1 이나 0 으로 한쪽만 돌릴 때 다른 쪽은 한 종도 넣지 않는다
        return n, total
    for sci, c in lst[start:]:
        if (n or start) and total + c > budget:
            break
        n += 1
        total += c
    return n, total


def next_batch(chars, reptile_share=REPTILE_SHARE):
    """조류와 파충류를 따로 시트 순서대로. 글자 수의 reptile_share는 파충류, 나머지는 조류.
    한쪽이 모자라면 남은 몫을 다른 쪽이 쓴다."""
    q = queue()
    g = by_group(q)
    birds, reps = g["AVES"], g["REPTILIA"]
    nr, cr = take(reps, chars * reptile_share)
    nb, cb = take(birds, chars - cr if reptile_share < 1 else 0)
    if nb == len(birds) and nr < len(reps) and reptile_share > 0:  # 조류가 다 끝났으면 파충류로 채운다
        k, c = take(reps, chars - cb - cr, nr)
        nr, cr = nr + k, cr + c
    picked = [s for s, _ in birds[:nb]] + [s for s, _ in reps[:nr]]
    prep(picked, again={s for s, _ in grown()} & set(picked))
    print(f"이번 {len(picked)}종 {cb + cr:,}자 (조류 {nb}종 {cb:,}자 · 파충류 {nr}종 {cr:,}자)"
          f" · 남은 전체 {len(q):,}종 {sum(c for _, c in q):,}자")


SPELLING = {k: v for k, v in load(DATA / "ko_spelling.json", {}).items() if not k.startswith("_")}


def spell(text):
    """버타피디아 표기로: 도마뱀붙이 → 도마뱀부치 (data/ko_spelling.json). 바꾼 글자 수도 받침이 같아 조사는 그대로 둔다."""
    for a, b in SPELLING.items():
        text = text.replace(a, b)
    return text


def spelling():
    """이미 합친 번역본 전체에 표기 교정을 적용한다."""
    n = 0
    for f in FINAL.glob("*.json"):
        s = f.read_text(encoding="utf-8")
        d = json.loads(s)
        for sec in d["sections"]:
            sec["h"] = sec["h"] and spell(sec["h"])
            for p in sec["paras"]:
                p["text"] = spell(p["text"])
        for x in d["notes"]:
            x["text"] = spell(x["text"])
        t = json.dumps(d, ensure_ascii=False, indent=1)
        if t != s:
            f.write_text(t, encoding="utf-8")
            n += 1
    print(f"표기 교정 {n}종")


def check():
    FINAL.mkdir(parents=True, exist_ok=True)
    bad = ok = 0
    for f in sorted({OUT / (x.name.split(".")[0] + ".json") for x in OUT.glob("*.json")}):
        sci = f.stem.replace("_", " ")
        parts = [x for x in OUT.glob(f.stem + "*.json") if x.stem == f.stem or x.stem.startswith(f.stem + ".")]
        if "--all" not in sys.argv and (FINAL / f.name).exists() and (FINAL / f.name).stat().st_mtime >= max(x.stat().st_mtime for x in parts):
            continue  # 합친 뒤로 바뀌지 않은 번역본
        src = load(IN / f.name)
        if src is None:  # 처음 10종처럼 입력 파일이 없으면 만들어 둔 번역본을 그대로 검사
            print("입력 없음:", f.name)
            bad += 1
            continue
        tr = merged(f.stem)
        errs = []
        ko, heads, notes = tr.get("ko", {}), tr.get("heads", {}), tr.get("notes", [])
        ko = {k: spell(v) for k, v in ko.items()}
        heads = {k: v and spell(v) for k, v in heads.items()}
        notes = [dict(n, text=spell(n.get("text", ""))) if isinstance(n, dict) else {"type": "번역 메모", "text": spell(str(n))} for n in (notes if isinstance(notes, list) else [notes])]
        # omit: 일부러 뺀 문단(끊긴 문단을 앞 문단에 합쳤거나, 다른 문서를 가리키기만 하는 문장)
        src["paras"] = {k: v for k, v in src["paras"].items() if k not in tr.get("omit", [])}
        missing = [k for k in src["paras"] if not (ko.get(k) or "").strip()]
        # 작업 중인 문서: 옮긴 절만 싣고 나머지는 옮기지 않은 절로 적는다(첫 문단은 있어야 한다)
        partial = "--partial" in sys.argv and missing and "0.0" in ko
        if partial:
            gone = {int(k.split(".")[0]) for k in missing}
            src["skipped"] = [src["heads"][str(i)] for i in sorted(gone) if str(i) in src["heads"]]
            src["paras"] = {k: v for k, v in src["paras"].items() if k not in missing}
            src["heads"] = {k: v for k, v in src["heads"].items() if k in heads}
            notes = [n for n in notes if n.get("ref") in ko]
            ko = {k: v for k, v in ko.items() if k in src["paras"]}
            notes = [n for n in notes if n.get("ref") in ko]
        else:
            errs += [f"문단 없음 {k}" for k in missing]
        errs += [f"남는 문단 {k}" for k in ko if k not in src["paras"]]
        errs += [f"제목 없음 {k}" for k in src["heads"] if not (heads.get(k) or "").strip()]
        errs += [f"주석 종류 {n.get('type')}" for n in notes if n.get("type") not in TYPES]
        errs += [f"주석 위치 {n.get('ref')}" for n in notes if n.get("ref") not in ko]
        warn = []
        for k, p in src["paras"].items():
            for num in NUM.findall(IMPERIAL.sub("", p)):
                num = num.rstrip(",")
                if num not in ko.get(k, "") and num.replace(",", "") not in ko.get(k, "").replace(",", ""):
                    warn.append(f"{k}:{num}")
            if len(p) > 80 and len(ko.get(k, "")) < len(p) * 0.25:
                warn.append(f"{k}:짧음")
            if re.search(r"[A-Za-z]{4,} [a-z]{4,} [a-z]{4,} [a-z]{4,}", re.sub(r"\*[^*]+\*", "", ko.get(k, ""))):
                warn.append(f"{k}:영어 문장?")
        if errs:
            bad += 1
            print("오류", sci, errs[:8])
            continue
        secs_by = {}
        for k in src["paras"]:
            secs_by.setdefault(int(k.split(".")[0]), []).append(k)
        w = wiki_of(sci)
        levels = [s.get("level") for s in w.get("sections") or []]
        sections = [dict(h=heads.get(str(i)), en=src["heads"].get(str(i)), level=levels[i] if i < len(levels) else 2,
                         paras=[dict(ref=k, text=ko[k]) for k in refs]) for i, refs in sorted(secs_by.items())]
        final = dict(sci=sci, title=src["title"], url=src["url"], revision=src["revision"], translator=tr.get("translator") or "Claude", date=tr.get("date") or date.today().isoformat(),
                     names=names_used(src), sections=sections, skipped=src.get("skipped") or [], notes=notes)
        (FINAL / f.name).write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
        ok += 1
        if warn:
            print("확인", sci, warn[:12])
    print(f"합침 {ok} · 오류 {bad}")


if __name__ == "__main__":
    if sys.argv[1] == "prep":
        if "--korea" in sys.argv:
            ksci = {k.get("sheet_sci") for k in load(DATA / "kshr.json", [])}
            names = [t["sci"] for t in load(DATA / "names.json", []) if t.get("rank") == "species" and (t.get("kos") or t["sci"] in ksci)]
            prep([s for s in names if wiki_of(s).get("sections")])
        else:
            prep([a for a in sys.argv[2:] if not a.startswith("--")])
    elif sys.argv[1] == "spelling":
        spelling()
    elif sys.argv[1] == "next":
        share = float(sys.argv[sys.argv.index("--reptiles") + 1]) if "--reptiles" in sys.argv else REPTILE_SHARE
        next_batch(int(sys.argv[sys.argv.index("--chars") + 1]), share)
    elif sys.argv[1] == "status":
        q = queue()
        g = by_group(q)
        print(f"남은 {len(q):,}종 {sum(c for _, c in q):,}자 (조류 {len(g['AVES']):,}종 · 파충류 {len(g['REPTILIA']):,}종)"
              f" · 다음: {[s for s, _ in g['AVES'][:2] + g['REPTILIA'][:2]]}")
    else:
        check()
