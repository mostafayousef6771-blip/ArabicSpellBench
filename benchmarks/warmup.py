from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class WarmupPlan:
    warmup_runs: int
    query_count: int
    executed_inside_cpp_engine: bool = True

    def to_dict(self) -> Dict[str, object]:
        return {
            "warmup_runs": self.warmup_runs,
            "query_count": self.query_count,
            "total_warmup_searches": self.warmup_runs * self.query_count,
            "executed_inside_cpp_engine": self.executed_inside_cpp_engine,
        }


class WarmupManager:
    """Validates warmup configuration and documents unmeasured cache-priming passes."""

    def create_plan(self, *, warmup_runs: int, query_count: int) -> WarmupPlan:
        if warmup_runs < 0 or warmup_runs > 50:
            raise ValueError("warmup_runs must be between 0 and 50.")
        if query_count < 1:
            raise ValueError("query_count must be >= 1.")
        return WarmupPlan(
            warmup_runs=warmup_runs,
            query_count=query_count,
            executed_inside_cpp_engine=True,
        )
