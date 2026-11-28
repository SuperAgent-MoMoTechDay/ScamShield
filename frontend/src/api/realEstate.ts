import { getApiBaseUrl } from "./auth";

type Fields = Record<string, string | number | null>;

export interface RealEstateReport {
  page_count: number;
  document: {
    document_type: string;
    property_info: Fields;
    legal_info: Fields;
    investment_info: Fields;
    missing_information: string[];
    planning_reference?: { decision_number: string; issue_date: string; project_name: string };
  };
  risk: {
    risk_score: number;
    verdict: string;
    triggered_rules: { rule_id: string; severity: string; title: string; detail: string }[];
    llm_risk_findings: {
      category: string;
      severity: string;
      description: string;
      source_page: number | null;
      evidence_text: string | null;
    }[];
    company_verification?: { company_name: string | null; summary: string; sources: string[] };
  };
  planning: {
    status: string;
    sources: { title: string; url: string; snippet: string; decision_reference_matched: boolean }[];
  };
  verification_checklist: string[];
}

export async function analyzeRealEstate(files: File[], includeWeb: boolean): Promise<RealEstateReport> {
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  body.set("include_web", String(includeWeb));
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}/api/real-estate/analyze`, {
      method: "POST",
      body,
    });
  } catch {
    throw new Error("Không kết nối được với máy chủ phân tích hồ sơ. Hãy thử lại.");
  }
  const result = await response.json().catch(() => null);
  if (!response.ok || !result?.document || !result?.planning) {
    throw new Error(typeof result?.detail === "string" ? result.detail : "Chưa nhận được kết quả rà soát. Hãy thử lại.");
  }
  return result;
}
