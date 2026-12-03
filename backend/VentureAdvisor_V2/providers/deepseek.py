import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse
from pydantic import Field
from .common import completion, structured
from ..schemas import CostInput, Finding, Model, Research, Section
from ..errors import V2Error
from ..prompts import read_prompt

logger = logging.getLogger("venture_v2.deepseek")

_MD_LINK_RE = re.compile(r"\[([^\]]{1,240})\]\((https?://[^\s)\"'>]+)\)")
_BARE_URL_RE = re.compile(r"(https?://[^\s)\"'>\]\}]+)")


class _ResearchPartA(Model):
    headline: str = Field(max_length=500)
    first_customers: Section
    competition: Section
    sourcing: Section
    unit_economics: Section
    assumptions: list[str] = Field(default_factory=list, max_length=30)
    missing_information: list[str] = Field(default_factory=list, max_length=30)


class _ResearchPartB(Model):
    working_capital: Section
    study_schedule: Section
    customer_acquisition: Section
    next_experiment: Section


class _ResearchPartC(Model):
    costs: CostInput = Field(default_factory=CostInput)
    cost_provenance: dict[str, Finding] = Field(default_factory=dict, max_length=20)


def _clean_url(raw: str) -> str:
    return raw.strip().rstrip(".,;:!?\"'”’")


def source_catalog(message, content: str | None = None):
    sources = {}

    def add(value, role):
        if isinstance(value, str):
            value = {"url": value}
        if not isinstance(value, dict):
            return
        raw_url = value.get("url") or value.get("link") or value.get("href")
        if not isinstance(raw_url, str):
            return
        url = _clean_url(raw_url)
        parsed = urlparse(url)
        if parsed.scheme not in ("https", "http") or not parsed.hostname or "." not in parsed.hostname:
            return
        source = sources.setdefault(url, {"id": f"s{len(sources)+1}", "url": url, "title": parsed.hostname,
                                          "domain": parsed.hostname, "accessed_at": datetime.now(timezone.utc).isoformat(),
                                          "published_at": None, "geography": None, "source_type": "other", "roles": []})
        if role not in source["roles"]:
            source["roles"].append(role)
        title = value.get("title") or value.get("name")
        if title and source["title"] == source["domain"]:
            source["title"] = str(title).strip()[:500]
        elif title:
            source["title"] = str(title).strip()[:500]
        published = value.get("published_at") or value.get("publish_date") or value.get("date")
        if published:
            source["published_at"] = str(published)[:100]

    for annotation in message.get("annotations") or []:
        if isinstance(annotation, dict):
            if annotation.get("type") == "url_citation":
                add(annotation.get("url_citation") or annotation, "cited")
            elif annotation.get("url"):
                add(annotation, "cited")

    for key, role in (("citations", "cited"), ("references", "cited"),
                      ("search_results", "search_result"), ("web_search_results", "search_result")):
        for item in message.get(key) or []:
            add(item, role)

    for step in message.get("server_tool_calls") or []:
        if not isinstance(step, dict):
            continue
        for hit in step.get("sources") or step.get("results") or []:
            add(hit, "search_result")
        for call in step.get("calls") or []:
            if not isinstance(call, dict):
                continue
            status = call.get("status")
            if status is not None and status not in ("completed", "success", "ok"):
                continue
            for hit in call.get("sources") or call.get("results") or []:
                add(hit, "search_result")
            if call.get("page"):
                add(call["page"], "opened")

    # Also extract explicit Markdown links / URLs cited in the web-search response text
    # when the provider embeds search URLs inline instead of structured annotations.
    if isinstance(content, str) and content:
        for title, url in _MD_LINK_RE.findall(content):
            add({"url": url, "title": title}, "cited")
        for url in _BARE_URL_RE.findall(content):
            add({"url": url}, "cited")

    return list(sources.values())[:100]


