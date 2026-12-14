"""대표 사진 고르기(site/cover.html) 자료.

  python scripts/cover_picks.py candidates  고를 종과 후보 사진 → site/data/cover_candidates.json (빌드 뒤에)
  python scripts/cover_picks.py pull        의견 서버에 관리자가 고른 사진 → data/cover_override.json 에 합친다 (빌드 전에)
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
        "관리자가 site/cover.html 에서 고르면 의견 서버에 저장되고, 빌드 전에 scripts/cover_picks.py pull 이 여기에 합친다.")


def load_override():
    return json.loads(OVERRIDE.read_text(encoding="utf-8")) if OVERRIDE.exists() else {}


def save_override(o):
    o = {"_note": NOTE, **{k: o[k] for k in sorted(o) if not k.startswith("_")}}
    OVERRIDE.write_text(json.dumps(o, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def candidates():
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
        if cur and cur[0].get("pos", 0) == 0:
            stat["ok"] += 1
            continue
        kind = "fallback" if cur else "obs_only"
        stat[kind] += 1
        cands, seen = [], set()
        for p in cur + ph:
            k = pid(p)
            if k not in seen:
                seen.add(k)
                cands.append([k, p["url"].replace("{size}", "small"), "c" if "pos" in p else "o"])
        rows.append(dict(sci=t["sci"], name=t.get("name") or t.get("en") or "", g=t["group"][0],
                         kr=bool(t.get("kos") or t.get("kshr")), kind=kind, cur=cands[0][0], c=cands[:14], i=i))
    rows.sort(key=lambda r: (not r["kr"], r["kind"] != "fallback", r["i"]))
    for r in rows:
        del r["i"]
    out = SITE / "data" / "cover_candidates.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(stat=stat, rows=rows), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("대표 사진 고를 종:", len(rows), stat)


def pull():
    r = requests.get(API + "/covers", timeout=30)
    r.raise_for_status()
    picks = r.json().get("picks") or {}
    o = load_override()
    o.update(picks)
    save_override(o)
    print("의견 서버에서 받은 대표 사진:", len(picks), "· 합친 뒤", len(o) - (1 if "_note" in o else 0))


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
