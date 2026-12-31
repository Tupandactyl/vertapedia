"""공룡·익룡 분류 체계(상위 분류군)를 Paleobiology Database(CC BY 4.0)에서 받아 data/fossil_tree.json 에 둔다.

{"fetched", "parent": {분류군: 바로 위 분류군}} — 시트에 있는 속의 조상만 남긴다. 계통 분석 결과가 아니라 분류 체계다.

    python scripts/fetch_fossil_tree.py
"""
import datetime
import json
import urllib.request
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Vertapedia/0.1 (https://github.com/Tupandactyl/vertapedia)"}
R = {}
for base in ("Dinosauria%5EAves", "Pterosauria"):
    url = f"https://paleobiodb.org/data1.2/taxa/list.json?base_name={base}&show=parent&taxon_status=all&vocab=pbdb"
    for r in json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120))["records"]:
        R[str(r["orig_no"])] = r
by = {}
for r in R.values():
    if r["taxon_name"] not in by or r["orig_no"] == r.get("accepted_no"):
        by[r["taxon_name"]] = r
wb = openpyxl.load_workbook(ROOT / "data" / "reptiles.xlsx", read_only=True)
parent, miss = {}, []
for tab in ("익룡", "용각류", "수각류", "조반류"):
    for row in wb[tab].iter_rows(min_row=2, values_only=True):
        r = by.get(row[2])
        if not r:
            miss.append(row[2])
            continue
        name, no = row[2], str(r.get("parent_no"))
        while no in R and name not in parent:
            q = R[no]
            if str(q.get("accepted_no") or no) != no and str(q["accepted_no"]) in R:
                q = R[str(q["accepted_no"])]
            if q["taxon_name"] == name:
                break
            parent[name] = q["taxon_name"]
            name, no = q["taxon_name"], str(q.get("parent_no"))
out = dict(fetched=str(datetime.date.today()), parent=dict(sorted(parent.items())))
(ROOT / "data" / "fossil_tree.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8", newline="\n")
print("분류군", len(parent), "· 못 찾은 속", miss)
