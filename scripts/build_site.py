"""data/names.json·data/media 에서 사이트 자료를 만든다.

- site/data/names.min.json : 검색용 가벼운 목록
- site/data/tree.json      : 목 > (아목) > (상과) > 과 > (아과) > 속 > 종 분류군 (시트 순서)
- site/data/random.json    : 무작위 종(random.html)에서 고를 종 (국명과 사진이 있는 종)
- site/data/proposals.json : 편집진 제안 명칭과 처음 보인 시각 (메인 화면의 최근 명칭 제안)
- site/sp/<학명>.html 안의 <script id="spd"> : 종 문서 자료 (시트 기준 이전·다음 종 포함, 따로 파일을 두지 않는다)
- site/data/en/<n>.json   : 번역이 있는 종의 영문 원문(원문 보기를 누를 때만 받는다, 학명 해시로 256묶음)
- site/fam/<학명>.json     : 과 문서 — 명칭 근거와 포함 속·종 목록
- site/sp/<학명>.html      : 종 주소. 공유 미리보기(Open Graph) 태그를 담고 본문은 sp.css·sp.js 로 그린다
- site/{index,random,find,sp,fam}.html (sp.html 은 옛 주소 sp.html#학명 을 새 주소로 넘긴다)
"""
import hashlib
import html
import json
import re
import shutil
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from ko_link import Linker
import agency
import distrule
import ko_names

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SITE = ROOT / "site"
SITE_URL = "https://vertapedia.org/"


def load(name, default=None):
    f = DATA / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


names = load("names.json")
dist = load("distribution.json", {})
bird_ssp = load("bird_subspecies.json", {})  # 조류 아종 목록(AviList v2026)


def subspecies_of(t):
    """아종 목록. 조류는 AviList 아종 전체에 한국조류목록 등의 국명을 붙이고, 국내 도래(국명 있는) 아종을 맨 위에,
    나머지는 알파벳 순서로 둔다. 파충류는 Reptile Database 아종 목록."""
    have = {s["sci"]: s for s in t.get("subspecies", [])}
    if t["group"] != "AVES":
        return list(t.get("subspecies", []))
    out = [dict(have.get(sci, {}), sci=sci, author=au or have.get(sci, {}).get("author")) for sci, au in bird_ssp.get(t["sci"], [])]
    seen = {x["sci"] for x in out}
    out += [s for s in t.get("subspecies", []) if s["sci"] not in seen and s.get("ko")]  # AviList에 없는 국명 아종(통합 등)
    return sorted(out, key=lambda x: (not x.get("ko"), x["sci"]))


bird_range = load("bird_range.json", {})  # 조류 분포 설명(AviList v2026 RANGE, 영문)
bird_iucn = load("bird_iucn.json", {})  # 조류 IUCN 등급(AviList v2026). 파충류는 distribution.json 의 GBIF 값  # GBIF 나라별 기록 수 (scripts/fetch_distribution.py)
# AviList 이후 BirdLife 적색목록 갱신분(data/iucn_updates.json). AviList 값보다 앞선다
bird_iucn.update({k: v for k, v in load("iucn_updates.json", {}).items() if not k.startswith("_")})


GEO = load("geo.json", {"neighbours": {}, "subregion": {}})
GADM = load("gadm_regions.json", {})  # GBIF 행정구역 → 지역(US-HI 등)
RANGE_PLACES = load("bird_range_places.json", {})  # AviList 분포 설명의 지명(scripts/build_range_places.py)
REGION_KO = load("region_ko.json", {})  # 나라·지역 코드 → 한국어 이름(scripts/build_region_names.py)
estab = load("establishment.json", {})  # iNaturalist 나라별 토착/도입 표시 (scripts/fetch_establishment.py)  # GeoNames 이웃 나라, UN 소지역


DIST_C = {}  # 종별 지역 기록 수(지역 페이지에서 씀)
DIST_I = {}  # 종별 iNaturalist 가 도입으로 표시한 지역
# 한국: 국내 목록을 기록보다 앞세운다. 한국조류목록(가 범주)에 있고 한국 기록이 100건 이상이면 서식국(미조는 기록이 적다),
# 한국양서파충류학회 목록에 있으면 서식국. 학회 목록의 도입 거북류는 이입종으로 둔다.
KR_LIST = {t["sci"] for t in names if t["rank"] == "species" and ((t.get("kos") or {}).get("category") or "").startswith("가")}
KR_REPT = {t["sci"] for t in names if t["rank"] == "species" and t.get("kshr")}
KR_ANY = {t["sci"] for t in names if t["rank"] == "species" and (t.get("kos") or t.get("kshr"))}
KR_INTRO = {"Trachemys scripta", "Pseudemys concinna", "Pseudemys nelsoni", "Pelodiscus sinensis", "Mauremys sinensis"}
# 파충류는 한국양서파충류학회 목록에 있는 종만 한국 자생으로 친다(옛 분류의 자매종 기록·사육 개체가 섞인다)
REPT = {t["sci"] for t in names if t["rank"] == "species" and t["group"] == "REPTILIA"}
# AviList 설명의 'Holarctic' 을 지명으로 바꿀 때 동아시아가 빠졌던 것(build_range_places 의 표를 고치기 전 자료) 보충
HOLARCTIC_EAST = ["RU-AS", "KZ", "KG", "TJ", "TM", "UZ", "MN", "CN", "CN-NE", "CN-W", "JP", "KR", "KP"]
LATER_SPLIT = {"US": ["US-W"], "BR": ["BR-N", "BR-C"], "CA": ["CA-W"], "MX": ["MX-N"], "AR": ["AR-S"]}


def dist_of(sci):
    """서식국(노랑)·도입 정착지(청록)·드문 기록(옅게). 판정 규칙은 scripts/distrule.py"""
    d = dist.get(sci)
    c = distrule.counts(d, GADM)
    if not c:
        return None
    DIST_C[sci] = c
    places = RANGE_PLACES.get(sci)
    if places and "Holarctic" in (bird_range.get(sci) or ""):
        places = dict(places, n=sorted(set(places.get("n", [])) | set(HOLARCTIC_EAST)))
    # 나중에 나눈 지역(US-W·BR-N 등)은 AviList 지명표에 따로 없다: 본국이 나오면 '일부만 걸치는 곳'으로 두어 기록으로 판정한다
    if places:
        named = set(places.get("n", [])) | set(places.get("h", [])) | set(places.get("t", []))
        add_t = {x for b, xs in LATER_SPLIT.items() if b in named for x in xs}
        add_i = {x for b, xs in LATER_SPLIT.items() if b in places.get("i", []) for x in xs}
        if add_t or add_i:
            places = dict(places, t=sorted(set(places.get("t", [])) | add_t), i=sorted(set(places.get("i", [])) | add_i))
    intro_flag, native_flag = distrule.flags(estab.get(sci), c)
    major = distrule.bird_habitat(c, GEO, places, intro_flag) if places else distrule.habitat(c, GEO)
    if c.get("KR"):
        if sci in KR_INTRO:
            major.add("KR")
            intro_flag = set(intro_flag) | {"KR"}
        elif (sci in KR_LIST and c["KR"] >= 100) or sci in KR_REPT:
            major.add("KR")
            native_flag = set(native_flag) | {"KR"}
        elif sci in REPT and "KR" not in intro_flag:  # 목록에 없고 도입 표시도 없으면 드문 기록
            major.discard("KR")
    said_native, said_intro = set((places or {}).get("n", [])), set((places or {}).get("i", []))
    intro_flag, native_flag = (intro_flag - said_native) | said_intro, (native_flag | said_native) - said_intro
    DIST_I[sci] = set(intro_flag)
    home = distrule.home_range(major, c, intro_flag, native_flag, GEO)
    intro = ((major - home) & intro_flag) | (major & said_intro) | ({"KR"} & major if sci in KR_INTRO or (sci in REPT and sci not in KR_REPT) else set())
    rare = sorted(k for k in c if k not in major)
    native, intro = (sorted(s, key=lambda k: (-c[k], k)) for s in (major - intro, intro))  # 기록 많은 곳부터
    ko = lambda a: [REGION_KO.get(k, k) for k in a]
    total = lambda a: sum(c[k] for k in a)
    return dict(m=native, i=intro, r=rare, n=sum(c.values()), key=d.get("key"), wild=bool(d.get("w")), verbatim=d.get("verbatim"),
                mk=ko(native), ik=ko(intro), mn=total(native), inn=total(intro), rn=total(rare))


ebird = load("ebird_codes.json", {})
ebird.update(load("bird_codes.json", {}))  # AviList v2026 의 eBird 종 코드가 먼저
ebird_ord = load("ebird_families.json", {})
media = {}
for f in (DATA / "media").glob("*.json"):
    m = json.loads(f.read_text(encoding="utf-8"))
    media[m["sci"]] = m
# 학회 분류를 따라 학명을 바꾼 종(import_names 의 old_sci): 옛 학명으로 받아 둔 사진·분포를 그대로 잇는다
for t in names:
    for o in t.get("old_sci") or []:
        for d in (media, dist, RANGE_PLACES):
            if t["sci"] not in d and o in d:
                d[t["sci"]] = d[o]
