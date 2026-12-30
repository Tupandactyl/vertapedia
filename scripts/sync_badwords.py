"""의견창 비속어 목록과 서버 코드를 Cloudflare 에 올린다.

목록은 .secrets/badwords.json 에만 둔다(저장소가 공개라 커밋하지 않는다). 서버에는 비밀값 BADWORDS 로 넣는다.
  python scripts/sync_badwords.py          목록만 올림(낱말을 더하거나 뺀 뒤)
  python scripts/sync_badwords.py --code   workers/comments/worker.js 도 함께 올림(바인딩·비밀값은 그대로)
"""
import json
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import truststore

truststore.inject_into_ssl()
ROOT = Path(__file__).resolve().parent.parent
NAME = "vertapedia-comments"
cf = json.loads((ROOT / ".secrets" / "cloudflare.json").read_text(encoding="utf-8"))


def put(path, data, ctype):
    url = f"https://api.cloudflare.com/client/v4/accounts/{cf['account_id']}/workers/scripts/{NAME}{path}"
    req = urllib.request.Request(url, data=data, method="PUT", headers={"Authorization": "Bearer " + cf["token"], "Content-Type": ctype})
    try:
        ok = json.load(urllib.request.urlopen(req, timeout=30))["success"]
    except urllib.error.HTTPError as e:
        sys.exit(f"{path} 실패: {e.code} {e.read()[:300].decode(errors='replace')}")
    print(path, "완료" if ok else "실패")


words = json.loads((ROOT / ".secrets" / "badwords.json").read_text(encoding="utf-8"))
assert all(words.get(k) for k in ("pre", "start", "any")), "목록이 비었습니다"
text = json.dumps(words, ensure_ascii=False, separators=(",", ":"))
assert len(text.encode()) < 5000, "비밀값은 5KB 까지"
put("/secrets", json.dumps(dict(name="BADWORDS", text=text, type="secret_text")).encode(), "application/json")

if "--code" in sys.argv:
    b = uuid.uuid4().hex
    js = (ROOT / "workers" / "comments" / "worker.js").read_bytes()
    body = (f'--{b}\r\nContent-Disposition: form-data; name="metadata"\r\nContent-Type: application/json\r\n\r\n{{"main_module":"worker.js"}}\r\n'
            f'--{b}\r\nContent-Disposition: form-data; name="worker.js"; filename="worker.js"\r\nContent-Type: application/javascript+module\r\n\r\n').encode() + js + f"\r\n--{b}--\r\n".encode()
    put("/content", body, "multipart/form-data; boundary=" + b)
