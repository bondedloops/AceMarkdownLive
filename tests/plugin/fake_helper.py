#!/usr/bin/env python3
"""A fake preview helper. It speaks the ADR-003 protocol on stdin and stdout.

Environment:
  FAKE_ACE_LOG   file that receives each message of the package (JSON lines)
  FAKE_ACE_MODE  normal | no_ready | protocol_0 | protocol_2 | fatal |
                 garbage | ignore_quit | exit_now

A render text can contain control lines:
  !!emit {json}          send this message after "rendered"
  !!crash                exit with code 3
  !!crash-once <file>    exit with code 3 if <file> does not exist
"""
import json
import os
import signal
import sys
import time

MODE = os.environ.get("FAKE_ACE_MODE", "normal")
LOG = os.environ.get("FAKE_ACE_LOG")


def record(obj):
    if LOG:
        with open(LOG, "a", encoding="utf-8") as stream:
            stream.write(json.dumps(obj) + "\n")


def send(obj):
    sys.stdout.buffer.write((json.dumps(obj) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def main():
    assert sys.argv[1:] == ["--stdio"], sys.argv
    record({"type": "_start", "pid": os.getpid(), "cwd": os.getcwd(),
            "python_vars": sorted(k for k in os.environ if k.startswith("PYTHON"))})
    print("fake helper started", file=sys.stderr, flush=True)
    if MODE == "exit_now":
        return 2
    if MODE == "ignore_quit":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    for raw in iter(sys.stdin.buffer.readline, b""):
        message = json.loads(raw.decode("utf-8"))
        record(message)
        kind = message["type"]
        if kind == "hello" and MODE != "no_ready":
            if MODE == "garbage":
                sys.stdout.buffer.write(b"not json\n[1]\n\xff\xfe\n")
                send({"type": "from_the_future"})
            version = {"protocol_0": 0, "protocol_2": 2}.get(MODE, 1)
            send({"type": "ready", "protocol": version, "version": "0.0-fake",
                  "renderer_version": "0.0-fake", "extra_field": True})
        elif kind == "render":
            if MODE == "fatal":
                send({"type": "error", "code": "bundle", "message": "bundle missing", "fatal": True})
                return 1
            lines = message["text"].split("\n")
            for line in lines:
                if line == "!!crash":
                    return 3
                if line.startswith("!!crash-once "):
                    marker = line.split(" ", 1)[1]
                    if not os.path.exists(marker):
                        open(marker, "w").close()
                        return 3
            send({"type": "rendered", "rev": message["rev"], "view_id": message["view_id"], "ms": 1})
            for line in lines:
                if line.startswith("!!emit "):
                    out = json.loads(line[7:])
                    out.setdefault("view_id", message["view_id"])
                    send(out)
        elif kind == "quit" and MODE != "ignore_quit":
            record({"type": "_exit", "reason": "quit"})
            return 0
    if MODE == "ignore_quit":
        time.sleep(60)
    record({"type": "_exit", "reason": "eof"})
    return 0


if __name__ == "__main__":
    sys.exit(main())
