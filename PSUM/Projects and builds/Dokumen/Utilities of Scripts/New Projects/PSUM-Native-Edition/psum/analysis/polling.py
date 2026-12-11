"""Cadence for automatic Windows battery polling, measured after completion."""

from dataclasses import dataclass


@dataclass
class LivePollCadence:
    visible_ms: int = 10_000
    minimized_ms: int = 30_000
    maximum_ms: int = 60_000
    result_check_ms: int = 250
    empty_results: int = 0

    def completed(self, has_data: bool) -> None:
        self.empty_results = 0 if has_data else min(3, self.empty_results + 1)

    def delay_ms(self, minimized: bool = False) -> int:
        retry = min(self.maximum_ms, self.visible_ms * (2 ** self.empty_results))
        return max(self.minimized_ms if minimized else self.visible_ms, retry)
