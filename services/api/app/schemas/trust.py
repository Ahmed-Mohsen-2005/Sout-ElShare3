"""Hold-out benchmarks and validation results (blueprint 7.8, 14.1; tasks M2-09, M2-10).

No accuracy number exists until an evaluation has actually run: these types store measured results only.
"""
from datetime import datetime
from typing import Literal, Optional

from pydantic import Field

from .common import Id, Schema

QuestionType = Literal["binary", "categorical", "ordinal", "numeric"]


class Benchmark(Schema):
    id: Id
    dataset_version: str = Field(description="e.g. 'Arab Barometer Wave VII Egypt, v<checksum>'")
    question_id: str = Field(description="Variable name in the source codebook")
    question_text: str
    question_type: QuestionType
    answer_options: list[str] = []
    benchmark_split: Literal["holdout", "train", "validation"] = "holdout"
    used_in_persona_construction: Literal[False] = False  # a hold-out question never feeds the personas
    observed_distribution: dict[str, float] = Field(description="Weighted share per answer option")
    subgroup_distributions: dict[str, dict[str, float]] = Field({}, description="'Dimension=Value' -> distribution")
    weighted: bool = True
    evaluation_method: str = Field(description="Metric chosen for this question type, e.g. 'MAE in points'")
    source: str
    url: Optional[str] = None


class ValidationResult(Schema):
    id: Id
    benchmark_id: Id
    run_id: Optional[Id] = None
    model_version: str
    dataset_version: str
    simulated_distribution: dict[str, float]
    metrics: dict[str, float] = Field(description="e.g. {'mae_pts': 7.2, 'brier': 0.21}")
    subgroup_metrics: dict[str, dict[str, float]] = {}
    n_agents: int = Field(ge=1)
    evaluated_at: datetime
