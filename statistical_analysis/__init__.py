"""ArabicSpellBench Phase 09 Statistical Analysis & Visualization package."""

from statistical_analysis.ablation import AblationAnalyzer
from statistical_analysis.accuracy_analysis import AccuracyErrorAnalyzer
from statistical_analysis.analyzer.contracts import StatisticalTestConfig
from statistical_analysis.confidence_intervals import ConfidenceIntervalCalculator
from statistical_analysis.config import (
    MATPLOTLIB_AVAILABLE,
    NUMPY_AVAILABLE,
    PANDAS_AVAILABLE,
    SCIPY_AVAILABLE,
    AnalysisValidationError,
    AnalysisWorkspaceConfig,
    StatisticalAnalysisConfig,
    get_runtime_capabilities,
    validate_analysis_id,
)
from statistical_analysis.descriptive import DescriptiveStatisticsCalculator, compute_numeric_summary
from statistical_analysis.effect_sizes import EffectSizeCalculator
from statistical_analysis.hypothesis_testing import (
    HypothesisTester,
    compute_paired_permutation_test,
    compute_wilcoxon_signed_rank,
    holm_bonferroni_adjust,
)
from statistical_analysis.loader import ExperimentDataLoader
from statistical_analysis.report import StatisticalAnalysisPipeline
from statistical_analysis.scaling import ScalingAnalyzer, fit_log_log_scaling
from statistical_analysis.tables import ResearchTableExporter
from statistical_analysis.validator import ExperimentValidator
from statistical_analysis.visualizations import VisualizationGenerator

__all__ = [
    "AblationAnalyzer",
    "AccuracyErrorAnalyzer",
    "AnalysisValidationError",
    "AnalysisWorkspaceConfig",
    "ConfidenceIntervalCalculator",
    "DescriptiveStatisticsCalculator",
    "EffectSizeCalculator",
    "ExperimentDataLoader",
    "ExperimentValidator",
    "HypothesisTester",
    "MATPLOTLIB_AVAILABLE",
    "NUMPY_AVAILABLE",
    "PANDAS_AVAILABLE",
    "ResearchTableExporter",
    "SCIPY_AVAILABLE",
    "ScalingAnalyzer",
    "StatisticalAnalysisConfig",
    "StatisticalAnalysisPipeline",
    "StatisticalTestConfig",
    "VisualizationGenerator",
    "compute_numeric_summary",
    "compute_paired_permutation_test",
    "compute_wilcoxon_signed_rank",
    "fit_log_log_scaling",
    "get_runtime_capabilities",
    "holm_bonferroni_adjust",
    "validate_analysis_id",
]
