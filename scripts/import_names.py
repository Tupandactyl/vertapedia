"""국명 자료를 하나로 모은다.

- (국가생물종목록 Ⅱ (2019) PDF → 지금은 쓰지 않음: USE_NIBR)
- 한국조류목록 2025 (한국조류학회) → 조류 국명 보충
- 한국양서파충류학회 파충류 종 목록 2025 (data/kshr2025.json, scripts/parse_kshr.py) → 파충류 국명 우선
- 조류·파충류 구글 시트(xlsx 내보내기) → 학명 체계, 합의본·개인 제안·명칭 근거
- Reptile Database 종 목록(data/rdb_checklist.xlsx) → 파충류 학명·아종의 기준 (scripts/rdb.py)
- data/overrides.json → 편집자가 직접 정한 대응

결과: data/names.json, data/report.txt
"""
import json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
import pypdf

import rdb

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PDF = Path(sys.argv[1]) if len(sys.argv) > 1 else None

RDB_LABEL = "Reptile Database"
# 한국양서파충류학회 2025 학명(속)을 Reptile Database 대신 따르는 종. 2026-11-16 편집진 결정: 능구렁이는 Lycodon,
# 줄꼬리뱀은 Orthriophis 를 Elaphe 에 통합한 Reptile Database 를 그대로 따른다
KSHR_GENUS = {"Lycodon rufozonatus"}
USE_NIBR = False  # 국가생물종목록 Ⅱ(2019): 2026-10-21 편집진 결정으로 국명 출처에서 뺐다
RANKS = ["class", "order", "suborder", "family", "subfamily", "genus"]
UNSETTLED = re.compile(r"[/\-‐–—]")


def cell(r, i):
    return r[i] if i is not None and i < len(r) else None


def norm(v):
    """국명 비교용: 첫 줄의 괄호 앞부분만, 공백·물음표 없이."""
    if not v:
        return ""
    return re.split(r"[\n(（/]", str(v))[0].replace(" ", "").replace("?", "").strip()


def stem(ep):
    """라틴어 종소명의 성 어미를 떼어 낸다."""
    return re.sub(r"(us|um|a|is|e|er|ra|rum)$", "", ep)


def ko_keys(v):
    """한 칸에 적힌 이름과 괄호 속 이명을 모두 비교 열쇠로."""
    if not v:
        return set()
    parts = re.split(r"[\n()（）/;,]", str(v))
    return {p.replace(" ", "").replace("?", "").strip() for p in parts if re.search(r"[가-힣]", p)}


def clean(v):
    if v is None:
        return None
    v = str(v).strip()
    return v or None


# ---------- 국가생물종목록 ----------
def parse_nibr(pdf_path, first=155, last=215):
    reader = pypdf.PdfReader(str(pdf_path))
    text = "\n".join((reader.pages[i].extract_text() or "") for i in range(first, last))
    rank_re = re.compile(r"^(Class|Order|Suborder|Family|Subfamily|Genus)\s+(\S+)\s*(.*?)\s*([가-힣][가-힣()]*)?$")
    sp_re = re.compile(r"^([A-Z][a-z]+ [a-z\-]+(?: [a-z\-]+)?)\s+(.*?)\s*([가-힣][가-힣()]*)?$")
    out, cur, cls = [], {}, None
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line or re.fullmatch(r"\d+", line) or "척삭동물문" in line:
            continue
        m = rank_re.match(line)
        if m:
            rk, name, author, ko = m.groups()
            rk = rk.lower()
            if rk == "class":
                cls = name.upper()
            if cls not in ("REPTILIA", "AVES"):
                continue
            # 하위 계급은 지운다
            for r in RANKS[RANKS.index(rk):]:
                cur.pop(r, None)
            cur[rk] = name
            out.append(dict(rank=rk, sci=name, author=author or None, ko=ko, group=cls, lineage=dict(cur)))
            continue
        if cls in ("REPTILIA", "AVES"):
            m = sp_re.match(line)
            if m:
                sci, author, ko = m.groups()
                out.append(dict(rank="species", sci=sci, author=author or None, ko=ko, group=cls, lineage=dict(cur)))
    return out


# 시트 열 이름이 바뀌기 전·후를 모두 읽는다
OLD_HEAD = {"환경부 지정명": "국가기관 지정명"}


# ---------- 조류 시트 ----------
FAM_RE = re.compile(r"^([A-Z][a-z]+idae)\b\s*(?:\(([^)]*)\))?")
SUBGENUS_RE = re.compile(r"^[A-Z][a-z]+ \([^)]+\)$")  # 옛 꼴 아속 줄 「Varanus (Odatria)」
NOSUB = ("미분류", "(아속 미정)")  # 아속을 못 정한 종들의 머리 줄(뒤는 옛 꼴)
SUBFAM_RE = re.compile(r"^(?:[A-Z][a-z]+inae|Incertae sedis)\b")  # 아과 머리 줄 「Eugongylinae (뱀눈도마뱀아과)」(scripts/group_subfamily_rows.py)


def parse_birds_v2026(title, rows):
    """AviList v2026 형식 탭. 과단위 탭은 order·family 행, 나머지는 family·genus·species 행."""
    h = [OLD_HEAD.get(clean(c), clean(c)) for c in rows[0]]
    col = lambda name: h.index(name) if name in h else None
    i_rank, i_ord, i_fam = 0, col("ORDER"), col("FAMILY")
    i_sci = col("SCIENTIFIC NAME")
    i_en = col("ENGLISH NAME: AVILIST") if col("ENGLISH NAME: AVILIST") is not None else col("English common name(s)")
    i_cons, i_why = col("명칭 제안"), col("해설")
    props = {i: c.replace(" 제안", "") for i, c in enumerate(h) if c and c.endswith("제안") and c != "명칭 제안"}
    out = []
    for r in rows[1:]:
        rank = (clean(cell(r, i_rank)) or "").lower()
        if rank not in ("order", "family", "genus", "species", "subspecies"):
            continue
        sci = clean(cell(r, i_sci)) if i_sci is not None else None
        if rank == "order":
            sci = clean(cell(r, i_ord))
        elif rank == "family" and not sci:
            sci = clean(cell(r, i_fam))
        if not sci:
            continue
        p = {props[i]: clean(cell(r, i)) for i in props if clean(cell(r, i))}
        t = dict(group="AVES", rank=rank, sci=sci, en=clean(cell(r, i_en)), consensus=clean(cell(r, i_cons)),
                 consensus_label="명칭 제안", proposals=p, rationale=clean(cell(r, i_why)), sheet=title,
                 nk=clean(cell(r, col("북한명"))), moe=clean(cell(r, col("국가기관 지정명"))), trade=clean(cell(r, col("국내 통용/유통명"))))
        if rank in ("family", "genus", "species", "subspecies"):
            t["family"] = clean(cell(r, i_fam))
            t["order"] = clean(cell(r, i_ord))
        if rank == "family" and i_sci is not None:
            t["from_header"] = True  # 과단위 탭이 따로 있으면 그쪽 이름을 쓴다
        out.append(t)
    return out


