"""과단위 번역 탭의 유린목 과·아과 행 묶음을 분기도 순서로 이동한다."""
import argparse
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
TAB = "과단위 번역"


def moves(rows, sheet_id, merges=()):
    order = json.loads((DATA / "phylo/squamata_family_order.json").read_text())
    rank = {family: i for i, family in enumerate(order)}
    aliases = json.loads((DATA / "overrides.json").read_text())["family_alias"]["REPTILIA"]
    groups = {}
    section = None
    seen = set()
    for i, row in enumerate(rows):
        family, _, _, _, _, group = (list(row) + [""] * 6)[:6]
        if group:
            section = group if group in ("Lizards", "Serpentes") else None
        if not section or not any(row):
            continue
        blocks = groups.setdefault(section, [])
        if group:
            continue
        if family:
            family = aliases.get(family, family)
            if family not in rank or family in seen:
                raise ValueError(f"분기도와 대응할 수 없는 과: {family}")
            seen.add(family)
            blocks.append([family, i, 1])
        else:
            if not blocks or blocks[-1][1] + blocks[-1][2] != i:
                raise ValueError(f"{i+1}행의 소속 과를 확인할 수 없다")
            blocks[-1][2] += 1
    if seen != set(order):
        raise ValueError(f"시트에서 찾지 못한 과: {sorted(set(order) - seen)}")
    expected = [b[0] for g in ("Lizards", "Serpentes") for b in sorted(groups[g], key=lambda b: rank[b[0]])]
    if expected != order:
        raise ValueError("뱀아목 경계와 기준 순서가 다르다")
    requests = []
    for blocks in groups.values():
        start = blocks[0][1]
        for _, pos, size in blocks:
            if pos != start:
                raise ValueError("과 사이에 분류되지 않은 행이 있다")
            start += size
        pos = blocks[0][1]
        for i, target in enumerate(sorted(blocks, key=lambda b: rank[b[0]])):
            j = blocks.index(target)
            if j != i:
                src = pos + sum(b[2] for b in blocks[i:j])
                requests.append({"moveDimension": {"source": {"sheetId": sheet_id, "dimension": "ROWS",
                                                               "startIndex": src, "endIndex": src + target[2]},
                                                    "destinationIndex": pos}})
                blocks.insert(i, blocks.pop(j))
            pos += target[2]
    if not requests:
        return []
    # Order 열은 도마뱀 전체·뱀아목 전체에 걸쳐 각각 세로 병합돼 있다.
    # 같은 원자적 업데이트 안에서 이 두 범위만 풀었다가 원래 자리에 복원한다.
    spans = {(min(b[1] for b in blocks) - 1, max(b[1] + b[2] for b in blocks)) for blocks in groups.values()}
    section_merges = [m for m in merges if m.get("startColumnIndex", 0) == 5
                      and m["endColumnIndex"] == 6 and (m["startRowIndex"], m["endRowIndex"]) in spans]
    return ([{"unmergeCells": {"range": m}} for m in section_merges] + requests
            + [{"mergeCells": {"range": m, "mergeType": "MERGE_ALL"}} for m in section_merges])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    from sheets_api import Sheet
    sheet = Sheet("reptiles")
    tab = next(x for x in sheet.meta(fields="sheets(properties,merges)")["sheets"] if x["properties"]["title"] == TAB)
    tab_id = tab["properties"]["sheetId"]
    rows = sheet.values(TAB)
    plan = moves(rows, tab_id, tab.get("merges", []))
    print("과·아과 묶음 이동", sum("moveDimension" in request for request in plan), "건")
    if args.apply and plan:
        if sheet.values(TAB) != rows:
            raise SystemExit("점검 중 시트가 바뀌었다. 다시 실행할 것.")
        sheet.batch(plan)
        if moves(sheet.values(TAB), tab_id):
            raise SystemExit("시트 순서 재검증 실패")
