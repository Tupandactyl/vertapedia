"""대표 사진 고르기(site/cover.html) 자료.

  python scripts/cover_picks.py candidates  고를 종과 후보 사진 → site/data/cover_candidates.json (빌드 뒤에)
  python scripts/cover_picks.py pull        의견 서버에 관리자가 고른 사진 → data/cover_override.json 을 바꾼다 (빌드 전에)
  python scripts/cover_picks.py push        data/cover_override.json 을 의견 서버에 올린다 (처음 옮겨 넣기용, SYNC_TOKEN 필요)

고를 종: iNaturalist 대표 사진을 라이선스 때문에 쓸 수 없어 뒤 사진이 대표가 된 종(curated[0].pos > 0)과
큐레이터 사진이 없어 관찰 사진이 대표가 된 종. 고른 결과는 build_site.py 의 pics() 가 쓴다.
"""
import json
import os
import sys
from pathlib import Path

import requests

try:  # 회사·학교망처럼 TLS 를 가로채는 곳에서는 윈도 인증서 저장소를 쓴다(없으면 넘어간다)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
DATA, SITE = ROOT / "data", ROOT / "site"
OVERRIDE = DATA / "cover_override.json"
API = os.environ.get("COMMENTS_API", "https://api.vertapedia.org")
NOTE = ("대표 사진을 사람이 고른 종: 학명 → iNaturalist 사진 번호(\"ok\" 는 지금 대표 사진을 그대로 쓰기로 검토한 종). "
        "관리자가 site/cover.html 에서 고르면 의견 서버에 저장되고, 빌드 전에 scripts/cover_picks.py pull 이 이 파일을 서버 내용으로 바꾼다.")


def load_override():
    return json.loads(OVERRIDE.read_text(encoding="utf-8")) if OVERRIDE.exists() else {}


def save_override(o):
    o = {"_note": NOTE, **{k: o[k] for k in sorted(o) if not k.startswith("_")}}
    OVERRIDE.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


CHUNK = 50
S3 = "https://inaturalist-open-data.s3.amazonaws.com/photos/"


def candidates():
    """사진이 있는 모든 종 목록(가벼운 목록) + 후보 사진(50종씩 나눈 파일, 화면에 보일 때만 받는다).
    목록 순서: 검토 대상(대표 사진 대체·관찰 사진뿐) 먼저, 그중 한국 기록종 먼저, 그 뒤로 대표 사진이 정상인 종."""
    import shutil
    names = json.loads((DATA / "names.json").read_text(encoding="utf-8"))
    pid = lambda p: p["url"].split("/photos/")[-1].split("/")[0]
    rows, stat = [], {"fallback": 0, "obs_only": 0, "ok": 0}
    for i, t in enumerate(x for x in names if x.get("rank") == "species"):
        f = DATA / "media" / (t["sci"].replace(" ", "_") + ".json")
        if not f.exists():
            continue
        m = json.loads(f.read_text(encoding="utf-8"))
        cur, ph = m.get("curated") or [], m.get("photos") or []
        if not m.get("inat") or not (cur or ph):
            continue
        kind = "ok" if cur and cur[0].get("pos", 0) == 0 else "fallback" if cur else "obs_only"
        stat[kind] += 1
        cands, seen = [], set()
        for p in cur + ph:
            k = pid(p)
            if k not in seen:
                seen.add(k)
                u = p["url"].replace("{size}", "small")
                cands.append([k, u[len(S3) + len(k) + 1:] if u.startswith(S3 + k + "/") else u, "c" if "pos" in p else "o"])
        rows.append(dict(sci=t["sci"], name=t.get("name") or "", en=t.get("en") or "", g=t["group"][0],
                         kr=bool(t.get("kos") or t.get("kshr")), kind=kind, c=cands[:14], i=i))
    rows.sort(key=lambda r: (r["kind"] == "ok", not r["kr"], r["kind"] != "fallback", r["i"]))
    out = SITE / "data" / "cover"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for n in range(0, len(rows), CHUNK):
        part = [r["c"] for r in rows[n:n + CHUNK]]
        (out / f"{n // CHUNK}.json").write_text(json.dumps(part, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # 목록 한 줄: [학명, 국명, 영명, 동물군, 한국 기록종, 종류(0 정상·1 대체·2 관찰뿐)]. 후보 사진은 data/cover/<줄번호//50>.json
    lst = [[r["sci"], r["name"], r["en"], r["g"], 1 if r["kr"] else 0, {"ok": 0, "fallback": 1, "obs_only": 2}[r["kind"]]] for r in rows]
    (SITE / "data" / "cover_candidates.json").write_text(
        json.dumps(dict(stat=stat, chunk=CHUNK, s3=S3, rows=lst), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("대표 사진 후보 종:", len(rows), stat)


def pull():
    r = requests.get(API + "/covers", timeout=30)
    r.raise_for_status()
    picks = r.json().get("picks") or {}
    if not picks:  # 서버가 비어 있으면 저장소에 있는 것을 그대로 쓴다
        return print("의견 서버에 고른 대표 사진이 없음")
    save_override(picks)  # 서버가 기준이다. 합치기만 하면 관리자가 취소한 종이 되살아난다
    print("의견 서버에서 받은 대표 사진:", len(picks))


def push():
    tok = os.environ.get("COMMENTS_SYNC_TOKEN")
    if not tok:
        sec = ROOT / ".secrets" / "comments.json"
        tok = json.loads(sec.read_text(encoding="utf-8"))["sync_token"]
    picks = {k: str(v) for k, v in load_override().items() if not k.startswith("_")}
    r = requests.post(API + "/covers", json={"picks": picks}, headers={"Authorization": "Bearer " + tok}, timeout=30)
    print(r.status_code, r.json())


if __name__ == "__main__":
    {"candidates": candidates, "pull": pull, "push": push}.get(sys.argv[1] if len(sys.argv) > 1 else "", lambda: print(__doc__))()
