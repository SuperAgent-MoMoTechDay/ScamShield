export type WorkspaceModuleKey = "fraud" | "real-estate" | "venture";

export interface CaseRouteQuery {
  conversationId: string | null;
  analysisId: string | null;
}

export const MODULE_BASE_PATHS: Record<WorkspaceModuleKey, string> = {
  fraud: "/fraud-detection",
  "real-estate": "/real-estate",
  venture: "/venture-advisor",
};

export function normalizePathname(pathname: string): string {
  const clean = pathname.split("?")[0].split("#")[0];
  return clean.replace(/\/+$/, "") || "/";
}

export function splitUrlParts(target: string): {
  pathname: string;
  search: string;
  hash: string;
} {
  try {
    const parsed = new URL(target, window.location.origin);
    return {
      pathname: normalizePathname(parsed.pathname),
      search: parsed.search,
      hash: parsed.hash,
    };
  } catch {
    const [withoutHash, hashPart] = target.split("#");
    const [pathPart, searchPart] = withoutHash.split("?");
    return {
      pathname: normalizePathname(pathPart || "/"),
      search: searchPart ? `?${searchPart}` : "",
      hash: hashPart ? `#${hashPart}` : "",
    };
  }
}

export function parseCaseQuery(search: string): CaseRouteQuery {
  const params = new URLSearchParams(search);
  const rawConv = params.get("conversation")?.trim() ?? "";
  const rawAnalysis = params.get("analysis")?.trim() ?? "";

  // Restrict IDs to safe opaque token characters to avoid malformed URLs
  const safeId = (val: string): string | null => {
    if (!val || val.length > 160) return null;
    return /^[A-Za-z0-9._:-]+$/.test(val) ? val : null;
  };

  return {
    conversationId: safeId(rawConv),
    analysisId: safeId(rawAnalysis),
  };
}

export function buildCaseUrl(
  module: WorkspaceModuleKey,
  options?: { conversationId?: string | null; analysisId?: string | null }
): string {
  const basePath = MODULE_BASE_PATHS[module];
  const params = new URLSearchParams();
  if (options?.conversationId) {
    params.set("conversation", options.conversationId);
  }
  if (options?.conversationId && options?.analysisId) {
    params.set("analysis", options.analysisId);
  }
  const qs = params.toString();
  return qs ? `${basePath}?${qs}` : basePath;
}

export interface VentureV2Query {
  sourceProjectId: string | null;
  projectId: string | null;
  reportId: string | null;
  experimentId: string | null;
  view: 'research' | 'validation' | 'tracking';
}

export function parseVentureV2Query(search: string): VentureV2Query {
  const params = new URLSearchParams(search);
  const id = (key: string) => {
    const value = params.get(key) || '';
    return /^[A-Za-z0-9_-]{1,128}$/.test(value) ? value : null;
  };
  const view = params.get('view');
  return { sourceProjectId: id('source'), projectId: id('project'), reportId: id('report'), experimentId: id('experiment'), view: view === 'validation' || view === 'tracking' ? view : 'research' };
}
