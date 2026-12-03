"""종마다 나라별 기록 수를 GBIF에서 받아 data/distribution.json 에 둔다
→ {학명: {"key": GBIF키, "n": 전체, "c": {나라코드: 기록 수}, "iucn": IUCN 등급}}

- GBIF 학명 대조(species/match, 조강·파충강으로 좁힘)로 키를 찾고, 그 키(하위 아종 포함)의 출현 기록을
  나라별로 센다(occurrence/search facet=country). 조류는 eBird 관찰 자료가 GBIF에 들어가 있어 촘촘하다.
- 이미 받은 종은 건너뛴다(이어 받기). 이 PC 또는 GitHub Actions에서 돌린다.

    python scripts/fetch_distribution.py                 # 전부(이어 받기)
    python scripts/fetch_distribution.py --limit 50      # 시험
    python scripts/fetch_distribution.py --retry         # 못 찾은 종도 다시 (--group AVES 로 강을 좁힐 수 있다)
    python scripts/fetch_distribution.py --wild          # 야생 출처(eBird·iNaturalist·표본)만 센 나라별 기록 w 채우기
    python scripts/fetch_distribution.py --verbatim      # 못 찾은 종을 원자료에 적힌 학명(옛 학명 포함)으로 찾기
"""
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "distribution.json"
UA = {"User-Agent": "Vertapedia/0.1 (https://github.com/Tupandactyl/vertapedia)"}
# GBIF 분류 체계는 파충강을 따로 두지 않고 유린목·거북목·악어목·훼두목을 각각 강으로 다룬다
CLASS = {"AVES": {"Aves"}, "REPTILIA": {"Reptilia", "Squamata", "Testudines", "Crocodylia", "Sphenodontia", "Rhynchocephalia"}}


def get(url, params):
    url += "?" + urllib.parse.urlencode(params)
    for attempt in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60))
        except urllib.error.HTTPError as e:  # 429: 요청이 많다 → 길게 쉰다
            time.sleep(90 * (attempt + 1) if e.code == 429 else 5 * (attempt + 1))
        except Exception:
            time.sleep(5 * (attempt + 1))
    return None


def avilist_aliases():
    """GBIF 가 아직 모르는 조류 새 학명 → 찾아 볼 다른 학명: AviList v2025 에서 같은 Avibase ID 의 학명
    (아종이던 종은 그 아종 학명), 원기재 학명. AviList 원본이 없으면 비워 둔다(scripts/fetch_types.py 가 받는다)."""
    p25, p26 = DATA / "avilist2025.xlsx", DATA / "avilist2026.xlsx"
    if not (p25.exists() and p26.exists()):
        return {}
    import openpyxl

    def rows(path, sheet, want):
        it = openpyxl.load_workbook(path, read_only=True, data_only=True)[sheet].iter_rows(values_only=True)
        head = list(next(it))
        ix = [head.index(w) for w in want]
        return [[r[i] for i in ix] for r in it]

    def binomial(protonym):
        """'Polymitra (Fringillaria) cabanisi', 'AEgialitis forbesi' → 속 + 종소명. 대괄호로 줄인 이름은 못 쓴다"""
        text = unicodedata.normalize("NFKD", re.sub(r"\([^)]*\)|\?", " ", protonym or "")).encode("ascii", "ignore").decode()
        words = text.split()
        if len(words) < 2 or not all(w.isalpha() for w in words):
            return None
        return f"{words[0].capitalize()} {words[-1].lower()}"

    old = {}
    for rank, sci, av in rows(p25, "AviList v2025 extended", ("Taxon_rank", "Scientific_name", "AvibaseID")):
        if av and rank in ("species", "subspecies"):
            old[av] = sci
    out = {}
    for rank, sci, av, prot in rows(p26, "AviList v2026", ("RANK", "SCIENTIFIC NAME", "AVIBASE ID", "PROTONYM")):
        if rank == "species":
            names = [n for n in (old.get(av), binomial(prot)) if n and n != sci]
            if names:
                out[sci] = list(dict.fromkeys(names))
    return out


ALIASES = {}


def gbif_match(name, grp, exact_species=False):
    """학명 대조 결과(없으면 None). 다른 학명으로 찾을 때는 철자가 정확히 맞는 종·아종만 받는다"""
    m = get("https://api.gbif.org/v1/species/match", dict(name=name, kingdom="Animalia", strict="true"))
    if not m or m.get("matchType") not in ("EXACT", "FUZZY") or m.get("class") not in CLASS[grp]:
        return None
    if exact_species and (m["matchType"] != "EXACT" or m.get("rank") not in ("SPECIES", "SUBSPECIES")):
        return None
    return m


