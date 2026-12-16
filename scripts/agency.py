"""국가기관 지정명의 출처: 이름마다 그 이름이 실제로 적힌 문서를 찾는다.

- 파충류: data/agency_reptiles.json {학명: {문서: 문서에 적힌 국명}} — 고시·별표 원문에서 학명과 나란히 적힌 국명만 뽑은 것(2026-12-16 확인)
  + data/nibr2018_reptiles.json (국립생물자원관 2018 보고서의 개칭명)
- 조류: data/moe_birds.json (scripts/parse_moe_birds.py)
시트의 이름이 어느 문서에도 없으면 출처를 달지 않는다. 문서 정보는 data/references.json (cite = 본문 속 인용 표기).
"""
import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
load = lambda f: json.loads((DATA / f).read_text(encoding="utf-8"))
KEYS = ("cites", "white", "inflow", "disrupt", "endangered", "export", "facility", "nibr")
norm = lambda s: re.sub(r"\s+", "", s or "")

REFS = load("references.json")
CITE = {r["id"]: [r["cite"], r["text"]] for r in REFS if r.get("cite")}
TABLE = {"REPTILIA": {}, "AVES": {}}
for _s, _v in load("agency_reptiles.json").items():
    TABLE["REPTILIA"].setdefault(_s, {}).update(_v)
for _s, _v in load("nibr2018_reptiles.json").items():
    if _v.get("new"):
        TABLE["REPTILIA"].setdefault(_s, {})["nibr"] = _v["new"]
for _r in load("moe_birds.json"):
    _d = TABLE["AVES"].setdefault(_r["sci"], {})
    _d.update(_r["names"])
    if (_r.get("nibr") or {}).get("new"):
        _d["nibr"] = _r["nibr"]["new"]
# 문서의 옛 학명이 사이트 학명과 다르면 이름으로 찾는다
BY_NAME = {}
for _g, _t in TABLE.items():
    for _d in _t.values():
        for _k, _n in _d.items():
            BY_NAME.setdefault((_g, norm(_n)), set()).add(_k)


def names(moe):
    return [x for x in re.split(r"\s*,\s*", moe or "") if x]


def sources(group, sci, moe):
    """'이름1, 이름2' → [[문서 id, ...], ...] (이름 순서대로, 찾지 못하면 빈 목록)"""
    own = TABLE.get(group, {}).get(sci)
    out = []
    for n in names(moe):
        hit = {k for k, v in own.items() if norm(v) == norm(n)} if own else set()
        out.append([k for k in KEYS if k in (hit or BY_NAME.get((group, norm(n)), set()))])
    return out


if __name__ == "__main__":  # 출처를 찾지 못한 이름 목록
    import csv
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    KO = {r["id"]: r["cite"] for r in REFS if r.get("cite")}
    rows, n = [], 0
    for t in load("names.json"):
        if t["rank"] != "species" or not t.get("moe"):
            continue
        for x, s in zip(names(t["moe"]), sources(t["group"], t["sci"], t["moe"])):
            n += 1
            if not s:
                law = TABLE[t["group"]].get(t["sci"], {})
                rows.append(["조류" if t["group"] == "AVES" else "파충류", t["sci"], x, " / ".join(f"{v} ({KO[k]})" for k, v in law.items())])
    print("이름", n, "· 출처 못 찾음", len(rows))
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows([["동물군", "학명", "시트의 이름", "문서에 적힌 이름"]] + rows)
