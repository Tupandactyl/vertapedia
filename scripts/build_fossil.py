"""공룡·익룡 속 문서(site/genus/*.html)와 모아보기(site/fossil.html), 검색 목록(site/data/fossil.min.json).

build_site.py 다음에 돌린다(site/sp.js 와 사이트맵을 고쳐 쓴다). 이름·관용명·명칭 근거·비고·종의 한글 표기는 파충류 시트의
익룡·용각류·수각류·조반류 탭, 분류·종·이명·산지는 data/fossil.json(PBDB), 사진·본문은 data/fossil_media, 번역은 data/fossil_ko.
일반 종 문서에는 아무것도 더하지 않는다: 화석 문서만 fossil.js(sp.js 를 고친 사본)와 fossil.css 를 읽는다.
"""
import collections
import html
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import openpyxl

import fossil_tree
import ko_names

ROOT = Path(__file__).resolve().parent.parent
DATA, SITE = ROOT / "data", ROOT / "site"
URL = "https://vertapedia.org/"
load = lambda p, d=None: json.loads(p.read_text(encoding="utf-8")) if p.exists() else d
dump = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
e = lambda s: html.escape(str(s or ""), quote=True)
TABS = {"익룡": ("Pterosauria", "익룡"), "용각류": ("Sauropodomorpha", "공룡"), "수각류": ("Theropoda", "공룡"), "조반류": ("Ornithischia", "공룡")}
FORM = {"Hell Creek": "헬크릭층", "Lance": "랜스층", "Denver": "덴버층", "Ferris": "페리스층", "Scollard": "스콜라드층", "Frenchman": "프렌치맨층",
        "Dinosaur Park": "다이노소어파크층", "Laramie": "래러미층", "Ilseongsan": "일성산층", "Morrison": "모리슨층", "Tendaguru": "텐다구루층", "Kadzi": "카지층",
        "Süntel": "쥔텔층", "Niobrara": "나이오브라라층", "Pierre Shale": "피어셰일층", "Merchantville": "머천트빌층", "Sharon Springs": "샤론스프링스층"}

PBDB = load(DATA / "fossil.json")
F, KO = PBDB["genera"], load(DATA / "fossil_ko.json")
UNITS = load(DATA / "fossil_timescale.json")["units"]
UID = {u["id"]: u for u in UNITS}
AGES = [u for u in UNITS if u["rank"] == "age"]
PERIODS = [[u["ko"], u["color"], u["base"], u["top"]] for u in sorted(UNITS, key=lambda u: -u["base"]) if u["ko"] in ("트라이아스기", "쥐라기", "백악기")]
EPOCHS = [[UID[u["parent"]]["ko"], u["ko"], u["en"], u["color"], u["base"], u["top"]] for u in sorted(UNITS, key=lambda u: -u["base"])
          if u["rank"] == "epoch" and UID.get(u["parent"], {}).get("ko") in ("트라이아스기", "쥐라기", "백악기")]
REGION = load(DATA / "region_ko.json", {})
CC = {"UK": "GB", "AA": "AQ"}
# 분포용 지역 이름(중국 중남부 등)이 아니라 나라 이름으로 적는다
LAND = {"US": "미국", "CN": "중국", "CA": "캐나다", "MX": "멕시코", "AR": "아르헨티나", "BR": "브라질", "ES": "스페인", "PT": "포르투갈", "JP": "일본", "AU": "호주",
        "IN": "인도", "ID": "인도네시아", "RU": "러시아", "EC": "에콰도르", "AQ": "남극", "O2": "공해"}
# 이름이 유래한 속의 철자가 과 이름과 다르거나 시트에 없는 과
FAM = {"Anchiornithidae": "Anchiornis", "Caudipterygidae": "Caudipteryx", "Ctenochasmatidae": "Ctenochasma", "Dimorphodontidae": "Dimorphodon", "Euhelopodidae": "Euhelopus",
       "Fabrosauridae": "Fabrosaurus", "Sauropodidae": "Sauropus", "Hypsilophodontidae": "Hypsilophodon", "Lonchodraconidae": "Lonchodraco", "Protazhdarchidae": "Protazhdarcho", "Pteranodontidae": "Pteranodon",
       "Rhabdodontidae": "Rhabdodon", "Iguanodontidae": "Iguanodon", "Ceratopsidae": "Ceratops", "Troodontidae": "Troodon", "Scansoriopterygidae": "Scansoriopteryx", "Sinosauropterygidae": "Sinosauropteryx", "Caenagnathidae": "Caenagnathus", "Plateosauridae": "Plateosaurus"}


