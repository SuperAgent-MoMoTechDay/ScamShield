"""Main Venture Advisor V2 Orchestrator: Intake/Clarification -> Reference Gate -> Readiness -> Engine -> Explainability."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Union

from backend.DataContract.data_contracts import PersonalCashflow

from ..llm_intake import VentureIntakeLLMClient
from ..rules import DEFAULT_STUDENT_MIN_RESERVE_MONTHS, stress_test_student_cashflow
from .config import (
    V2_ENGINE_VERSION,
    V2_INTAKE_PROMPT_VERSION,
    V2_MEMO_PROMPT_VERSION,
    V2_RULES_VERSION,
    V2_SCHEMA_VERSION,
)
from .engine import (
    DEFAULT_HORIZON_MONTHS,
    compute_breakeven,
    compute_scenarios_and_sensitivity,
    compute_trial_budget,
    compute_unit_economics,
)
from .explainability import build_explanations, build_verification_checklist
from .intake import (
    apply_profile_updates,
    detect_profile_contradictions,
    generate_clarification_questions,
    run_v2_structured_intake,
    screen_scam_signals_v2,
)
from .memo import VentureV2MemoGenerator
from .readiness import evaluate_readiness
from .reference_data import select_references_for_profile
from .schemas import (
    BusinessModelScope,
    ChannelMixItem,
    ClarificationAnswerInput,
    ReferenceCatalogV2,
    RequestStatus,
    VentureProfileV2,
    VentureV2IntakeResponse,
    VentureV2Report,
    VentureV2VersionMeta,
    utc_now_iso,
)


async def run_v2_intake_step(
    *,
    idea_text: Optional[str] = None,
    capital_vnd: Optional[float] = None,
    weekly_hours: Optional[float] = None,
    existing_profile: Optional[VentureProfileV2] = None,
    answers: Optional[List[ClarificationAnswerInput]] = None,
    channel_mix: Optional[List[ChannelMixItem]] = None,
    business_model_scope: Optional[BusinessModelScope] = None,
    edit_source: str = "clarification_answer",
    llm_client: Optional[VentureIntakeLLMClient] = None,
    catalog: Optional[ReferenceCatalogV2] = None,
    as_of_date: Optional[date] = None,
) -> VentureV2IntakeResponse:
    """Create or iteratively refine a VentureProfileV2 with revision tracking and top 2-3 clarification questions."""
    stale_previous = False

    if existing_profile is None:
        if not idea_text or len(idea_text.strip()) < 5:
            raise ValueError("Cần nhập mô tả phương án ít nhất 5 ký tự khi khởi tạo hồ sơ V2.")
        (
            profile,
            scam,
            request_status,
            request_status_message,
            intake_source,
            intake_model,
        ) = await run_v2_structured_intake(
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
            llm_client=llm_client,
        )
        # If initial request ALSO passed structured answers/channel_mix, apply them cleanly
        if answers or channel_mix is not None or business_model_scope is not None:
            profile, changed = apply_profile_updates(
                profile,
                answers=answers,
                channel_mix=channel_mix,
                business_model_scope=business_model_scope,
                source=edit_source,
            )
            stale_previous = bool(changed)
    else:
        profile = existing_profile.model_copy(deep=True)
        if idea_text and idea_text.strip() and idea_text.strip() != profile.idea_text:
            profile.idea_text = " ".join(idea_text.strip().split())
            stale_previous = True

        # Optional top-level capital/hours overrides if passed alongside answers
        merged_answers = list(answers or [])
        if capital_vnd is not None and not any(a.field_path == "resources.capital_vnd" for a in merged_answers):
            merged_answers.append(ClarificationAnswerInput(field_path="resources.capital_vnd", value=capital_vnd))
        if weekly_hours is not None and not any(a.field_path == "resources.weekly_hours" for a in merged_answers):
            merged_answers.append(ClarificationAnswerInput(field_path="resources.weekly_hours", value=weekly_hours))

        profile, changed = apply_profile_updates(
            profile,
            answers=merged_answers,
            channel_mix=channel_mix,
            business_model_scope=business_model_scope,
            source=edit_source,
        )
        stale_previous = stale_previous or bool(changed)
        scam = screen_scam_signals_v2(profile.idea_text)
        request_status = "ok"
        request_status_message = None
        intake_source = "structured_update"
        intake_model = None

    ref_selection = select_references_for_profile(
        profile,
        catalog=catalog,
        as_of_date=as_of_date,
    )
    readiness = evaluate_readiness(profile, ref_selection)
    conflict_params = [c.parameter_key for c in ref_selection.conflicts]
    questions = generate_clarification_questions(
        profile,
        scam_status=scam.status,
        max_questions=3,
        conflict_parameters=conflict_params,
    )

    return VentureV2IntakeResponse(
        schema_version=V2_SCHEMA_VERSION,
        request_status=request_status,
        request_status_message=request_status_message,
        readiness_status=readiness.status,
        readiness_summary=readiness.summary,
        scam_alert_status=scam.status,
        scam_screening=scam,
        profile=profile,
        clarification_questions=questions,
        missing_for_unit_economics=readiness.missing_for_unit_economics,
        missing_for_scenarios=readiness.missing_for_scenarios,
        out_of_scope_info=readiness.out_of_scope_info,
        intake_source=intake_source,
        intake_model=intake_model,
        stale_previous_analysis=stale_previous,
    )


async def analyze_venture_v2(
    *,
    profile: Optional[VentureProfileV2] = None,
    idea_text: Optional[str] = None,
    capital_vnd: Optional[float] = None,
    weekly_hours: Optional[float] = None,
    personal_cashflow: Optional[Union[PersonalCashflow, Dict[str, Any]]] = None,
    minimum_reserve_months: int = DEFAULT_STUDENT_MIN_RESERVE_MONTHS,
    horizon_months: int = DEFAULT_HORIZON_MONTHS,
    include_ai_memo: bool = False,
    parent_analysis_id: Optional[str] = None,
    llm_client: Optional[VentureIntakeLLMClient] = None,
    memo_generator: Optional[VentureV2MemoGenerator] = None,
    catalog: Optional[ReferenceCatalogV2] = None,
    as_of_date: Optional[date] = None,
) -> VentureV2Report:
    """Execute full Venture Advisor V2 deterministic analysis pipeline.

    Backend always re-evaluates anti-scam guardrails, contradictions, reference freshness/scope,
    and readiness authoritatively (never trusting client-supplied 'verified' flags).
    """
    request_status: RequestStatus = "ok"
    request_status_message: Optional[str] = None
    intake_source: Optional[str] = "profile_snapshot"
    intake_model: Optional[str] = None

    if profile is None:
        if not idea_text or len(idea_text.strip()) < 5:
            raise ValueError("Cần cung cấp 'profile' hoặc 'idea_text' (ít nhất 5 ký tự).")
        intake_res = await run_v2_intake_step(
            idea_text=idea_text,
            capital_vnd=capital_vnd,
            weekly_hours=weekly_hours,
            llm_client=llm_client,
            catalog=catalog,
            as_of_date=as_of_date,
        )
        working_profile = intake_res.profile
        scam = intake_res.scam_screening
        request_status = intake_res.request_status
        request_status_message = intake_res.request_status_message
        intake_source = intake_res.intake_source
        intake_model = intake_res.intake_model
    else:
        working_profile = profile.model_copy(deep=True)
        # Re-run deterministic contradiction check and anti-scam screening authoritatively
        working_profile.contradictions = detect_profile_contradictions(working_profile)
        scam = screen_scam_signals_v2(working_profile.idea_text)

    effective_date = as_of_date if as_of_date is not None else datetime.now(timezone.utc).date()
    ref_selection = select_references_for_profile(
        working_profile,
        catalog=catalog,
        as_of_date=effective_date,
    )
    readiness = evaluate_readiness(working_profile, ref_selection)
    conflict_params = [c.parameter_key for c in ref_selection.conflicts]
    questions = generate_clarification_questions(
        working_profile,
        scam_status=scam.status,
        max_questions=3,
        conflict_parameters=conflict_params,
    )

    # Personal cashflow stress-test (strictly liquidity vs capital & reserve months, NO Monte Carlo VaR95)
    planned_capital = working_profile.resources.capital_vnd.value
    personal_cf_stress: Optional[Dict[str, Any]] = None
    if planned_capital is not None:
        personal_cf_stress = stress_test_student_cashflow(
            capital_vnd=float(planned_capital),
            sim_result=None,
            personal_cashflow=personal_cashflow,
            minimum_reserve_months=minimum_reserve_months,
        )

    unit_econ = None
    cost_struct = None
    breakeven = None
    scenarios = []
    sensitivity = []
    trial_budget = None

    # Only run financial calculations when NOT scam-blocked and readiness permits!
    if scam.status == "blocked":
        trial_budget = compute_trial_budget(
            working_profile,
            unit_econ=None,
            personal_cashflow_stress=personal_cf_stress,
            scam_blocked=True,
        )
    elif readiness.status in {"unit_economics_only", "scenario_ready"}:
        unit_econ, cost_struct = compute_unit_economics(
            working_profile,
            ref_selection,
            catalog=catalog,
        )
        breakeven = compute_breakeven(working_profile, unit_econ)
        if readiness.status == "scenario_ready":
            scenarios, sensitivity = compute_scenarios_and_sensitivity(
                working_profile,
                unit_econ,
                cost_struct,
                horizon_months=max(1, min(12, int(horizon_months))),
            )
        trial_budget = compute_trial_budget(
            working_profile,
            unit_econ=unit_econ,
            personal_cashflow_stress=personal_cf_stress,
            scam_blocked=False,
        )
    elif readiness.status == "needs_clarification":
        trial_budget = compute_trial_budget(
            working_profile,
            unit_econ=None,
            personal_cashflow_stress=personal_cf_stress,
            scam_blocked=False,
        )

    explanations = build_explanations(
        profile=working_profile,
        readiness_status=readiness.status,
        scam_screening=scam,
        reference_selection=ref_selection,
        unit_econ=unit_econ,
        cost_struct=cost_struct,
        breakeven=breakeven,
        scenarios=scenarios,
        trial_budget=trial_budget,
        personal_cashflow_stress=personal_cf_stress,
    )

    checklist = build_verification_checklist(
        profile=working_profile,
        readiness_status=readiness.status,
        scam_screening=scam,
        reference_selection=ref_selection,
        unit_econ=unit_econ,
        scenarios=scenarios,
    )

    report = VentureV2Report(
        schema_version=V2_SCHEMA_VERSION,
        request_status=request_status,
        request_status_message=request_status_message,
        readiness_status=readiness.status,
        readiness_summary=readiness.summary,
        missing_for_unit_economics=readiness.missing_for_unit_economics,
        missing_for_scenarios=readiness.missing_for_scenarios,
        scam_alert_status=scam.status,
        scam_screening=scam,
        profile=working_profile,
        clarification_questions=questions,
        reference_selection=ref_selection,
        unit_economics=unit_econ,
        breakeven=breakeven,
        scenarios=scenarios,
        sensitivity=sensitivity,
        trial_budget=trial_budget,
        personal_cashflow_stress=personal_cf_stress,
        explanations=explanations,
        verification_checklist=checklist,
        out_of_scope_info=readiness.out_of_scope_info,
        versions=VentureV2VersionMeta(
            schema_version=V2_SCHEMA_VERSION,
            engine_version=V2_ENGINE_VERSION,
            rules_version=V2_RULES_VERSION,
            catalog_version=ref_selection.catalog_version,
            intake_prompt_version=V2_INTAKE_PROMPT_VERSION,
            memo_prompt_version=V2_MEMO_PROMPT_VERSION,
            intake_source=intake_source,
            intake_model=intake_model,
            as_of_date=effective_date.isoformat(),
            analyzed_at=utc_now_iso(),
            profile_revision=working_profile.revision,
        ),
        ai_memo=None,
        parent_analysis_id=parent_analysis_id,
    )

    if include_ai_memo:
        gen = memo_generator if memo_generator is not None else VentureV2MemoGenerator()
        report.ai_memo = await gen.generate_memo(report)

    return report
