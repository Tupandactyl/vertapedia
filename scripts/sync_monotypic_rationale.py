"""종이 하나뿐인 속(1속 1종): 속 행의 근거 칸(조류 '해설', 파충류 '명칭 근거')이 비어 있으면
'1종만을 포함하므로 종명을 그대로 사용함' 을 적는다.

- 대상: data/names.json 에서 그 속의 종이 하나뿐이고, 그 종에 사이트 이름이 있고, 속 이름이 '종 이름+속'(또는 종 이름과 같음)이며,
  사이트 자료의 속 근거가 비어 있는 속. 속 이름이 종 이름과 다르거나 속 이름이 없는 속은 건드리지 않고 목록만 보인다.
- 시트에서는 빈 칸에만 쓴다. 이미 글이 있는 칸은 고치지 않는다. 같은 속 행이 여러 탭에 있으면 각 탭의 빈 칸에 쓴다.
- 먼저 fetch_sheets.py · import_names.py 를 돌려 data/names.json 이 최신이어야 한다.
- 시트 쪽은 자동으로 돌지 않는다. 새로 1속 1종이 생기면 이 스크립트를 다시 돌린다.
  (사이트 자료는 import_names.py 가 같은 조건의 속에 이 문구를 스스로 채운다. 시트 원문은 그대로 둔다.)

    python scripts/sync_monotypic_rationale.py           # 미리보기(data/sheet_monotypic_preview.csv)
    python scripts/sync_monotypic_rationale.py --apply   # .secrets/backup 에 xlsx 백업 뒤 시트에 쓴다
"""
import collections
import csv
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

from sheets_api import Sheet

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
TEXT = "1종만을 포함하므로 종명을 그대로 사용함"
SKIP_TABS = ("통합목록", "지정관리종목록", "과단위 번역", "익룡", "용각류", "수각류", "조반류")


def col_letter(i):
    s, i = "", i + 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def nospace(v):
    return re.sub(r"\s", "", v or "")


def monotypic(taxa):
    """(대상 {(group, 속): (속 이름, 종)}, 건드리지 않는 속 [(group, 속, 속 이름, 종 이름, 까닭)])"""
    sp = collections.defaultdict(list)
    for t in taxa:
        if t["rank"] == "species":
            sp[t["group"], t["sci"].split()[0]].append(t)
    target, left = {}, []
    for t in taxa:
        if t["rank"] != "genus":
            continue
        L = sp.get((t["group"], t["sci"]), [])
        if len(L) != 1 or not L[0].get("name") or t.get("rationale"):
            continue
        s, g = L[0], t.get("name")
        if not g:
            left.append((t["group"], t["sci"], "", s["name"], "속 이름 없음"))
        elif nospace(g) in (nospace(s["name"]) + "속", nospace(s["name"])):
            target[t["group"], t["sci"]] = (g, s)
        else:
            left.append((t["group"], t["sci"], g, s["name"], "속 이름이 종 이름과 다름"))
    return target, left


def main(apply):
    taxa = json.loads((ROOT / "data" / "names.json").read_text(encoding="utf-8"))
    target, left = monotypic(taxa)
    print("대상 속:", dict(collections.Counter(g for g, _ in target)))
    for x in left:
        print("  건드리지 않음:", *x)
    rows = [["시트", "탭", "칸", "속", "속 이름", "종", "바꿀 값"]]
    for which, g, h_sci, h_why in (("birds", "AVES", "SCIENTIFIC NAME", "해설"), ("reptiles", "REPTILIA", "학명", "명칭 근거")):
        sh = Sheet(which)
        tabs = [s["properties"]["title"] for s in sh.meta()["sheets"]]
        tabs = [x for x in tabs if x not in SKIP_TABS and not x.startswith("과단위")]
        cells, stat, per_tab, found = [], collections.Counter(), collections.Counter(), set()
        for tab, vals in sh.values_many(tabs).items():
            h = [str(x).strip() for x in vals[0]] if vals else []
            if h_sci not in h or h_why not in h:
                continue
            a, b = h.index(h_sci), h.index(h_why)
            seen = set()  # 파충류: 속 줄 아래 같은 이름의 명명 아속 줄은 건너뛴다(탭마다 첫 줄만)
            for i, r in enumerate(vals[1:], start=2):
                sci = r[a].strip() if a < len(r) else ""
                if g == "AVES" and (r[0].strip().lower() if r else "") != "genus":
                    continue
                if " " in sci or (g, sci) not in target or sci in seen:
                    continue
                seen.add(sci)
                found.add(sci)
                old = r[b] if b < len(r) else ""
                if old.strip():
                    stat["글 있음(그대로 둠)"] += 1
                    print("  시트에 글 있음:", tab, sci, "|", old[:60])
                    continue
                cell = f"{col_letter(b)}{i}"
                cells.append({"range": f"'{tab}'!{cell}", "values": [[TEXT]]})
                per_tab[tab] += 1
                gname, s = target[g, sci]
                rows.append([which, tab, cell, sci, gname, f"{s['sci']} {s['name']}", TEXT])
        miss = sorted(s for gg, s in target if gg == g and s not in found)
        print(which, dict(stat), "· 쓸 칸", len(cells), "· 시트에서 못 찾은 속", len(miss), miss[:20])
        for tab, n in per_tab.items():
            print(f"  {tab}: {n}")
        if apply and cells:
            with urllib.request.urlopen(f"https://docs.google.com/spreadsheets/d/{sh.id}/export?format=xlsx", timeout=180) as r:
                body = r.read()
            if not body.startswith(b"PK"):
                sys.exit("백업 실패: xlsx 가 아닌 응답")
            bk = ROOT / ".secrets" / "backup" / f"{which}_before_monotypic_rationale_{datetime.now():%Y%m%d_%H%M}.xlsx"
            bk.parent.mkdir(parents=True, exist_ok=True)
            bk.write_bytes(body)
            print("백업:", bk.name, "· 쓴 칸", sh.update(cells).get("totalUpdatedCells"))
            now = sh.values_many(sorted({re.match(r"'(.+)'!", c["range"])[1] for c in cells}))
            bad = 0
            for c in cells:
                tab, cell = re.match(r"'(.+)'!(.+)", c["range"]).groups()
                i = int(re.sub(r"\D", "", cell)) - 1
                b = [str(x).strip() for x in now[tab][0]].index(h_why)
                got = now[tab][i][b] if b < len(now[tab][i]) else ""
                bad += got != c["values"][0][0]
            print("다시 읽어 확인: 어긋난 칸", bad)
    with open(ROOT / "data" / "sheet_monotypic_preview.csv", "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f).writerows(rows)
    return rows


if __name__ == "__main__":
    main("--apply" in sys.argv)
