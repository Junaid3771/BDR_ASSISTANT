"""Session-local request spacing and fail-fast Gemini quota handling."""

from hashlib import sha256
import re
from threading import Lock
from time import monotonic


class QuotaBlocked(Exception):
    """Safe explanation of why the session cannot start a provider request."""


class ModelQuotaBlocked(QuotaBlocked):
    """The same credential and model have already returned HTTP 429."""


class RequestPacer:
    def __init__(self, minimum_seconds, clock=monotonic):
        self.minimum_seconds = minimum_seconds
        self.clock = clock
        self.next_start = None
        self.blocked = {}
        self.lock = Lock()
        self.wait_seconds = 0.0

    @staticmethod
    def identity(key, model):
        return sha256(key.encode()).digest(), model

    def reserve(self, key, model, deadline=None):
        """Reserve the next start time across all provider roles in this run."""
        with self.lock:
            identity = self.identity(key, model)
            if identity in self.blocked:
                raise ModelQuotaBlocked(self.blocked[identity])
            now = self.clock()
            starts = now if self.next_start is None else max(now, self.next_start)
            if deadline is not None and starts >= deadline:
                raise QuotaBlocked("The evaluation's request-start window has closed.")
            self.next_start = starts + self.minimum_seconds
            delay = starts - now
            self.wait_seconds += delay
            return delay

    def block(self, key, model, retry_after=None):
        message = (
            "Gemini returned HTTP 429. Further requests for this credential and model "
            "are paused for this run. Check quota and retry in a new run."
        )
        if isinstance(retry_after, str) and re.fullmatch(r"[0-9]{1,7}", retry_after):
            message += f" Gemini reported Retry-After {int(retry_after)} seconds."
        with self.lock:
            return self.blocked.setdefault(self.identity(key, model), message)

    def summary(self):
        with self.lock:
            return {
                "minimum_request_spacing_seconds": self.minimum_seconds,
                "reserved_wait_seconds": round(self.wait_seconds, 3),
                "blocked_models": sorted({model for _, model in self.blocked}),
            }