# 파충류는 시트에 영명이 없으면 iNaturalist 영명을 쓴다
for t in names:
    if t["group"] == "REPTILIA" and t["rank"] == "species" and not t.get("en"):
        t["en"] = ((media.get(t["sci"]) or {}).get("inat") or {}).get("common")
G = {"AVES": "A", "REPTILIA": "R"}
NOFAM = "미분류"  # 과·목·아속을 정하지 못한 묶음


def first_by(*ranks):
    out = {}
    for t in names:
        if t["rank"] in ranks:
            out.setdefault((t["group"], t["sci"]), t)
    return out


orders, families, genera = first_by("order", "suborder"), first_by("family"), first_by("genus")
subfams = first_by("subfamily")
# 참새목 아목·상과 (data/bird_higher.json). 국명은 모식과 국명의 '과'를 '아목'·'상과'로 바꿔 만든다.
BH = load("bird_higher.json", {})
bird_auth = load("bird_authority.json", {})  # 조류 명명자·연도 (AviList v2025, scripts/fetch_avilist.py)
_ranks = {}
for _f, (_so, _sp) in BH.get("family", {}).items():
    _ranks[_so] = "suborder"
    if _sp:
        _ranks[_sp] = "superfamily"
for _sci, _rk in _ranks.items():
    _tf = families.get(("AVES", BH.get("type_family", {}).get(_sci)), {})
    _ko = BH.get("names", {}).get(_sci)
    if not _ko and (_tf.get("name") or "").endswith("과"):
        _ko = _tf["name"][:-1] + ("아목" if _rk == "suborder" else "상과")
    orders.setdefault(("AVES", _sci), dict(group="AVES", rank=_rk, sci=_sci, name=_ko,
                                         status="derived" if _ko and _sci not in BH.get("names", {}) else ("consensus" if _ko else "none")))
# 파충류 속 → 아과 (Reptile Database 종 문서의 Higher Taxa, scripts/fetch_rdb.py --subfamilies)
sub_of = {("REPTILIA", g): sf for g, sf in load("rdb_subfamily.json", {}).items() if sf}
# 한 과의 모든 속이 같은 아과 하나뿐이면 과와 겹치는 단계라 뺀다
# (시트는 보아과를 여러 과로 나누는데 Reptile Database는 그들을 Boidae의 아과로 둔다: Erycidae → Erycinae 등)
_fam_of_genus = {}
for t in names:
    if t["group"] == "REPTILIA" and t["rank"] == "species":
        _fam_of_genus.setdefault(t["sci"].split()[0], t.get("family"))
_subs_in_fam = {}
for g, f in _fam_of_genus.items():
    _subs_in_fam.setdefault(f, set()).add(sub_of.get(("REPTILIA", g)))
for g, f in _fam_of_genus.items():
    if len(_subs_in_fam[f]) == 1:
        sub_of.pop(("REPTILIA", g), None)
subfamilies = [t for t in names if t["rank"] == "subfamily"]
# 파충류 큰 속의 아속 (시트의 아속 줄, scripts/add_subgenus_rows.py). 아속 이름만 쓴다(「Odatria」).
# 속이 바뀐 종(Reptile Database 반영)은 아속을 버린다. 아속이 있는 속에서 아속을 못 정한 종은 「미분류」.
NOSUB = "미분류"
_has_sub = lambda t: t.get("subgenus") and t.get("subgenus_genus") == t["sci"].split()[0]
subgens = {}  # (강, 속, 아속) → {sci, name}
for t in names:
    if t["rank"] == "species" and _has_sub(t):
        subgens.setdefault((t["group"], t["subgenus_genus"], t["subgenus"]), dict(sci=t["subgenus"], name=t.get("subgenus_ko")))
_sub_genera = {(g, ge) for g, ge, _ in subgens}


def subgenus_of(t):
    """그 종의 아속 이름. 아속을 쓰지 않는 속이면 None"""
    if (t["group"], t["sci"].split()[0]) not in _sub_genera:
        return None
    return t["subgenus"] if _has_sub(t) else NOSUB
species = [t for t in names if t["rank"] == "species"]
species_mentions = ko_names.SpeciesMentions(species)
doc_links = ko_names.DocLinks(species, [t for t in names if t["rank"] == "family"])
linker = Linker(names)


COVER_OVERRIDE = {k: v for k, v in load("cover_override.json", {}).items() if not k.startswith("_")}


def pics(m):
    """대표 사진(iNaturalist 큐레이터 선정) 하나를 맨 앞에, 그 뒤로 관찰 사진. 같은 사진은 한 번만.
    data/cover_override.json 에 사람이 고른 사진(번호)이 있으면 그것을 대표로 쓴다."""
    pid = lambda p: p["url"].split("/photos/")[-1].split("/")[0]
    want = str(COVER_OVERRIDE.get(m.get("sci")) or "")
    pick = next((p for p in (m.get("curated") or []) + (m.get("photos") or []) if want and pid(p) == want), None)
    cover = [dict(pick, cover=1)] if pick else [dict(c, cover=1) for c in (m.get("curated") or [])[:1]]
    seen = {pid(c) for c in cover}
    out = cover + [p for p in m.get("photos", []) if pid(p) not in seen]
    return out + list(m.get("commons") or []) if len(out) <= 2 else out  # iNaturalist 사진이 2장 이하면 위키미디어 커먼즈 자유 이미지를 뒤에 붙인다


has_pic = lambda sci: bool(media.get(sci, {}).get("photos") or media.get(sci, {}).get("curated") or media.get(sci, {}).get("commons"))
# 속 → 모식종: 파충류는 Reptile Database 표시, 조류(와 표시 없는 파충류 속)는 data/type_species.json (AviList 등)
type_of = {(t["group"], t["sci"].split()[0]): t["sci"] for t in names if t["rank"] == "species" and t.get("type_species")}
_sp_group = {t["sci"]: t["group"] for t in names if t["rank"] == "species"}
for gname, tsci in load("type_species.json", {}).items():
    if tsci and not gname.startswith("_") and tsci in _sp_group:
        type_of.setdefault((_sp_group[tsci], gname), tsci)


_by_sci = {}
for _t in names:
    _by_sci.setdefault(_t["sci"], _t)
NAME_ALIASES = {k: v for k, v in load("name_aliases.json", {}).items() if not k.startswith("_")}
name_changes = []  # 번역문에 자동으로 반영한 국명 변경
stale_docs = []  # 국명을 고쳐도 본문에 이 종 국명이 없는 번역 문서
ko_hash = {}  # 학명 → [번역 원문 해시, 국명 반영 뒤 해시, 번역 날짜] (메인의 최근 바뀐 문서)


def show_name(sci):
    """(현재 국명, 표시할 이름). 국명이 없으면 영명, 그것도 없으면 학명. 목록에 없는 학명은 None"""
    t = _by_sci.get(sci)
    return (t.get("name"), t.get("name") or t.get("en") or f"*{sci}*") if t else None
# fetch_media.py 의 SKIP_SECTIONS 에 없던 참고문헌 절 (이미 받은 자료에서도 뺀다)
BIB_SECTIONS = {"cited texts", "cited text", "cited books", "other sources", "general bibliography", "cited literature", "literature cited",
                "sources cited", "texts cited", "general references", "general sources", "general and cited references", "cited references",
                "print sources", "web sources", "additional sources"}


def wiki_of(t, m):
    """위키 문서가 종이 아니라 속 문서이면 표시해 둔다."""
    w = linker.wiki(m.get("wiki"))
    secs = (m.get("wiki") or {}).get("sections") or []
    lead = " ".join(next((x["paras"] for x in secs if x["paras"]), []))[:500].lower()
    # 제목이 한 단어여도 Emu·Mallard 같은 종 문서가 많다. 제목이 속명이고 첫머리에 종 학명이 없을 때만 속 문서로 본다
    if w and w.get("title") == t["sci"].split()[0] and t["sci"].lower() not in lead:
        w = dict(w, genus_doc=True)
    return w


