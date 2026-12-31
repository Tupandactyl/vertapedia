"""공룡·익룡 속마다 위키미디어 커먼스 자유 이미지와 영문 위키백과 본문을 받아 data/fossil_media/<속>.json 에 둔다.

이미지는 화석 → 복원도 → 골격 그림 → 그 외 순서. 종류는 커먼스 분류와 파일 이름으로 가린다.
'Inaccurate paleoart' 처럼 부정확하다고 표시된 그림, AI 생성 그림은 뺀다.

    python scripts/fetch_fossil_media.py [--limit N] [--only 속,속] [--max-age 60]
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

sys.path.insert(0, __file__.rsplit("fetch_fossil_media", 1)[0])
from fetch_media import COMMONS_API, COMMONS_FREE, DATA, UA, clean_artist, strip_html, wiki_full  # noqa: E402

OUT = DATA / "fossil_media"
TABS = ("익룡", "용각류", "수각류", "조반류")
BAD_CAT = re.compile(r"inaccurate|outdated|obsolete|ai[- ]generated|artificial intelligence|low quality|disputed|toys?\b|coins?\b|stamps? |logos?\b|video games?|comics|costume|pornograph|nudity", re.I)
BAD_FILE = re.compile(r"\.(svg|gif|pdf|djvu|ogg|ogv|wav|mp3|webm|stl|tiff?)$|\b(map|range|distribution|cladogram\w*|phylogen\w*|timeline|logo|stamp|toy|locality|localities|stratigraph\w*)\b", re.I)
SKEL = re.compile(r"skeletal (reconstruction|restoration|diagram|drawing)|skeletals?\b|reconstructed skeleton diagram", re.I)
LIFE = re.compile(r"life restoration|restorations?\b|reconstruction|paleoart|palaeoart|artwork|illustration|life appearance|\bNT( new)?\.|\bBW\b|\bDB\b|statue|sculpture|\bmodel", re.I)
FOSS = re.compile(r"fossil|skeleton|skull|cranium|holotype|paratype|specimen|\bmount|\bcasts?\b|\bbones?\b|teeth|tooth|femur|tibia|humerus|vertebra|jaw|dentary|maxilla|claw|museum|\bNHM\b|AMNH|FMNH|USNM|\bROM\b|\bUCMP|exhibit|trackway|footprint|\begg", re.I)
SIZE = re.compile(r"size|scale|comparison|diagram|chart|human", re.I)
MAIN = re.compile(r"skeleton|skull|holotype|mount|fossil", re.I)
DULL = re.compile(r"frequenc|chronolog|osteocyt|vessel|histolog|biomech|microscop|\bCT\b|scan|graph|speculative|footprint|limbs|size|scale|comparison|muscle|fragment|cropped|close.?up|bite|patholog|brain|medullary|choking|anatomy|\bmodel|hatchling|jigz|\baff\b|\bcf\b|knight|\bold\b|histor|\b1[89]\d\d\b|metatars|juvenile|hebrew|svg", re.I)
KIND = ["화석", "복원도", "골격 그림", "그 외"]
CAP = {"화석": 4, "복원도": 3, "골격 그림": 1, "그 외": 1}


def api(**q):
    url = COMMONS_API + "?" + urllib.parse.urlencode(dict(q, format="json", formatversion=2, action="query"))
    for attempt in range(5):
        try:
            time.sleep(0.25)
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r).get("query") or {}
        except (urllib.error.URLError, OSError, ValueError):
            time.sleep(6 * (attempt + 1))
    raise RuntimeError("커먼스 응답 없음")


def pages_all(**q):
    """이어받기까지 합쳐 문서별로 돌려준다(분류·사용처가 많으면 한 번에 다 오지 않는다)"""
    out, cont = {}, {}
    for _ in range(12):
        url = COMMONS_API + "?" + urllib.parse.urlencode(dict(q, format="json", formatversion=2, action="query", **cont))
        for attempt in range(5):
            try:
                time.sleep(0.2)
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                    d = json.load(r)
                break
            except (urllib.error.URLError, OSError, ValueError):
                time.sleep(6 * (attempt + 1))
        else:
            raise RuntimeError("커먼스 응답 없음")
        for p in (d.get("query") or {}).get("pages", []):
            o = out.setdefault(p["title"], {})
            for k, v in p.items():
                if k in ("categories", "globalusage"):
                    o.setdefault(k, []).extend(v)
                else:
                    o[k] = v
        cont = d.get("continue") or {}
        if not cont:
            break
    return list(out.values())


def members(cat):
    return [m["title"] for m in api(list="categorymembers", cmtitle=cat, cmtype="file|subcat", cmlimit=200).get("categorymembers", [])]


PARENT = re.compile(r"dinosaur|pterosaur|saur|pter|idae|inae|fossil|theropod|ornith|cerat|genera|taxa|prehistoric|reptil|mesozoic|cretaceous|jurassic|triassic|paleont", re.I)


def category(g):
    """그 속의 커먼스 분류. 이름이 같은 다른 것(칼 이름 Mei 등)이면 '속명 (dinosaur)' 꼴을 찾는다."""
    names = [f"Category:{g}{x}" for x in ("", " (dinosaur)", " (pterosaur)", " (genus)")]
    ps = {p["title"]: p for p in api(titles="|".join(names), prop="categories", cllimit="max", clshow="!hidden").get("pages", []) if not p.get("missing")}
    for n in names:
        if n in ps and PARENT.search(" · ".join(c["title"][9:] for c in ps[n].get("categories") or [])):
            return n
    return None


def article_files(w):
    """영문 위키백과 문서에 실린 파일(문서 순서는 알 수 없다)"""
    if not w:
        return []
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(dict(action="query", titles=w["title"], prop="images|pageimages", piprop="name", imlimit="max", format="json", formatversion=2))
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                pg = json.load(r)["query"]["pages"][0]
                lead = "File:" + pg["pageimage"].replace("_", " ") if pg.get("pageimage") else None
                return ([lead] if lead else []) + [i["title"] for i in pg.get("images", []) if i["title"] != lead]
        except (urllib.error.URLError, OSError, ValueError, KeyError):
            time.sleep(6 * (attempt + 1))
    raise RuntimeError("위키백과 응답 없음")


def images(g, w):
    cat = category(g)
    top = members(cat) if cat else []
    files = {t: g for t in top if t.startswith("File:")}
    subs = [t for t in top if t.startswith("Category:") and g.lower() in t.lower() and not BAD_CAT.search(t)][:10]
    for s in subs:
        for t in members(s):
            if t.startswith("File:"):
                files[t] = s[9:]
            elif len(subs) < 14 and g.lower() in t.lower() and not BAD_CAT.search(t) and t not in subs:
                subs.append(t)
    art = article_files(w)  # 첫 번째는 문서 대표 그림
    lead, art = art[0] if art else None, set(art)
    for t in art:
        files.setdefault(t, "")
    titles = sorted((t for t in files if not BAD_FILE.search(t)), key=lambda t: (t not in art, g.lower() not in t.lower()))[:100]
    got = []
    for i in range(0, len(titles), 40):
        for p in pages_all(titles="|".join(titles[i:i + 40]), prop="imageinfo|categories", iiprop="url|extmetadata|mime|size",
                     iiurlwidth=1280, cllimit="max", clshow="!hidden"):
            ii = (p.get("imageinfo") or [None])[0]
            if not ii or not ii.get("mime", "").startswith("image/") or min(ii.get("width", 0), ii.get("height", 0)) < 220:
                continue
            em = ii.get("extmetadata") or {}
            lic = strip_html((em.get("LicenseShortName") or {}).get("value"))
            if not COMMONS_FREE.match(lic):
                continue
            cats = " · ".join(c["title"][9:] for c in p.get("categories") or []) + " · " + files[p["title"]]
            allcats = cats + " · " + strip_html((em.get("Categories") or {}).get("value"))
            if BAD_CAT.search(allcats):
                continue
            name = p["title"][5:].rsplit(".", 1)[0]
            desc = strip_html((em.get("ImageDescription") or {}).get("value"))[:300]
            own = re.sub(re.escape(g), "", name, flags=re.I)
            named = g.lower() in name.lower()
            if not named and not files[p["title"]] and g.lower() not in (desc + allcats).lower():
                continue  # 문서에 실렸지만 다른 동물 그림
            kind = ("골격 그림" if SKEL.search(name) or (SKEL.search(cats) and p["title"].lower().endswith(".png")) else
                    "그 외" if SIZE.search(own) and not re.search("skull|skelet", own, re.I) else
                    "복원도" if LIFE.search(name) or re.search("life restoration", cats, re.I) else
                    "화석" if FOSS.search(own) else
                    "복원도" if LIFE.search(cats) else
                    "화석" if FOSS.search(name) or FOSS.search(cats) or FOSS.search(desc) else
                    "복원도" if LIFE.search(desc) else "그 외")
            inart = p["title"] in art
            if kind == "그 외" and not (named and inart):
                continue
            use = {u["wiki"] for u in p.get("globalusage") or []}
            got.append((KIND.index(kind), 0 if p["title"] == lead else 1 + (not named) + (not inart) + 2 * bool(DULL.search(name)) - bool(kind == "화석" and MAIN.search(name)), -len(use), dict(src="commons", kind=kind, url=(ii.get("thumburl") or ii["url"]).split("?")[0], page=ii.get("descriptionurl"),
                        license=lic, artist=clean_artist(strip_html((em.get("Artist") or {}).get("value"))), title=p["title"][5:], use=len(use))))
    got.sort(key=lambda x: (x[0], x[1], x[2], x[3]["title"]))
    out, n = [], {}
    for *_, p in got:
        if n.get(p["kind"], 0) < CAP[p["kind"]]:
            n[p["kind"]] = n.get(p["kind"], 0) + 1
            out.append(p)
    return out


FOSSILISH = re.compile(r"dinosaur|pterosaur|theropod|sauropod|ornithischia|ceratop|hadrosaur|ankylosaur|stegosaur|ornithopod|reptile|archosaur|fossil|extinct|nomen dubium|cretaceous|jurassic|triassic", re.I)


def wiki(g):
    """그 속을 다루는 문서만: 제목이 속명이거나 '속명 (dinosaur)' 꼴이고 첫머리가 화석 동물 이야기일 것. 다른 속 문서로 넘어가면 쓰지 않는다."""
    for t in (g, g + " (dinosaur)", g + " (pterosaur)", g + " (genus)", g + " (theropod)", g + " (reptile)"):
        w = wiki_full("/wiki/" + t.replace(" ", "_"))
        if not w or not w["sections"]:
            continue
        lead = " ".join(w["sections"][0]["paras"])[:900]
        if FOSSILISH.search(lead) and (re.sub(r" \(.*", "", w["title"]) == g or re.match(r"[^.]{0,60}\b" + g + r"\b", lead)):
            return w
        if t == g and FOSSILISH.search(lead):  # 다른 속 문서로 넘어간 이명
            return None
    return None


def one(g):
    f = OUT / (g + ".json")
    try:
        w = wiki(g)
        m = dict(sci=g, fetched=date.today().isoformat(), photos=images(g, w), wiki=w)
    except Exception as e:
        return g, "실패 " + repr(e)[:120]
    f.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    return g, f"이미지 {len(m['photos'])} · 문서 {'있음' if m['wiki'] else '없음'}"


def genera():
    import openpyxl
    wb = openpyxl.load_workbook(DATA / "reptiles.xlsx", read_only=True, data_only=True)
    out = []
    for tab in TABS:
        rows = wb[tab].iter_rows(values_only=True)
        c = [str(x or "").strip() for x in next(rows)].index("학명")
        out += [str(r[c]).strip() for r in rows if r[c]]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=10_000)
    ap.add_argument("--only")
    ap.add_argument("--max-age", type=int, default=60)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    cutoff = (date.today() - timedelta(days=a.max_age)).isoformat()

    def stale(g):
        f = OUT / (g + ".json")
        return not f.exists() or json.loads(f.read_text(encoding="utf-8"))["fetched"] < cutoff

    todo = a.only.split(",") if a.only else [g for g in genera() if stale(g)][:a.limit]
    print("받을 속", len(todo), flush=True)
    with ThreadPoolExecutor(3) as ex:
        for i, (g, msg) in enumerate(ex.map(one, todo), 1):
            if a.only or i % 50 == 0 or msg.startswith("실패"):
                print(i, g, msg, flush=True)
    print("끝", flush=True)
