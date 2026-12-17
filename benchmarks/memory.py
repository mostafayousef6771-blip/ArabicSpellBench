from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict


@dataclass(frozen=True)
class MemorySummary:
    index_heap_bytes: int
    peak_rss_bytes: int
    memory_is_estimated: bool
    calculation_notes: str
    structural_counts: Dict[str, int]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index_heap_bytes": self.index_heap_bytes,
            "peak_rss_bytes": self.peak_rss_bytes,
            "index_heap_mb": round(self.index_heap_bytes / (1024.0 * 1024.0), 4),
            "peak_rss_mb": round(self.peak_rss_bytes / (1024.0 * 1024.0), 4),
            "memory_is_estimated": self.memory_is_estimated,
            "calculation_notes": self.calculation_notes,
            "structural_counts": self.structural_counts,
        }


class MemoryCollector:
    """Collects C++17 index memory estimates, process Peak RSS, and index structural counters."""

    def collect(self, raw_cpp_output: Dict[str, Any]) -> MemorySummary:
        mem = raw_cpp_output.get("memory") or {}
        stats = raw_cpp_output.get("index_statistics") or {}
        structural_counts = {
            "entry_count": int(stats.get("entry_count", 0)),
            "unique_normalized_count": int(stats.get("unique_normalized_count", 0)),
            "node_count": int(stats.get("node_count", 0)),
            "tree_depth": int(stats.get("tree_depth", 0)),
            "edge_count": int(stats.get("edge_count", 0)),
            "terminal_node_count": int(stats.get("terminal_node_count", 0)),
            "prefix_length": int(stats.get("prefix_length", 0)),
            "delete_key_count": int(stats.get("delete_key_count", 0)),
            "delete_association_count": int(stats.get("delete_association_count", 0)),
            "max_bucket_size": int(stats.get("max_bucket_size", 0)),
            "generated_delete_variants": int(stats.get("generated_delete_variants", 0)),
        }
        return MemorySummary(
            index_heap_bytes=int(mem.get("index_heap_bytes", stats.get("memory_usage_bytes", 0))),
            peak_rss_bytes=int(mem.get("peak_rss_bytes", 0)),
            memory_is_estimated=bool(mem.get("memory_is_estimated", True)),
            calculation_notes=str(stats.get("memory_calculation_notes", "")),
            structural_counts=structural_counts,
        )
