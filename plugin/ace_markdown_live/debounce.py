"""Trailing debounce with a maximum wait, by buffer size (ADR-003)."""

KB = 1024
MB = 1024 * 1024

SMALL_LIMIT = 200 * KB
LARGE_LIMIT = 2 * MB


def utf8_size(text):
    """The size of a buffer for the limits: bytes, not characters."""
    return len(text.encode("utf-8", "replace"))


def timing(size):
    """Return (delay, max_wait) in seconds. max_wait None means: no maximum.

    size is in bytes of UTF-8.
    """
    if size <= SMALL_LIMIT:
        return 0.05, 0.25
    if size <= LARGE_LIMIT:
        return 0.3, 1.0
    return 1.0, None


def is_large(size):
    return size > LARGE_LIMIT


class Debouncer:
    """Calls fire() after changes stop, or at least each max_wait.

    schedule(function, delay_ms) is sublime.set_timeout or a test double.
    All calls must come from one thread.
    """

    def __init__(self, fire, schedule, clock):
        self._fire = fire
        self._schedule = schedule
        self._clock = clock
        self._first = None
        self._due = None
        self._timer_at = None
        self._token = 0

    @property
    def pending(self):
        return self._due is not None

    def change(self, size):
        now = self._clock()
        delay, max_wait = timing(size)
        if self._first is None:
            self._first = now
        due = now + delay
        if max_wait is not None:
            due = min(due, self._first + max_wait)
        self._due = due
        if self._timer_at is None or due < self._timer_at - 0.001:
            self._arm(due, now)

    def flush(self):
        """Fire now if a change waits."""
        if self.pending:
            self.cancel()
            self._fire()

    def cancel(self):
        self._token += 1
        self._first = self._due = self._timer_at = None

    def _arm(self, due, now):
        self._token += 1
        token = self._token
        self._timer_at = due
        delay_ms = max(0, int((due - now) * 1000 + 0.999))
        self._schedule(lambda: self._on_timer(token), delay_ms)

    def _on_timer(self, token):
        if token != self._token or self._due is None:
            return
        now = self._clock()
        if now < self._due - 0.001:
            self._arm(self._due, now)
            return
        self.cancel()
        self._fire()