def one(t):
    sci, grp = t["sci"], t["group"]
    m, via = gbif_match(sci, grp), None
    for name in ALIASES.get(sci, []) if not m else []:
        m = gbif_match(name, grp, exact_species=True)
        if m:
            via = name
            break
    if not m:
        return sci, None
    key = m.get("acceptedUsageKey") or m.get("usageKey")
    d = get("https://api.gbif.org/v1/occurrence/search", dict(
        taxon_key=key, limit=0, facet="country", facetLimit=300, occurrence_status="present"))
    if d is None:
        return sci, None
    facets = (d.get("facets") or [{}])[0].get("counts", [])
    rec = dict(key=key, n=d.get("count", 0), c={f["name"]: f["count"] for f in facets}, iucn=iucn(key))
    if via:
        rec["via"] = via  # GBIF 에서 찾을 때 쓴 다른 학명
    return sci, rec


GADM = json.loads((DATA / "gadm_regions.json").read_text(encoding="utf-8")) if (DATA / "gadm_regions.json").exists() else {}
EBIRD = "4fa7b334-ce0d-4e88-aaae-2e0c138d049e"   # eBird 관찰(야생만)
INAT = "50c9509d-22c7-4a22-a47d-8c48425ef4a7"    # iNaturalist 연구등급(사육·재배 제외)


def wild(key=None, verbatim=()):
    """야생 출처만 나라별로: eBird·iNaturalist 관찰 + 박물관 표본. 다른 관찰 기록 사이트의 동물원 기록을 뺀다.
    key 대신 verbatim 을 주면 원자료에 적힌 학명으로 찾는다."""
    base = dict(limit=0, facet="country", facetLimit=300, occurrence_status="present")
    if key:
        base["taxon_key"] = key
    url = "https://api.gbif.org/v1/occurrence/search"
    # 나눈 나라(US·ID·RU 등)의 지역별 기록을 위해 행정구역(GADM 1단계) 집계도 함께 받는다
    extra = [("facet", "gadmLevel1Gid"), ("gadmLevel1Gid.facetLimit", 2000)] + [("verbatimScientificName", n) for n in verbatim]
    obs = get_multi(url, base, [("dataset_key", EBIRD), ("dataset_key", INAT)] + extra)
    spec = get_multi(url, dict(base, basis_of_record="PRESERVED_SPECIMEN"), extra)
    if obs is None or spec is None:
        return None
    out, gid = {}, {}
    for d in (obs, spec):
        for fac in d.get("facets") or []:
            tgt = out if fac["field"] == "COUNTRY" else gid
            for f in fac.get("counts", []):
                if tgt is gid and f["name"] not in GADM:
                    continue
                tgt[f["name"]] = tgt.get(f["name"], 0) + f["count"]
    return out, gid


def get_multi(url, params, extra):
    """같은 이름의 매개변수를 여러 번(dataset_key=…&dataset_key=…) 보낸다"""
    q = urllib.parse.urlencode(list(params.items()) + extra)
    for attempt in range(5):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url + "?" + q, headers=UA), timeout=60))
        except urllib.error.HTTPError as e:  # 429: 요청이 많다 → 길게 쉰다
            time.sleep(90 * (attempt + 1) if e.code == 429 else 5 * (attempt + 1))
        except Exception:
            time.sleep(5 * (attempt + 1))
    return None


def iucn(key):
    """GBIF 가 IUCN 적색목록에서 가져온 등급(LC·NT·VU·EN·CR·EW·EX·DD). 없으면 None"""
    r = get(f"https://api.gbif.org/v1/species/{key}/iucnRedListCategory", {})
    return (r or {}).get("code")


def old_names(names, targets):
    """찾을 학명: 지금 학명 + AviList 옛 학명·원기재 학명 + 시트 이명 + Reptile Database 이명.
    다른 현재 종의 학명이거나 대상 종 둘 이상이 함께 쓰는 옛 학명은 다른 종 기록이 섞이므로 뺀다."""
    current = {t["sci"] for t in names if t["rank"] == "species"}
    syn, owners = {}, {}
    p = DATA / "rdb_synonyms.xlsx"
    if p.exists():
        import openpyxl
        for a, b in list(openpyxl.load_workbook(p, read_only=True).worksheets[0].iter_rows(values_only=True))[1:]:
            if a and b:
                syn.setdefault(b.strip(), []).append(a.strip())
                owners.setdefault(a.strip(), set()).add(b.strip())
    syn = {k: [n for n in v if len(owners[n]) == 1] for k, v in syn.items()}  # 여러 종의 이명으로 쓰인 이름은 뺀다
    aliases = avilist_aliases()
    cand = {t["sci"]: [n for n in dict.fromkeys(aliases.get(t["sci"], []) + (t.get("synonyms") or []) + syn.get(t["sci"], []))
                       if n != t["sci"] and n not in current and len(n.split()) >= 2] for t in targets}
    uses = Counter(n for v in cand.values() for n in v)
    return {s: [s] + [n for n in v if uses[n] == 1] for s, v in cand.items()}


def by_verbatim(sci, names):
    """GBIF 분류 체계에 항목이 없는 종: 원자료에 적힌 학명으로 기록을 모은다. 기록이 없으면 None"""
    url = "https://api.gbif.org/v1/occurrence/search"
    base = dict(limit=0, facet="country", facetLimit=300, occurrence_status="present")
    d = get_multi(url, base, [("verbatimScientificName", n) for n in names])
    if d is None or not d.get("count"):
        return None
    w = wild(verbatim=names)
    if w is None:
        return None
    rec = dict(key=None, verbatim=names, n=d["count"], c={f["name"]: f["count"] for f in (d.get("facets") or [{}])[0].get("counts", [])}, iucn=None)
    rec["w"], rec["g"] = w
    return rec


