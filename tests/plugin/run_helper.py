#!/usr/bin/env python3
"""`make run`: start the helper with one Markdown file, without Sublime Text.

It uses the package protocol and process code. It stops when the preview window
closes, when the helper stops, on Ctrl-C, or after --seconds.
"""
import argparse
import os
import queue
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "plugin"))

from ace_markdown_live import __version__, discovery, protocol  # noqa: E402
from ace_markdown_live.process import HelperProcess  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("file", help="Markdown file")
    parser.add_argument("--helper", help="the .app bundle or its executable")
    parser.add_argument("--seconds", type=float, help="stop after this time")
    args = parser.parse_args(argv)

    executable = discovery.find_helper(args.helper, default_apps=())[0]
    if executable is None:
        print("run: no helper at %s. Build it with: make helper" % args.helper)
        return 1
    path = os.path.abspath(args.file)
    with open(path, encoding="utf-8") as stream:
        text = stream.read()

    events = queue.Queue()
    process = HelperProcess(
        executable, events.put, lambda: events.put({"type": "_exit"}),
        lambda line: print("helper stderr: " + line), print)
    process.send(protocol.hello(__version__))
    end = time.monotonic() + (args.seconds or float("inf"))
    ready, status = False, 0
    try:
        while time.monotonic() < end:
            try:
                message = events.get(timeout=0.1)
            except queue.Empty:
                continue
            print("helper: %s" % message)
            if message["type"] == "ready":
                if message.get("protocol") != protocol.PROTOCOL:
                    print("run: protocol mismatch")
                    status = 1
                    break
                ready = True
                process.send(protocol.config("free", False))
                process.send(protocol.show())
                process.send(protocol.render(
                    1, 1, path, os.path.dirname(path), os.path.basename(path), text, 0.0))
            elif message["type"] == "closed":
                break
            elif message["type"] == "_exit":
                status = 1
                break
    except KeyboardInterrupt:
        pass
    finally:
        process.close()
        process.join()
    if not ready:
        print("run: the helper did not send ready")
        return 1
    return status


if __name__ == "__main__":
    sys.exit(main())
