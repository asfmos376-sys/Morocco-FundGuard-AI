"""Local per-session request budget shared by Gemini entry points."""
from collections import deque
from dataclasses import dataclass, field
from time import monotonic


@dataclass
class GeminiBudget:
    maximum: int = 12
    window_seconds: int = 60
    cooldown_seconds: int = 60
    requests: deque = field(default_factory=deque, repr=False)
    blocked_until: float = 0

    def permit(self, now=None):
        now = monotonic() if now is None else now
        while self.requests and self.requests[0] <= now - self.window_seconds:
            self.requests.popleft()
        if now < self.blocked_until or len(self.requests) >= self.maximum:
            return False
        self.requests.append(now)
        return True

    def record(self, status, now=None):
        if status == 429:
            now = monotonic() if now is None else now
            self.blocked_until = max(self.blocked_until, now + self.cooldown_seconds)
