"""배포 전 점검: 만든 사이트(site/)가 깨지지 않았는지 확인한다. 하나라도 어긋나면 0이 아닌 값으로 끝나 배포를 막는다.

1. 자바스크립트 문법: site/*.js 와 각 페이지(.html) 안의 <script> 를 node --check 로 검사한다.
   (sp.js 의 따옴표·줄바꿈 하나만 틀려도 종 문서 전체가 그려지지 않는다)
   node 가 없으면(로컬) 이 단계만 건너뛰고 알린다. CI(GitHub Actions)에는 node 가 있다.
2. 자료: 종 문서 JSON 이 모두 읽히고, 꼭 있어야 할 값(학명·분류군)과 IUCN 등급 값이 올바른지,
   종 수가 갑자기 줄지 않았는지 본다.

    python scripts/check_site.py          # 전체
    python scripts/check_site.py --js     # 자바스크립트만 (빠름)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
MIN_SPECIES = 20000  # 지금 약 23,800종. 이보다 적으면 자료를 덜 읽은 것이다
IUCN = {"EX", "EW", "CR", "EN", "VU", "NT", "LC", "DD", "NE", "NR", "LR/cd", "LR/nt", "LR/lc"}
SCRIPT = re.compile(r"<script(?P<attr>[^>]*)>(?P<body>.*?)</script>", re.S | re.I)

errors = []


def fail(msg):
    errors.append(msg)
    print("  ✗", msg, flush=True)


def check_js():
    node = shutil.which("node")
    if not node:
        msg = "node 가 없어 자바스크립트 문법 검사를 건너뜀"
        if os.environ.get("CI"):
            fail(msg)
        else:
            print("  -", msg + " (CI 에서는 검사함)")
        return
    targets = [p for p in SITE.glob("*.js")]
    pages = [p for p in SITE.glob("*.html") if ".template." not in p.name and ".mock." not in p.name]
    for sub in ("sp", "fam", "genus"):  # 같은 껍데기를 쓰므로 하나씩만
        first = next((SITE / sub).glob("*.html"), None)
        if first:
            pages.append(first)
    with tempfile.TemporaryDirectory() as tmp:
        for page in pages:
            for i, m in enumerate(SCRIPT.finditer(page.read_text(encoding="utf-8"))):
                attr, body = m["attr"], m["body"]
                if "src=" in attr or "json" in attr.lower() or not body.strip():
                    continue
                f = Path(tmp) / f"{page.stem}.{i}.js"
                f.write_text(body, encoding="utf-8")
                targets.append((page, i, f))
        n = 0
        for t in targets:
            label, path = (f"{t[0].relative_to(SITE)} <script #{t[1]}>", t[2]) if isinstance(t, tuple) else (str(t.relative_to(SITE)), t)
            r = subprocess.run([node, "--check", str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace")
            n += 1
            if r.returncode:
                detail = next((l for l in r.stderr.splitlines() if "Error" in l), r.stderr.strip()[:200])
                line = re.search(r":(\d+)\n", r.stderr)
                fail(f"{label}: {detail}" + (f" ({line[1]}번째 줄)" if line else ""))
    print(f"  자바스크립트 {n}개 검사", flush=True)


SPD = re.compile(r'<script type="application/json" id="spd">(.*?)</script>', re.S)


def check_data():
    # 종 문서 자료는 sp/<학명>.html 안의 <script type="application/json" id="spd"> 에 들어 있다
    files = [f for f in (SITE / "sp").glob("*.html") if f.stat().st_size > 2000]  # 옛 학명 넘김 페이지는 뺀다
    if len(files) < MIN_SPECIES:
        fail(f"종 문서가 {len(files)}개뿐 (최소 {MIN_SPECIES})")
    bad_iucn = []
    for f in files:
        m = SPD.search(f.read_text(encoding="utf-8"))
        if not m:
            fail(f"sp/{f.name}: 종 자료(spd)가 없음")
            continue
        try:
            d = json.loads(m.group(1))
        except Exception as e:
            fail(f"sp/{f.name}: 종 자료 JSON 을 읽지 못함 ({e})")
            continue
        if not d.get("sci") or d.get("group") not in ("AVES", "REPTILIA"):
            fail(f"sp/{f.name}: 학명이나 분류군이 없음")
        c = d.get("iucn")
        if c and c.split(" ")[0] not in IUCN:
            bad_iucn.append(f"{d.get('sci')}={c}")
    fossils = list((SITE / "genus").glob("*.html"))
    if len(fossils) < 1500:
        fail(f"공룡·익룡 속 문서가 {len(fossils)}개뿐 (최소 1500)")
    for f in fossils:
        m = SPD.search(f.read_text(encoding="utf-8"))
        d = json.loads(m.group(1)) if m else {}
        if d.get("sci") != f.stem or not d.get("name") or not re.search("[가-힣]", d["name"]):
            fail(f"genus/{f.name}: 속 자료나 이름이 없음")
        for x in (d.get("prev"), d.get("next")):
            if x and not (SITE / "genus" / f"{x['sci']}.html").exists():
                fail(f"genus/{f.name}: 이웃 문서 {x['sci']} 가 없음")
    if bad_iucn:
        fail(f"알 수 없는 IUCN 등급 {len(bad_iucn)}종: " + ", ".join(bad_iucn[:5]))
    for name in ("index.html", "sp.js", "sp.css", "fossil.js", "fossil.css", "fossil.html", "fossil-tree.html", "data/fossil.tree.json", "data"):
        if not (SITE / name).exists():
            fail(f"{name} 가 없음")
    print(f"  종 문서 {len(files)}개 검사", flush=True)


if __name__ == "__main__":
    print("자바스크립트 문법", flush=True)
    check_js()
    if "--js" not in sys.argv:
        print("자료", flush=True)
        check_data()
    if errors:
        print(f"점검 실패 {len(errors)}건: 배포하지 않는다", flush=True)
        sys.exit(1)
    print("점검 통과", flush=True)
