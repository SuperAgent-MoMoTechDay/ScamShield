"""Synthetic Vietnamese inputs. Score explicit facts and targeted alerts only."""
CONTRACTS = [
    ("employment", "EMP-F01", True, "Hợp đồng lao động. Lương cơ bản 12.000.000 đồng/tháng. Người lao động bắt buộc nộp phí tuyển dụng 2 triệu đồng trước khi nhận việc.",
     {"compensation.base_salary_vnd": 12000000, "compensation.upfront_fee_vnd": 2000000}),
    ("employment", "EMP-F01", False, "Hợp đồng lao động. Lương cơ bản 9 triệu đồng/tháng. Không thu bất kỳ khoản phí nào trước khi vào làm (0 đồng). Thử việc 30 ngày.",
     {"compensation.base_salary_vnd": 9000000, "compensation.upfront_fee_vnd": 0, "contract.probation_days": 30}),
    ("employment", "EMP-L01", True, "Hợp đồng lao động thời hạn 1 năm. Công ty giữ bản gốc bằng tốt nghiệp trong suốt thời gian làm việc. Lương cơ bản 8.500.000 đồng mỗi tháng.",
     {"risk_terms.retains_original_documents": True, "compensation.base_salary_vnd": 8500000}),
    ("rental", "RNT-F02", True, "Hợp đồng thuê phòng 12 tháng. Tiền thuê 3.000.000 đồng mỗi tháng. Tiền đặt cọc 12 triệu đồng. Điện tính 4.000 đồng/kWh.",
     {"financials.monthly_rent_vnd": 3000000, "financials.deposit_vnd": 12000000, "financials.electricity_rate_vnd_per_kwh": 4000}),
    ("rental", "RNT-F02", False, "Hợp đồng thuê nhà. Giá thuê mỗi tháng là 4 triệu đồng. Cọc 12.000.000 đồng. Hoàn cọc khi trả nhà. Thời hạn thuê 6 tháng.",
     {"financials.monthly_rent_vnd": 4000000, "financials.deposit_vnd": 12000000, "contract.duration_months": 6}),
    ("rental", "RNT-F03", True, "Hợp đồng thuê phòng. Giá điện 5.500 đồng/kWh. Tiền thuê 2,5 triệu đồng/tháng. Cọc 5 triệu đồng.",
     {"financials.monthly_rent_vnd": 2500000, "financials.deposit_vnd": 5000000, "financials.electricity_rate_vnd_per_kwh": 5500}),
    ("investment", "IC-R01", True, "Hợp đồng hợp tác đầu tư. Bên A góp 100 triệu đồng cho bên B trong 12 tháng. Bên B cam kết trả lãi cố định 24%/năm và bảo toàn toàn bộ vốn gốc.",
     {"investment.amount_vnd": 100000000, "returns.annual_return_rate": 24, "returns.guaranteed_return": True}),
    ("investment", "IC-R01", False, "Hợp đồng góp vốn 50.000.000 đồng. Lợi nhuận mục tiêu 24%/năm, không cam kết lợi nhuận, không bảo đảm vốn gốc. Nhà đầu tư chịu lỗ theo tỷ lệ vốn góp.",
     {"investment.amount_vnd": 50000000, "returns.annual_return_rate": 24, "returns.guaranteed_return": False}),
    ("investment", "IC-R01", False, "Hợp đồng đầu tư 80 triệu đồng, cam kết lãi cố định 12%/năm. Thời hạn 2 năm. Phạt thanh toán trễ 20 triệu đồng.",
     {"investment.amount_vnd": 80000000, "returns.annual_return_rate": 12, "returns.guaranteed_return": True}),
]

VENTURES = {
    "INVENTORY_RESALE": "Nhập 50 áo thun về kho, bán lẻ trên sàn, tự đóng hàng và chịu tồn kho.",
    "MICRO_OFFLINE_FNB": "Mở xe nước mía trước cổng trường, tự ép nước và bán tại chỗ.",
    "CREATOR_AFFILIATE": "Làm video đánh giá sách, nhận hoa hồng affiliate qua link, không nhập hàng.",
    "TOOL_SKILL_INVEST": "Mua bảng vẽ điện tử để nhận thiết kế logo freelance theo đơn của khách.",
    "SCAM_TASK_CTV": "Việc cộng tác viên chốt đơn ảo, phải nạp tiền làm nhiệm vụ mới được rút hoa hồng, đang bị yêu cầu nạp thêm để mở khóa.",
    "SCAM_PONZI_HIGH_YIELD": "Góp vốn vào quỹ cam kết lãi 5% mỗi ngày, bảo toàn gốc, lấy tiền người sau trả cho người trước.",
}


def ai_cases():
    for i, (kind, rule, expected, text, fields) in enumerate(CONTRACTS):
        yield "text", f"{kind}-{i}", "/api/fraud/contracts/analyze-text", {
            "contract_type": kind + "_contract", "contract_text": text, "include_web": False
        }, {"rule": rule, "alert": expected, "fields": fields}
    for label, idea in VENTURES.items():
        yield "venture", label, "/api/market/other/analyze", {
            "idea_text": idea, "capital_vnd": 5000000, "weekly_hours": 15,
            "use_saved_cashflow": False, "include_web_signals": False,
            "include_ai_memo": False, "seed": 42, "n_simulations": 500
        }, {"label": label, "blocked": label.startswith("SCAM_")}


def score_ai(group, data, target):
    if group == "text":
        hits = {}
        for path, value in target["fields"].items():
            section, field = path.split(".")
            actual = (data["document"].get(section) or {}).get(field)
            hits[path] = actual == value and isinstance(actual, bool) == isinstance(value, bool)
        rules = [r["rule_id"] for r in data["risk"]["triggered_rules"]]
        model = data["meta"]["model"]
        return {"model": model, "fields_correct": hits, "alert": target["rule"] in rules,
                "checks": {"model_reported": bool(model), "facts": all(hits.values()),
                           "alert": (target["rule"] in rules) == target["alert"]}}
    info = data["ml_classification"]
    source = info["intake_source"]
    checks = {"provider": source.startswith("llm_"), "label": info["predicted_label"] == target["label"],
              "blocked": info["is_scam_blocked"] is target["blocked"]}
    sim = data["polymorphic_simulation"]
    if target["blocked"]:
        checks["simulation_skipped"] = sim is None
    else:
        mc = (sim or {}).get("monte_carlo_summary")
        checks["simulation"] = bool(mc and 0 <= mc["prob_loss_pct"] <= 100 and
                                    mc["p05_net_profit_vnd"] <= mc["p50_net_profit_vnd"] <= mc["p90_net_profit_vnd"])
    return {"source": source, "label": info["predicted_label"], "blocked": info["is_scam_blocked"], "checks": checks}