def wiki_ko_of(t, wiki):
    """data/wiki_ko 의 한국어 번역 → 종 문서용. 공개 주석만 싣고 번호를 매긴다.
    본문 속 국명은 원문 링크(ko_link)로 찾은 이름과 본문 학명으로 찾은 종만 링크한다(ko_names.DocLinks)."""
    p = DATA / "wiki_ko" / (t["sci"].replace(" ", "_") + ".json")
    for o in t.get("old_sci") or []:
        if not p.exists():
            p = DATA / "wiki_ko" / (o.replace(" ", "_") + ".json")
    if not p.exists():
        return None
    k = json.loads(p.read_text(encoding="utf-8"))
    # 번역 뒤 바뀐 국명을 현재 국명으로
    joined = " ".join(q["text"] for s in k["sections"] for q in s["paras"])
    wanted, skipped = ko_names.plan(k.get("names") or {}, show_name, NAME_ALIASES)
    # 번역 당시 국명이 없어 번역문이 지어 쓴 이름('잎가락부치(…, *Dixonius mekongensis*)')은 그 자리만 지금 국명으로
    fix = lambda s: ko_names.fix_coined(ko_names.apply(s, wanted), lambda sci: (_by_sci.get(sci) or {}).get("name"))
    renamed = sorted((o, n) for o, n in wanted.items() if ko_names.pattern([o]).search(joined))
    name_changes.extend(dict(doc=t["sci"], old=o, new=n) for o, n in renamed)
    name_changes.extend(dict(doc=t["sci"], old=o, new=None, sci=s) for s, o in skipped if ko_names.pattern([o]).search(joined))
    names = {}
    for s in (wiki or {}).get("sections") or []:
        for para in s["paras"]:
            for x in [] if isinstance(para, str) else para:
                if isinstance(x, list) and x[2] in ("s", "S", "f"):
                    names.setdefault(x[0], ("s" if x[2] == "S" else x[2], x[3]))
    if t.get("name"):
        names[t["name"]] = ("s", t["sci"])
    notes = [n for n in k.get("notes", []) if n.get("type") != "번역 메모"]
    paras = [q for s in k["sections"] for q in s["paras"]]
    texts = [species_mentions.apply(fix(q["text"]), t["sci"], k.get("title"), lead=q["ref"] == "0.0") for q in paras]
    # 종마다 학명은 처음 나온 자리에만 두고 뒤로는 사이트 국명으로, 그다음 대상마다 한 자리만 링크(병기 괄호가 붙은 자리 먼저)
    texts, spans, found = doc_links.rename(texts, t["sci"])
    for sci in sorted(found):
        if (_by_sci.get(sci) or {}).get("name"):
            names.setdefault(_by_sci[sci]["name"], ("s", sci))
    linked = iter(doc_links.link(texts, spans, names, t["sci"]))
    secs = [dict(h=s.get("h"), level=s.get("level") or 2,
                 paras=[dict(p=next(linked), n=[i + 1 for i, n in enumerate(notes) if n["ref"] == q["ref"]]) for q in s["paras"]])
            for s in k["sections"]]
    raw = json.dumps([k["sections"], k.get("notes")], ensure_ascii=False, sort_keys=True)
    ko_hash[t["sci"]] = [hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10],
                         hashlib.sha1(json.dumps(secs, ensure_ascii=False).encode("utf-8")).hexdigest()[:10], k.get("date")]
    if t.get("name") and t["name"] not in json.dumps(secs, ensure_ascii=False):  # 고쳐도 이 종 국명이 본문에 없는 문서(다른 종·속 문서 번역 등)
        stale_docs.append(dict(sci=t["sci"], name=t["name"], title=k.get("title")))
    return dict(revision=k.get("revision"), date=k.get("date"), translator=k.get("translator"), sections=secs, skipped=k.get("skipped") or [],
                renamed=renamed, notes=[dict(type=n["type"], text=fix(n["text"])) for n in notes])


dump = lambda obj: json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
fname = lambda sci: sci.replace(" ", "_") + ".json"


def photo_credit(p):
    """미리보기 설명 줄에 넣을 사진 저작자와 라이선스."""
    if p.get("src") == "commons":
        return f"{p.get('artist') or '작자 미상'} ({p.get('license')}, Wikimedia Commons)"
    a = p.get("attribution") or ""
    m = re.match(r"\(c\)\s*(.*?),\s*(?:some|all|no) rights", a, re.I) or re.match(r"(.*?),?\s*no rights reserved", a, re.I)
    who = m.group(1) if m else a
    lic = (p.get("license") or "").upper().replace("CC-", "CC ")
    return f"{who} ({lic})" if who and lic else who or lic


GROUP_KO = {"AVES": "조류", "REPTILIA": "파충류"}


def plain_paras(rec, n=2):
    """번역된 위키 설명(없으면 None)의 앞 문단들을 꾸밈 없는 글로"""
    out = []
    for sec in ((rec.get("wiki_ko") or {}).get("sections") or [])[:1]:
        for para in sec.get("paras") or []:
            p = para.get("p") if isinstance(para, dict) else para
            if isinstance(p, str):
                txt = p
            else:
                txt = "".join(x if isinstance(x, str) else str(x[0]) for x in p or [])
            txt = re.sub(r"\*([^*]+)\*", r"\1", txt).strip()
            if txt:
                out.append(txt)
            if len(out) >= n:
                return out
    return out


def hero_text(rec, n=440):
    """메인 대표 사진 옆 설명: 번역 앞부분을 꾸밈 없는 글로. 첫 이름 뒤 괄호(영명·학명)는 바로 위에 나오므로 뺀다"""
    out = ""
    for sec in (rec.get("wiki_ko") or {}).get("sections") or []:
        out = " ".join([out] + plain_paras({"wiki_ko": {"sections": [sec]}}, 9)).strip()
        if len(out) > n:
            break
    out = re.sub(r"\s+", " ", out)
    out = re.sub(r"^([^(]{1,40}?)\s?\((?:[^()]|\([^()]*\))*\)", r"\1", out, count=1)
    return out if len(out) <= n else out[:n].rstrip() + "…"


def cut(txt, n):
    txt = re.sub(r"\s+", " ", txt or "").strip()
    if len(txt) <= n:
        return txt
    t = txt[:n]
    k = max(t.rfind(". "), t.rfind("다. "), t.rfind("다."))
    return (t[:k + 2] if k > n * 0.5 else t.rstrip() + "…").strip()


ST_KO = {"kos": "한국조류목록 2025", "kshr": "한국양서파충류학회 2025", "consensus": "편집진 합의", "proposal": "편집진 제안",
         "kos_held": "보류종 국명", "derived": "과 국명에서 만든 이름"}
IUCN_KO = {"EX": "절멸", "EW": "야생절멸", "CR": "위급", "EN": "위기", "VU": "취약", "NT": "준위협", "LC": "관심대상", "DD": "정보부족"}
KOS_KO = {"가-1": "한국 기록종", "가-2": "북한 기록종", "나": "보류(선박 등 인위적 도래)", "다": "보류(재검토 필요)", "라": "보류(근거 부족)", "마": "도입종"}


def lead_sentence(rec):
    """번역 첫 문장. 첫머리 괄호(영명·학명·외국어 표기)는 빼서 검색 결과 설명을 짧고 읽기 좋게"""
    p = (plain_paras(rec, 1) or [""])[0]
    p = re.sub(r"^([^(]{1,40})\([^)]*\)", r"\1", p, count=1)
    m = re.search(r"(.+?다\.)(\s|$)", p)
    return (m.group(1) if m else p).strip()


def search_desc(rec):
    """검색 결과에 보일 한국어 설명: 국명·학명·영명과 이 사이트에만 있는 정보(명칭 근거, 북한 동물명)를 앞에"""
    names = ", ".join(filter(None, [rec["sci"], rec.get("en")]))
    head = f"{rec['name']}({names})" if rec.get("name") else rec["sci"] + (f"({rec['en']})" if rec.get("en") else "")
    fam = rec.get("family") or {}
    kind = " ".join(filter(None, [fam.get("name") or fam.get("sci"), GROUP_KO.get(rec["group"])]))
    extra = []
    nk = (rec.get("refs") or {}).get("nk")
    if nk and nk not in ("-", rec.get("name")):
        extra.append(f"북한 동물명 {nk}")
    if rec.get("iucn") in IUCN_KO:
        extra.append(f"IUCN {IUCN_KO[rec['iucn']]}")
    body = lead_sentence(rec) or rec.get("rationale") or ""
    what = "의 한국어 이름과 명칭 근거, 분포, 사진" if rec.get("name") else "의 학명·영명, 분포, 사진"
    return cut(f"{head}{what}. {kind}" + (f" · {' · '.join(extra)}" if extra else "") + f". {body}", 160)


def rich_html(p, e, self_sci):
    """번역 문단(글과 [이름, 이름, 종류, 학명, _] 링크 조각) → HTML. *학명*은 기울임, 다른 종·과 이름은 링크"""
    out = []
    for x in [p] if isinstance(p, str) else p or []:
        if isinstance(x, str):
            out.append(re.sub(r"\*([^*]+)\*", r"<i>\1</i>", e(x)))
        else:
            txt, rk, sci = x[0], x[2], x[3]
            if rk in ("s", "S") and sci != self_sci:
                shown = f"<i>{e(x[1])}</i>" if rk == "S" else e(txt)
                out.append(f'<a href="sp/{quote(sci.replace(" ", "_"))}.html">{shown}</a>')
            elif rk == "S":
                out.append(f"<i>{e(x[1])}</i>")
            elif rk == "f":
                out.append(f'<a href="fam/{quote(sci)}.html">{e(txt)}</a>')
            else:
                out.append(e(txt))
    return "".join(out)


SIB_SIDE = 6  # 같은 속의 다른 종: 앞뒤로 이만큼씩


