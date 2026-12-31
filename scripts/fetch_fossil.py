"""공룡·익룡 속 문서 자료를 Paleobiology Database(CC BY 4.0)에서 받아 data/fossil.json 에 둔다.

- 어떤 속을 싣는지는 파충류 시트의 익룡·용각류·수각류·조반류 탭이 정한다(여기서는 분류군 전체를 받는다).
- 종: 유효한 종과 그 이명(명명자·연도), 모식종, 산출 시대. 산지: 오늘날 좌표와 당시 좌표(PALEOMAP, pgm=scotese).

    python scripts/fetch_fossil.py
"""
import collections
import csv
import io
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

DATA = Path(__file__).resolve().parent.parent / "data"
API = "https://paleobiodb.org/data1.2/"
UA = {"User-Agent": "Vertapedia/0.1 (https://github.com/Tupandactyl/vertapedia)"}
CLADES = ["Pterosauria", "Sauropodomorpha", "Ornithischia", "Theropoda^Aves", "Dinosauria^Aves^Theropoda^Sauropodomorpha^Ornithischia"]


def get(path, **q):
    url = API + path + "?" + urllib.parse.urlencode(q, safe="^,")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r:
                return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))
        except OSError:
            if attempt == 2:
                raise


def author(s, parens=True):
    """'(Cope 1876)' → '(Cope, 1876)'. 이명은 PBDB 의 괄호가 원래 속 기준이 아니라 믿을 수 없어 뗀다."""
    s = re.sub(r" (\d{4}[a-z]?)(\)?)$", r", \1\2", (s or "").strip())
    return s if parens else s.strip("()")


num = lambda x: float(x) if x else None


def main():
    jobs = {}
    with ThreadPoolExecutor(5) as ex:
        for c in CLADES:
            jobs[c, "g"] = ex.submit(get, "taxa/list.csv", base_name=c, rank="genus", taxon_status="all", show="attr,app,class,parent")
            jobs[c, "s"] = ex.submit(get, "taxa/list.csv", base_name=c, rank="species", taxon_status="all", variant="all", show="attr,app,parent")
            jobs[c, "o"] = ex.submit(get, "occs/list.csv", base_name=c, show="coords,loc,paleoloc,strat,ident,class", pgm="scotese")
        rows = {k: v.result() for k, v in jobs.items()}
    genera, valid, syn, occ = {}, collections.defaultdict(dict), collections.defaultdict(dict), collections.defaultdict(list)
    for c in CLADES:
        for r in rows[c, "g"]:
            genera.setdefault(r["taxon_name"], dict(no=r["orig_no"], au=author(r["taxon_attr"]), type=r.get("type_taxon") or None,
                              ma=[num(r["firstapp_max_ma"]), num(r["lastapp_min_ma"])], diff=r["difference"], acc=r["accepted_name"]))
        for r in rows[c, "s"]:
            n, a, d = r["taxon_name"], r["accepted_name"], r["difference"]
            if "misspelling" in d:
                continue
            if n == a and not d:
                valid[n.split()[0]][n] = dict(sci=n, au=author(r["taxon_attr"]), ma=[num(r["firstapp_max_ma"]), num(r["lastapp_min_ma"])])
            elif n != a:
                syn[a][n] = [n, author(r["taxon_attr"], False), d, r["accepted_rank"]]
        for r in rows[c, "o"]:
            g = r["genus"]
            if not g or not r["lng"]:
                continue
            unsure = bool(re.search(r"\?|cf|aff|ex gr", r["primary_reso"] + r["species_reso"]))
            occ[g].append([num(r["lng"]), num(r["lat"]), num(r["paleolng"]), num(r["paleolat"]), int(unsure), r["cc"], r["formation"], num(r["max_ma"]), num(r["min_ma"])])
    out = {}
    names = set(genera) | set(valid)
    for g in sorted(names):
        sp = []
        for s in valid.get(g, {}).values():
            s["syn"] = sorted(([n, a] for n, a, d, rk in syn.get(s["sci"], {}).values() if rk == "species"), key=lambda x: (x[1][-4:], x[0]))
            sp.append(s)
        own = [v for a in syn.values() for v in a.values() if v[0].split()[0] == g]
        moved = {}
        for a, d in syn.items():
            for n, au, diff, rk in d.values():
                if n.split()[0] == g:
                    moved[n] = [n, au, a, diff, rk]
        out[g] = dict(genera.get(g) or {}, sp=sorted(sp, key=lambda s: s["sci"]), moved=sorted(moved.values()), occ=occ.get(g, []))
    (DATA / "fossil.json").write_text(json.dumps(dict(fetched=date.today().isoformat(), genera=out), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("속", len(out), "· 유효 종", sum(len(x["sp"]) for x in out.values()), "· 산지", sum(len(x["occ"]) for x in out.values()),
          "·", (DATA / "fossil.json").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
