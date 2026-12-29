"""AviList 확장판(v2026)에서 조류 종·속의 명명자와 연도를 뽑아 data/bird_authority.json 에 둔다 → {학명: "Gould, 1845"}
eBird 종 코드(SPECIES CODE CORNELL LAB)도 data/bird_codes.json 에 둔다(eBird·Macaulay 링크용).
아종 목록은 data/bird_subspecies.json, 분포 설명은 bird_range.json, IUCN 등급은 bird_iucn.json.

- Authority 「Reichenow, A, 1883」 → 「Reichenow, 1883」 (이름 머리글자는 뺀다)
- 원래 속에서 옮겨진 종의 괄호 「(Linnaeus, 1758)」는 AviList 표기를 그대로 둔다(국제동물명명규약 관례)
- 우리 목록(eBird 학명)과 학명이 다르면 같은 속의 종소명(어간)으로 잇는다.
AviList 원본(data/avilist2026.xlsx)은 저장소에 올리지 않는다(없으면 scripts/fetch_types.py 가 받는다).

    python scripts/fetch_avilist.py
"""
import json
import re
from pathlib import Path

import openpyxl

from fetch_types import AVILIST, AVILIST_FILE, avilist_index, stem  # noqa: F401  (원본 주소는 fetch_types 와 같이 쓴다)

DATA = Path(__file__).resolve().parent.parent / "data"


def clean_author(a):
    """AviList 「(Linnaeus, C, 1758)」·「Cabanis, JL; Heine, F, 1860」 → 「(Linnaeus, 1758)」·「Cabanis & Heine, 1860」
    괄호(원래 속에서 옮겨진 종)는 AviList 표기를 그대로 둔다."""
    a = str(a or "").strip()
    paren = a.startswith("(") and a.endswith(")")
    a = a.strip("() ")
    m = re.search(r"(\d{4})\s*$", a)
    year = m.group(1) if m else None
    body = a[: m.start()].strip(" ,;") if m else a
    names = []
    for p in re.split(r"\s*(?:;|&| and )\s*", body):
        p = re.sub(r",\s*[A-Z][A-Za-z.\-]{0,5}$", "", p.strip())  # 「Linnaeus, C」 → 「Linnaeus」
        if p:
            names.append(p)
    who = " & ".join(names) if len(names) <= 2 else ", ".join(names[:-1]) + " & " + names[-1]
    out = f"{who}, {year}" if year else who
    return f"({out})" if paren else out


def main():
    names = json.loads((DATA / "names.json").read_text(encoding="utf-8"))
    ours = {t["sci"] for t in names if t["group"] == "AVES" and t["rank"] in ("species", "genus")}
    by_genus = {}
    for s in ours:
        if " " in s:
            by_genus.setdefault(s.split()[0], []).append(s)
    rows = list(openpyxl.load_workbook(DATA / AVILIST_FILE, read_only=True).worksheets[0].iter_rows(values_only=True))
    h = list(rows[0])
    ix = avilist_index(h, ("Taxon_rank", "Scientific_name", "Authority", "Protonym"))
    try:
        i_code = avilist_index(h, ("SPECIES CODE CORNELL LAB",))["SPECIES CODE CORNELL LAB"]
    except ValueError:
        i_code = None
    codes = {r[ix["Scientific_name"]]: r[i_code] for r in rows[1:] if i_code is not None and r[i_code]
             and r[ix["Taxon_rank"]] == "species"}
    (DATA / "bird_codes.json").write_text(json.dumps(codes, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    # 아종 목록 → {종 학명: [[아종 학명, 명명자], …]}
    ssp = {}
    for r in rows[1:]:
        if r[ix["Taxon_rank"]] == "subspecies" and r[ix["Scientific_name"]]:
            sci = str(r[ix["Scientific_name"]]).strip()
            ssp.setdefault(" ".join(sci.split()[:2]), []).append([sci, clean_author(r[ix["Authority"]]) if r[ix["Authority"]] else None])
    (DATA / "bird_subspecies.json").write_text(json.dumps(ssp, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # 분포 설명(RANGE, 영문)
    try:
        i_rng = avilist_index(h, ("RANGE",))["RANGE"]
        rng = {r[ix["Scientific_name"]]: str(r[i_rng]).strip() for r in rows[1:]
               if r[ix["Taxon_rank"]] == "species" and r[i_rng]}
        # 원본 표에 다른 종의 분포가 잘못 든 종은 바로잡은 설명으로
        fixes = json.loads((DATA / "bird_range_fix.json").read_text(encoding="utf-8"))
        rng.update({k: v for k, v in fixes.items() if not k.startswith("_")})
        (DATA / "bird_range.json").write_text(json.dumps(rng, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    except ValueError:
        pass
    # IUCN 적색목록 등급(BirdLife 가 조류 평가를 맡는다; AviList v2026 은 2025년 10월 갱신분)
    try:
        i_iucn = avilist_index(h, ("IUCN RED LIST CATEGORY",))["IUCN RED LIST CATEGORY"]
        iucn = {r[ix["Scientific_name"]]: str(r[i_iucn]).strip() for r in rows[1:]
                if r[ix["Taxon_rank"]] == "species" and r[i_iucn]}
        (DATA / "bird_iucn.json").write_text(json.dumps(iucn, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    except ValueError:
        pass
    out = {}
    for r in rows[1:]:
        rank, sci, auth = r[ix["Taxon_rank"]], r[ix["Scientific_name"]], r[ix["Authority"]]
        if rank not in ("species", "genus") or not sci or not auth:
            continue
        a = clean_author(auth)
        if rank == "species":
            target = sci if sci in ours else None
            if not target:
                same = [s for s in by_genus.get(sci.split()[0], []) if stem(s.split()[1]) == stem(sci.split()[1])]
                target = same[0] if len(same) == 1 else None
        else:
            target = sci if sci in ours else None
        if target:
            out.setdefault(target, a)
    (DATA / "bird_authority.json").write_text(json.dumps(out, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    sp = [s for s in ours if " " in s]
    print("명명자 붙은 종", sum(1 for s in sp if s in out), "/", len(sp), "· 속", sum(1 for s in ours if " " not in s and s in out))


if __name__ == "__main__":
    main()
