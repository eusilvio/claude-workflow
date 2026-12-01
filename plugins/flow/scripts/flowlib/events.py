"""flowctl - events. Parte de scripts/flowctl.py; o CLI continua sendo flowctl.py."""
import fcntl
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

from .core import state_dir


RUN_LIVE_FILE = "run-live.jsonl"


def emit_run(ev):
    """Evento do escritorio ao vivo do run. No-op sem <dir>/run-live.on."""
    d = state_dir()
    if not os.path.exists(os.path.join(d, "run-live.on")):
        return
    ev = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **ev}
    try:
        with open(os.path.join(d, RUN_LIVE_FILE), "a", encoding="utf-8") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
            fcntl.flock(fh, fcntl.LOCK_UN)
    except OSError:
        pass


def emit_stage(data):
    emit_run({"type": "stage", "issue": data.get("issue"), "stage": data.get("stage"), "round": data.get("round", 0),
              "note": data.get("note", ""), "pr": data.get("pr", ""), "verdict": data.get("verdict", ""),
              "busy": [x for x in str(data.get("busy", "")).split(",") if x],
              "waiting": [x for x in str(data.get("waiting", "")).split(",") if x]})
