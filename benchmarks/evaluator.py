from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from backend.app.services.dataset_pipeline.normalizer import (
    NormalizationOptions,
    normalize_arabic_text,
)
from benchmarks.config import BenchmarkNormalizationConfig
from benchmarks.dataset_loader import LoadedQueryItem


@dataclass(frozen=True)
class CorrectnessSummary:
    ground_truth_available: bool
    evaluated_queries: int
    top_1_accuracy: Optional[float]
    top_k_accuracy: Optional[float]
    mrr: Optional[float]
    recall_at_max_edit_distance: Optional[float]
    queries_within_max_edit_distance: int
    hits_top_1: int
    hits_top_k: int
    empty_result_queries: int
    total_states_visited: int
    total_transitions_evaluated: int
    total_branches_pruned: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ground_truth_available": self.ground_truth_available,
            "evaluated_queries": self.evaluated_queries,
            "top_1_accuracy": self.top_1_accuracy,
            "top_k_accuracy": self.top_k_accuracy,
            "mrr": self.mrr,
            "recall_at_max_edit_distance": self.recall_at_max_edit_distance,
            "queries_within_max_edit_distance": self.queries_within_max_edit_distance,
            "hits_top_1": self.hits_top_1,
            "hits_top_k": self.hits_top_k,
            "empty_result_queries": self.empty_result_queries,
            "total_states_visited": self.total_states_visited,
            "total_transitions_evaluated": self.total_transitions_evaluated,
            "total_branches_pruned": self.total_branches_pruned,
        }


@dataclass(frozen=True)
class CrossAlgorithmParityReport:
    comparable_algorithms: List[str]
    queries_checked: int
    exact_candidate_set_parity_count: int
    exact_top1_parity_count: int
    parity_verified: bool
    sample_discrepancies: List[Dict[str, Any]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "comparable_algorithms": self.comparable_algorithms,
            "queries_checked": self.queries_checked,
            "exact_candidate_set_parity_count": self.exact_candidate_set_parity_count,
            "exact_top1_parity_count": self.exact_top1_parity_count,
            "parity_verified": self.parity_verified,
            "sample_discrepancies": self.sample_discrepancies,
        }