def main():
    limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
    names = json.loads((DATA / "names.json").read_text(encoding="utf-8"))
    out = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    if "--verbatim" in sys.argv:  # 못 찾은 종을 원자료 학명(옛 학명 포함)으로 다시 찾는다
        targets = [t for t in names if t["rank"] == "species" and not out.get(t["sci"])]
        targets.sort(key=lambda t: (not t.get("name"), t["group"] != "AVES"))
        targets = targets[:limit] if limit else targets
        lists = old_names(names, targets)
        found = 0
        with ThreadPoolExecutor(max_workers=2) as ex:
            for i, (t, rec) in enumerate(zip(targets, ex.map(lambda t: by_verbatim(t["sci"], lists[t["sci"]]), targets)), 1):
                if rec:
                    out[t["sci"]] = rec
                    found += 1
                if i % 100 == 0:
                    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                    print(f"원자료 학명 {i}/{len(targets)} · 찾음 {found}", flush=True)
        OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("원자료 학명으로 찾은 종:", found, "/", len(targets), flush=True)
        return
    # 예전에 받은 기록에 IUCN 등급이 없으면 등급만 채운다
    old = [s for s, v in out.items() if v and "iucn" not in v]
    if old:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for s, code in zip(old, ex.map(lambda s: iucn(out[s]["key"]), old)):
                out[s]["iucn"] = code
        print("IUCN 등급 채움:", len(old), flush=True)
    if "--wild" in sys.argv:  # 받아 둔 종마다 야생 출처 나라별 기록(w)을 채운다
        todo_w = [s for s, v in out.items() if v and "g" not in v]  # 행정구역 집계(g)까지 없는 종
        if "--countries" in sys.argv:  # 새로 나눈 나라(BR,CA 등)에 기록이 있는 종은 행정구역 집계를 다시 받는다
            cs = set(sys.argv[sys.argv.index("--countries") + 1].split(","))
            iso3 = {"BR": "BRA", "CA": "CAN", "MX": "MEX", "AR": "ARG", "PE": "PER", "CO": "COL", "CL": "CHL"}
            pre = tuple(iso3[c] + "." for c in cs if c in iso3)
            # 이미 다시 받은 종(그 나라 행정구역 기록이 있는 종)은 건너뛴다: 중간에 멈추면 이어서 받는다
            todo_w = [s for s, v in out.items() if v and v.get("key") and not v.get("via") and cs & set(v.get("w") or {})
                      and not any(g.startswith(pre) for g in (v.get("g") or {}))]
        done = 0
        ex = ThreadPoolExecutor(max_workers=1)  # 많이 받으면 GBIF 가 429 를 낸다: 하나씩
        futs = [(s, ex.submit(wild, out[s]["key"])) for s in todo_w]
        for s, fu in futs:
            try:
                w = fu.result(timeout=1500)
            except TimeoutError:  # 가끔 연결이 끊긴 채 멈춘다: 받은 데까지 저장하고 끝낸다(다시 돌리면 이어서 받는다)
                OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                print(f"멈춤: {done}/{len(todo_w)} 에서 저장하고 끝냄", flush=True)
                os._exit(3)
            if w is not None:
                out[s]["w"], out[s]["g"] = w
            done += 1
            if done % 500 == 0:
                OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                print(f"야생 {done}/{len(todo_w)}", flush=True)
        ex.shutdown(wait=False)
        OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print("야생 기록 채운 종:", done, flush=True)
        return
    retry = "--retry" in sys.argv  # 못 찾은 종(None)도 다시
    todo = [t for t in names if t["rank"] == "species" and (t["sci"] not in out or (retry and out[t["sci"]] is None))]
    # 국명 있는 종부터
    todo.sort(key=lambda t: (not t.get("name"), t["group"] != "AVES"))
    if "--group" in sys.argv:
        grp = sys.argv[sys.argv.index("--group") + 1]
        todo = [t for t in todo if t["group"] == grp]
    if limit:
        todo = todo[:limit]
    ALIASES.update(avilist_aliases())
    done = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(one, todo))
    # 다른 학명으로 찾았는데 그 GBIF 항목을 다른 종도 쓰면 갈라지기 전 기록이 섞인 것이라 버린다
    uses = Counter(v["key"] for v in out.values() if v and v.get("key"))
    uses.update(rec["key"] for _, rec in results if rec)
    dropped = 0
    for sci, rec in results:
        if rec and rec.get("via") and uses[rec["key"]] > 1:
            print("다른 종과 겹쳐 버림:", sci, rec["via"], flush=True)
            rec, dropped = None, dropped + 1
        out[sci] = rec
        done += 1
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("분포 받은 종:", done, "· 겹쳐 버림", dropped, "· 전체", len(out), "· 못 찾음", sum(1 for v in out.values() if not v))


if __name__ == "__main__":
    main()
