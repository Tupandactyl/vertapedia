"""사이트 국명이 국가기관 지정명과 같은 종: 그 이름이 실린 문서를 시트의 근거 칸(조류 '해설', 파충류 '명칭 근거')에 적는다.

- 형식은 시트에서 쓰는 '(기관, 연도); (기관, 연도)'. 글이 이미 있으면 맨 앞 인용 뒤에 잇고, 인용이 없으면 글 앞에 '(기관, 연도). ' 로 붙인다.
- 이미 같은 문서를 적은 칸('(국제적 멸종위기종 목록. 환경부)' 같은 옛 꼴 포함)에는 그 문서를 다시 적지 않는다.
- 이미 적힌 글은 지우거나 고치지 않는다. 먼저 import_names.py 를 돌려 data/names.json 이 있어야 한다.

    python scripts/sync_agency_rationale.py           # 미리보기(data/sheet_sync_preview.csv)
    python scripts/sync_agency_rationale.py --apply   # .secrets/backup 에 xlsx 백업 뒤 시트에 쓴다
"""
import collections
import csv
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

import agency
from sheets_api import Sheet

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
LEAD = re.compile(r"^\s*(\([^()]*\)(?:\s*;\s*\([^()]*\))*)")
CITED = re.compile(r"\d{4}|목록|국립생물자원관|환경부|학회|별표|명명")  # 맨 앞 괄호가 인용인지
# 같은 문서를 가리키는 옛 표기
OLD = {"cites": r"국제적 ?멸종위기종 ?목록", "white": r"백색목록", "inflow": r"유입주의", "disrupt": r"생태계 ?교란",
       "nibr": r"국가지정 주요 관리대상"}


def col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def merged(old, ids):
    old = old or ""
    add = [f"({agency.CITE[k][0]})" for k in ids
           if f"({agency.CITE[k][0]})" not in old and not (k in OLD and re.search(OLD[k], old))]
    if not add:
        return None
    new = "; ".join(add)
    if not old.strip():
        return new
    m = LEAD.match(old)
    if m and CITED.search(m[1]):
        return old[:m.end()] + "; " + new + old[m.end():]
    return new + ". " + old.lstrip()


def main(apply):
    taxa = {}
    for t in json.loads((ROOT / "data" / "names.json").read_text(encoding="utf-8")):
        if t["rank"] == "species":
            taxa[t["group"], t["sci"]] = t
    for (g, _), t in list(taxa.items()):
        for o in t.get("old_sci") or []:
            taxa.setdefault((g, o), t)
    rows = [["시트", "탭", "칸", "학명", "국명", "지금", "바꿀 값"]]
    for which, g, h_sci, h_why in (("birds", "AVES", "SCIENTIFIC NAME", "해설"), ("reptiles", "REPTILIA", "학명", "명칭 근거")):
        sh = Sheet(which)
        tabs = [s["properties"]["title"] for s in sh.meta()["sheets"]]
        tabs = [x for x in tabs if x not in ("통합목록", "지정관리종목록", "과단위 번역", "익룡", "용각류", "수각류", "조반류") and not x.startswith("과단위")]
        cells, seen, stat = [], set(), collections.Counter()
        for tab, vals in sh.values_many(tabs).items():
            h = [str(x).strip() for x in vals[0]] if vals else []
            if h_sci not in h or h_why not in h:
                continue
            a, b = h.index(h_sci), h.index(h_why)
            for i, r in enumerate(vals[1:], start=2):
                sci = r[a].strip() if a < len(r) else ""
                t = taxa.get((g, sci))
                if not t or not t.get("name") or not t.get("moe"):
                    continue
                ids = next((s for n, s in zip(agency.names(t["moe"]), agency.sources(g, t["sci"], t["moe"]))
                            if agency.norm(n) == agency.norm(t["name"])), None)
                if ids is None:
                    continue
                stat["이름 같음"] += 1
                if not ids:
                    stat["출처 없음"] += 1
                    continue
                old = r[b] if b < len(r) else ""
                if old.lstrip().startswith("[AviList") or "비공인" in old:  # 앞에 글이 붙으면 이전 학명을 못 읽는 메모 · 편집진이 비공인이라고 적은 이름
                    stat["건드리지 않음"] += 1
                    print("  건드리지 않음:", sci, t["name"], "|", old[:60])
                    continue
                new = merged(old, ids)
                if new is None:
                    stat["이미 적힘"] += 1
                    continue
                stat["빈 칸" if not old.strip() else "뒤에 이음"] += 1
                cell = f"{col_letter(b)}{i}"
                cells.append({"range": f"'{tab}'!{cell}", "values": [[new]]})
                rows.append([which, tab, cell, sci, t["name"], old, new])
        print(which, dict(stat), "· 쓸 칸", len(cells))
        if apply and cells:
            with urllib.request.urlopen(f"https://docs.google.com/spreadsheets/d/{sh.id}/export?format=xlsx", timeout=180) as r:
                body = r.read()
            if not body.startswith(b"PK"):
                sys.exit("백업 실패: xlsx 가 아닌 응답")
            bk = ROOT / ".secrets" / "backup" / f"{which}_before_agency_rationale_{datetime.now():%Y%m%d_%H%M}.xlsx"
            bk.write_bytes(body)
            print("백업:", bk.name, "· 쓴 칸", sh.update(cells).get("totalUpdatedCells"))
            now = sh.values_many(tabs)
            bad = 0
            for c in cells:
                tab, cell = re.match(r"'(.+)'!(.+)", c["range"]).groups()
                i = int(re.sub(r"\D", "", cell)) - 1
                b = now[tab][0].index(h_why) if h_why in now[tab][0] else [str(x).strip() for x in now[tab][0]].index(h_why)
                bad += now[tab][i][b] != c["values"][0][0]
            print("다시 읽어 확인: 어긋난 칸", bad)
    with open(ROOT / "data" / "sheet_sync_preview.csv", "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)
    return rows


if __name__ == "__main__":
    main("--apply" in sys.argv)