def country(c):
    c = CC.get(c, c)
    v = LAND.get(c) or REGION.get(c) or c
    return v if isinstance(v, str) else v.get("ko") or c


# --- 시트 ---
wb = openpyxl.load_workbook(DATA / "reptiles.xlsx", read_only=True, data_only=True)
rows = []
for tab in TABS:
    it = wb[tab].iter_rows(values_only=True)
    head = [str(x or "").strip() for x in next(it)]
    for r in it:
        d = {h: str(v).strip() if v is not None else "" for h, v in zip(head, r)}
        if d.get("학명"):
            rows.append(dict(d, tab=tab))
NAME = {r["학명"]: r["한글 표기"] or KO.get(r["학명"]) or r["학명"] for r in rows}
SPKO = {}
for r in rows:
    a, b = [x.strip() for x in r["종"].split(",")], [x.strip() for x in r["종 한글 표기"].split(",")]
    if len(a) == len(b):
        SPKO.update({x: y for x, y in zip(a, b) if y})


def ko_sp(s):
    g, *rest = s.split(" ", 1)
    auto = " ".join([NAME.get(g, KO.get(g, g))] + ([KO.get(s, s).split(" ", 1)[-1]] if rest else []))
    return SPKO.get(s) or auto


TYPEG = {}  # 과 → 모식속(이름이 유래한 속)


def fam_ko(f):
    """과 이름: 이름이 유래한 속의 한글 표기 + 과"""
    stem = f[:-4]
    if f in FAM:
        TYPEG[f] = FAM[f]
        k = NAME.get(FAM[f]) or KO.get(FAM[f]) or {"Fabrosaurus": "파브로사우루스", "Ceratops": "케라톱스", "Troodon": "트로돈", "Protazhdarcho": "프로타즈다르코"}.get(FAM[f])
        return k and k + "과"
    c = [g for g in set(NAME) | {k for k in KO if " " not in k} if g.startswith(stem) and len(g) - len(stem) <= 4 and (g in NAME or not re.search("(ia|idae|inae|ini|oidea)$", g))]
    if not c:
        return None
    g = TYPEG[f] = min(c, key=lambda g: (len(g), g))
    return NAME.get(g, KO.get(g)) + "과"


def ma(x):
    n = round(x * 100)
    if n < 10000:
        return f"{n}만"
    return f"{n // 10000}억" + (f" {n % 10000}만" if n % 10000 else "")


def ages(a, b):
    return sorted((u for u in AGES if u["base"] > b + .05 and u["top"] < a - .05), key=lambda u: -u["base"])


def epochs(st):
    return list(dict.fromkeys(UID[u["parent"]]["full"] for u in st if u["parent"] in UID))


# 지도·발굴지 그림은 빼고, 여러 종을 모아 그린 그림은 맨 뒤로 보낸다
NOT = re.compile(r"\b(maps?|quarry|localit(y|ies)|geological setting)\b", re.I)
GROUP = re.compile(r"\b(fauna|diversity|comparison|compared|teeth)\b|\bformation (v\d|sao)|sao khua", re.I)
ORDER = ["화석", "복원도", "골격 그림", "그 외"]
SKIP = load(DATA / "fossil_photo_skip.json", {})  # {속: [파일 이름]} 사람이 보고 뺀 그림


def photos(g, ps):
    name = lambda p: unquote(p["page"]).split("File:")[-1].rsplit(".", 1)[0].replace("_", " ")
    ps = [p for p in ps if not NOT.search(name(p)) and name(p) not in SKIP.get(g, [])]
    many = lambda p: bool(GROUP.search(name(p))) and g.lower() not in name(p).lower()
    return sorted(ps, key=lambda p: (many(p), ORDER.index(p["kind"])))


