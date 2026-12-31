"""Decide when the current sheet-derived site data is ready for deployment."""
import hashlib
import json
import os
import time
from pathlib import Path

import openpyxl

STATE = Path(".sheet-deploy.json")
# 시트 변경을 처음 감지한 뒤 이만큼 기다렸다 배포한다. 빌드·배포에 10분 남짓 걸리므로 감지 후 1시간 안에 사이트에 반영된다.
WAIT = 45 * 60
INPUTS = ("names", "review", "conflicts", "kos", "kshr", "rdb")


def decide(state, digest, revision, scheduled, now):
    if not scheduled or state.get("revision") != revision:
        return True, state
    if state["digest"] == digest:
        return False, {k: v for k, v in state.items() if k != "since"}
    pending = {**state, "since": state.get("since", now)}
    return now - pending["since"] >= WAIT, pending


if __name__ == "__main__":
    digest = hashlib.sha256()
    for name in INPUTS:
        digest.update(hashlib.sha256(Path(f"data/{name}.json").read_bytes()).digest())
    # 공룡·익룡 탭은 import_names.py 를 거치지 않으므로 시트에서 바로 읽어 넣는다
    book = openpyxl.load_workbook("data/reptiles.xlsx", read_only=True, data_only=True)
    for tab in ("익룡", "용각류", "수각류", "조반류"):
        for row in book[tab].iter_rows(values_only=True):
            digest.update(repr(row).encode())
    fingerprint = digest.hexdigest()
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    check_sheets = os.environ["GITHUB_EVENT_NAME"] == "schedule" or os.environ.get("CHECK_SHEETS") == "true"
    deploy, pending = decide(state, fingerprint, os.environ["GITHUB_SHA"], check_sheets, int(time.time()))
    wake = pending["since"] if "since" in pending and "since" not in state else ""
    if state != pending:
        STATE.write_text(json.dumps(pending))
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"deploy={str(deploy).lower()}", f"changed={str(state != pending).lower()}",
              f"digest={fingerprint}", f"wake={wake}", sep="\n", file=output)
