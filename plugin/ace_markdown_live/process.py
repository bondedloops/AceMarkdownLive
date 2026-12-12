"""The helper child process and its three threads (ADR-003, ADR-007).

Callbacks run on the reader threads. The caller moves them to the UI thread.
"""
import collections
import os
import subprocess
import threading

from . import discovery, protocol

# Only the newest pending message of these types stays in the queue.
_COALESCE = ("render", "scroll")


class OutgoingQueue:
    def __init__(self):
        self._items = collections.deque()
        self._condition = threading.Condition()
        self._closed = False

    def put(self, message):
        with self._condition:
            if self._closed:
                return
            if message["type"] in _COALESCE:
                for index, old in enumerate(self._items):
                    if old["type"] != message["type"]:
                        continue
                    del self._items[index]
                    # Keep the first-paint line of a view switch.
                    if (message["type"] == "render" and message.get("line") is None
                            and old.get("view_id") == message.get("view_id")):
                        message = dict(message, line=old.get("line"))
                    break
            self._items.append(message)
            self._condition.notify()

    def close(self, last_message=None):
        with self._condition:
            if last_message is not None and not self._closed:
                self._items.append(last_message)
            self._closed = True
            self._condition.notify()

    def get(self):
        """Block for the next message. None means: closed and empty."""
        with self._condition:
            while not self._items and not self._closed:
                self._condition.wait()
            return self._items.popleft() if self._items else None


class HelperProcess:
    def __init__(self, executable, on_message, on_exit, on_stderr, log, quit_timeout=1.0,
                 extra_args=()):
        """extra_args is for tests of the real helper (for example --renderer-dir)."""
        self._on_message = on_message
        self._on_exit = on_exit
        self._on_stderr = on_stderr
        self._log = log
        self._quit_timeout = quit_timeout
        self._queue = OutgoingQueue()
        self._closing = False
        self.popen = subprocess.Popen(
            [executable, "--stdio"] + list(extra_args),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            close_fds=True, cwd=os.path.expanduser("~"),
            env=discovery.helper_environment(os.environ),
        )
        self._threads = [
            threading.Thread(target=target, name="AceMarkdownLive-" + name, daemon=True)
            for name, target in (("writer", self._write), ("reader", self._read),
                                 ("stderr", self._read_errors))
        ]
        for thread in self._threads:
            thread.start()

    def send(self, message):
        self._queue.put(message)

    def close(self):
        """Send quit, close stdin, and terminate after the timeout. Does not block."""
        if self._closing:
            return
        self._closing = True
        self._queue.close(protocol.quit_message())
        threading.Thread(target=self._reap, name="AceMarkdownLive-reaper", daemon=True).start()

    def join(self, timeout=5.0):
        """For tests: wait for the process and the threads."""
        self.popen.wait(timeout)
        for thread in self._threads:
            thread.join(timeout)

    def _reap(self):
        try:
            self.popen.wait(self._quit_timeout)
            return
        except subprocess.TimeoutExpired:
            self.popen.terminate()
        try:
            self.popen.wait(self._quit_timeout)
        except subprocess.TimeoutExpired:
            self.popen.kill()
            self.popen.wait()

    def _write(self):
        stream = self.popen.stdin
        try:
            while True:
                message = self._queue.get()
                if message is None:
                    break
                try:
                    data = protocol.encode(message)
                except Exception as error:  # a bad value must not stop the writer
                    self._log("dropped %s message: %s: %s" % (
                        message.get("type"), type(error).__name__, error))
                    continue
                stream.write(data)
                stream.flush()
        except (OSError, ValueError) as error:  # ValueError: the pipe is closed
            # The reader thread reports the end of the helper.
            self._log("write to helper failed: %s" % error)
        try:
            stream.close()
        except OSError:
            pass

    def _read(self):
        with self.popen.stdout as stream:
            for line in iter(stream.readline, b""):
                message = protocol.decode(line)
                if message is None:
                    self._log("invalid line from helper: %r" % line[:200])
                    continue
                self._on_message(message)
        # No more protocol: the helper must not stay alive.
        if not self._closing:
            try:
                self.popen.wait(self._quit_timeout)
            except subprocess.TimeoutExpired:
                self.popen.kill()
                self.popen.wait()
        self._on_exit()

    def _read_errors(self):
        with self.popen.stderr as stream:
            for line in iter(stream.readline, b""):
                self._on_stderr(line.decode("utf-8", "replace").rstrip("\n"))
