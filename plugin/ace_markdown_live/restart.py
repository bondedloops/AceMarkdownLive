"""Restart limit after a helper crash (ADR-003): 3 restarts in 60 seconds."""


class RestartPolicy:
    def __init__(self, clock, limit=3, window=60.0):
        self._clock = clock
        self.limit = limit
        self.window = window
        self._times = []

    def allow(self):
        """Return True and record the restart if the limit permits it."""
        now = self._clock()
        self._times = [t for t in self._times if now - t < self.window]
        if len(self._times) >= self.limit:
            return False
        self._times.append(now)
        return True

    def reset(self):
        self._times = []
