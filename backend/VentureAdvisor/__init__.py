"""ScamSheild VentureAdvisor — Neuro-Symbolic LLM + Polymorphic Monte Carlo Engine.

Module tư vấn và thẩm định rủi ro cho phân nhánh đầu tư/kinh doanh nhỏ ("other") của sinh viên:
    - Layer 1 (`llm_intake.py`): Structured LLM Intake (gpt-6-luna + deepseek-flash fallback + offline rule fallback) & Hard Python Guardrails.
    - Layer 2 (`market_intelligence.py`): Curated Tier 1 Benchmarks + Conditional Tier 2 WebSearch + Parameter Imputation.
    - Layer 3 (`simulators.py`): 5 Polymorphic Monte Carlo Simulators (2,000 paths NumPy) + Opportunity Cost Matrix.
    - Layer 4 (`rules.py`): Student Cashflow Stress-Test + Quantitative OTH-* Rule Engine.
    - Layer 5 (`pipeline.py`): Unified Playbook, Ecosystem Linker & Optional Devil's Advocate AI Memo.
"""

from .llm_intake import (
    ARCHETYPE_LABELS_VI,
    LEGIT_ARCHETYPES,
    SCAM_BLOCK_THRESHOLD,
    SCAM_LABELS,
    SCAM_SCHEME_LABELS_VI,
    SCAM_WARN_THRESHOLD,
    VALID_LABELS,
    VentureIntakeLLMClient,
    VentureIntakeResult,
    fallback_local_intake,
    needs_semantic_reintake,
    rescreen_intake_with_updates,
    run_venture_intake,
    validate_and_enforce_intake_guardrails,
)
from .market_intelligence import (
    fetch_live_market_signals,
    get_category_benchmark,
    impute_missing_parameters,
    list_all_benchmarks,
    load_venture_benchmarks,
)
from .pipeline import (
    VentureDevilAdvocateMemoGenerator,
    analyze_other_investment,
    build_validation_playbook,
    clear_venture_intake_cache,
)
from .rules import evaluate_venture_rules, stress_test_student_cashflow
from .seven_step_engine import (
    apply_inputs_and_clarifications,
    build_clarification_questions,
    build_decision_and_experiment,
    clear_venture_market_cache,
    compute_market_scope_fingerprint,
    compute_traceable_economics,
    evaluate_resource_fit,
    resolve_market_references,
    should_defer_search_for_clarification,
)
from .simulators import build_opportunity_cost_matrix, run_polymorphic_simulation

__all__ = [
    "ARCHETYPE_LABELS_VI",
    "LEGIT_ARCHETYPES",
    "SCAM_BLOCK_THRESHOLD",
    "SCAM_LABELS",
    "SCAM_SCHEME_LABELS_VI",
    "SCAM_WARN_THRESHOLD",
    "VALID_LABELS",
    "VentureDevilAdvocateMemoGenerator",
    "VentureIntakeLLMClient",
    "VentureIntakeResult",
    "analyze_other_investment",
    "apply_inputs_and_clarifications",
    "build_clarification_questions",
    "build_decision_and_experiment",
    "build_opportunity_cost_matrix",
    "build_validation_playbook",
    "clear_venture_intake_cache",
    "clear_venture_market_cache",
    "compute_market_scope_fingerprint",
    "compute_traceable_economics",
    "evaluate_resource_fit",
    "evaluate_venture_rules",
    "fallback_local_intake",
    "fetch_live_market_signals",
    "get_category_benchmark",
    "impute_missing_parameters",
    "list_all_benchmarks",
    "load_venture_benchmarks",
    "needs_semantic_reintake",
    "rescreen_intake_with_updates",
    "resolve_market_references",
    "run_polymorphic_simulation",
    "run_venture_intake",
    "should_defer_search_for_clarification",
    "stress_test_student_cashflow",
    "validate_and_enforce_intake_guardrails",
]
