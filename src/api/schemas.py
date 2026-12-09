"""Typed response models (Pydantic v2). Wording: relative ranking / regional percentile only."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

INTERPRETATION = (
    "Prospectivity score 0-100 is a relative ranking within this region (regional percentile given), "
    "not a probability. It ranks cells by mapped mineral-system evidence only."
)


class Components(BaseModel):
    source: float
    energy: float
    pathway: float
    deposition: float


class Driver(BaseModel):
    kind: Literal["layer", "component"] = Field(description="supporting layer or limiting component")
    name: str = Field(description="layer column (e.g. 'S6') or component name")
    component: Literal["source", "energy", "pathway", "deposition"]
    points: float = Field(description="score points: + supporting (above floor), - limiting (below 100)")
    text: str


class Coverage(BaseModel):
    confidence: Literal["high", "medium", "low"]
    missing_layers: list[str]
    thin_layers: list[str]
    flags: list[str] = Field(description="missing, thin, edge, far, unstable, disagree, offshore")
    reasons: list[str]
    footprint_frac: float
    dist_known_iocg_km: float = Field(description="to nearest known strict-IOCG cell (validation context)")
    dist_any_deposit_km: float = Field(description="to nearest Appendix A deposit of any class")
    offshore: bool = Field(description="inside the APPROXIMATE hand-drawn Gulf polygon (not data-derived)")


class CellSummary(BaseModel):
    cell_id: str
    lat: float = Field(description="cell-centre latitude (EPSG:4283)")
    lon: float = Field(description="cell-centre longitude (EPSG:4283)")
    score: float = Field(ge=0, le=100, description="baseline prospectivity score (primary)")
    percentile: float = Field(ge=0, le=100, description="regional percentile of the score")
    components: Components
    confidence: Literal["high", "medium", "low"]
    model_version: str
    interpretation: str = INTERPRETATION


class Decomposition(BaseModel):
    floor_score: float = Field(description="score with no evidence in any component (all at epsilon)")
    deductions: Components = Field(description="points below 100 per component; sum = 100 - score")
    component_gains: Components = Field(description="points above the floor per component")
    layer_points: dict[str, float] = Field(
        description="points above the floor per layer (non-zero only); sum = score - floor_score"
    )
    identity: str = "score = 100 - sum(deductions) = floor_score + sum(layer_points)"


class EnsembleDisagreement(BaseModel):
    member_logodds_std: float = Field(description="std of the members' log-odds for this cell")
    member_percentile_std: float = Field(description="std of the members' regional percentiles (points)")
    note: str = (
        "Disagreement between ensemble members trained on different background samples. Not calibrated "
        "predictive uncertainty and not geological survey coverage."
    )


class MLExplanation(BaseModel):
    model_version: str
    percentile: float = Field(description="regional percentile of the model's log-odds ranking value")
    log_odds: float
    intercept: float = Field(
        description="intercept (Models A/B) or, for PU bagging, the ensemble log-odds of the reference cell"
    )
    component_contributions: Components = Field(
        description="exact contributions to log_odds summed per component; sum + intercept = log_odds"
    )
    attribution: str = "linear: coef x standardised feature vs the training-mean cell"
    feature_contributions: dict[str, float] | None = Field(
        default=None, description="per-layer contributions (PU bagging only); sum + intercept = log_odds"
    )
    top_drivers: list[str] | None = Field(default=None, description="largest |layer contributions| in words")
    ensemble_disagreement: EnsembleDisagreement | None = None


class Uncertainty(BaseModel):
    refit_pct_std: float = Field(description="Model A percentile std over 55 refits")
    refit_p10_p90_width: float
    top10_share: float = Field(description="share of refits ranking the cell in the regional top 10 %")
    note: str = "Refit instability of the data-driven ranking; not an extrapolation measure."


class MLBlock(BaseModel):
    model_A: MLExplanation
    model_B: MLExplanation
    model_PUBAG: MLExplanation | None = Field(
        default=None, description="PU bagging (experimental comparison; absent in older artefacts)"
    )
    uncertainty: Uncertainty
    note: str = (
        "Data-driven comparisons; not the primary score. Model A failed the leave-one-district-out "
        "test; PU bagging did not meet the model-selection rule (reports/validation.md)."
    )


class GAModel(BaseModel):
    final: float
    components: Components


class GAReference(BaseModel):
    comprehensive: GAModel
    consistently_mapped: GAModel


class Reference(BaseModel):
    ga_potential: GAReference
    note: str = (
        "Geoscience Australia potential values (2 km cell mean, 0-1), read-only for comparison; "
        "never used in scoring. GA built its maps knowing deposit locations."
    )


class Explanation(CellSummary):
    top_drivers: list[str] = Field(description="three plain-language layer/component drivers")
    drivers: list[Driver]
    decomposition: Decomposition
    coverage: Coverage
    ml: MLBlock
    reference: Reference
    layer_values: dict[str, float | None] = Field(description="cell value of every input layer (0-1)")


class Target(BaseModel):
    rank: int
    cell_id: str
    lat: float
    lon: float
    score: float = Field(description="baseline prospectivity score (primary)")
    percentile: float = Field(description="regional percentile of the baseline score")
    confidence: Literal["high", "medium", "low"]
    dist_any_deposit_km: float
    reason: str
    top_drivers: list[str]
    model_percentile: float | None = Field(
        default=None, description="regional percentile under the ranking model (when not the baseline)"
    )
    tiebreak_model_A_percentile: float | None = Field(
        default=None,
        description="baseline ranking only: Model A regional percentile, first tie-break key (higher first)",
    )
    tiebreak_refit_pct_std: float | None = Field(
        default=None,
        description="baseline ranking only: Model A refit spread (percentile points), second tie-break key "
        "(lower first)",
    )


RankingModel = Literal["baseline", "model_PUBAG"]


class TargetsResponse(BaseModel):
    model: RankingModel = Field(default="baseline", description="model whose ranking ordered the targets")
    n_requested: int
    n_returned: int
    min_km_from_known: float
    min_separation_km: float
    bbox: list[float] | None
    include_offshore: bool
    ranking: str
    targets: list[Target]
    interpretation: str = INTERPRETATION


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    model_versions: dict[str, str]
    llm_provider: str
    missing_artefacts: list[str]
    detail: str


class Meta(BaseModel):
    region: dict
    grid: dict
    crs: dict
    sources: list[dict]
    model_versions: dict[str, str]
    primary_score: str
    validation: dict
    confidence_counts: dict[str, int]
    attribution: str
    interpretation: str = INTERPRETATION


class ModelInfo(BaseModel):
    name: str
    version: str
    role: Literal["served", "comparison", "experimental"]
    description: str
    attribution: str
    validation: dict = Field(description="spatial-CV results for this model (out-of-fold only)")
    selection: dict | None = Field(default=None, description="model-selection rule outcome (candidates only)")


class ModelsResponse(BaseModel):
    served_model: str
    selection_rule: str
    models: list[ModelInfo]
    interpretation: str = INTERPRETATION


class LayerInfo(BaseModel):
    name: str
    title: str
    description: str
    url: str
    bounds: list[float] = Field(description="[west, south, east, north] lon/lat")
    coordinates: list[list[float]] = Field(description="MapLibre image corners: TL, TR, BR, BL")
    width: int
    height: int
    legend: dict


# ------------------------------------------------------------ analyst (POST /ask) ------------------
class AskContext(BaseModel):
    lat: float = Field(description="map-selected cell latitude (EPSG:4283); answers 'this cell' / 'here'")
    lon: float = Field(description="map-selected cell longitude (EPSG:4283)")


class AskTurn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    context: AskContext | None = None
    history: list[AskTurn] = Field(
        default_factory=list,
        max_length=6,
        description="earlier turns of THIS conversation (oldest first), kept by the client; context for the "
        "LLM only - their numbers are never accepted as evidence, so facts are re-fetched with tools",
    )


class ToolCallTrace(BaseModel):
    name: str
    args: dict
    ok: bool
    ms: float
    error: str | None = None


class Grounding(BaseModel):
    grounded: bool
    numbers_checked: list[str]
    unsupported: list[str] = Field(description="numbers not found in tool outputs, the question or constants")
    wording_violations: list[str] = Field(
        description="sentences presenting the score as a probability, AUC as accuracy, targets as guaranteed "
        "or unlabelled cells as confirmed negatives"
    )
    mislabeled: list[str] = Field(
        default_factory=list,
        description="numbers labelled as a score / percentile / AUC that match only tool values of another "
        "kind",
    )


class Citation(BaseModel):
    label: str
    cell_id: str
    lat: float
    lon: float


class AskAttempt(BaseModel):
    provider: str
    model: str
    stage: Literal["initial", "regenerated", "withheld"] = "initial"
    ok: bool
    answer: str | None
    grounding: Grounding | None
    tool_calls: list[ToolCallTrace]
    error: str | None


class AskResponse(BaseModel):
    answer: str
    provider: Literal["deterministic", "ollama", "groq"] = Field(
        description="provider that produced the answer (groq: opt-in hosted provider)"
    )
    requested_provider: str = Field(description="LLM_PROVIDER setting")
    fallback_used: bool
    fallback_reason: str | None
    llm_model: str | None = Field(
        default=None, description="exact LLM model identifier when an LLM produced the answer"
    )
    regenerated: bool = Field(
        default=False, description="the LLM's first answer failed grounding and was rewritten once"
    )
    route: Literal["policy_guard", "tools"] = Field(
        description="policy_guard: override / probability / price / unavailable-data questions, always "
        "answered deterministically"
    )
    intent: str | None
    grounded: bool = Field(
        description="every number in the answer is supported by this request's tool outputs"
    )
    grounding: Grounding
    tool_calls: list[ToolCallTrace]
    citations: list[Citation] = Field(description="cells referenced by the answer (pan/zoom targets)")
    attempts: list[AskAttempt] = Field(description="rejected/failed LLM attempts before a fallback")
    model_version: str
    latency_ms: float
    interpretation: str = INTERPRETATION