async def research(config, brief, stage):
    user = json.loads(brief)
    await stage("research")
    research_messages = [{"role": "system", "content": read_prompt("research.md")},
                         {"role": "user", "content": brief}]
    try:
        text, message, first = await completion(config.deepseek_base, config.deepseek_key, config.deepseek_model,
                                                research_messages, config, web=True)
    except V2Error as exc:
        # If deep-thinking tokens exhausted the output ceiling, retry web search without thinking
        # so the full token budget goes directly into the 8-section cited report.
        if exc.code != "provider_incomplete":
            raise
        text, message, first = await completion(config.deepseek_base, config.deepseek_key, config.deepseek_model,
                                                research_messages, config, web=True, thinking=False)
    sources = source_catalog(message, content=text)
    logger.info(
        "DeepSeek research catalog count=%d message_keys=%s",
        len(sources),
        sorted(k for k in message.keys() if k != "reasoning_content"),
    )
    prioritized_sources = sorted(
        sources,
        key=lambda s: (0 if ("cited" in s["roles"] or "opened" in s["roles"]) else 1, s["id"]),
    )[:35]
    await stage("normalize")

    use_sol = bool(config.sol_base and config.sol_key and config.sol_model)

    async def call(messages):
        if not use_sol:
            return await completion(
                config.deepseek_base, config.deepseek_key, config.deepseek_model,
                messages, config, temperature=0.1,
            )
        try:
            return await completion(
                config.sol_base, config.sol_key, config.sol_model,
                messages, config,
                token_field="max_completion_tokens",
                temperature=0.1,
                reasoning_effort="low",
            )
        except V2Error as exc:
            if exc.code == "provider_rejected" and "HTTP 400" in exc.message:
                return await completion(
                    config.sol_base, config.sol_key, config.sol_model,
                    messages, config,
                    token_field="max_completion_tokens",
                    temperature=None,
                    reasoning_effort=None,
                )
            raise

    norm_prompt = read_prompt("research_normalize.md")
    norm_context = {"research": text[:35000], "source_catalog": prioritized_sources, "input_snapshot": user}
    calls_meta = [first]
    try:
        output, second = await structured(call, Research, norm_prompt, norm_context)
        calls_meta.append(second)
    except V2Error as exc:
        if exc.code != "provider_incomplete":
            raise
        # Split rich 8-section JSON normalization into 3 balanced parallel calls so nothing is truncated.
        (part_a, meta_a), (part_b, meta_b), (part_c, meta_c) = await asyncio.gather(
            structured(
                call,
                _ResearchPartA,
                norm_prompt + "\n\nChỉ chuẩn hóa PHẦN 1 gồm: headline, 4 mục (first_customers, competition, sourcing, unit_economics), assumptions và missing_information.",
                norm_context,
            ),
            structured(
                call,
                _ResearchPartB,
                norm_prompt + "\n\nChỉ chuẩn hóa PHẦN 2 gồm: 4 mục (working_capital, study_schedule, customer_acquisition, next_experiment).",
                norm_context,
            ),
            structured(
                call,
                _ResearchPartC,
                norm_prompt + "\n\nChỉ chuẩn hóa PHẦN 3 gồm: costs và cost_provenance.",
                norm_context,
            ),
        )
        calls_meta.extend([meta_a, meta_b, meta_c])
        output = Research.model_validate({
            "headline": part_a.headline,
            "sections": {
                "first_customers": part_a.first_customers.model_dump(),
                "competition": part_a.competition.model_dump(),
                "sourcing": part_a.sourcing.model_dump(),
                "unit_economics": part_a.unit_economics.model_dump(),
                "working_capital": part_b.working_capital.model_dump(),
                "study_schedule": part_b.study_schedule.model_dump(),
                "customer_acquisition": part_b.customer_acquisition.model_dump(),
                "next_experiment": part_b.next_experiment.model_dump(),
            },
            "assumptions": part_a.assumptions,
            "missing_information": part_a.missing_information,
            "costs": part_c.costs.model_dump(),
            "cost_provenance": {k: v.model_dump() for k, v in part_c.cost_provenance.items()},
        })
    valid = {s["id"] for s in sources}
    accepted = output.model_dump()
    actual = {"weekly_hours": user["weekly_hours"]}
    for source_key, target in (("unit_cost_vnd", "unit_cost_vnd"), ("expected_price_vnd", "price_vnd")):
        value = user.get("user_overrides", {}).get(source_key)
        if value is not None and float(value).is_integer():
            actual[target] = int(value)
    if accepted["costs"]["period"] == "month":
        rent = user.get("user_overrides", {}).get("monthly_fixed_rent_vnd")
        if rent is not None and float(rent).is_integer():
            actual["fixed_cost_vnd"] = int(rent)
    for key, value in accepted["costs"].items():
        if value is None or key in ("unit", "period", "cash_events", "reserve_vnd") or key in actual:
            continue
        finding = accepted["cost_provenance"].get(key)
        web_supported = (
            finding
            and finding["basis"] == "web_source"
            and finding["source_ids"]
            and set(finding["source_ids"]) <= valid
        )
        assumption_supported = (
            finding
            and finding["basis"] == "assumption"
            and bool(str(finding.get("limitation", "")).strip())
        )
        if not (web_supported or assumption_supported) or finding["value"] != value:
            accepted["costs"][key] = None
            accepted["missing_information"].append("Chưa có xuất xứ đủ rõ cho " + key)
    for key, value in actual.items():
        accepted["costs"][key] = value
        accepted["cost_provenance"][key] = {"label": key, "value": value, "unit": "giờ/tuần" if key == "weekly_hours" else "VND",
                                            "basis": "user_input", "source_ids": [], "input_refs": ["weekly_hours" if key == "weekly_hours" else "user_overrides"],
                                            "assumption_ids": [], "observed_at": None, "limitation": "Số liệu người dùng cung cấp, chưa kiểm chứng thị trường."}
    # Intake does not contain an actual dated cash ledger or a business reserve figure.
    accepted["costs"]["cash_events"] = []
    accepted["costs"]["reserve_vnd"] = 0
    accepted["missing_information"].append(
        "Chưa có lịch tiền thực tế và khoản dự phòng kinh doanh; không coi số 0 tạm thời là đã xác minh.")
    for section in output.sections.model_dump().values():
        for finding in section["findings"]:
            if not set(finding["source_ids"]) <= valid:
                raise V2Error("source_reference", "Báo cáo dẫn nguồn ngoài catalog của lần nghiên cứu.", 503)
    return {**accepted, "sources": sources, "quality_status": "sources_need_verification" if any("cited" in s["roles"] or "opened" in s["roles"] for s in sources) else "insufficient_sources",
            "provider_meta": {"provider": "deepseek", "normalizer": "sol" if use_sol else "deepseek", "calls": calls_meta},
            "source_limitations": ["Nguồn được provider trả về; đối chiếu nội dung gốc trước quyết định chi tiền."]}