class CorrectnessEvaluator:
    """Computes genuine Top-1, Top-K, MRR, Recall@k, and multi-algorithm candidate parity."""

    def evaluate(
        self,
        *,
        queries: List[LoadedQueryItem],
        predictions: List[Dict[str, Any]],
        normalization: BenchmarkNormalizationConfig,
        max_edit_distance: int,
    ) -> CorrectnessSummary:
        norm_opts = NormalizationOptions(
            unicode_normalization=normalization.unicode_normalization,
            normalize_alif=normalization.normalize_alif,
            normalize_alif_maqsura=normalization.normalize_alif_maqsura,
            normalize_ta_marbuta=normalization.normalize_ta_marbuta,
            strip_diacritics=normalization.strip_diacritics,
            strip_tatweel=normalization.strip_tatweel,
            normalize_whitespace=normalization.normalize_whitespace,
        )

        total_states = 0
        total_transitions = 0
        total_pruned = 0
        empty_results = 0

        for pred in predictions:
            total_states += int(pred.get("states_visited", 0))
            total_transitions += int(pred.get("transitions_evaluated", 0))
            total_pruned += int(pred.get("branches_pruned", 0))
            if not pred.get("candidates"):
                empty_results += 1

        paired_count = sum(1 for q in queries if q.correct_word is not None)
        if paired_count == 0 or len(predictions) != len(queries):
            return CorrectnessSummary(
                ground_truth_available=False,
                evaluated_queries=len(predictions),
                top_1_accuracy=None,
                top_k_accuracy=None,
                mrr=None,
                recall_at_max_edit_distance=None,
                queries_within_max_edit_distance=0,
                hits_top_1=0,
                hits_top_k=0,
                empty_result_queries=empty_results,
                total_states_visited=total_states,
                total_transitions_evaluated=total_transitions,
                total_branches_pruned=total_pruned,
            )

        hits_top_1 = 0
        hits_top_k = 0
        rr_sum = 0.0
        within_k_total = 0
        within_k_hits = 0

        for q_item, pred in zip(queries, predictions):
            if q_item.correct_word is None:
                continue
            target_raw = q_item.correct_word.strip()
            target_norm = normalize_arabic_text(target_raw, norm_opts)
            candidates = pred.get("candidates") or []

            matched_rank: Optional[int] = None
            for idx, cand in enumerate(candidates, start=1):
                c_term = str(cand.get("term", "")).strip()
                c_norm = str(cand.get("normalized_term", "")).strip()
                if c_term == target_raw or c_norm == target_norm:
                    matched_rank = idx
                    break

            if matched_rank == 1:
                hits_top_1 += 1
            if matched_rank is not None:
                hits_top_k += 1
                rr_sum += 1.0 / float(matched_rank)

            if q_item.edit_count is None or q_item.edit_count <= max_edit_distance:
                within_k_total += 1
                if matched_rank is not None:
                    within_k_hits += 1

        return CorrectnessSummary(
            ground_truth_available=True,
            evaluated_queries=paired_count,
            top_1_accuracy=round(hits_top_1 / float(paired_count), 6),
            top_k_accuracy=round(hits_top_k / float(paired_count), 6),
            mrr=round(rr_sum / float(paired_count), 6),
            recall_at_max_edit_distance=round(within_k_hits / float(within_k_total), 6)
            if within_k_total > 0
            else None,
            queries_within_max_edit_distance=within_k_total,
            hits_top_1=hits_top_1,
            hits_top_k=hits_top_k,
            empty_result_queries=empty_results,
            total_states_visited=total_states,
            total_transitions_evaluated=total_transitions,
            total_branches_pruned=total_pruned,
        )

    def check_cross_algorithm_parity(
        self,
        predictions_by_algorithm: Dict[str, List[Dict[str, Any]]],
    ) -> Optional[CrossAlgorithmParityReport]:
        algorithms = list(predictions_by_algorithm.keys())
        if len(algorithms) < 2:
            return None

        ref_alg = algorithms[0]
        ref_preds = predictions_by_algorithm[ref_alg]
        query_count = len(ref_preds)

        def signature_set(pred: Dict[str, Any]) -> Tuple[Tuple[str, int], ...]:
            return tuple(
                (str(c.get("normalized_term", c.get("term", ""))), int(c.get("edit_distance", 0)))
                for c in (pred.get("candidates") or [])
            )

        def top1_sig(pred: Dict[str, Any]) -> Optional[Tuple[str, int]]:
            cands = pred.get("candidates") or []
            if not cands:
                return None
            c0 = cands[0]
            return (str(c0.get("normalized_term", c0.get("term", ""))), int(c0.get("edit_distance", 0)))

        exact_set_matches = 0
        exact_top1_matches = 0
        discrepancies: List[Dict[str, Any]] = []

        for qi in range(query_count):
            ref_sig = signature_set(ref_preds[qi])
            ref_top1 = top1_sig(ref_preds[qi])

            all_set_equal = True
            all_top1_equal = True
            for other_alg in algorithms[1:]:
                other_preds = predictions_by_algorithm[other_alg]
                if qi >= len(other_preds):
                    all_set_equal = False
                    all_top1_equal = False
                    break
                if signature_set(other_preds[qi]) != ref_sig:
                    all_set_equal = False
                if top1_sig(other_preds[qi]) != ref_top1:
                    all_top1_equal = False

            if all_set_equal:
                exact_set_matches += 1
            elif len(discrepancies) < 5:
                discrepancies.append(
                    {
                        "query_index": qi,
                        "query": ref_preds[qi].get("query", ""),
                        "reference_algorithm": ref_alg,
                    }
                )
            if all_top1_equal:
                exact_top1_matches += 1

        return CrossAlgorithmParityReport(
            comparable_algorithms=algorithms,
            queries_checked=query_count,
            exact_candidate_set_parity_count=exact_set_matches,
            exact_top1_parity_count=exact_top1_matches,
            parity_verified=(exact_set_matches == query_count),
            sample_discrepancies=discrepancies,
        )