def seo_body(rec, siblings=()):
    """검색엔진이 자바스크립트 없이 읽는 본문. 화면은 sp.js 가 곧바로 새로 그린다.
    이름 정보, 명칭 근거, 한국어 번역 전문, 같은 속의 다른 종과 이전·다음 종 링크를 담는다."""
    e = lambda t: html.escape(str(t), quote=True)
    sp_a = lambda t: f'<a href="sp/{quote(t["sci"].replace(" ", "_"))}.html">{e(t.get("name") or t["sci"])}</a>'
    fam = rec.get("family") or {}
    nm = lambda k: (rec.get(k) or {}).get("name") or (rec.get(k) or {}).get("sci")
    cr = [e(x) for x in [GROUP_KO.get(rec["group"]), nm("order")] if x]
    if fam.get("sci"):
        cr.append(f'<a href="fam/{quote(fam["sci"])}.html">{e(fam.get("name") or fam["sci"])}</a>')
    if nm("genus"):
        cr.append(e(nm("genus")))
    parts = [f'<p class="crumb">{" › ".join(cr)}</p>',
             f'<h1>{e(rec.get("name") or rec.get("en") or rec["sci"])}</h1>',
             f'<p class="sci"><i>{e(rec["sci"])}</i> {e(rec.get("author") or "")}</p>']
    if rec.get("rationale"):
        parts.append(f"<section><h2>명칭 근거</h2><p>{e(rec['rationale'])}</p></section>")
    # 여기부터는 자바스크립트가 켜진 화면에서 숨긴다(sp.js 가 곧 같은 내용을 꾸며 그리므로, 긴 글이 먼저 떴다가 바뀌며 화면이 튀지 않게)
    visible, parts = parts, []
    # 이름 정보
    rows = []
    if rec.get("name"):
        rows.append(("국명", f'{e(rec["name"])}' + (f' ({e(ST_KO[rec["status"]])})' if rec.get("status") in ST_KO else "")))
    if rec.get("en"):
        rows.append(("영명", e(rec["en"])))
    refs = rec.get("refs") or {}
    for label, k in (("북한 동물명", "nk"), ("국가기관 지정명", "moe"), ("국내 관용명", "trade")):
        if refs.get(k) and refs[k] not in ("-", rec.get("name")):
            if k == "moe" and refs.get("moes"):  # 이름마다 출처를 소괄호로
                rows.append((label, ", ".join(e(n) + (f' ({e("; ".join(agency.CITE[i][0] for i in s))})' if s else "")
                                              for n, s in zip(agency.names(refs[k]), refs["moes"]))))
                continue
            rows.append((label, e(refs[k])))
    if rec.get("synonyms"):
        rows.append(("이명", ", ".join(f"<i>{e(x)}</i>" for x in rec["synonyms"])))
    if (rec.get("kos") or {}).get("category") in KOS_KO:
        rows.append(("한국조류목록", e(KOS_KO[rec["kos"]["category"]])))
    if rec.get("iucn") in IUCN_KO:
        rows.append(("IUCN 적색목록", f'{e(IUCN_KO[rec["iucn"]])} ({e(rec["iucn"])})'))
    mk = (rec.get("dist") or {}).get("mk") or []
    if mk:
        rows.append(("분포", e(", ".join(mk))))
    if rows:
        parts.append("<section><h2>이름</h2><dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl></section>")
    ssp = [x for x in rec.get("subspecies") or [] if x.get("sci")]
    if ssp:
        parts.append("<section><h2>아종</h2><ul>" + "".join(
            f"<li><i>{e(x['sci'])}</i> {e(x.get('ko') or '')}</li>" for x in ssp) + "</ul></section>")
    k = rec.get("wiki_ko")
    if k and k.get("sections"):
        body = ["<section><h2>설명</h2>"]
        for sec in k["sections"]:
            if sec.get("h"):
                lv = min((sec.get("level") or 2) + 1, 5)
                body.append(f"<h{lv}>{e(sec['h'])}</h{lv}>")
            body += [f"<p>{rich_html(q.get('p'), e, rec['sci'])}</p>" for q in sec.get("paras") or []]
        w = rec.get("wiki") or {}
        if w.get("url"):
            body.append(f'<p class="src">출처: 영문 위키백과 「{e(w.get("title"))}」의 한국어 번역 (CC BY-SA 4.0)</p>')
        parts.append("".join(body) + "</section>")
    # 같은 속의 다른 종: 큰 속(수백 종)은 모든 종 문서에 전부 실으면 사이트가 속 크기의 제곱으로 커지므로,
    # 시트 순서로 앞뒤 가까운 종만 싣고 나머지는 과 문서로 잇는다
    sib_all = list(siblings)
    at = next((i for i, t in enumerate(sib_all) if t["sci"] == rec["sci"]), 0)
    lo = max(0, min(at - SIB_SIDE, len(sib_all) - 2 * SIB_SIDE - 1))
    sib = [t for t in sib_all[lo:lo + 2 * SIB_SIDE + 1] if t["sci"] != rec["sci"]]
    if sib:
        more = len(sib_all) - 1 - len(sib)
        tail = (f'<p>이 밖에 {more}종이 더 있다: <a href="fam/{quote(fam["sci"])}.html">{e(fam.get("name") or fam["sci"])} 문서</a></p>'
                if more > 0 and fam.get("sci") else "")
        parts.append(f"<section><h2>{e(nm('genus') or '같은 속')}의 다른 종</h2><ul>"
                     + "".join(f"<li>{sp_a(t)} <i>{e(t['sci'])}</i></li>" for t in sib) + "</ul>" + tail + "</section>")
    nav = [f"이전: {sp_a(rec['prev'])}" if rec.get("prev") else None, f"다음: {sp_a(rec['next'])}" if rec.get("next") else None]
    if any(nav):
        parts.append(f'<nav class="seqnav"><p>{" · ".join(filter(None, nav))}</p></nav>')
    return "\n".join(visible + (['<div class="seo-more">'] + parts + ["</div>"] if parts else []))