def rec(r, i):
    g, tab = r["학명"], r["tab"]
    x, m = F.get(g) or {}, load(DATA / "fossil_media" / f"{g}.json", {}) or {}
    sp = x.get("sp") or []
    note = r.get("비고", "")
    syn_to = re.search(r"이명\(synonym\) → (\w+)", note)
    lo = [s["ma"] for s in sp if s["ma"][0]]
    if not lo and syn_to:
        want = {v[2] for v in x.get("moved", [])}
        lo = [s["ma"] for s in (F.get(syn_to[1]) or {}).get("sp", []) if s["sci"] in want and s["ma"][0]]
    if not lo and (x.get("ma") or [None])[0]:
        lo = [x["ma"]]
    age = [max(v[0] for v in lo), min(v[1] for v in lo)] if lo else None
    st = ages(*age) if age else []
    occ = x.get("occ") or []
    cc, fm = collections.Counter(country(o[5]) for o in occ if o[5]), collections.Counter(FORM.get(o[6], o[6]) for o in occ if o[6])
    mid = sorted((o[7] + o[8]) / 2 for o in occ if o[7])
    at = max(65, min(255, 5 * round((mid[len(mid) // 2] if mid else (sum(age) / 2 if age else 100)) / 5)))
    typ = x.get("type")
    species = sorted((dict(sci=s["sci"], ko=ko_sp(s["sci"]), author=s["au"], type=s["sci"] == typ or (len(sp) == 1), syn=s["syn"]) for s in sp),
                     key=lambda s: (not s["type"], s["sci"]))
    moved = [dict(sci=n, ko=ko_sp(n), author=au, to=a, rel=("의문명" if "nomen dubium" in d else "무효명" if "nomen" in d else "이명" if "synonym" in d else "옮김"), page=a.split()[0] in NAME, rk=rk)
             for n, au, a, d, rk in x.get("moved", []) if "subgroup" not in d] if not sp else []
    fam = r["과"] or None
    f = dict(age=age, stages=[[u["ko"], u["color"], u["en"], UID[u["parent"]]["full"]] for u in st], epoch=epochs(st), pts=[o[:5] for o in occ], ma=at, cc=cc.most_common(), fm=fm.most_common(8),
             species=species, moved=moved, note=note or None, tab=tab)
    w, k = m.get("wiki"), load(DATA / "fossil_ko" / f"{g}.json")
    d = dict(group="FOSSIL", sci=g, name=NAME[g], status="translit", en=None, author=r["명명자"] or x.get("au"), rationale=r.get("명칭 근거") or None,
             refs=dict(trade=r["관용명"] or None), photos=photos(g, m.get("photos") or []), fetched=m.get("fetched"), iucn=None, fossil=f,
             fam=[fam, fam_ko(fam)] if fam else None, wiki=w, pos=[i + 1, len(rows)])
    if k and w:
        # 번역 뒤 시트에서 바뀐 이름은 번역 때의 이름 기록(names)과 견주어 고친다(scripts/ko_names.py)
        wanted = ko_names.plan(k.get("names") or {}, lambda s: (ALLKO[s],) * 2 if ALLKO.get(s) else None)[0]
        fix = lambda s: ko_names.apply(s, wanted)
        notes = [n for n in k.get("notes") or [] if n["type"] != "번역 메모"]
        para = lambda p: dict(p=fix(p), n=[]) if isinstance(p, str) else dict(p=fix(p["text"]), n=[i + 1 for i, n in enumerate(notes) if n["ref"] == p["ref"]])
        d["wiki_ko"] = dict(revision=k["revision"], date=k["date"], translator=k["translator"], skipped=["첫머리와 일부 절만 옮김"] if k.get("partial") else [], renamed=[],
                            notes=[dict(type=n["type"], text=fix(n["text"])) for n in notes],
                            sections=[dict(h=s["h"], level=s["level"], paras=[para(p) for p in s["paras"]]) for s in k["sections"]])
    where = "·".join(c for c, _ in cc.most_common(3))
    ep = "~".join([f["epoch"][0], f["epoch"][-1]] if len(f["epoch"]) > 1 else f["epoch"])
    kind = {"익룡": "익룡", "용각류": "용각형류 공룡", "수각류": "수각류 공룡", "조반류": "조반류 공룡"}[tab]
    head = f"{NAME[g]}({g})는 " if (ord(NAME[g][-1]) - 0xAC00) % 28 == 0 else f"{NAME[g]}({g})은 "
    d["sum"] = head + (f"{ep}에 " if ep else "") + (f"지금의 {where}{' 등' if len(cc) > 3 else ''}에 살았던 " if where else "살았던 " if ep else "") + f"{kind}의 한 속이다." + (
        f" 유효한 종은 {len(species)}종이다." if len(species) > 1 else f" 유효한 종은 {species[0]['ko']}({species[0]['sci']}) 하나다." if species else "")
    return d


# 번역에 쓰는 이름표: 속·종·과(시트와 변환 규칙). 번역 폴더가 있는 PC 에서만 파일로 쓴다(scripts/fossil_ko.py)
ALLKO = {**NAME, "Theropoda": "수각류", "Sauropoda": "용각류", "Sauropodomorpha": "용각형류", "Ornithischia": "조반류", "Saurischia": "용반류", "Ornithopoda": "조각류"}  # 이름이 정해지지 않은 상위 분류군은 학명 그대로 둔다
for r in rows:
    for s in [s for x in (F.get(r["학명"]) or {}).get("sp") or [] for s in [x["sci"]] + [y if isinstance(y, str) else y[0] for y in x.get("syn") or []] if s == x["sci"] or s in KO] + [x.strip() for x in r["종"].split(",") if x.strip()]:
        ALLKO[s] = ko_sp(s)
    for v in (F.get(r["학명"]) or {}).get("moved", []):  # 이명·옮긴 종(알리오라무스 알타이)도 본문에 자주 나온다
        if v[0] in KO:
            ALLKO.setdefault(v[0], ko_sp(v[0]))
    if r["과"] and fam_ko(r["과"]):
        ALLKO[r["과"]] = fam_ko(r["과"])
recs = [rec(r, i) for i, r in enumerate(rows)]
if (ROOT / "translation_review").exists():
    (ROOT / "translation_review" / "fossil_names.json").write_text(dump(dict(
        ko=ALLKO, order=[[r["학명"], bool(r["관용명"]), not r.get("비고", "").startswith(fossil_tree.INVALID)] for r in rows],
        info={d["sci"]: dict(group=d["fossil"]["tab"], family=d["fam"], age_ma=d["fossil"]["age"], epoch=d["fossil"]["epoch"], stages=[s[0] for s in d["fossil"]["stages"]],
                             species=[[s["sci"], s["ko"], s["author"]] for s in d["fossil"]["species"]], author=d["author"], status=d["fossil"]["note"]) for d in recs})), encoding="utf-8")
if "--names" in sys.argv:  # 번역용 이름표만 만들고 끝낸다(사이트를 짓지 않은 클라우드 세션)
    sys.exit(print("이름표", len(recs)))
# 순서: 탭 → 과(가장 이른 출현 시기가 오래된 순, 과 미정은 끝) → 속(출현 시기 순, 시대 자료가 없으면 끝).
# 과의 시기는 유효한 속으로만 잰다(이명·의문명뿐인 과는 그 속들로)
valid = lambda d: not (d["fossil"]["note"] or "").startswith(fossil_tree.INVALID)
FKEY = lambda d: (d["fossil"]["tab"], d["fam"] and d["fam"][0])
SPAN = {}
for only in (True, False):
    got = collections.defaultdict(list)
    for d in recs:
        if d["fossil"]["age"] and (valid(d) or not only):
            got[FKEY(d)].append(d["fossil"]["age"])
    for k, v in got.items():
        SPAN.setdefault(k, [max(a[0] for a in v), min(a[1] for a in v)])
first = lambda a: (-a[0], -a[1]) if a else (1, 0)
recs.sort(key=lambda d: (list(TABS).index(d["fossil"]["tab"]), d["fam"] is None, first(SPAN.get(FKEY(d))), (d["fam"] or [""])[0], first(d["fossil"]["age"]), d["name"]))
for i, d in enumerate(recs):
    d["pos"][0] = i + 1
nb = lambda d: dict(sci=d["sci"], name=d["name"])
for i, d in enumerate(recs):
    d["prev"], d["next"] = nb(recs[i - 1]), nb(recs[(i + 1) % len(recs)])

# --- fossil.js: sp.js 를 고친 사본 ---
js = (SITE / "sp.js").read_text(encoding="utf-8").replace("\r\n", "\n")


def sub(a, b):
    global js
    assert js.count(a) >= 1, "sp.js 가 바뀌어 화석 문서용으로 고칠 자리를 찾지 못함: " + a[:80]
    js = js.replace(a, b, 1)


sub("split:'국명 없음'", "split:'국명 없음',translit:'학명 한글 표기'")
sub("const link=x=>pageUrl('sp',x.sci);", "const link=x=>'genus/'+encodeURIComponent(x.sci)+'.html';")
sub("function render(d){", "function render(d){d.subspecies=null;")
sub("].filter(Boolean);\n  const chips=[];", "].filter(Boolean);{crumb.length=0;crumb.push(...crumbsOf(d))}\n  const chips=chipsOf(d);")
sub("const dist=distCard(d);", "const dist=siteCard(d);")
sub("${iucnCard(d)}", "${ageCard(d)}")
sub('<div class="more">${ssp}', '<div class="more">${spCard(d)}')
sub("<h3>국명</h3>", "<h3>한글 표기</h3>")
sub("${desc}</section>", "${d.wiki_ko?'':`<p class=\"fsum\">${esc(d.sum)}</p>`}${desc}</section>")
sub("['국내 관용명',d.refs.trade]", "['관용명',d.refs.trade]")
sub("<figcaption>${esc(credit(p))}", "<figcaption>${p.kind?`<b class=\"kd\">${esc(p.kind)}</b> `:''}${esc(credit(p))}")
sub("  drawDist(d);", "  drawSites(d);")
sub("'‹ 이전 종'", "'‹ 이전 속'")
sub("'다음 종 ›'", "'다음 속 ›'")
sub("then(t=>{TREE=t;drawTree()})", "then(t=>fetch('data/fossil.drawer.json').then(r=>r.json()).then(f=>{t.F=f;TREE=t;drawTree()}))")
sub("const g=CUR.group==='AVES'?['A','R']:['R','A'];VTree(document.getElementById('tree'),TREE,{groups:g,folded:[g[1]],", "VTree(document.getElementById('tree'),TREE,{groups:['F','R','A'],folded:['R','A'],")
sub("  if(w)links.push(", "  links.push(`<li><a href=\"https://paleobiodb.org/classic/basicTaxonInfo?taxon_name=${encodeURIComponent(d.sci)}\" target=\"_blank\" rel=\"noopener\">Paleobiology Database ↗</a><small>분류, 산지, 문헌</small></li>`);if(ph.length)links.push(`<li><a href=\"https://commons.wikimedia.org/wiki/Category:${encodeURIComponent(d.sci)}\" target=\"_blank\" rel=\"noopener\">Wikimedia Commons ↗</a><small>화석 사진, 복원도</small></li>`);\n  if(w)links.push(")
sub("function admCover(){", "function admCover(){return;")
sub("fetch(`sp/${encodeURIComponent(sci)}.html`", "fetch(`genus/${encodeURIComponent(sci)}.html`")
sub(r"!/\/sp\/[^/]+\.html$/", r"!/\/genus\/[^/]+\.html$/")
js += (SITE / "fossil.part.js").read_text(encoding="utf-8").replace("\r\n", "\n").replace("/*PERIODS*/null", dump(PERIODS)).replace("/*TABS*/null", dump(TABS)).replace("/*EPOCHS*/null", dump(EPOCHS))
(SITE / "fossil.js").write_text(js, encoding="utf-8")

# --- 문서 틀: 종 문서와 같은 틀 ---
KST = timezone(timedelta(hours=9))
tpl = (SITE / "sp.template.html").read_text(encoding="utf-8")
c0, c1, j0, j1 = tpl.index("<style>"), tpl.index("</style>"), tpl.rindex("<script>"), tpl.rindex("</script>")
shell = (tpl[:c0] + '<link rel="stylesheet" href="sp.css">' + tpl[c1 + 8:j0] + '<script src="fossil.js"></script>' + tpl[j1 + 9:])
shell = shell.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="../">', 1)
assert '<link rel="stylesheet" href="vp.css">' in shell
shell = shell.replace('<link rel="stylesheet" href="vp.css">', '<link rel="stylesheet" href="vp.css"><link rel="stylesheet" href="fossil.css">', 1)
EMPTY = '<main class="wrap" id="main"><p class="empty">불러오는 중입니다.</p></main>'
assert EMPTY in shell and "<title>Vertapedia</title>" in shell


def tags(d, path, title, desc, ph=None):
    u = URL + path
    t = [f"<title>{e(title)} · Vertapedia</title>", f'<meta name="description" content="{e(desc)}">', f'<link rel="canonical" href="{e(u)}">',
         '<meta property="og:site_name" content="Vertapedia">', '<meta property="og:type" content="article">', f'<meta property="og:url" content="{e(u)}">',
         f'<meta property="og:title" content="{e(title)}">', f'<meta property="og:description" content="{e(desc)}">']
    if ph:
        t += [f'<meta property="og:image" content="{e(ph["url"])}">', '<meta name="twitter:card" content="summary_large_image">']
    if d:
        ld = [{"@context": "https://schema.org", "@type": "Taxon", "name": d["sci"], "taxonRank": "genus", "url": u, "alternateName": [x for x in (d["name"], d["refs"]["trade"]) if x]},
              {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                  {"@type": "ListItem", "position": 1, "name": "Vertapedia", "item": URL}, {"@type": "ListItem", "position": 2, "name": "공룡·익룡", "item": URL + "fossil.html"},
                  {"@type": "ListItem", "position": 3, "name": d["name"], "item": u}]}]
        t.append('<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + "</script>")
    return "\n".join(t)


def body(d):
    f = d["fossil"]
    li = "".join(f"<li>{e(s['ko'])} <i>{e(s['sci'])}</i> {e(s['author'])}</li>" for s in f["species"])
    ph = (d["photos"] or [None])[0]
    return (f"<h1>{e(d['name'])}</h1><p><i>{e(d['sci'])}</i> {e(d['author'])}</p>" + (f'<img src="{e(ph["url"])}" alt="{e(d["name"])}" loading="lazy">' if ph else "")
            + f"<p>{e(d['sum'])}</p>" + (f"<ul>{li}</ul>" if li else "")
            + f'<nav><a href="genus/{d["prev"]["sci"]}.html">{e(d["prev"]["name"])}</a> <a href="fossil.html">공룡·익룡</a> <a href="genus/{d["next"]["sci"]}.html">{e(d["next"]["name"])}</a></nav>')


# 속마다 위에서부터의 분류 자리 [(단위, 학명)]
PARENT = load(DATA / "fossil_tree.json")["parent"]
KO_OF = fossil_tree.namer({**{k: v for k, v in KO.items() if " " not in k and not re.search("(ia|idae|inae|ini|oidea|formes)$", k)}, **{d["sci"]: d["name"] for d in recs}}, fam_ko)
LINE = fossil_tree.lines(PARENT, recs)
LINE_KO = {s: fossil_tree.RANKS[s][1] if s in fossil_tree.RANKS else KO_OF(s) or s for L in LINE.values() for _, s in L}
for d in recs:
    d["fossil"]["line"] = LINE[d["sci"]]
    d["fossil"]["lineko"] = [LINE_KO[s] for _, s in LINE[d["sci"]]]

shutil.rmtree(SITE / "genus", ignore_errors=True)
(SITE / "genus").mkdir(parents=True)
for d in recs:
    ph = (d["photos"] or [None])[0]
    data = '<script type="application/json" id="spd">' + dump(d).replace("</", "<\\/") + "</script>\n"
    page = shell.replace("<title>Vertapedia</title>", tags(d, f"genus/{d['sci']}.html", f"{d['name']} {d['sci']}", d["sum"], ph), 1)
    page = page.replace(EMPTY, '<main class="wrap" id="main">' + body(d) + "</main>", 1).replace('<script src="fossil.js"></script>', data + '<script src="fossil.js"></script>', 1)
    (SITE / "genus" / f"{d['sci']}.html").write_text(page, encoding="utf-8")

# --- 모아보기 ---
parts = []


def span_p(tab, k):
    """과 문서에서 속의 명칭 근거가 놓이는 줄(.genus>p)에 과의 서식시기를 적는다(유효한 속들의 시기를 합친 것)"""
    s = SPAN.get((tab, k[0])) if k else None
    if not s:
        return ""
    ep = epochs(ages(*s))
    ko = ep[0] if len(ep) == 1 else ep[0] + "~" + (ep[-1].split()[-1] if ep[0].split()[0] == ep[-1].split()[0] else ep[-1]) if ep else ""
    return f"<p>{ko} ({ma(s[0])}~{ma(s[1])} 년 전)</p>"


def item(d, typ):
    """과 문서의 종 칸(spItem)과 같은 모양. 오른쪽 칸에는 발굴지 연대, 이명·의문명이면 그 사실"""
    ep, note = d["fossil"]["epoch"], d["fossil"]["note"] or ""
    if valid(d):
        right = f'<span class="st age">{e(ep[0] if len(ep) == 1 else ep[0] + "~" + (ep[-1].split()[-1] if ep[0].split()[0] == ep[-1].split()[0] else ep[-1]))}</span>' if ep else ""
    else:
        right = f'<span class="st none">{e(re.split(r"[ (→]", note)[0] if not note.startswith("유효한") else "유효한 종 없음")}</span>'
    return (f'<li{"" if valid(d) else " class=syn"}><a href="genus/{d["sci"]}.html"><span class="ko">{e(d["name"])}' + ('<span class="pic" title="사진 있음">●</span>' if d["photos"] else "")
            + ('<span class="tsp">모식속</span>' if typ else "") + f'</span>{right}<span class="s"><i>{e(d["sci"])}</i>' + (f' · {e(d["author"])}' if d["author"] else "") + "</span></a></li>")


def fam_card(tab, k, v):
    head = (f"<b>{e(k[1])}</b><i>{e(k[0])}</i>" if k[1] else f"<b>{e(k[0])}</b>") if k else "<b>과 미정</b>"
    return (f'<article class="genus"{f' id="{e(k[0])}"' if k else ""}><header>{head}<span class="n">{len(v)}속</span></header>{span_p(tab, k)}<ul>'
            + "".join(item(d, bool(k) and TYPEG.get(k[0]) == d["sci"]) for d in v) + "</ul></article>")


# 분류군 창(tree.js)의 서랍과 목록이 함께 쓰는 짜임: 목 > 아목 > 하목 > 소목 > 상과 > 과 > 아과 > 속. 같은 자리끼리는 출현 시기가 오래된 순, 과 미정은 끝
def put(root, d):
    n = root
    for key in d["fossil"]["line"] + ([] if d["fam"] else [("f", "")]):
        n = n["kids"].setdefault(tuple(key), dict(kids={}, recs=[]))
    n["recs"].append(d)


def every(n):
    return n["recs"] + [d for k in n["kids"].values() for d in every(k)]


def oldest(n):
    ds = every(n)
    return -max([d["fossil"]["age"][0] for d in ds if d["fossil"]["age"] and valid(d)] or [d["fossil"]["age"][0] for d in ds if d["fossil"]["age"]] or [0])


def ordered(n):
    return sorted(n["kids"].items(), key=lambda x: (x[0][1] == "", oldest(x[1])))


def cards(tab, n, path=()):
    """단위가 바뀔 때마다 그 자리까지의 이름을 한 줄로 적고 과 칸을 잇는다"""
    out, said = "", False
    # 과를 먼저, 그 아래 단위를 뒤에 놓아 같은 이름줄이 되풀이되지 않게 한다
    for (rank, sci), k in sorted(ordered(n), key=lambda x: x[0][0] != "f"):
        if rank == "f":
            if path and not said:
                out += '<h2 class="rk">' + " › ".join(f"<span{f' id="{s}"' if (s not in SEEN and not SEEN.add(s)) else ''}>{e(LINE_KO[s])}</span>" for s in path) + f" <i>{path[-1]}</i></h2>"
                said = True
            ds = every(k)
            out += fam_card(tab, tuple(ds[0]["fam"]) if sci else None, sorted(ds, key=lambda d: AT[d["sci"]]))
        else:
            out += cards(tab, k, path + (() if rank == "o" else (sci,)))
            said = False
    return out


SEEN, AT = set(), {d["sci"]: i for i, d in enumerate(recs)}
for tab, (sci, _) in TABS.items():
    root = dict(kids={}, recs=[])
    ds = [d for d in recs if d["fossil"]["tab"] == tab]
    for d in ds:
        put(root, d)
    parts.append((tab, len(ds), f'<div class="fgrp" id="list-g-{sci}" data-t="{e(tab)}"{"" if not parts else " hidden"}>{cards(tab, root)}</div>'))
tabs = "".join(f'<button type="button" data-g="g-{TABS[t][0]}" aria-pressed="{"true" if i == 0 else "false"}">{t} <small>{n}</small></button>' for i, (t, n, _) in enumerate(parts))
desc = f"공룡과 익룡 {len(recs):,}속. 속마다 화석 사진, 발굴지 연대, 화석 산지, 종 목록을 싣는다."
idx = (SITE / "fossil.template.html").read_text(encoding="utf-8")
tree_page = idx
for a, b in {"{{TAGS}}": tags(None, "fossil.html", "공룡·익룡", desc), "{{TABS}}": tabs, "{{LIST}}": "".join(p[2] for p in parts), "{{N}}": f"{len(recs):,}",
             }.items():
    assert a in idx, a
    idx = idx.replace(a, b)
(SITE / "fossil.html").write_text(idx, encoding="utf-8")

# --- 분기도 ---
trees, lost = fossil_tree.build(PARENT, recs, KO, fam_ko)
if lost:
    print("분기도에 자리가 없는 속(scripts/fetch_fossil_tree.py 를 다시 돌린다):", ", ".join(lost))
per = [[u["ko"], u["full"], u["color"], u["base"], u["top"], u["rank"]] for u in UNITS if u["rank"] in ("period", "epoch") and u["base"] < 253 and u["top"] >= 66]
(SITE / "data" / "fossil.tree.json").write_text(dump(dict(t=trees, per=per)), encoding="utf-8")
tree_page = tree_page.replace("{{TAGS}}", tags(None, "fossil-tree.html", "공룡·익룡 분기도", "공룡과 익룡의 속을 분류 체계에 따라 그린 분기도. 속마다 발굴지 연대를 막대로 보인다."))
a, b = tree_page.index('  <div class="fview">'), tree_page.index("</main>")
tree_page = tree_page[:a] + '  <div class="fview"><a href="fossil.html">목록</a><b>분기도</b></div>\n  <div id="ft"></div>\n' + tree_page[b:]
a = tree_page.index("<script>\n(function")
tree_page = tree_page[:a] + '<script src="fossil-tree.js"></script>\n</html>\n'
tree_page = tree_page.replace("</style>", '</style>\n<link rel="stylesheet" href="fossil-tree.css">', 1)
(SITE / "fossil-tree.html").write_text(tree_page, encoding="utf-8")

# --- 분류군 창(tree.js)의 서랍. 이름을 누르면 목록의 그 자리로 간다 ---
TOP = {"Pterosauria": "g-Pterosauria", "Saurischia": "g-Sauropodomorpha", "Ornithischia": "g-Ornithischia", "Sauropodomorpha": "g-Sauropodomorpha", "Theropoda": "g-Theropoda"}


def nodes(n):
    out = []
    for (rank, sci), k in ordered(n):
        kids = nodes(k) + [[d["sci"], d["name"], None, 1 if d["photos"] else 0] for d in sorted(k["recs"], key=lambda d: AT[d["sci"]])]
        to = None if not sci or rank == "s" else "fossil.html#" + TOP.get(sci, sci)
        out.append([rank, sci, (LINE_KO.get(sci) or None) if sci else "과 미정", kids, to])
    return out


root = dict(kids={}, recs=[])
for d in recs:
    put(root, d)
drawer = nodes(root)
(SITE / "data" / "fossil.drawer.json").write_text(dump(drawer), encoding="utf-8")

# --- 검색 목록(names.min.json 과 같은 모양. 군 F, 계급 g) ---
out = []
for d in recs:
    al = [["국내 관용명", v.strip()] for v in (d["refs"]["trade"] or "").split(",") if v.strip()]
    if KO.get(d["sci"]) and KO[d["sci"]] != d["name"]:
        al.append(["국내 관용명", KO[d["sci"]]])  # 규칙대로 적은 이름으로도 찾는다
    out.append(["F", "g", d["sci"], d["name"], None, "translit", (d["fam"] or [None])[0], None, (d["fam"] or [None, None])[1], 1 if d["photos"] else 0, al or None])
(SITE / "data" / "fossil.min.json").write_text(dump(out), encoding="utf-8")

# --- 사이트맵 ---
urls = "".join(f"<url><loc>{URL}{p}</loc></url>\n" for p in ["fossil.html", "fossil-tree.html"] + [f"genus/{d['sci']}.html" for d in recs])
for n in ("sitemap.xml", "sitemap-all.xml"):
    p = SITE / n
    if p.exists():
        t = re.sub(r"<url><loc>https://vertapedia\.org/(?:fossil(?:-tree)?\.html|genus/[^<]*)</loc></url>\n", "", p.read_text(encoding="utf-8"))
        p.write_text(t.replace("</urlset>", urls + "</urlset>"), encoding="utf-8")
print("화석 속 문서", len(recs), "· 사진", sum(bool(d["photos"]) for d in recs), "· 영문 본문", sum(bool(d["wiki"]) for d in recs), "· 번역", sum("wiki_ko" in d for d in recs),
      "· 과 이름 없음", len({d["fam"][0] for d in recs if d["fam"] and not d["fam"][1]}), "· 검색", (SITE / "data" / "fossil.min.json").stat().st_size // 1024, "KB")
