"""
High-resolution timer utility for tracking agent processing times.
"""
import time


class Timer:
    def __init__(self):
        self._start = time.monotonic()

    def elapsed_ms(self) -> float:
        return (time.monotonic() - self._start) * 1000

    def reset(self):
        self._start = time.monotonic()
        return self

    def lap_ms(self) -> float:
        elapsed = self.elapsed_ms()
        self.reset()
        return elapsed
