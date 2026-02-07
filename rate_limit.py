from __future__ import annotations

import logging
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)

@dataclass
class TokenBucket:
    capacity: int
    refill_per_sec: float
    tokens: float
    last_refill: float

    @classmethod
    def per_minute(cls, capacity: int, per_minute: int) -> "TokenBucket":
        refill_per_sec = per_minute / 60.0
        return cls(
            capacity=capacity,
            refill_per_sec=refill_per_sec,
            tokens=capacity,
            last_refill=time.time(),
        )

    def take(self, cost: float = 1.0) -> None:
        while True:
            self._refill()
            if self.tokens >= cost:
                self.tokens -= cost
                return
            sleep_for = max(0.1, (cost - self.tokens) / self.refill_per_sec)
            logger.info("Rate limit hit, sleeping %.2fs", sleep_for)
            time.sleep(sleep_for)

    def _refill(self) -> None:
        now = time.time()
        delta = max(0.0, now - self.last_refill)
        self.tokens = min(self.capacity, self.tokens + delta * self.refill_per_sec)
        self.last_refill = now