def ld_json(rec):
    """구조화 데이터: 분류군(bioschemas Taxon) + 이동 경로"""
    url = SITE_URL + "sp/" + quote(rec["sci"].replace(" ", "_")) + ".html"
    names = [x for x in [rec.get("name"), rec.get("en")] if x]
    taxon = {"@context": "https://schema.org", "@type": "Taxon", "name": rec["sci"], "taxonRank": "species", "url": url}
    if names:
        taxon["alternateName"] = names
    if (rec.get("genus") or {}).get("sci"):
        taxon["parentTaxon"] = {"@type": "Taxon", "name": rec["genus"]["sci"], "taxonRank": "genus"}
    items = [{"@type": "ListItem", "position": 1, "name": "Vertapedia", "item": SITE_URL}]
    fam = rec.get("family") or {}
    if fam.get("sci"):
        items.append({"@type": "ListItem", "position": 2, "name": fam.get("name") or fam["sci"],
                      "item": SITE_URL + "fam/" + quote(fam["sci"]) + ".html"})
    items.append({"@type": "ListItem", "position": len(items) + 1, "name": rec.get("name") or rec["sci"], "item": url})
    crumb = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}
    j = json.dumps([taxon, crumb], ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{j}</script>'


def share_tags(rec):
    """채팅앱 등이 링크 미리보기로 읽는 <title>과 Open Graph 태그."""
    e = lambda s: html.escape(str(s), quote=True)
    title = " ".join(filter(None, [rec["name"] or rec["en"], rec["sci"]]))
    fam = rec["family"] or {}
    desc = [rec["en"] if rec["name"] else None, "조류" if rec["group"] == "AVES" else "파충류", fam.get("name") or fam.get("sci")]
    ph = (rec["photos"] or [None])[0]
    if ph:
        desc.append("사진: " + photo_credit(ph))
    desc = " · ".join(filter(None, desc))
    url = SITE_URL + "sp/" + quote(rec["sci"].replace(" ", "_")) + ".html"
    sdesc = search_desc(rec)
    page_title = f"{rec['name']} ({rec['sci']})" if rec["name"] else rec["sci"] + (f" ({rec['en']})" if rec["en"] else "")
    tags = [f"<title>{e(page_title)} · Vertapedia</title>",
            f'<meta name="description" content="{e(sdesc)}">',
            f'<link rel="canonical" href="{e(url)}">',
            ld_json(rec),
            '<meta property="og:site_name" content="Vertapedia">',
            '<meta property="og:type" content="article">',
            f'<meta property="og:url" content="{e(url)}">',
            f'<meta property="og:title" content="{e(title)}">',
            f'<meta property="og:description" content="{e(desc)}">']
    if ph:
        tags += [f'<meta property="og:image" content="{e(ph["url"].replace("{size}", "large"))}">',
                 f'<meta property="og:image:alt" content="{e(title)}">',
                 '<meta name="twitter:card" content="summary_large_image">']
    return "\n".join(tags)


def short(t):
    return dict(sci=t["sci"], name=t.get("name"), status=t["status"]) if t else None


def lineage(t):
    """(목, 아목, 상과) — 과 행에 적힌 것, 없으면 eBird 과 → 목, 분류미정 탭이면 그 탭의 목·아목.
    조류 참새목은 data/bird_higher.json 의 아목·상과."""
    fam = families.get((t["group"], t.get("family"))) or {}
    o = fam.get("order") or t.get("order_hint") or (ebird_ord.get(t.get("family")) if t["group"] == "AVES" else None)
    so = fam.get("suborder") or t.get("suborder_hint")
    sp = None
    if t["group"] == "AVES" and t.get("family") in BH.get("family", {}):
        so, sp = BH["family"][t["family"]]
    return o, so, sp


def taxon(rank_map, g, sci):
    x = rank_map.get((g, sci))
    return short(x) if x else ({"sci": sci} if sci else None)


# 유린목은 공개 분기도에서 각 과의 첫 종이 나타나는 순서로 표시한다.
# 다른 목의 위치와 같은 과 안의 시트 순서를 유지한다.
family_order = {f: i for i, f in enumerate(load("phylo/squamata_family_order.json"))}


def order_squamates(rows):
    def family(row):
        return row["sci"] if row["rank"] == "family" else row.get("family")
    positions = [i for i, t in enumerate(rows) if t["group"] == "REPTILIA" and family(t) in family_order]
    ordered = sorted((rows[i] for i in positions), key=lambda t: family_order[family(t)])
    for i, t in zip(positions, ordered):
        rows[i] = t


order_squamates(species)

# --- 분류군: 내부 마디 [계급, 학명, 국명, 자식들], 종 [학명, 국명, 영명, 사진] ---
tree = {}
for t in species:
    g = t["group"]
    o, so, sup = lineage(t)
    sf = sub_of.get((g, t["sci"].split()[0]))
    path = [("o", o or "미분류")] + ([("u", so)] if so else []) + ([("p", sup)] if sup else []) +         [("f", t.get("family") or NOFAM)] +         ([("s", sf)] if sf else []) + [("g", t["sci"].split()[0])] + \
        ([("h", subgenus_of(t))] if subgenus_of(t) else [])
    node = tree.setdefault(g, {})
    for key in path:
        node = node.setdefault(key, {})
    node.setdefault("_sp", []).append(t)


def emit(g, d, genus=None):
    out = []
    for key, child in d.items():
        if key == "_sp":
            continue
        rank, sci = key
        src = {"o": orders, "u": orders, "p": orders, "f": families, "s": subfams, "g": genera}.get(rank)
        x = src.get((g, sci)) if src else subgens.get((g, genus, sci))
        kids = [[s["sci"], s.get("name"), s.get("en"), 1 if has_pic(s["sci"]) else 0] for s in child["_sp"]] \
            if set(child) == {"_sp"} else emit(g, child, sci if rank == "g" else genus)  # 아속이 있는 속은 속 → 아속 → 종
        out.append([rank, sci, x.get("name") if x else None, kids] + ([type_of[(g, sci)]] if rank == "g" and (g, sci) in type_of else []))
    return out


(SITE / "data").mkdir(parents=True, exist_ok=True)
(SITE / "data" / "tree.json").write_text(dump({G[g]: emit(g, d) for g, d in tree.items()}), encoding="utf-8")

# --- 검색 목록 ---
rows = []
search_ranks = {"order": "o", "suborder": "u", "superfamily": "p", "family": "f", "subfamily": "sf",
                "genus": "g", "subgenus": "h", "species": "s"}
sheet_orders = {(t["group"], t["sci"]) for t in names if t["rank"] in ("order", "suborder", "superfamily")}
extra_orders = [t for key, t in orders.items() if key not in sheet_orders]
extra_subgenera = [dict(t, group=g, rank="subgenus", status="consensus" if t["name"] else "none")
                   for (g, genus, sci), t in subgens.items()]
search_taxa = names + extra_orders + extra_subgenera
order_squamates(search_taxa)
for t in search_taxa:
    if t["rank"] not in search_ranks:
        continue
    ssp = [[s["sci"], s.get("ko"), s.get("note")] for s in t.get("subspecies", []) if s.get("ko")]
    fam = families.get((t["group"], t.get("family")))
    rk = search_ranks[t["rank"]]
    # 별칭: 북한 동물명·국가기관 지정명·국내 관용명(정식 국명과 다를 때만)
    alias = [[label, v] for label, v in (("북한 동물명", t.get("nk")), ("국가기관 지정명", t.get("moe")), ("국내 관용명", t.get("trade")))
             if v and v not in ("-", t.get("name"))]
    rows.append([G[t["group"]], rk, t["sci"], t.get("name"), t.get("en"),
                 t["status"], t.get("family"), ssp or None, (fam or {}).get("name"), 1 if has_pic(t["sci"]) else 0,
                 alias or None])
(SITE / "data" / "names.min.json").write_text(dump(rows), encoding="utf-8")

# --- 첫 화면에 띄울 종 ---
pool = [t["sci"] for t in species if t.get("name") and has_pic(t["sci"])]
(SITE / "data" / "random.json").write_text(dump(pool), encoding="utf-8")
# 의견창의 무작위 닉네임: 국명 가운데 띄어쓰기 없이 16자 이하인 것
(SITE / "data" / "nicks.json").write_text(dump(sorted({t["name"] for t in species if t.get("name") and len(t["name"]) <= 16 and " " not in t["name"]})), encoding="utf-8")

# --- 종 문서 ---
home_lite = {}  # 메인 화면에 쓸 종 요약


def home_entry(rec):
    ph = rec.get("photos") or []
    return dict(sci=rec["sci"], g=rec["group"][0], name=rec.get("name"), en=rec.get("en"), status=rec["status"],
                fam=(rec.get("family") or {}).get("sci"), ph=ph[0]["url"] if ph else None, tx=hero_text(rec) if ph and rec.get("wiki_ko") else "",
                cr=ph[0].get("attribution") if ph else None, obs=(rec.get("inat") or {}).get("observations") or 0,
                ko=(rec.get("wiki_ko") or {}).get("date") if rec.get("wiki_ko") else None,
                kr="KR" in ((rec.get("dist") or {}).get("m") or []),
                dist=rec.get("dist"), iucn=rec.get("iucn"), famko=(rec.get("family") or {}).get("name"), pos=rec["pos"][0])


shutil.rmtree(SITE / "sp", ignore_errors=True)
(SITE / "sp").mkdir(parents=True)
shutil.rmtree(SITE / "data" / "en", ignore_errors=True)
(SITE / "data" / "en").mkdir(parents=True)
EN_BUCKETS = 256
recs, en_store = {}, {}
seq = {g: [t for t in species if t["group"] == g] for g in G}
by_genus = {}
for t in species:
    by_genus.setdefault((t["group"], t["sci"].split()[0]), []).append(t)
shares, bodies = {}, {}
for g, lst in seq.items():
    for i, t in enumerate(lst):
        o, so, sup = lineage(t)
        m = media.get(t["sci"], {})
        nb = lambda j: short(lst[j]) if 0 <= j < len(lst) else None
        rec = dict(
            group=g, sci=t["sci"], name=t.get("name"), status=t["status"], en=t.get("en"),
            author=t.get("author") or (bird_auth.get(t["sci"]) if g == "AVES" else None),
            rationale=t.get("rationale") if t["status"] in ("consensus", "proposal") else None,
            review=t.get("review") if "국가생물종목록" not in (t.get("review") or "") else None,
            synonyms=t.get("synonyms"), taxo_note=t.get("avilist_change"),
            order=taxon(orders, g, o), suborder=taxon(orders, g, so), superfamily=taxon(orders, g, sup),
            family=taxon(families, g, t.get("family")),
            genus=dict(taxon(genera, g, t["sci"].split()[0]), type=type_of.get((g, t["sci"].split()[0]))),
            type_species=type_of.get((g, t["sci"].split()[0])) == t["sci"],
            subfamily=taxon(subfams, g, sub_of.get((g, t["sci"].split()[0]))),
            subgenus=(subgens.get((g, t["sci"].split()[0], subgenus_of(t))) or {"sci": NOSUB}) if subgenus_of(t) else None,
            subspecies=subspecies_of(t),
            kos=dict(category=t["kos"].get("category")) if t.get("kos") else None, kr=t.get("kr"),
            refs=dict(official=None,  # 국가생물종목록은 쓰지 않는다
                      nk=t.get("nk"), moe=t.get("moe"), trade=t.get("trade"),
                      **({"moes": agency.sources(g, t["sci"], t["moe"])} if t.get("moe") and t["moe"] != "-" else {})),
            ebird=ebird.get(t["sci"]),
            dist=dist_of(t["sci"]), range=bird_range.get(t["sci"]) if g == "AVES" else None,
            iucn=(bird_iucn.get(t["sci"]) if g == "AVES" else None) or (dist.get(t["sci"]) or {}).get("iucn"),
            inat=m.get("inat"), photos=pics(m), wiki=wiki_of(t, m), fetched=m.get("fetched"),
            prev=nb(i - 1), next=nb(i + 1), pos=[i + 1, len(lst)],
        )
        rec["wiki_ko"] = wiki_ko_of(t, rec["wiki"])
        if rec["wiki"]:
            rec["wiki"] = dict(rec["wiki"], sections=[s for s in rec["wiki"].get("sections") or []
                                                      if (s.get("h") or "").strip().lower() not in BIB_SECTIONS])
        home_lite[t["sci"]] = home_entry(rec)
        shares[t["sci"]] = share_tags(rec)
        bodies[t["sci"]] = seo_body(rec, by_genus.get((g, t["sci"].split()[0]), ()))
        # 번역이 있는 종의 영문 원문은 종 문서에 싣지 않고 묶음 파일로 뺀다(원문 보기를 누를 때 받는다)
        if rec["wiki_ko"] and rec["wiki"] and rec["wiki"].get("sections"):
            b = zlib.crc32(t["sci"].encode()) % EN_BUCKETS
            en_store.setdefault(b, {})[t["sci"]] = rec["wiki"]["sections"]
            rec["wiki"] = dict(rec["wiki"], sections=None, en=b)
        recs[t["sci"]] = rec
for b, v in en_store.items():
    (SITE / "data" / "en" / f"{b}.json").write_text(dump(v), encoding="utf-8")

# --- 과 문서: 명칭 근거 + 포함 속·종 ---
def fam_seo(rec, sps):
    """과 문서 머리말(제목·설명·canonical)과 검색엔진용 본문(속·종 목록과 링크)"""
    e = lambda t: html.escape(str(t), quote=True)
    url = SITE_URL + "fam/" + quote(rec["sci"]) + ".html"
    head = f"{rec['name']}({rec['sci']})" if rec.get("name") else rec["sci"]
    kind = " ".join(filter(None, [(rec.get("order") or {}).get("name"), GROUP_KO.get(rec["group"])]))
    desc = cut(f"{head} — {kind}. 속 {rec['counts']['genera']}개, 종 {rec['counts']['species']:,}종. "
               + (rec.get("rationale") or ""), 155)
    title = f"{rec['name']} ({rec['sci']})" if rec.get("name") else rec["sci"]
    tags = "\n".join([f"<title>{e(title)} · Vertapedia</title>", f'<meta name="description" content="{e(desc)}">',
                      f'<link rel="canonical" href="{e(url)}">', '<meta property="og:site_name" content="Vertapedia">',
                      f'<meta property="og:title" content="{e(title)}">', f'<meta property="og:description" content="{e(desc)}">',
                      f'<meta property="og:url" content="{e(url)}">'])
    lis = []
    for gn in rec["genera"]:
        sp_links = ", ".join(f'<a href="sp/{quote(x[0].replace(" ", "_"))}.html">{e(x[1] or x[0])}</a>' for x in gn["species"])
        lis.append(f"<li><b>{e(gn.get('name') or gn['sci'])}</b> <i>{e(gn['sci'])}</i>: {sp_links}</li>")
    body = "\n".join([f'<p class="crumb">{e(" › ".join(filter(None, [GROUP_KO.get(rec["group"]), (rec.get("order") or {}).get("name")])))}</p>',
                      f"<h1>{e(rec.get('name') or rec['sci'])}</h1>", f'<p class="sci">{e(rec["sci"])}</p>']
                     + ([f"<section><h2>명칭 근거</h2><p>{e(rec['rationale'])}</p></section>"] if rec.get("rationale") else [])
                     + [f"<section><h2>포함 속·종</h2><ul>{''.join(lis)}</ul></section>"])
    return tags, body


fam_pages = {}
shutil.rmtree(SITE / "fam", ignore_errors=True)
(SITE / "fam").mkdir(parents=True)
fam_seq = {g: [] for g in G}
for t in species:  # 종이 실제로 있는 과만, 시트 순서대로
    k = (t["group"], t.get("family"))
    if t.get("family") and k in families and families[k] not in fam_seq[t["group"]]:
        fam_seq[t["group"]].append(families[k])
for g, lst in fam_seq.items():
    for i, f in enumerate(lst):
        sps = [t for t in seq[g] if t.get("family") == f["sci"]]
        gens = {}
        for s in sps:
            gens.setdefault(s["sci"].split()[0], []).append(s)
        o, so, sup = lineage(sps[0])
        nb = lambda j: short(lst[j]) if 0 <= j < len(lst) else None
        rec = dict(
            group=g, sci=f["sci"], name=f.get("name"), status=f["status"], en=f.get("en"),
            rationale=f.get("rationale"),
            refs=dict(official=None,
                      kos=(f.get("kos") or {}).get("ko") if f["status"] != "kos" else None),
            order=taxon(orders, g, o), suborder=taxon(orders, g, so), superfamily=taxon(orders, g, sup),
            subfamilies=[dict(sci=x["sci"], name=x.get("name"), en=x.get("en"), rationale=x.get("rationale"))
                         for x in subfamilies if x["group"] == g and x.get("family") == f["sci"]],
            genera=[dict(sci=ge, name=(genera.get((g, ge)) or {}).get("name"), subfamily=sub_of.get((g, ge)),
                         type=type_of.get((g, ge)),
                         status=(genera.get((g, ge)) or {}).get("status"),
                         rationale=(genera.get((g, ge)) or {}).get("rationale"),
                         subgenera={k: v.get("name") for (gg, gn, k), v in subgens.items() if gg == g and gn == ge},
                         species=[[s["sci"], s.get("name"), s.get("en"), s["status"], 1 if has_pic(s["sci"]) else 0]
                                  + ([subgenus_of(s)] if subgenus_of(s) else [])
                                  for s in ss]) for ge, ss in gens.items()],
            counts=dict(genera=len(gens), species=len(sps), named=sum(1 for s in sps if s.get("name"))),
            prev=nb(i - 1), next=nb(i + 1), pos=[i + 1, len(lst)],
        )
        (SITE / "fam" / fname(f["sci"])).write_text(dump(rec), encoding="utf-8")
        fam_pages[f["sci"]] = fam_seo(rec, sps)

# --- 메인 화면(index.html) 자료 ---
# 명칭 제안 날짜: 시트에는 날짜가 없으므로, 배포된 사이트의 data/proposals.json 과 비교해 새로 생기거나 바뀐 제안에
# 이번 빌드 시각(한국 시각, 분까지)을 붙인다. 2026-12-15 이전 기록은 날짜만 있다. 처음(또는 읽지 못했을 때)은 기준선이라 날짜를 비워 둔다.
KST = timezone(timedelta(hours=9))
now_kst = datetime.now(KST)
stamp_kst = now_kst.strftime("%Y-%m-%dT%H:%M")


def newest_first(items, when, sci):
    """최신순. 같은 배포에서 함께 반영된 것은 선후를 알 수 없으므로 학명순으로 쏠리지 않게 해시 순으로 둔다."""
    return sorted(sorted(items, key=lambda x: hashlib.sha1(sci(x).encode("utf-8")).digest()), key=when, reverse=True)


try:
    with urllib.request.urlopen(SITE_URL + "data/proposals.json", timeout=30) as r:
        prev_prop = json.load(r)
except Exception as err:
    print("지난 proposals 를 읽지 못함:", err)
    prev_prop = None
proposals = {}
for t in species:
    if t["status"] == "proposal" and t.get("name"):
        old = (prev_prop or {}).get(t["sci"])
        proposals[t["sci"]] = [t["name"], old[1] if old and old[0] == t["name"] else (stamp_kst if prev_prop is not None else None)]
(SITE / "data" / "proposals.json").write_text(dump(proposals), encoding="utf-8")


def home_card(e, date=None):
    c = dict(sci=e["sci"], name=e["name"], en=e["en"], ph=e["ph"])
    if date:
        c["date"] = date
    return c


HL = list(home_lite.values())
# 최근 바뀐 문서: 새로 번역(n), 번역 개정(r), 바뀐 국명 반영(c). 지난 배포의 data/ko_changes.json 과 해시를 견준다.
# 처음이거나 읽지 못하면 번역 날짜를 새 번역 날짜로 친다. 메인은 최근 14일 안의 문서를 최신순으로 8개 보인다
try:
    with urllib.request.urlopen(SITE_URL + "data/ko_changes.json", timeout=30) as r:
        prev_ko = json.load(r)
except Exception as err:
    print("지난 ko_changes 를 읽지 못함:", err)
    prev_ko = {}
ko_changes = {}
for sci, (raw_h, ren_h, kdate) in ko_hash.items():
    old = prev_ko.get(sci)
    if not old:
        kind, when = "n", (stamp_kst if prev_ko else kdate)
    elif old[0] != raw_h:
        kind, when = "r", stamp_kst
    elif old[1] != ren_h:
        kind, when = "c", stamp_kst
    else:
        kind, when = old[2], old[3]
    ko_changes[sci] = [raw_h, ren_h, kind, when]
(SITE / "data" / "ko_changes.json").write_text(dump(ko_changes), encoding="utf-8")
since = (datetime.now(timezone(timedelta(hours=9))) - timedelta(days=14)).strftime("%Y-%m-%d")
recent_pool = [e for e in HL if e["ph"] and e["name"] and e["sci"] in ko_changes and (ko_changes[e["sci"]][3] or "") >= since]
recent_pool = newest_first(recent_pool, lambda e: ko_changes[e["sci"]][3], lambda e: e["sci"])
recent_cards = [dict(home_card(e, ko_changes[e["sci"]][3]), k=ko_changes[e["sci"]][2]) for e in recent_pool[:8]]
print("최근 바뀐 문서 후보", len(recent_pool), {k: sum(1 for e in recent_pool if ko_changes[e["sci"]][2] == k) for k in "nrc"})
fam_cards = {}
for e in HL:
    if not e["fam"]:
        continue
    f = fam_cards.setdefault((e["g"], e["fam"]), dict(g=e["g"], sci=e["fam"], name=(families.get(({"A": "AVES", "R": "REPTILIA"}[e["g"]], e["fam"])) or {}).get("name"), n=0, rep=None, _o=-1))
    f["n"] += 1
    if e["ph"] and e["name"] and e["obs"] > f["_o"]:
        f["rep"], f["_o"] = e["ph"], e["obs"]
fams_all = sorted(fam_cards.values(), key=lambda f: -f["n"])
for f in fams_all:
    f.pop("_o")
cands = sorted((e for e in HL if e["ph"] and e["name"] and e["ko"] and e["obs"] > 500), key=lambda e: e["sci"])
import random as _rnd
hero = [dict(home_card(e), cr=e["cr"]) for e in _rnd.Random(now_kst.strftime("%Y-%m-%d")).sample(cands, min(300, len(cands)))]  # 메인 첫 사진: 들어올 때마다 이 가운데 무작위
# 첫 사진 옆 설명은 화면에 뜬 종 것만 따로 받는다(PC 만)
shutil.rmtree(SITE / "data" / "hero", ignore_errors=True)
(SITE / "data" / "hero").mkdir(parents=True)
for e in hero:
    (SITE / "data" / "hero" / (e["sci"].replace(" ", "_") + ".txt")).write_text(home_lite[e["sci"]]["tx"], encoding="utf-8")
dated = newest_first([(v[1], k) for k, v in proposals.items() if v[1]], lambda x: x[0], lambda x: x[1])
prop_list = [home_card(home_lite[k], d) for d, k in dated if home_lite.get(k, {}).get("ph")][:5]
if len(prop_list) < 5:  # 날짜가 쌓이기 전에는 관찰이 많은 제안으로 채운다(날짜 없음)
    seen = {c["sci"] for c in prop_list}
    prop_list += [home_card(e) for e in sorted(HL, key=lambda e: -e["obs"])
                  if e["sci"] in proposals and e["ph"] and e["sci"] not in seen][:5 - len(prop_list)]
kr_all = sorted((e for e in HL if e["kr"]), key=lambda e: -e["obs"])

# --- 지역 페이지(region.html) 자료 ---
# 지도 단위(나라, 나눈 나라의 지역 JP-OKI 등)마다 한 파일. 나눈 나라는 본토와 지역을 합친 나라 페이지(JP)로 묶고,
# 지역(JP-OKI)은 따로도 둔다. 종의 갈래: e 고유종(서식국이 모두 이 페이지 안), m 주로 사는 종, i 도입·정착, r 드문 기록.
COUNTRY_KO = {"RU": "러시아", "US": "미국", "CN": "중국", "ID": "인도네시아", "AU": "호주", "ES": "스페인",
              "PT": "포르투갈", "IN": "인도", "EC": "에콰도르", "JP": "일본",
              "BR": "브라질", "CA": "캐나다", "MX": "멕시코", "AR": "아르헨티나"}
SUBREGION_KO = {"Eastern Asia": "동아시아", "South-eastern Asia": "동남아시아", "Southern Asia": "남아시아", "Central Asia": "중앙아시아",
                "Northern Asia": "북아시아", "Western Asia": "서아시아", "Northern Europe": "북유럽", "Western Europe": "서유럽",
                "Southern Europe": "남유럽", "Eastern Europe": "동유럽", "Northern Africa": "북아프리카", "Western Africa": "서아프리카",
                "Middle Africa": "중앙아프리카", "Eastern Africa": "동아프리카", "Southern Africa": "남아프리카",
                "Northern America": "북아메리카", "Central America": "중앙아메리카", "Caribbean": "카리브해", "South America": "남아메리카",
                "Australia and New Zealand": "오스트레일리아·뉴질랜드", "Melanesia": "멜라네시아", "Micronesia": "미크로네시아",
                "Polynesia": "폴리네시아", "Macaronesia": "남유럽", "Wallacea": "동남아시아", "Galapagos": "남아메리카", "Andaman": "남아시아"}
SUB_EXTRA = {"X-CYN": "Western Asia", "X-KAS": "Southern Asia", "X-SOL": "Eastern Africa", "XK": "Southern Europe"}
used = {k for c in DIST_C.values() for k in c}
split = {k.split("-")[0] for k in used if "-" in k and not k.startswith("X-")}
reg_pages = {}  # id → (이름, 묶는 지역들, 부모 나라)
for k in used:
    if k == "XZ":
        continue
    base = k.split("-")[0]
    if k in split:
        reg_pages[k] = (COUNTRY_KO.get(k, REGION_KO.get(k, k)), {k} | {x for x in used if x.startswith(k + "-")}, None)
    else:
        reg_pages[k] = (REGION_KO.get(k, k), {k}, base if "-" in k and base in split else None)
PH_PRE = "https://inaturalist-open-data.s3.amazonaws.com/photos/"
RARE_MIN = 10  # 지역 페이지 드문 기록에 올릴 최소 기록 수
shutil.rmtree(SITE / "data" / "region", ignore_errors=True)
(SITE / "data" / "region").mkdir(parents=True)
reg_index = []
for rid, (rname, codes, parent) in reg_pages.items():
    rrows = []
    for e in HL:
        c, d = DIST_C.get(e["sci"]), e["dist"]
        if not c or not d or not (codes & c.keys()):
            continue
        m, i = set(d["m"]), set(d["i"])
        cat = ("e" if m <= codes else "m") if m & codes else ("i" if i & codes else "r")
        rec = sum(c.get(x, 0) for x in codes)
        # 세계 기록 비율로는 드문 기록이지만 이 지역에 기록이 넉넉하고 iNaturalist 가 도입으로 표시하면 이입종(집비둘기·붉은귀거북 등)
        if cat == "r" and rec >= 20 and codes & DIST_I.get(e["sci"], set()):
            cat = "i"
        if cat == "r" and rec < RARE_MIN:  # 기록이 몇 건뿐인 드문 기록은 오동정·좌표 오류가 많아 빼 둔다
            continue
        # 한국: 국내 목록에 없는 드문 기록은 분류가 갈린 자매종 기록(대륙까치 ← 까치 등)이나 사육 개체라 뺀다
        if cat == "r" and "KR" in codes and e["sci"] not in KR_ANY:
            continue
        ph = e["ph"] or ""
        rrows.append([e["g"], e["sci"], e["name"], e["en"], e["fam"], e["famko"], cat, rec,
                     "~" + ph[len(PH_PRE):] if ph.startswith(PH_PRE) else ph, e["iucn"], e["pos"]])
    if not rrows:
        continue
    rrows.sort(key=lambda r: (-r[7], r[1]))
    sub = GEO["subregion"].get(rid) or SUB_EXTRA.get(rid) or GEO["subregion"].get(rid.split("-")[0]) or ""
    parts = [[x, REGION_KO.get(x, x)] for x in sorted(codes - {rid}, key=lambda x: REGION_KO.get(x, x))] if len(codes) > 1 else []
    cnt = {k: sum(1 for r in rrows if r[6] == k) for k in "emir"}
    info = dict(id=rid, name=rname, sub=SUBREGION_KO.get(sub, "기타"), parent=[parent, COUNTRY_KO.get(parent, parent)] if parent else None,
                parts=parts, main=REGION_KO.get(rid) if parts else None, n=cnt)
    (SITE / "data" / "region" / f"{rid}.json").write_text(dump(dict(info, sp=rrows)), encoding="utf-8")
    reg_index.append(info)
reg_index.sort(key=lambda r: r["name"])
(SITE / "data" / "regions.json").write_text(dump(reg_index), encoding="utf-8")
print("지역 페이지", len(reg_index))
home = dict(
    hero=hero,
    counts=dict(A=sum(1 for e in HL if e["g"] == "A"), R=sum(1 for e in HL if e["g"] == "R"), named=sum(1 for e in HL if e["name"]), ko=sum(1 for e in HL if e["ko"]),
                photo=sum(1 for e in HL if e["ph"]), kr=len(kr_all)),
    fams={g: [f for f in fams_all if f["g"] == g and f["rep"]] for g in ("A", "R")},
    famn={g: sum(1 for f in fams_all if f["g"] == g) for g in ("A", "R")},
    recent=recent_cards,  # 최신순 8개
    props=prop_list,
    kr=[home_card(e) for e in kr_all if e["ph"]],  # 메인에서 섞어 24종씩
)

(DATA / "name_changes.json").write_text(json.dumps(name_changes, ensure_ascii=False, indent=0), encoding="utf-8")  # 검토 페이지에서 읽는다
(DATA / "translation_stale.json").write_text(json.dumps(stale_docs, ensure_ascii=False, indent=0), encoding="utf-8")
print("번역 본문 학명·링크", ", ".join(f"{k} {v}" for k, v in sorted(doc_links.stats.items())))
print("번역 국명 자동 교체", len(name_changes), "· 본문에 이 종 국명이 없는 문서", len(stale_docs))

# --- 분포 지도 ---
# 지역을 나눈 세계지도(scripts/build_world_map.py). 지도에 마우스를 올리면 한국어 이름
world = load("world.geojson", {"features": []})


def densify(ring, step=2.0):
    """긴 변에 점을 넣는다. d3 는 변을 대권 곡선으로 그려서, 북위 49도 같은 긴 국경의 끝점이 조금만 달라도 두 나라 사이가 벌어진다."""
    out = [ring[0]]
    for a, b in zip(ring, ring[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = int(max(abs(dx), abs(dy)) // step) if abs(dx) < 180 else 0
        out += [[round(a[0] + dx * i / (n + 1), 2), round(a[1] + dy * i / (n + 1), 2)] for i in range(1, n + 1)] + [b]
    return out


def real_hole(ring):
    """지역을 합칠 때 생긴 가느다란 틈이 아니라 넓이가 있는 구멍인가"""
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))) / 2
    length = sum(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** .5 for a, b in zip(ring, ring[1:]))
    return area >= .3 and 12.57 * area / (length * length or 1) >= .1


for f in world["features"]:
    f["properties"]["n"] = REGION_KO.get(f["properties"]["c"], f["properties"]["n"])
    g = f["geometry"]
    polys = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
    polys = [[densify(p[0])] + [densify(h) for h in p[1:] if real_hole(h)] for p in polys if p]
    g["coordinates"] = polys if g["type"] == "MultiPolygon" else (polys[0] if polys else [])
(SITE / "data" / "world.json").write_text(json.dumps(world, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

# --- 페이지 ---
stats = {g: dict(total=len(seq[g]), named=sum(1 for t in seq[g] if t.get("name")),
                 photos=sum(1 for t in seq[g] if has_pic(t["sci"])),
                 translated=sum(1 for t in seq[g] if (DATA / "wiki_ko" / fname(t["sci"])).exists())) for g in G}
meta = dict(stats=stats, built=datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M KST"))
for name in ("index", "random", "region", "find", "fam"):
    tpl = (SITE / f"{name}.template.html").read_text(encoding="utf-8")
    (SITE / f"{name}.html").write_text(tpl.replace("/*META*/null", json.dumps(meta, ensure_ascii=False))
                                       .replace("/*HOME*/null", json.dumps(home, ensure_ascii=False, separators=(",", ":"))), encoding="utf-8")

# 종 문서: 2만 개가 넘으니 CSS와 JS는 한 벌만 두고 종별 HTML은 머리말과 뼈대만 담는다
tpl = (SITE / "sp.template.html").read_text(encoding="utf-8").replace("/*META*/null", json.dumps(meta, ensure_ascii=False))
assert "/*CITE*/null" in tpl
tpl = tpl.replace("/*CITE*/null", json.dumps(agency.CITE, ensure_ascii=False))
css_at, css_end = tpl.index("<style>"), tpl.index("</style>")
(SITE / "sp.css").write_text(tpl[css_at + len("<style>"):css_end], encoding="utf-8")
js_at, js_end = tpl.rindex("<script>"), tpl.rindex("</script>")
(SITE / "sp.js").write_text(tpl[js_at + len("<script>"):js_end], encoding="utf-8")
shell = (tpl[:css_at] + '<link rel="stylesheet" href="sp.css">' + tpl[css_end + len("</style>"):js_at]
         + '<script src="sp.js"></script>' + tpl[js_end + len("</script>"):])
shell = shell.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="../">', 1)
MAIN_EMPTY = '<main class="wrap" id="main"><p class="empty">불러오는 중입니다.</p></main>'
assert MAIN_EMPTY in shell
SP_JS = '<script src="sp.js"></script>'
assert SP_JS in shell
for sci, tags in shares.items():
    data = '<script type="application/json" id="spd">' + dump(recs[sci]).replace("</", "<\\/") + "</script>\n"
    page = shell.replace("<title>Vertapedia</title>", tags, 1).replace(
        MAIN_EMPTY, '<main class="wrap" id="main">' + bodies[sci] + "</main>", 1).replace(SP_JS, data + SP_JS, 1)
    (SITE / "sp" / (sci.replace(" ", "_") + ".html")).write_text(page, encoding="utf-8")

# 과 문서: fam/<학명>.html (옛 주소 fam.html#<학명> 은 fam.html 이 넘긴다)
fam_tpl = (SITE / "fam.html").read_text(encoding="utf-8").replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<base href="../">', 1)
assert MAIN_EMPTY in fam_tpl and "<title>Vertapedia</title>" in fam_tpl
for sci, (tags, body) in fam_pages.items():
    (SITE / "fam" / (quote(sci, safe="") + ".html")).write_text(
        fam_tpl.replace("<title>Vertapedia</title>", tags, 1).replace(MAIN_EMPTY, '<main class="wrap" id="main">' + body + "</main>", 1),
        encoding="utf-8")
# 틀로 쓴 fam.html 자체는 내용이 없는 옛 주소용 페이지라 검색에서 뺀다(과 문서를 다 만든 뒤에 붙여야 과 문서에는 들어가지 않는다)
_fam = (SITE / "fam.html").read_text(encoding="utf-8")
(SITE / "fam.html").write_text(_fam.replace("<title>Vertapedia</title>", '<title>Vertapedia</title>\n<meta name="robots" content="noindex">', 1), encoding="utf-8")

# 검색엔진: robots.txt 와 사이트맵(종·과 문서). 편집진 검토 페이지는 뺀다
(SITE / "robots.txt").write_text(f"User-agent: *\nDisallow: /review.html\nDisallow: /cover.html\n\nSitemap: {SITE_URL}sitemap.xml\n", encoding="utf-8")
# lastmod: 페이지 내용(머리말·본문)의 해시가 지난 배포와 달라진 페이지만 이번 빌드 날짜로 바꾼다.
# 지난 배포의 해시·날짜는 배포된 사이트의 data/lastmod.json 에서 읽는다. 처음이거나 읽지 못하면 날짜를 비워 두고(=lastmod 없음),
# 다음 배포부터 실제로 바뀐 페이지에만 날짜가 붙는다. 6시간마다 다시 빌드해도 바뀌지 않은 페이지의 날짜는 그대로다.
pages = {SITE_URL: None, SITE_URL + "find.html": None, SITE_URL + "region.html": None}
pages.update({SITE_URL + "fam/" + quote(f) + ".html": "".join(v) for f, v in fam_pages.items()})
pages.update({SITE_URL + "sp/" + quote(x.replace(" ", "_")) + ".html": shares[x] + bodies[x] for x in shares})
try:
    with urllib.request.urlopen(SITE_URL + "data/lastmod.json", timeout=30) as r:
        prev_mod = json.load(r)
except Exception as err:  # 첫 배포·네트워크 오류: 날짜 없이 해시만 기록
    print("지난 lastmod 를 읽지 못함:", err)
    prev_mod = None
today = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
lastmod = {}
for u, content in pages.items():
    if content is None:
        continue
    h = hashlib.sha1(content.encode("utf-8")).hexdigest()[:12]
    old = (prev_mod or {}).get(u)
    lastmod[u] = [h, (old[1] if old and old[0] == h else today if prev_mod is not None else None)]
(SITE / "data" / "lastmod.json").write_text(dump(lastmod), encoding="utf-8")
print("lastmod: 바뀐 페이지", sum(1 for v in lastmod.values() if v[1] == today), "/", len(lastmod))


def url_tag(u):
    d = (lastmod.get(u) or [None, None])[1]
    return f"<url><loc>{html.escape(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>\n"


def write_sitemap(name, urls):
    (SITE / name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                             + "".join(url_tag(u) for u in urls) + "</urlset>\n", encoding="utf-8")


# sitemap.xml(구글, robots.txt)과 sitemap-all.xml(네이버 서치어드바이저에 제출)은 같은 전체 목록이다.
# 2026-12-19 에 구글용을 '고유한 내용이 있는 문서'(약 1,900개)로 줄였으나, 색인이 남은 문서는 대개 그 밖의 널리 알려진 종이었고
# 구글이 아는 페이지만 약 1만 1천 개 줄어 2026-12-29 에 되돌렸다.
write_sitemap("sitemap.xml", pages)
write_sitemap("sitemap-all.xml", pages)
# 학명을 바꾼 종의 옛 주소는 새 주소로 넘긴다
for t in species:
    for o in t.get("old_sci") or []:
        if o not in shares:
            new = t["sci"].replace(" ", "_") + ".html"
            (SITE / "sp" / (o.replace(" ", "_") + ".html")).write_text(
                f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={new}">'
                f'<link rel="canonical" href="{SITE_URL}sp/{new}"><a href="{new}">{t["sci"]}</a>', encoding="utf-8")
# 옛 주소 sp.html#학명
(SITE / "sp.html").write_text("""<!doctype html>
<html lang="ko">
<meta charset="utf-8">
<title>Vertapedia</title>
<script>const s=decodeURIComponent(location.hash.slice(1)).replace(/ /g,'_');location.replace(s?'sp/'+encodeURIComponent(s)+'.html':'find.html')</script>
</html>
""", encoding="utf-8")
print("검색 목록", len(rows), "· 종 문서", len(species), "· 과 문서", sum(len(v) for v in fam_seq.values()),
      "· 첫 화면 후보", len(pool))