def parse_birds(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    taxa = []
    skip = {"남극해 조류 번역", "남극해 조류 스플릿 정리", "캐나다 조류 번역", "상사조과", "v2026 변경 대조",
            "지정관리종목록"}  # 지정관리종목록: 법정 목록 대조용(종 탭의 국가기관 지정명과 같은 내용)
    for ws in wb.worksheets:
        rows = [r for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
        if not rows:
            continue
        h0 = [clean(c) for c in rows[0]]
        missing_rank_header = (
            h0[:4] == [None, "ORDER", "FAMILY", "SCIENTIFIC NAME"]
            and any(clean(row[0]) in ("family", "genus", "species") for row in rows[1:])
        )
        if (h0 and h0[0] == "RANK") or missing_rank_header:  # AviList v2026 형식(RANK·ORDER·FAMILY·SCIENTIFIC NAME·영명·명칭 제안·…제안·해설)
            taxa += parse_birds_v2026(ws.title, rows)
            continue
        if ws.title == "과단위 번역":
            # 머리글이 한 칸씩 밀려 있다: 0 목 「Struthioniformes (타조목)」, 1 과 학명, 2 영명, 3 과 국명(합의), 4~ 개인 제안
            h = [clean(c) for c in rows[0]]
            props = {i: c.replace(" 제안", "") for i, c in enumerate(h) if c and c.endswith("제안")}
            order = None
            for r in rows[1:]:
                o = clean(cell(r, 0))
                if o:
                    m = re.match(r"^([A-Z][a-z]+formes)\s*(?:\(([^)]*)\))?", o)
                    if m:
                        order = m.group(1)
                        taxa.append(dict(group="AVES", rank="order", sci=order, en=None, consensus=m.group(2),
                                         proposals={}, rationale=None, sheet=ws.title))
                fam = clean(cell(r, 1))
                if not fam or not FAM_RE.match(fam):
                    continue
                p = {props[i]: clean(cell(r, i)) for i in props if clean(cell(r, i))}
                taxa.append(dict(group="AVES", rank="family", sci=FAM_RE.match(fam).group(1), en=clean(cell(r, 2)),
                                 order=order, consensus=clean(cell(r, 3)), proposals=p, rationale=None,
                                 sheet=ws.title))
            continue
        if ws.title in skip:
            continue
        h = [clean(c) for c in rows[0]]
        props = {i: c.replace(" 제안", "") for i, c in enumerate(h) if c and c.endswith("제안")}
        cons_i = 2
        cons_label = h[2]
        # 머리글이 비어 있는 열이 근거 열이다 (0~7 사이에서 처음 나오는 빈 머리글)
        why_i = next((i for i in range(3, 8) if i >= len(h) or h[i] is None), None)
        family = None
        for r in rows[1:]:
            first = clean(cell(r, 0))
            if not first:
                continue
            m = FAM_RE.match(first)
            if m:
                family = m.group(1)
                # 과단위 번역 탭에 이미 있으면 그쪽(합의·제안·목)을 쓴다
                if not any(t["rank"] == "family" and t["sci"] == family for t in taxa):
                    taxa.append(dict(group="AVES", rank="family", sci=family, en=None, consensus=m.group(2),
                                     proposals={}, rationale=None, sheet=ws.title, from_header=True))
                continue
            words = first.split()
            rank = "genus" if len(words) == 1 else "species" if len(words) == 2 else "subspecies"
            p = {props[i]: clean(cell(r, i)) for i in props if clean(cell(r, i))}
            taxa.append(dict(group="AVES", rank=rank, sci=first, family=family,
                             en=clean(cell(r, 1)), consensus=clean(cell(r, cons_i)),
                             consensus_label=cons_label, proposals=p,
                             rationale=clean(cell(r, why_i)), sheet=ws.title))
    # 종 탭의 과 행(from_header)은 과단위 탭에 같은 과가 있으면 버린다
    fams = {t["sci"] for t in taxa if t["rank"] == "family" and not t.get("from_header")}
    seen, out = set(), []
    for t in taxa:
        if t["rank"] == "family" and t.get("from_header"):
            if t["sci"] in fams or t["sci"] in seen:
                continue
            seen.add(t["sci"])
        out.append(t)
    return out


# ---------- 파충류 시트 ----------
def parse_reptiles(path, ov):
    """ov: overrides.json — reptile_orders(Order 열 → [목, 아목]), family_alias, unplaced_tabs"""
    ord_map = ov.get("reptile_orders", {})
    alias = ov.get("family_alias", {}).get("REPTILIA", {})
    unplaced = ov.get("unplaced_tabs", {})
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    taxa = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        h = [OLD_HEAD.get(clean(c), clean(c)) for c in rows[0]]
        if ws.title == "과단위 번역":
            # 0 과(또는 목), 1 아과, 2 영명, 3 국명 제안, 4 해설, 5 목
            order, suborder, cur_fam = None, None, None
            for r in rows[1:]:
                fam, sub, en, ko, why, ordr = (clean(cell(r, i)) for i in range(6))
                fam = alias.get(fam, fam)
                if ordr:
                    order, suborder = ord_map.get(ordr, [ordr, None])
                if fam and not fam.endswith("idae"):  # 목 행
                    if not ordr:
                        order, suborder = ord_map.get(fam, [fam, None])
                    taxa.append(dict(group="REPTILIA", rank="order", sci=fam, en=en, consensus=ko,
                                     proposals={}, rationale=why, sheet=ws.title))
                    continue
                if fam:
                    cur_fam = fam
                    taxa.append(dict(group="REPTILIA", rank="family", sci=fam, en=en, consensus=ko, order=order,
                                     suborder=suborder, proposals={}, rationale=why, sheet=ws.title))
                elif sub and sub != "-":
                    sub = sub[:1].upper() + sub[1:]  # natricinae → Natricinae
                    sub = ov.get("subfamily_alias", {}).get(sub, sub)
                    taxa.append(dict(group="REPTILIA", rank="subfamily", sci=sub, en=en, consensus=ko,
                                     family=cur_fam, order=order, proposals={}, rationale=why, sheet=ws.title))
            continue
        if ws.title in ("통합목록", "지정관리종목록") or "명칭 제안" not in h:
            continue
        ix = {k: h.index(k) for k in ("학명", "북한명", "국가기관 지정명", "국내 통용/유통명", "명칭 제안", "명칭 근거", "Author", "영명")
              if k in h}
        # 아속 줄은 아속 이름 한 단어(「Odatria」, 미분류는 「미분류」)라 속 줄과 모양이 같다.
        # 속 줄 아래 그 속 종들 사이에 있고 바로 다음 종이 그 속이면 아속 줄로 본다(속과 같은 이름이면 명명 아속).
        sci_col = [clean(cell(r, ix["학명"])) or "" for r in rows]
        next_genus, nxt = [None] * len(rows), None
        for i in range(len(rows) - 1, 0, -1):
            w = sci_col[i].split()
            if len(w) == 2 and not sci_col[i].endswith(")"):
                nxt = w[0]
            elif FAM_RE.match(sci_col[i]):
                nxt = None
            next_genus[i] = nxt
        family = genus = subgenus = subgenus_ko = None
        subgenus_seen = False
        for i, r in enumerate(rows[1:], start=1):
            sci = sci_col[i]
            if not sci:
                continue
            m = FAM_RE.match(sci)
            if m:
                family = m.group(1)
                genus = subgenus = subgenus_ko = None
                continue
            if SUBFAM_RE.match(sci):  # 아과 머리 줄: 아과는 Reptile Database(rdb_subfamily.json)에서 받는다
                genus = subgenus = subgenus_ko = None
                continue
            one = len(sci.split()) == 1
            if SUBGENUS_RE.match(sci) or sci in NOSUB or (one and genus and next_genus[i] == genus and (sci != genus or subgenus_seen)):
                # 아속 줄: 아래 종 행들이 이 아속에 든다. 「미분류」는 None. 옛 꼴 「Varanus (Odatria)」도 읽는다.
                sub = SUBGENUS_RE.match(sci)
                subgenus = None if sci in NOSUB or "미정" in sci else (re.sub(r"^[A-Z][a-z]+ \((.+)\)$", r"\1", sci) if sub else sci)
                subgenus_ko = clean(cell(r, ix["명칭 제안"])) or None
                subgenus_seen = True
                continue
            if one and genus == sci and next_genus[i] == genus:  # 속 줄 바로 다음의 명명 아속 줄(「Varanus」 아래 「Varanus」)
                subgenus, subgenus_ko, subgenus_seen = sci, clean(cell(r, ix["명칭 제안"])) or None, True
                continue
            rank = {1: "genus", 2: "species"}.get(len(sci.split()), "subspecies")  # 세 단어 = 아종 행
            if rank == "genus":
                genus, subgenus, subgenus_ko, subgenus_seen = sci, None, None, False
            elif rank == "species" and sci.split()[0] != genus:
                genus, subgenus, subgenus_ko = sci.split()[0], None, None
            hint = unplaced.get(ws.title.strip())
            taxa.append(dict(group="REPTILIA", rank=rank, sci=sci, family=alias.get(family, family),
                             order_hint=hint[0] if hint else None, suborder_hint=hint[1] if hint else None,
                             author=clean(cell(r, ix.get("Author"))), en=clean(cell(r, ix.get("영명"))),
                             nk=clean(cell(r, ix.get("북한명"))),
                             moe=clean(cell(r, ix.get("국가기관 지정명"))),
                             trade=clean(cell(r, ix.get("국내 통용/유통명"))),
                             consensus=clean(cell(r, ix["명칭 제안"])), proposals={},
                             rationale=clean(cell(r, ix["명칭 근거"])), sheet=ws.title,
                             **(dict(subgenus=subgenus, subgenus_ko=subgenus_ko, subgenus_genus=genus)
                                if subgenus and rank == "species" else {})))
    return taxa


# ---------- 한국조류목록 2025 ----------
def parse_kos(path):
    """한국조류학회 한국조류목록 2025(개정판 v2.1). IOC v15.1 학명."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = []
    for tab, held in (("공식목록", False), ("(참고) 보류종", True)):
        rows = list(wb[tab].iter_rows(values_only=True))
        h = [clean(c).replace(" ", "") if clean(c) else None for c in rows[0]]
        ix = {k: h.index(k) for k in ("분류", "범주", "국명", "학명", "명명자", "영명")}
        for r in rows[1:]:
            rank = (clean(cell(r, ix["분류"])) or "").lower()
            sci = clean(cell(r, ix["학명"]))
            if rank in ("family", "order") and sci:
                sci = sci.split()[-1].capitalize()
                out.append(dict(group="AVES", rank=rank, sci=sci, ko=clean(cell(r, ix["국명"])),
                                author=None, en=clean(cell(r, ix["영명"])), category=None, held=held))
                continue
            if rank not in ("species", "ssp") or not sci:
                continue
            out.append(dict(group="AVES", rank="species" if rank == "species" else "subspecies",
                            sci=sci, ko=clean(cell(r, ix["국명"])), author=clean(cell(r, ix["명명자"])),
                            en=clean(cell(r, ix["영명"])), category=clean(cell(r, ix["범주"])), held=held))
    return out


class Linker:
    """다른 목록의 학명을 시트(eBird·Reptile Database) 학명에 잇는다."""

    def __init__(self, sheet):
        self.sheet = [t for t in sheet if t["rank"] == "species"]
        self.keys = {(t["group"], t["sci"]): t for t in sheet}
        self.by_ep, self.by_ko, self.by_stem = defaultdict(list), defaultdict(list), defaultdict(list)
        for t in self.sheet:
            ep = t["sci"].split()[-1]
            self.by_ep[(t["group"], ep)].append(t)
            self.by_stem[(t["group"], stem(ep))].append(t)
            for k in {k for v in [t.get("consensus"), t.get("moe"), *t["proposals"].values()] for k in ko_keys(v)}:
                self.by_ko[(t["group"], k)].append(t)

    def link(self, group, sci, ko, family=None):
        """(시트 분류군, 연결 방법, 후보 학명들)"""
        if (group, sci) in self.keys:
            return self.keys[(group, sci)], "학명 일치", []
        ep = sci.split()[-1]
        e, s = self.by_ep[(group, ep)], self.by_stem[(group, stem(ep))]
        steps = [
            ("국명 일치", self.by_ko[(group, norm(ko))] if ko else []),
            ("같은 과·종소명", [c for c in e if family and c.get("family") == family]),
            ("종소명", e),
            ("같은 과·종소명 어간", [c for c in s if family and c.get("family") == family]),
            ("종소명 어간", s),
        ]
        cands = sorted({c["sci"] for _, cs in steps for c in cs})
        for how, cs in steps:
            if len(cs) == 1:
                return cs[0], how, cands
        return None, None, cands


INFIX_RE = re.compile(r"^[가-힣]+\([가-힣]+\)[가-힣]+$")  # 「히아신스(금강)앵무」: 괄호 부분은 넣어도 빼도 되는 말


def sheet_name(v):
    """명칭 제안 칸의 대표명. 이름 중간의 괄호는 그대로 둔다"""
    s = str(v).split("\n")[0].replace(" ", "")
    return s if INFIX_RE.match(s) else (norm(v) or v)


def pick_name(t):
    """국명 우선순위: 한국조류목록 2025(조류)·한국양서파충류학회 2025(파충류) > 시트 합의본
    > 일치하는 개인 제안 > 없음(영명). 국가생물종목록은 USE_NIBR 일 때만(지금은 쓰지 않음)."""
    if t.get("kos") and not t["kos"].get("held"):
        return t["kos"]["ko"], "kos"
    if t.get("kshr"):
        return t["kshr"]["ko"], "kshr"
    if USE_NIBR and t.get("official"):
        return t["official"], "official"
    if t.get("consensus"):
        return sheet_name(t["consensus"]), "consensus"
    if t["proposals"]:
        distinct = {norm(v) for v in t["proposals"].values()}
        if len(distinct) == 1:
            return next(iter(t["proposals"].values())), "proposal"
        return None, "split"
    if t.get("kos"):  # 보류종 국명은 마지막 참고로만
        return t["kos"]["ko"], "kos_held"
    return None, "none"


def main():
    nibr_path = DATA / "nibr.json"
    if PDF:
        nibr = parse_nibr(PDF)
        nibr_path.write_text(json.dumps(nibr, ensure_ascii=False, indent=1), encoding="utf-8")
    nibr = json.loads(nibr_path.read_text(encoding="utf-8"))
    if not USE_NIBR:  # 국명 근거를 한국조류목록 2025·한국양서파충류학회 2025로 옮겼으므로 국가생물종목록은 쓰지 않는다
        nibr = []
    ov = json.loads((DATA / "overrides.json").read_text(encoding="utf-8"))
    kos = parse_kos(DATA / "kos2025.xlsx")

    sheet = parse_birds(DATA / "birds.xlsx") + parse_reptiles(DATA / "reptiles.xlsx", ov)
    # 조류 시트의 절멸 과 묶음에는 소속 목 줄(닭목·두루미목 등)이 한 번 더 나온다.
    # 같은 목이 두 줄이 되면 검색 추천에 겹쳐 뜨고, 뒤 줄 영명은 그 과의 영명이라 틀리다 → 앞 줄만 남기고 빈 값만 채운다
    first = {}
    for t in list(sheet):
        if t["rank"] not in ("order", "suborder"):
            continue
        k = (t["group"], t["rank"], t["sci"])
        if k in first:
            for f, v in t.items():
                if v and not first[k].get(f) and f != "en":
                    first[k][f] = v
            sheet.remove(t)
        else:
            first[k] = t
    # 같은 학명의 종 행이 또 나오면(시트 입력 실수) 첫 행만 쓴다
    seen_sp, dup_rows = set(), []
    for t in list(sheet):
        if t["rank"] == "species":
            k = (t["group"], t["sci"])
            if k in seen_sp:
                sheet.remove(t)
                dup_rows.append(f"{t['sci']} ({t['sheet']})")
            seen_sp.add(k)
    rdb_log = rdb.apply(sheet, DATA, RDB_LABEL)
    # 파충류 시트의 아종 행(예: Trachemys scripta elegans 붉은귀거북) → 그 종의 아종 칸에 국명을 붙인다
    rep_sp = {t["sci"]: t for t in sheet if t["group"] == "REPTILIA" and t["rank"] == "species"}
    for t in [t for t in sheet if t["group"] == "REPTILIA" and t["rank"] == "subspecies"]:
        parent = rep_sp.get(" ".join(t["sci"].split()[:2]))
        sheet.remove(t)
        if parent is None:
            continue
        entry = next((x for x in parent.get("subspecies", []) if x["sci"] == t["sci"]), None)
        if entry is None:
            entry = dict(sci=t["sci"])
            parent.setdefault("subspecies", []).append(entry)
        ko = t.get("consensus")
        if ko:
            entry.update(ko=ko, source="시트", rationale=t.get("rationale"))
    # 과 머리줄이 없는 조류 탭(코뿔새목 등): eBird 분류표의 종 → 과로 채운다. 속 행은 그 속 종의 과를 따른다.
    fam_of = json.loads((DATA / "ebird_family_of.json").read_text(encoding="utf-8")) \
        if (DATA / "ebird_family_of.json").exists() else {}
    genus_fam = {}
    for t in sheet:
        if t["group"] == "AVES" and t["rank"] == "species" and not t.get("family") and t["sci"] in fam_of:
            t["family"] = fam_of[t["sci"]]
            t["family_from"] = "eBird"
        if t["group"] == "AVES" and t["rank"] == "species" and t.get("family"):
            genus_fam.setdefault(t["sci"].split()[0], t["family"])
    last = {}
    for t in sheet:
        if t["group"] == "AVES" and t["rank"] in ("genus", "species") and not t.get("family"):
            # 그 속 다른 종의 과 → 없으면 시트에서 바로 앞 행의 과(eBird에서 속이 바뀐 종: Milvago 등)
            t["family"] = genus_fam.get(t["sci"].split()[0]) or last.get(t["sheet"])
            t["family_from"] = t.get("family_from") or "앞 행"
        if t["group"] == "AVES" and t["rank"] in ("genus", "species") and t.get("family"):
            last[t["sheet"]] = t["family"]
    by_key = {(t["group"], t["sci"]): t for t in sheet}
    linker = Linker(sheet)
    nibr_by = {(t["group"], t["sci"]): t for t in nibr}

    # --- 손으로 정한 것 먼저 ---
    manual = {}
    for o in ov.get("link", []):
        manual[(o["group"], o["nibr_sci"])] = ("link", o)
    for o in ov.get("keep", []):
        manual[(o["group"], o["nibr_sci"])] = ("keep", o)
    for o in ov.get("subspecies", []):
        manual[(o["group"], o["nibr_sci"])] = ("ssp", o)

    def add_ssp(parent_sci, group, entry):
        p = by_key.get((group, parent_sci))
        if p is None:
            return False
        lst = p.setdefault("subspecies", [])
        old = next((x for x in lst if x["sci"] == entry["sci"]), None)
        if old:
            # 국가생물종목록 국명은 지키고, 한국조류목록 이름은 kos_ko 로 따로 둔다
            if old.get("source") == "국가생물종목록" and entry.get("ko"):
                entry = dict(entry, kos_ko=entry.pop("ko"))
                entry.pop("source", None)
            old.update({k: v for k, v in entry.items() if v})
        else:
            lst.append(entry)
        return True

    # 시트 과들이 가리키는 목·아목인데 그 행이 없으면 빈 분류군을 만들어 둔다(국명은 학회 목록 등에서 붙는다: 뱀아목)
    used_orders = {(t["group"], t.get(k)) for t in sheet if t["rank"] == "family" for k in ("order", "suborder") if t.get(k)}
    for t in [t for t in sheet if t["rank"] == "family"]:
        for k, rk in (("order", "order"), ("suborder", "suborder")):
            key = (t["group"], t.get(k))
            if t.get(k) and key not in by_key:
                by_key[key] = dict(group=t["group"], rank=rk, sci=t[k], en=None, consensus=None, proposals={},
                                   rationale=None, sheet="상위 분류군")
                sheet.insert(0, by_key[key])
    for o in nibr:
        k = (o["group"], o["sci"])
        if o["rank"] in ("order", "suborder") and k in used_orders and k not in by_key:
            t = dict(group=o["group"], rank=o["rank"], sci=o["sci"], en=None, consensus=None, proposals={},
                     rationale=None, sheet="국가생물종목록", official=o["ko"])
            sheet.insert(0, t)
            by_key[k] = t

    # --- 국가생물종목록 → 시트 ---
    review = []
    for o in nibr:
        if o["rank"] != "species":
            t = by_key.get((o["group"], o["sci"]))
            if t and o["ko"]:
                t["official"] = o["ko"]
            continue
        key = (o["group"], o["sci"])
        fam = o["lineage"].get("family")
        rec = dict(group=o["group"], family=fam, nibr_sci=o["sci"], ko=o["ko"])
        if key in manual:
            kind, m = manual[key]
            if kind == "link":
                t = by_key[(o["group"], m["sci"])]
                t.update(official=o["ko"], nibr_sci=o["sci"], review=f"학명 불일치: 국가생물종목록 {o['sci']}")
                if o["sci"] not in t.setdefault("synonyms", []):
                    t["synonyms"].append(o["sci"])
                rec.update(sheet_sci=t["sci"], result="편집자 지정", how=m.get("note") or "학명 직접 지정")
            elif kind == "keep":
                repl = by_key.pop((o["group"], m["replaces"]), None) if m.get("replaces") else None
                t = dict(group=o["group"], rank="species", sci=o["sci"],
                         family=(repl or {}).get("family") or fam, author=o["author"],
                         en=repl.get("en") if repl else None, consensus=None, proposals={}, rationale=None,
                         sheet="국가생물종목록", official=o["ko"], synonyms=[m["replaces"]] if repl else [],
                         review=m["note"])
                if repl:
                    sheet[sheet.index(repl)] = t
                else:
                    sheet.append(t)
                by_key[key] = t
                rec.update(sheet_sci=o["sci"], result="편집자 지정", how=m["note"])
            else:
                ok = add_ssp(m["parent"], o["group"], dict(sci=m["sci"], ko=o["ko"], source="국가생물종목록",
                                                            note=m["note"], nibr_sci=o["sci"]))
                rec.update(sheet_sci=m["sci"], result="편집자 지정" if ok else "후보 없음", how=m["note"])
            review.append(rec)
            continue
        if key in by_key:
            by_key[key]["official"] = o["ko"]
            continue
        t, how, cands = linker.link(o["group"], o["sci"], o["ko"], fam)
        if t:
            t.update(official=o["ko"], nibr_sci=o["sci"], review=f"학명 불일치: 국가생물종목록 {o['sci']}")
        review.append(dict(rec, sheet_sci=t["sci"] if t else None,
                           sheet_name=(t.get("consensus") or t.get("moe")) if t else None,
                           sheet_tab=t["sheet"] if t else None, how=how, candidates=cands,
                           result="자동 연결" if t else ("후보 여러 개" if cands else "후보 없음")))

    # --- 국가생물종목록 국명 vs 시트 이름: 종 분할로 국명이 옮겨간 경우 ---
    where = defaultdict(list)
    for t in sheet:
        for k in {k for v in [t.get("consensus"), *t["proposals"].values()] for k in ko_keys(v)}:
            where[(t["group"], k)].append(t["sci"])
    conflicts = []
    for t in list(sheet):
        o, c = t.get("official"), t.get("consensus") or next(iter(t["proposals"].values()), None)
        if not o or "moved" in t:
            continue
        own = {k for v in [t.get("consensus"), *t["proposals"].values()] for k in ko_keys(v)}
        if norm(o) in own or (c and norm(c) == norm(o)):
            continue
        other = [x for x in where[(t["group"], norm(o))] if x != t["sci"]]
        if not c and not other:
            continue
        conflicts.append(dict(group=t["group"], rank=t["rank"], sci=t["sci"], official=o, sheet=c, moved_to=other))
        if len(other) == 1:
            dst = by_key[(t["group"], other[0])]
            dst.update(official=o, moved=True, review=f"분류 변경: 국가생물종목록에서는 {t['sci']}")
            t.update(official=None, moved=True, review=f"분류 변경: 국가생물종목록 국명 {o} → {other[0]}")

    # --- 한국조류목록 2025 → 시트 (조류만) ---
    kos_rows = []
    for k in kos:
        if k["rank"] in ("family", "order"):
            t = by_key.get(("AVES", ov.get("kos_fix", {}).get(k["sci"], k["sci"])))
            if t and k["ko"] and not k["held"]:
                t["kos"] = dict(sci=k["sci"], ko=k["ko"], category=None, held=False)
            continue
        if k["rank"] == "subspecies":
            parent = " ".join(k["sci"].split()[:2])
            pt, _, _ = linker.link("AVES", parent, None)
            if pt and pt["sci"] != parent:
                pt = None
            ptk = by_key.get(("AVES", parent))
            if ptk and k["ko"]:
                add_ssp(parent, "AVES", dict(sci=k["sci"], ko=k["ko"], source="한국조류목록 2025"))
            continue
        m = manual.get(("AVES", k["sci"]))
        if m and m[0] == "ssp":  # IOC 종이 eBird에서는 아종으로 합쳐진 경우
            add_ssp(m[1]["parent"], "AVES", dict(sci=m[1]["sci"], kos_ko=k["ko"], note=m[1].get("note")))
            kos_rows.append(dict(kos_sci=k["sci"], ko=k["ko"], category=k["category"], held=k["held"],
                                 sheet_sci=m[1]["sci"], how="아종 단위 통합", candidates=[]))
            continue
        if ("AVES", k["sci"]) in by_key:
            t, how, cands = by_key[("AVES", k["sci"])], "학명 일치", []
        else:
            t, how, cands = linker.link("AVES", k["sci"], k["ko"])
        row = dict(kos_sci=k["sci"], ko=k["ko"], category=k["category"], held=k["held"],
                   sheet_sci=t["sci"] if t else None, how=how, candidates=cands)
        if t:
            if "kos" not in t or how == "학명 일치":
                t["kos"] = dict(sci=k["sci"], ko=k["ko"], category=k["category"], held=k["held"])
            row.update(official=t.get("official"), sheet=t.get("consensus"))
        kos_rows.append(row)
    # 한국조류목록의 종이 아종 하나로만 기록됐고 그 아종이 시트에서 독립 종이면 국명을 그 종으로 옮긴다
    # (예: Gygis alba candida → 시트의 Gygis candida)
    kos_ssp = defaultdict(list)
    for k in kos:
        if k["rank"] in ("family", "order"):
            t = by_key.get(("AVES", ov.get("kos_fix", {}).get(k["sci"], k["sci"])))
            if t and k["ko"] and not k["held"]:
                t["kos"] = dict(sci=k["sci"], ko=k["ko"], category=None, held=False)
            continue
        if k["rank"] == "subspecies":
            kos_ssp[" ".join(k["sci"].split()[:2])].append(k)
    for t in list(sheet):
        k = t.get("kos")
        if not k or k.get("sci") != t["sci"] or len(kos_ssp[t["sci"]]) != 1:
            continue
        ssp = kos_ssp[t["sci"]][0]
        g, _, e = ssp["sci"].split()
        dst = by_key.get(("AVES", f"{g} {e}"))
        if dst and dst is not t and not dst.get("kos"):
            dst["kos"] = dict(k, sci=ssp["sci"])
            dst["review"] = f"분류 변경: 한국조류목록 2025에서는 {ssp['sci']}"
            t["kos_ref"] = t.pop("kos")
            t["review"] = f"분류 변경: 한국조류목록 2025 국명 {k['ko']} → {dst['sci']}"
    # 하위 아종에 '아종 단위 통합'으로 붙인 국명은 한국조류목록 아종명과 비교해 둔다
    for t in sheet:
        if t["group"] != "AVES":
            continue
        for s in t.get("subspecies", []):
            s.setdefault("source", "한국조류목록 2025")

    # --- 한국양서파충류학회 파충류 종 목록 2025 → 시트 (파충류만, 국명은 국가생물종목록보다 먼저) ---
    kshr_rows = []
    kshr_f = DATA / "kshr2025.json"
    for k in (json.loads(kshr_f.read_text(encoding="utf-8"))["species"] if kshr_f.exists() else []):
        if k["superseded"]:
            continue
        words = k["sci"].split()
        sp_sci = " ".join(words[:2])
        t = by_key.get(("REPTILIA", sp_sci))
        how = "학명 일치"
        if t is None:  # Reptile Database 학명으로 바뀐 종: 이명으로 찾고, 없으면 종소명 등으로
            t = next((x for x in sheet if x["group"] == "REPTILIA" and x["rank"] == "species"
                      and sp_sci in (x.get("synonyms") or [])), None)
            how = "이명"
        if t is None:
            t, how, _ = linker.link("REPTILIA", sp_sci, k["ko"])
        kshr_rows.append(dict(kshr_sci=k["sci"], ko=k["ko"], sheet_sci=t["sci"] if t else None, how=how))
        if t is None:
            continue
        if len(words) == 3:  # 아종으로 실린 종(붉은귀거북 = T. scripta elegans): 아종 국명 + 종 국내 기록
            entry = next((x for x in t.get("subspecies", []) if x["sci"] == k["sci"]), None)
            if entry is None:
                entry = dict(sci=k["sci"])
                t.setdefault("subspecies", []).append(entry)
            entry.update(ko=k["ko"], source="한국양서파충류학회 2025")
            t["kshr_ssp"] = dict(k)
            if norm(t.get("official") or t.get("consensus") or "") == norm(k["ko"]):  # 종 국명도 같은 이름이면 출처를 학회 목록으로
                t.setdefault("kshr", dict(sci=k["sci"], ko=k["ko"], en=k["en"], north=k["north"]))
            continue
        t["kshr"] = dict(sci=k["sci"], ko=k["ko"], en=k["en"], north=k["north"])
        if k["sci"] != t["sci"] and k["sci"] not in KSHR_GENUS:
            t.setdefault("synonyms", [])
            if k["sci"] not in t["synonyms"]:
                t["synonyms"].append(k["sci"])
        elif k["sci"] != t["sci"]:
            # 편집진이 학회 분류를 따르기로 한 종(KSHR_GENUS)만 학회 학명으로 바꾼다.
            # Reptile Database 학명은 이명으로 남기고, 옛 학명으로 받아 둔 사진·분포·번역은 build_site 가 old_sci 로 잇는다.
            old = t["sci"]
            by_key.pop(("REPTILIA", old), None)
            t["sci"] = k["sci"]
            by_key[("REPTILIA", t["sci"])] = t
            t["old_sci"] = sorted(set(t.get("old_sci", [])) | {old})
            t["synonyms"] = [x for x in (t.get("synonyms") or []) if x != t["sci"]] + ([old] if old not in (t.get("synonyms") or []) else [])
            for x in t.get("subspecies", []):
                if x["sci"].startswith(old + " "):
                    x["sci"] = t["sci"] + x["sci"][len(old):]
            t["review"] = f"학명 변경: 한국양서파충류학회 2025 기준 (Reptile Database {old})"
            kshr_rows[-1]["sheet_sci"] = t["sci"]
            g, og = t["sci"].split()[0], old.split()[0]
            if ("REPTILIA", g) not in by_key:  # 시트에 없는 속(Orthriophis): 옛 속 행을 본떠 만든다
                src = by_key.get(("REPTILIA", og), {})
                row = dict(group="REPTILIA", rank="genus", sci=g, family=t.get("family"), order_hint=src.get("order_hint"),
                           suborder_hint=src.get("suborder_hint"), author=None, en=None, moe=None, trade=None, consensus=None,
                           proposals={}, rationale=None, sheet=t.get("sheet"))
                sheet.insert(sheet.index(src) + 1 if src in sheet else sheet.index(t), row)
                by_key[("REPTILIA", g)] = row
            # 시트 순서(이전·다음 종)도 학회 속 자리로: 같은 속 마지막 종 뒤, 없으면 속 행 바로 뒤
            sheet.remove(t)
            mates = [i for i, x in enumerate(sheet) if x["group"] == "REPTILIA" and x["rank"] == "species" and x["sci"].split()[0] == g]
            at = mates[-1] + 1 if mates else sheet.index(by_key[("REPTILIA", g)]) + 1
            sheet.insert(at, t)

    # 학회 목록의 목·아목·과·속 국명: ☆(수정의견) 줄이 같은 국명·같은 학명의 다른 줄을 대체한다.
    # 속은 그 속에 실린 학회 목록 종이 지금 어느 속에 있는지로 잇는다(예: Lycodon 능구렁이속 → Dinodon).
    kshr_all = json.loads(kshr_f.read_text(encoding="utf-8")) if kshr_f.exists() else {}
    higher = kshr_all.get("higher", [])
    star_ko = {(h["rank"], h["ko"]) for h in higher if h["revised"]}
    star_sci = {(h["rank"], h["sci"]) for h in higher if h["revised"]}
    now_genus = {}
    for r in kshr_rows:
        if r["sheet_sci"]:
            now_genus.setdefault(r["kshr_sci"].split()[0], r["sheet_sci"].split()[0])
    live_higher = [h for h in higher
                   if h["revised"] or ((h["rank"], h["ko"]) not in star_ko and (h["rank"], h["sci"]) not in star_sci)]
    for mapped in (False, True):  # 학명이 그대로 맞는 줄 먼저, 속을 옮겨 이은 줄은 빈 자리에만
        for h in live_higher:
            moved = h["rank"] == "genus" and now_genus.get(h["sci"], h["sci"]) != h["sci"]
            if moved != mapped:  # 학회 목록 종이 다른 속으로 옮겨 간 속 줄은 옮겨 간 속에만
                continue
            sci = now_genus[h["sci"]] if moved else {"Testudinata": "Testudines"}.get(h["sci"], h["sci"])
            t = by_key.get(("REPTILIA", sci))
            if t is not None and t["rank"] == h["rank"] and not t.get("kshr"):
                t["kshr"] = dict(sci=h["sci"], ko=h["ko"])

    # --- 국명 확정 ---
    stat = Counter()
    # 다른 분류군의 공식 국명과 겹치면 한국조류목록 이름으로 채우지 않는다(종 분할 뒤 중복 방지)
    # 한국조류목록 2025 국명이 다른 분류군에 이미 쓰였으면, 그 국가생물종목록 국명은 쓰지 않는다
    # 한국양서파충류학회 국명도 같다(예: 유혈목이 → R. lateralis 이므로 R. tigrinus 의 국가생물종목록 국명은 쓰지 않음)
    kos_taken = {(t["group"], norm(t["kos"]["ko"])): t["sci"] for t in sheet if t.get("kos") and not t["kos"].get("held")}
    kos_taken.update({(t["group"], norm(t["kshr"]["ko"])): t["sci"] for t in sheet if t.get("kshr")})
    for t in sheet:
        o = t.get("official")
        if o and not t.get("kos") and not t.get("kshr") and kos_taken.get((t["group"], norm(o)), t["sci"]) != t["sci"]:
            t["official_ref"] = o
            t["official"] = None
        t["name"], t["status"] = pick_name(t)
        # 한 칸에 빗금·하이픈으로 여러 이름을 적은 제안은 미합의로 보고 합의될 때까지 싣지 않는다
        if t["status"] in ("proposal", "consensus", "kos_held") and UNSETTLED.search(t["name"] or ""):
            t["name"], t["status"] = None, "split"
    # 개인 제안 국명이 다른 종과 겹치면 그 제안은 국명으로 쓰지 않는다(영명 표시)
    # (종뿐 아니라 속·과 등 같은 계급끼리도)
    used = Counter((t["group"], t["rank"], norm(t["name"])) for t in sheet if t["name"])
    for t in sheet:
        if t["status"] in ("proposal", "kos_held") and used[(t["group"], t["rank"], norm(t["name"]))] > 1:
            t["name"], t["status"] = None, "none"
            t["proposals_hidden"] = True
    # 편집자가 직접 정한 이름(overrides.json names) — 다른 모든 출처보다 먼저
    for o in ov.get("names", []):
        t = by_key.get((o["group"], o["sci"]))
        if t is None:
            t = dict(group=o["group"], rank=o["rank"], sci=o["sci"], en=None, consensus=None, proposals={},
                     rationale=None, sheet="편집자 결정")
            sheet.insert(0, t)
            by_key[(o["group"], o["sci"])] = t
        t.update(name=o["name"], status="consensus", rationale=o.get("note"))
    # 파충류 국내 기록: 한국양서파충류학회 목록(없으면 국가생물종목록)에 실린 종. 들여온 종은 overrides.json reptile_kr
    for t in sheet:
        if t["group"] != "REPTILIA" or t["rank"] != "species":
            continue
        if t.get("kshr") or t.get("kshr_ssp"):
            north = (t.get("kshr") or t["kshr_ssp"]).get("north")
            t["kr"] = ov.get("reptile_kr", {}).get(t["sci"], "북한 기록종" if north else "한국 기록종")
        elif USE_NIBR and (t.get("official") or t.get("nibr_sci")) and not kshr_rows:
            t["kr"] = ov.get("reptile_kr", {}).get(t["sci"], "한국 기록종")
    for t in sheet:
        stat[(t["group"], t["rank"], t["status"])] += 1
    # 아종: 한국조류목록 2025 이름이 있으면 그것을 먼저
    for t in sheet:
        for s_ in t.get("subspecies", []):
            if s_.get("kos_ko"):
                s_["nibr_ko"], s_["ko"] = s_.get("ko"), s_["kos_ko"]

    kos_diff = [r for r in kos_rows if r["sheet_sci"] and r.get("official") and norm(r["official"]) != norm(r["ko"])]
    kos_used = [r for r in kos_rows if r["sheet_sci"] and not r.get("official") and not r["held"]
                and by_key.get(("AVES", r["sheet_sci"]), {}).get("status") == "kos"]
    kos_unlinked = [r for r in kos_rows if not r["sheet_sci"]]
    (DATA / "kshr.json").write_text(json.dumps(kshr_rows, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "rdb.json").write_text(json.dumps(rdb_log, ensure_ascii=False, indent=1), encoding="utf-8")
    # 시트 해설 칸의 AviList 변경 메모([AviList v2026] …)는 명칭 근거가 아니다: 이전 학명·통합된 학명은 이명으로,
    # 종 분리·신종 기재·영명 변경은 분류 변경 메모로 옮긴다
    AVI_CHANGE = {"split": "종 분리", "newly-described species": "신종 기재", "english name change": "영명 변경"}
    for t in sheet:
        r = t.get("rationale") or ""
        m = re.match(r"^\[AviList v?(\d+)\]\s*(.*)$", r.strip(), re.S)
        if not m:
            continue
        t["rationale"] = None
        body, olds, notes = m[2].strip(), [], []
        for part in [p.strip() for p in body.split(";") if p.strip()]:
            if mm := re.match(r"^(?:이전 학명|통합:)\s*(.+)$", part):
                olds += [x.strip() for x in mm[1].split(",") if x.strip()]
            else:
                notes.append(AVI_CHANGE.get(part.lower(), part))
        syn = t.get("synonyms") or []
        t["synonyms"] = syn + [x for x in olds if x not in syn and x != t["sci"]] or None
        if notes:
            t["avilist_change"] = f"AviList v{m[1]}: " + " · ".join(notes)
    # 1속 1종: 속 이름이 '종 이름+속'(또는 종 이름)인데 근거가 비어 있으면 사이트 자료에만 문구를 채운다(시트 원문은 그대로).
    # 시트에 적으려면 scripts/sync_monotypic_rationale.py 를 돌린다.
    one_sp = defaultdict(list)
    for t in sheet:
        if t["rank"] == "species":
            one_sp[t["group"], t["sci"].split()[0]].append(t)
    for t in sheet:
        L = one_sp.get((t["group"], t["sci"])) if t["rank"] == "genus" else None
        if L and len(L) == 1 and L[0].get("name") and t.get("name") and not t.get("rationale") \
                and re.sub(r"\s", "", t["name"]) in (re.sub(r"\s", "", L[0]["name"]) + "속", re.sub(r"\s", "", L[0]["name"])):
            t["rationale"] = "1종만을 포함하므로 종명을 그대로 사용함"
    (DATA / "names.json").write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "conflicts.json").write_text(json.dumps(conflicts, ensure_ascii=False, indent=1), encoding="utf-8")
    kos_changed = [r for r in kos_rows if r["sheet_sci"] and r["sheet_sci"] != r["kos_sci"] and not r["held"]]
    (DATA / "kos.json").write_text(json.dumps(dict(diff=kos_diff, used=kos_used, unlinked=kos_unlinked, changed=kos_changed),
                                              ensure_ascii=False, indent=1), encoding="utf-8")

    rep = ["== 계급·상태별 개수 =="] + [f"{k[0]:9} {k[1]:10} {k[2]:10} {stat[k]}" for k in sorted(stat)]
    if dup_rows:
        rep.insert(0, "시트에 같은 학명 종 행이 두 번: " + ", ".join(dup_rows))
    rc = Counter(r["result"] for r in review)
    rep.append(f"\n학명 불일치 {len(review)}건: " + ", ".join(f"{k} {v}" for k, v in rc.items()))
    rep.append(f"국명 차이 {len(conflicts)}건 (분류 변경 {sum(1 for c in conflicts if len(c['moved_to']) == 1)})")
    rep.append(f"한국조류목록 2025: 연결 {len(kos_rows) - len(kos_unlinked)} / 못 이음 {len(kos_unlinked)} · "
               f"국가생물종목록과 국명 다름 {len(kos_diff)} · 빈 국명 채움 {len(kos_used)}")
    rep.append(f"한국양서파충류학회 2025: {len(kshr_rows)}종 · 못 이음 {sum(1 for r in kshr_rows if not r['sheet_sci'])}")
    rep += [f"  {r['kshr_sci']} {r['ko']} → {r['sheet_sci']} ({r['how']})" for r in kshr_rows if r["sheet_sci"] != r["kshr_sci"]]
    rep.append(f"{RDB_LABEL}: 학명 변경 {len(rdb_log['renamed'])} · 통합 {len(rdb_log['merged'])} · "
               f"목록에 없음 {len(rdb_log['dropped'])} · 새로 넣음 {len(rdb_log['added'])} · 과 배정 {len(rdb_log.get('placed', []))}")
    rep.append(f"  웹에서 빠진 checklist 종(통합 추정) {len(rdb_log['web_lumped'])}: " + ", ".join(rdb_log["web_lumped"]))
    rep += [f"  변경: {r['old']} → {r['new']} ({r['how']})" for r in rdb_log["renamed"]]
    rep += [f"  통합: {r['old']} → {r['into']} {r['ssp'] or ''} ({r['how']}) {r['name'] or ''}" for r in rdb_log["merged"]]
    rep += [f"  없음: {r['sci']} ({r['family']}) {r['name'] or ''}" for r in rdb_log["dropped"]]
    rep += [f"  못 이음: {r['kos_sci']} {r['ko']} 후보 {r['candidates'][:4]}" for r in kos_unlinked]
    (DATA / "report.txt").write_text("\n".join(rep), encoding="utf-8")
    print("\n".join(rep))


if __name__ == "__main__":
    main()
