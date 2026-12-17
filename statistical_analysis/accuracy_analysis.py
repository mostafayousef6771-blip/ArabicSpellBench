from __future__ import annotations

from typing import Any, Dict, List, Optional

from backend.app.services.dataset_pipeline.normalizer import (
    NormalizationOptions,
    normalize_arabic_text,
)
from statistical_analysis.loader import ExperimentDataLoader
from statistical_analysis.validator import ValidatedExperiment


def _to_norm_options(profile: Dict[str, Any]) -> NormalizationOptions:
    return NormalizationOptions(
        unicode_normalization=profile.get("unicode_normalization", "NFC"),
        normalize_alif=bool(profile.get("normalize_alif", False)),
        normalize_alif_maqsura=bool(profile.get("normalize_alif_maqsura", False)),
        normalize_ta_marbuta=bool(profile.get("normalize_ta_marbuta", False)),
        strip_diacritics=bool(profile.get("strip_diacritics", False)),
        strip_tatweel=bool(profile.get("strip_tatweel", True)),
        normalize_whitespace=bool(profile.get("normalize_whitespace", True)),
    )


def _length_bucket(text: str) -> str:
    n = len(text)
    if n <= 3:
        return "len_1_3"
    if n <= 5:
        return "len_4_5"
    if n <= 7:
        return "len_6_7"
    return "len_8_plus"


class AccuracyErrorAnalyzer:
    """Computes Top-1/Top-3/Top-5, MRR, P@K, R@K, error taxonomy, and operation breakdown."""

    def __init__(self, loader: Optional[ExperimentDataLoader] = None) -> None:
        self._loader = loader

    def analyze_experiment(self, experiment: ValidatedExperiment) -> Dict[str, Any]:
        gt_rows = (
            self._loader.load_ground_truth_for_experiment(experiment.raw_payload)
            if self._loader is not None
            else list(experiment.raw_payload.get("query_ground_truth") or [])
        )
        norm_opts = _to_norm_options(experiment.normalization_profile)

        by_algorithm: Dict[str, Any] = {}
        for alg, run in experiment.primary_runs.items():
            predictions = run.get("predictions") or []
            corr = run.get("correctness") or {}
            by_algorithm[alg] = self._analyze_single_run(
                experiment=experiment,
                algorithm=alg,
                predictions=predictions,
                correctness_block=corr,
                ground_truth_rows=gt_rows,
                norm_opts=norm_opts,
            )

        return {
            "experiment_id": experiment.experiment_id,
            "query_data_category": experiment.query_data_category,
            "is_synthetic_evaluation": experiment.query_data_category == "synthetic_evaluation_data",
            "per_query_ground_truth_resolved": bool(gt_rows),
            "by_algorithm": by_algorithm,
        }

    def _analyze_single_run(
        self,
        *,
        experiment: ValidatedExperiment,
        algorithm: str,
        predictions: List[Dict[str, Any]],
        correctness_block: Dict[str, Any],
        ground_truth_rows: List[Dict[str, Any]],
        norm_opts: NormalizationOptions,
    ) -> Dict[str, Any]:
        total_preds = len(predictions)
        empty_preds = sum(1 for p in predictions if not (p.get("candidates") or []))
        eval_total = total_preds or int(correctness_block.get("evaluated_queries") or experiment.query_count)
        no_result_rate = round(empty_preds / float(eval_total), 6) if eval_total > 0 else None

        can_join_per_query = (
            bool(ground_truth_rows)
            and bool(predictions)
            and len(ground_truth_rows) == len(predictions)
            and any(r.get("correct_word") is not None for r in ground_truth_rows)
        )

        if not can_join_per_query:
            gt_avail = bool(correctness_block.get("ground_truth_available", False))
            return {
                "algorithm": algorithm,
                "ground_truth_available": gt_avail,
                "per_query_breakdown_available": False,
                "evaluated_queries": eval_total,
                "top_1_accuracy": correctness_block.get("top_1_accuracy") if gt_avail else None,
                "top_3_accuracy": None,
                "top_5_accuracy": None,
                "top_k_accuracy": correctness_block.get("top_k_accuracy") if gt_avail else None,
                "mrr": correctness_block.get("mrr") if gt_avail else None,
                "precision_at_k": None,
                "recall_at_k": correctness_block.get("top_k_accuracy") if gt_avail else None,
                "candidate_recall_at_max_edit_distance": correctness_block.get("recall_at_max_edit_distance")
                if gt_avail
                else None,
                "no_result_rate": no_result_rate,
                "empty_result_queries": int(correctness_block.get("empty_result_queries", empty_preds)),
                "top_k": experiment.top_k,
                "error_taxonomy": None,
                "by_edit_distance": {},
                "by_query_length": {},
                "by_operation_type": {},
                "failure_samples": [],
            }

        labeled = 0
        hits_1 = 0
        hits_3 = 0
        hits_5 = 0
        hits_k = 0
        rr_sum = 0.0
        within_k_total = 0
        within_k_hits = 0
        precision_at_k_sum = 0.0

        taxonomy = {
            "top_1_correct": 0,
            "ranking_error": 0,
            "missing_target_error": 0,
            "no_result_error": 0,
            "false_positive_top1_suggestions": 0,
        }
        by_edit: Dict[str, Dict[str, int]] = {}
        by_len: Dict[str, Dict[str, int]] = {}
        by_op: Dict[str, Dict[str, int]] = {}
        failure_samples: List[Dict[str, Any]] = []

        for q_row, pred in zip(ground_truth_rows, predictions):
            correct_raw = q_row.get("correct_word")
            if correct_raw is None:
                continue
            labeled += 1
            target_raw = str(correct_raw).strip()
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
                hits_1 += 1
                taxonomy["top_1_correct"] += 1
            elif matched_rank is not None:
                taxonomy["ranking_error"] += 1
                taxonomy["false_positive_top1_suggestions"] += 1
            elif not candidates:
                taxonomy["no_result_error"] += 1
            else:
                taxonomy["missing_target_error"] += 1
                taxonomy["false_positive_top1_suggestions"] += 1

            if matched_rank is not None and matched_rank <= 3:
                hits_3 += 1
            if matched_rank is not None and matched_rank <= 5:
                hits_5 += 1
            if matched_rank is not None:
                hits_k += 1
                rr_sum += 1.0 / float(matched_rank)

            # Precision@K per query for single gold-standard target: 1 / len(returned) if hit else 0
            if candidates:
                precision_at_k_sum += (1.0 / float(len(candidates))) if matched_rank is not None else 0.0

            edit_cnt = q_row.get("edit_count")
            if edit_cnt is None or int(edit_cnt) <= experiment.max_edit_distance:
                within_k_total += 1
                if matched_rank is not None:
                    within_k_hits += 1

            edit_key = str(edit_cnt) if edit_cnt is not None else "unknown"
            e_bucket = by_edit.setdefault(edit_key, {"total": 0, "top_1": 0, "top_k": 0, "no_result": 0})
            e_bucket["total"] += 1
            if matched_rank == 1:
                e_bucket["top_1"] += 1
            if matched_rank is not None:
                e_bucket["top_k"] += 1
            if not candidates:
                e_bucket["no_result"] += 1

            q_text = str(pred.get("query") or q_row.get("incorrect_word") or "")
            len_key = _length_bucket(q_text)
            l_bucket = by_len.setdefault(len_key, {"total": 0, "top_1": 0, "top_k": 0})
            l_bucket["total"] += 1
            if matched_rank == 1:
                l_bucket["top_1"] += 1
            if matched_rank is not None:
                l_bucket["top_k"] += 1

            ops = q_row.get("operations_applied") or []
            if isinstance(ops, list):
                for op in ops:
                    op_name = str(op).strip().lower()
                    if op_name in ("insertion", "deletion", "substitution", "transposition"):
                        o_bucket = by_op.setdefault(
                            op_name, {"total": 0, "top_1": 0, "top_k": 0, "missing_target": 0}
                        )
                        o_bucket["total"] += 1
                        if matched_rank == 1:
                            o_bucket["top_1"] += 1
                        if matched_rank is not None:
                            o_bucket["top_k"] += 1
                        else:
                            o_bucket["missing_target"] += 1

            if matched_rank != 1 and len(failure_samples) < 10:
                failure_samples.append(
                    {
                        "query": q_text,
                        "expected_word": target_raw,
                        "edit_count": edit_cnt,
                        "operations_applied": ops if isinstance(ops, list) else [],
                        "top_predicted": str(candidates[0].get("term")) if candidates else None,
                        "matched_rank": matched_rank,
                        "failure_type": (
                            "no_result"
                            if not candidates
                            else ("ranking_error" if matched_rank is not None else "missing_target")
                        ),
                    }
                )

        def _rate(hits: int, denom: int) -> Optional[float]:
            return round(hits / float(denom), 6) if denom > 0 else None

        for bucket_map in (by_edit, by_len, by_op):
            for _, stats in bucket_map.items():
                tot = stats["total"]
                stats["top_1_rate"] = _rate(stats["top_1"], tot)
                stats["top_k_rate"] = _rate(stats["top_k"], tot)

        return {
            "algorithm": algorithm,
            "ground_truth_available": labeled > 0,
            "per_query_breakdown_available": True,
            "evaluated_queries": labeled,
            "top_1_accuracy": _rate(hits_1, labeled),
            "top_3_accuracy": _rate(hits_3, labeled) if experiment.top_k >= 3 else _rate(hits_k, labeled),
            "top_5_accuracy": _rate(hits_5, labeled) if experiment.top_k >= 5 else _rate(hits_k, labeled),
            "top_k_accuracy": _rate(hits_k, labeled),
            "mrr": round(rr_sum / float(labeled), 6) if labeled > 0 else None,
            "precision_at_k": round(precision_at_k_sum / float(labeled), 6) if labeled > 0 else None,
            "recall_at_k": _rate(hits_k, labeled),
            "candidate_recall_at_max_edit_distance": _rate(within_k_hits, within_k_total),
            "no_result_rate": _rate(taxonomy["no_result_error"], labeled),
            "empty_result_queries": taxonomy["no_result_error"],
            "top_k": experiment.top_k,
            "error_taxonomy": taxonomy,
            "by_edit_distance": by_edit,
            "by_query_length": by_len,
            "by_operation_type": by_op,
            "failure_samples": failure_samples,
        }
