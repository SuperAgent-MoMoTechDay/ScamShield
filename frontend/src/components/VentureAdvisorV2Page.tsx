import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  Archive,
  ArrowsClockwise,
  BookOpenText,
  ChartBar,
  ClipboardText,
  ClockCounterClockwise,
  CloudCheck,
  GitBranch,
  PencilSimple,
  Plus,
  SignIn,
  WarningCircle,
  X,
} from '@phosphor-icons/react';
import { type AuthSession } from '../api/auth';
import { executeWithTokenRefresh } from '../api/cashflow';
import {
  exportV2,
  hashIntent,
  keyV2,
  requestV2,
  type CallV2,
  type InputV2,
  type JobV2,
  type PageV2,
  type PlanV2,
  type ProjectV2,
  type RecordV2,
  type ReportV2,
  type SourceV2,
} from '../api/ventureV2';
import { VentureIntakeForm, type VentureSampleIdea } from './venture/VentureIntakeForm';
import { WorkspaceShell, type CommandCaseItem } from './WorkspaceShell';
import { WorkspaceWaitingPanel } from './workspace/AsyncState';
import { WorkspaceDialog } from './workspace/WorkspaceDialog';
import { StatusBadge } from './workspace/StatusBadge';
import { ResearchReport } from './venture-v2/ResearchReport';
import { ValidationWorkspace } from './venture-v2/ValidationWorkspace';
import { TrackingWorkspace } from './venture-v2/TrackingWorkspace';
import { parseVentureV2Query } from '../utils/workspaceRouting';
import { formatVietnamDateTime } from '../utils/formatters';
import { money, useAction } from './venture-v2/shared';
import type { AuthMode } from './AuthView';
import './VentureAdvisorPage.css';
import './venture-v2/VentureAdvisorV2.css';

interface Props {
  session: AuthSession | null;
  search: string;
  onNavigate: (path: string) => void;
  onOpenAuth: (mode?: AuthMode) => void;
  onOpenCashflow: () => void;
  onSessionUpdate: (session: AuthSession) => void;
  onLogout: () => void;
}

const emptyInput: InputV2 = {
  idea_text: '',
  capital_vnd: 2000000,
  weekly_hours: 8,
  minimum_reserve_months: 2,
  use_saved_cashflow: false,
  user_overrides: {},
  schema_version: 2,
};

const SAMPLE_IDEAS: VentureSampleIdea[] = [
  {
    id: 'lunch',
    label: 'Bữa trưa đặt trước (2 triệu)',
    capitalVnd: 2000000,
    weeklyHours: 8,
    ideaText:
      'Bán cơm trưa đặt trước cho sinh viên trong ký túc xá, nhận đơn từ tối hôm trước và giao tận sảnh vào giờ nghỉ trưa.',
  },
  {
    id: 'tutor',
    label: 'Dạy kèm học sinh (0 đồng)',
    capitalVnd: 0,
    weeklyHours: 6,
    ideaText:
      'Dạy kèm toán cho học sinh lớp 10 quanh khu vực trường đại học, hai buổi mỗi tuần vào buổi tối, tập trung ôn tập kiểm tra.',
  },
  {
    id: 'coffee',
    label: 'Xe cà phê mang đi (10 triệu)',
    capitalVnd: 10000000,
    weeklyHours: 14,
    ideaText:
      'Mở xe cà phê mang đi gần cổng trường đại học buổi sáng với vốn 10 triệu đồng, dự kiến bán 30 ly/ngày giá 18.000 VNĐ/ly.',
  },
  {
    id: 'fashion',
    label: 'Bán áo thun đặt trước (5 triệu)',
    capitalVnd: 5000000,
    weeklyHours: 10,
    ideaText:
      'Bán áo thun in theo chủ đề cho câu lạc bộ và sinh viên năm nhất bằng hình thức gom đơn đặt trước để hạn chế tồn kho.',
  },
];

const overrideKeys = [
  'unit_cost_vnd',
  'expected_price_vnd',
  'expected_monthly_units',
  'expected_daily_customers',
  'monthly_fixed_rent_vnd',
  'sunk_equipment_capex_vnd',
  'promised_return_pct_per_month',
];

const terminal = ['succeeded', 'failed', 'cancelled', 'timed_out'];

const stageSteps = [
  {
    id: 'received',
    label: 'Đã tiếp nhận yêu cầu',
    speech: 'Yêu cầu của bạn đã được lưu an toàn. Hệ thống đang bắt đầu nghiên cứu.',
    afterSeconds: 0,
  },
  {
    id: 'research',
    label: 'Đang thực hiện Deep Research',
    speech: 'Hệ thống đang tìm kiếm, đọc và đối chiếu các nguồn thông tin thị trường liên quan.',
    afterSeconds: 0,
  },
  {
    id: 'normalize',
    label: 'Tổng hợp báo cáo 8 hạng mục',
    speech: 'Đang chuẩn hóa số liệu, phân tách giả định và gắn trích dẫn nguồn.',
    afterSeconds: 0,
  },
  {
    id: 'calculate',
    label: 'Tính chi phí & công suất',
    speech: 'Đang tính biên đóng góp, ngưỡng hòa vốn và giới hạn thực hiện từ số liệu có căn cứ.',
    afterSeconds: 0,
  },
  {
    id: 'persist',
    label: 'Lưu báo cáo vào hồ sơ',
    speech: 'Đang lưu toàn bộ báo cáo và danh mục nguồn để bạn mở lại bất cứ lúc nào.',
    afterSeconds: 0,
  },
];

function storedDraft(uid: string | undefined): InputV2 {
  try {
    if (uid && sessionStorage.getItem('venture-draft-after-auth') === '1') {
      return JSON.parse(localStorage.getItem('venture-draft:guest') || 'null') || emptyInput;
    }
    return JSON.parse(localStorage.getItem(`venture-draft:${uid || 'guest'}`) || 'null') || emptyInput;
  } catch {
    return emptyInput;
  }
}

export function VentureAdvisorV2Page(props: Props) {
  const {
    session,
    search,
    onNavigate,
    onOpenAuth,
    onOpenCashflow,
    onSessionUpdate,
    onLogout,
  } = props;

  const currentSession = useRef(session);
  currentSession.current = session;

  const [input, setInput] = useState<InputV2>(() => storedDraft(session?.uid));
  const [advanced, setAdvanced] = useState(false);
  const [intakeOpen, setIntakeOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [project, setProject] = useState<ProjectV2 | null>(null);
  const [projects, setProjects] = useState<ProjectV2[]>([]);
  const [nextProjects, setNextProjects] = useState<string | null>(null);
  const [report, setReport] = useState<ReportV2 | null>(null);
  const [reports, setReports] = useState<RecordV2[]>([]);
  const [sources, setSources] = useState<SourceV2[]>([]);
  const [experiment, setExperiment] = useState<RecordV2 | null>(null);
  const [experiments, setExperiments] = useState<RecordV2[]>([]);
  const [plan, setPlan] = useState<PlanV2 | null>(null);
  const [plans, setPlans] = useState<RecordV2[]>([]);
  const [job, setJob] = useState<JobV2 | null>(null);
  const [waiting, setWaiting] = useState(false);
  const [jobError, setJobError] = useState('');
  const [kitDraft, setKitDraft] = useState<RecordV2 | null>(null);
  const [notePreview, setNotePreview] = useState<RecordV2 | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [saved, setSaved] = useState('Bản nháp được giữ trên thiết bị');
  const [online, setOnline] = useState(typeof navigator === 'undefined' ? true : navigator.onLine);

  const [creatingExperiment, setCreatingExperiment] = useState(false);
  const [hypothesis, setHypothesis] = useState('');
  const [segment, setSegment] = useState('');
  const [channel, setChannel] = useState('Tiếp cận trực tiếp');
  const [offer, setOffer] = useState('');
  const [budget, setBudget] = useState('0');
  const [hours, setHours] = useState('2');
  const [end, setEnd] = useState('');
  const [success, setSuccess] = useState('Ghi nhận số khách thực sự đặt mua');
  const [stop, setStop] = useState('Dừng khi hết ngân sách hoặc quỹ giờ');
  const action = useAction();

  const query = parseVentureV2Query(search);
  const pid = query.projectId;
  const view = query.view;

  const sourceProject = useRef<string | null>(query.sourceProjectId);
  const intakeKey = useRef(keyV2());
  const researchKey = useRef(keyV2());
  const epoch = useRef(0);
  const owner = useRef(session?.uid || null);
  const editorOpen = useRef(intakeOpen);
  editorOpen.current = intakeOpen;

  const routeScope = useRef('');
  const nextScope = `${session?.uid || 'guest'}:${search}`;
  if (routeScope.current !== nextScope) {
    routeScope.current = nextScope;
    epoch.current += 1;
  }

  const [dataOwner, setDataOwner] = useState(session?.uid || null);

  useEffect(() => {
    const uid = session?.uid || null;
    if (owner.current === uid) return;
    epoch.current += 1;
    const previous = owner.current;
    owner.current = uid;
    sourceProject.current = null;
    setProject(null);
    setReport(null);
    setSources([]);
    setExperiment(null);
    setPlan(null);
    setJob(null);
    setProjects([]);
    setReports([]);
    setExperiments([]);
    setPlans([]);
    setKitDraft(null);
    setNotePreview(null);
    setWaiting(false);
    setIntakeOpen(false);
    setJobError('');
    setInput(
      previous === null && uid ? storedDraft(undefined) : uid ? storedDraft(uid) : emptyInput
    );
    setDataOwner(uid);
  }, [session?.uid]);

  const call: CallV2 = useCallback(
    async <T,>(path: string, body?: unknown, method = 'GET', key?: string): Promise<T> => {
      const active = currentSession.current;
      if (!active) throw new Error('Đăng nhập để lưu và tiếp tục dự án.');
      let retryKey = key;
      let intentStorage = '';
      if (method === 'POST' && !(body instanceof FormData)) {
        const digest = await hashIntent(JSON.stringify([path, body]));
        intentStorage = `venture-req:${active.uid}:${digest}`;
        try {
          retryKey = sessionStorage.getItem(intentStorage) || key || keyV2();
          sessionStorage.setItem(intentStorage, retryKey);
        } catch {
          retryKey = key || keyV2();
        }
      }
      const result = await executeWithTokenRefresh(active, (token) =>
        requestV2<T>(path, token, body, method, retryKey)
      );
      if (currentSession.current?.uid !== active.uid) {
        const stale = new Error('Yêu cầu thuộc tài khoản trước.');
        stale.name = 'AbortError';
        throw stale;
      }
      if (intentStorage) {
        try {
          sessionStorage.removeItem(intentStorage);
        } catch {
          // Ignore storage error
        }
      }
      if (result.session.idToken !== active.idToken) {
        currentSession.current = result.session;
        onSessionUpdate(result.session);
      }
      return result.data;
    },
    [onSessionUpdate]
  );

  const navigate = useCallback(
    (p: string, target: string = view, e?: string, r?: string) => {
      const q = new URLSearchParams({ project: p, view: target });
      if (e) q.set('experiment', e);
      if (r) q.set('report', r);
      onNavigate(`/venture-advisor?${q}`);
    },
    [onNavigate, view]
  );

  const loadProjects = useCallback(
    async (cursor?: string) => {
      const uid = currentSession.current?.uid;
      const page = await call<PageV2<ProjectV2>>(
        `/projects?limit=30${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ''}`
      );
      if (uid !== currentSession.current?.uid) return;
      setProjects((old) => (cursor ? [...old, ...page.items] : page.items));
      setNextProjects(page.next_cursor || null);
    },
    [call]
  );

  const loadProject = useCallback(
    async (id: string, selectedReport?: string | null, selectedExperiment?: string | null) => {
      const requestEpoch = ++epoch.current;
      const uid = currentSession.current?.uid;
      const p = await call<ProjectV2>(`/projects/${id}`);
      const [rs, es] = await Promise.all([
        call<PageV2>(`/projects/${id}/reports`),
        call<PageV2>(`/projects/${id}/experiments`),
      ]);
      const rid = selectedReport || p.latest_report_id;
      const eid = selectedExperiment || p.active_experiment_id;
      const [r, ss, e, ps, j] = await Promise.all([
        rid ? call<ReportV2>(`/projects/${id}/reports/${rid}`) : Promise.resolve(null),
        rid
          ? call<PageV2<SourceV2>>(`/projects/${id}/reports/${rid}/sources?limit=100`)
          : Promise.resolve(null),
        eid ? call(`/projects/${id}/experiments/${eid}`) : Promise.resolve(null),
        eid ? call<PageV2>(`/projects/${id}/experiments/${eid}/plans`) : Promise.resolve(null),
        p.active_job_id ? call<JobV2>(`/jobs/${p.active_job_id}`) : Promise.resolve(null),
      ]);
      const currentPlan = e?.active_plan_id
        ? await call<PlanV2>(`/projects/${id}/experiments/${eid}/plans/${e.active_plan_id}`)
        : null;

      let kit: RecordV2 | null = null;
      let notes: RecordV2 | null = null;
      if (j?.state === 'succeeded' && j.result_ref && j.result_ref.experiment_id === eid) {
        const ref = j.result_ref;
        if (ref.type === 'kit_draft') {
          kit = await call(`/projects/${id}/experiments/${eid}/kit-drafts/${ref.id}`);
        }
        if (ref.type === 'note_extraction') {
          notes = await call(`/projects/${id}/experiments/${eid}/note-extractions/${ref.id}`);
        }
      }
      if (requestEpoch !== epoch.current || uid !== currentSession.current?.uid) return;
      setProject(p);
      setReports(rs.items);
      setExperiments(es.items);
      setReport(r);
      setSources(ss?.items || []);
      setExperiment(e);
      setPlans(ps?.items || []);
      setPlan(currentPlan);
      setJob(j);
      setKitDraft(kit);
      setNotePreview(notes);
      if (!editorOpen.current) setInput(p.current_input);
      setSaved('Đã đồng bộ hồ sơ');
    },
    [call]
  );

  useEffect(() => {
    const listener = () => setOnline(navigator.onLine);
    window.addEventListener('online', listener);
    window.addEventListener('offline', listener);
    return () => {
      window.removeEventListener('online', listener);
      window.removeEventListener('offline', listener);
    };
  }, []);

  useEffect(() => {
    if (dataOwner !== (session?.uid || null)) return;
    try {
      localStorage.setItem(`venture-draft:${session?.uid || 'guest'}`, JSON.stringify(input));
      if (session) sessionStorage.removeItem('venture-draft-after-auth');
    } catch {
      setSaved('Không ghi được bản nháp trên thiết bị');
    }
  }, [input, session?.uid, dataOwner]);

  useEffect(() => {
    if (!pid) {
      epoch.current += 1;
      setProject(null);
      setReport(null);
      setExperiment(null);
      setPlan(null);
      setJob(null);
    }
    const scope = routeScope.current;
    if (session) {
      void action.run(async () => {
        await loadProjects();
        if (scope !== routeScope.current) return;
        if (pid) {
          await loadProject(pid, query.reportId, query.experimentId);
        }
      });
    }
  }, [session?.uid, search]);

  const latestProject = useRef(project);
  latestProject.current = project;
  const saveChain = useRef<Promise<ProjectV2 | null>>(Promise.resolve(null));

  const saveInput = (value: InputV2) => {
    const scope = routeScope.current;
    const request = saveChain.current
      .catch(() => null)
      .then(async () => {
        const current = latestProject.current;
        if (
          !current ||
          scope !== routeScope.current ||
          JSON.stringify(current.current_input) === JSON.stringify(value)
        ) {
          return current;
        }
        setSaved('Đang lưu…');
        const savedProject = await call<ProjectV2>(
          `/projects/${current.id}`,
          { expected_version: current.version, current_input: value },
          'PATCH'
        );
        if (scope !== routeScope.current) return null;
        latestProject.current = savedProject;
        setProject(savedProject);
        setSaved('Đã lưu thay đổi');
        return savedProject;
      });
    saveChain.current = request;
    return request;
  };

  useEffect(() => {
    if (
      !project ||
      !intakeOpen ||
      input.idea_text.trim().length < 5 ||
      JSON.stringify(project.current_input) === JSON.stringify(input)
    ) {
      return;
    }
    setSaved('Có thay đổi chưa lưu');
    const timer = setTimeout(() => void action.run(() => saveInput(input)), 1000);
    return () => clearTimeout(timer);
  }, [input, intakeOpen, project?.id]);

  const reload = async () => {
    if (project) {
      await loadProject(project.id, query.reportId, query.experimentId);
      setRefreshKey((n) => n + 1);
    }
  };

  const acceptJob = (result: RecordV2) => {
    setJob({
      ...result,
      id: result.job_id,
      stage: 'received',
      type: result.type || 'pending',
    } as JobV2);
    setWaiting(true);
    setJobError('');
  };

  useEffect(() => {
    if (!job || terminal.includes(job.state) || !session) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await call<JobV2>(`/jobs/${job.id}`);
        if (cancelled || (pid && next.project_id !== pid)) return;
        setJob(next);
        if (next.state === 'succeeded') {
          const completionScope = routeScope.current;
          await loadProject(
            next.project_id,
            next.result_ref?.type === 'report' ? next.result_ref.id : query.reportId,
            next.result_ref?.experiment_id || query.experimentId
          );
          if (cancelled || completionScope !== routeScope.current) return;
          setRefreshKey((n) => n + 1);
          setWaiting(false);
          setIntakeOpen(false);
        } else if (terminal.includes(next.state)) {
          setWaiting(false);
          setJobError(
            next.error_message ||
              (next.state === 'cancelled'
                ? 'Đã hủy tác vụ.'
                : 'Tác vụ chưa hoàn tất. Kiểm tra dữ liệu hoặc cấu hình rồi thử lại.')
          );
        } else {
          timer = setTimeout(poll, 3000);
        }
      } catch (e) {
        if (!cancelled) {
          setJobError(e instanceof Error ? e.message : 'Không đọc được trạng thái tác vụ.');
          timer = setTimeout(poll, 8000);
        }
      }
    };
    timer = setTimeout(poll, 1000);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [job?.id, session?.uid, pid, call]);

  const setField = <K extends keyof InputV2>(key: K, value: InputV2[K]) =>
    setInput((old) => ({ ...old, [key]: value }));

  const setOverride = (key: string, value: string) =>
    setInput((old) => {
      const overrides = { ...old.user_overrides };
      if (!value.trim()) delete overrides[key];
      else {
        const parsed = Number(value.replace(/\./g, '').replace(',', '.'));
        if (Number.isFinite(parsed) && parsed >= 0) overrides[key] = parsed;
      }
      return { ...old, user_overrides: overrides };
    });

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!session) {
      sessionStorage.setItem('venture-draft-after-auth', '1');
      onOpenAuth('login');
      return;
    }
    await action.run(async () => {
      let p = project;
      if (!p) {
        p = await call<ProjectV2>(
          '/projects',
          {
            title: input.idea_text.trim().slice(0, 90),
            current_input: input,
            source_project_id: sourceProject.current,
          },
          'POST',
          intakeKey.current
        );
        setProject(p);
      } else {
        p = await saveInput(input);
        if (!p) return;
      }
      setProject(p);
      acceptJob(await call(`/projects/${p.id}/research`, {}, 'POST', researchKey.current));
      researchKey.current = keyV2();
      navigate(p.id, 'research');
      await loadProjects();
    });
  }

  function newProject(sourceId?: string) {
    sourceProject.current = sourceId || null;
    setProject(null);
    setReport(null);
    setExperiment(null);
    setPlan(null);
    setJob(null);
    setKitDraft(null);
    setNotePreview(null);
    setInput(emptyInput);
    setIntakeOpen(true);
    setHistoryOpen(false);
    intakeKey.current = keyV2();
    researchKey.current = keyV2();
    onNavigate(
      sourceId ? `/venture-advisor?source=${encodeURIComponent(sourceId)}` : '/venture-advisor'
    );
  }

  const handleExport = async (type: 'costs' | 'results' | 'orders') => {
    const active = currentSession.current;
    if (!active || !project || !experiment) return;
    const exportPath = `/projects/${project.id}/experiments/${experiment.id}/export?type=${type}`;
    const result = await executeWithTokenRefresh(active, async (token) => {
      await exportV2(exportPath, token, `venture-${type}.csv`);
      return true;
    });
    if (result.session.idToken !== active.idToken) {
      currentSession.current = result.session;
      onSessionUpdate(result.session);
    }
  };

  const loadedCasesForSearch = useMemo<CommandCaseItem[]>(
    () =>
      projects.map((item) => ({
        id: item.id,
        label: item.title,
        hint: `${item.archived ? 'Đã lưu trữ · ' : ''}${formatVietnamDateTime(item.updated_at)}`,
        onSelect: () => {
          setKitDraft(null);
          setNotePreview(null);
          setIntakeOpen(false);
          navigate(item.id, 'research');
        },
      })),
    [projects, navigate]
  );

  if (dataOwner !== (session?.uid || null)) {
    return (
      <WorkspaceShell
        activeNav="venture"
        title="Tư vấn khởi nghiệp"
        session={session}
        onNavigate={onNavigate}
        onOpenAuth={onOpenAuth}
        onOpenCashflow={onOpenCashflow}
        onLogout={onLogout}
      >
        <p role="status" className="va-section-note">
          Đang chuyển phiên tài khoản…
        </p>
      </WorkspaceShell>
    );
  }

  if (pid && project?.id !== pid) {
    return (
      <WorkspaceShell
        activeNav="venture"
        title="Tư vấn khởi nghiệp"
        session={session}
        onNavigate={onNavigate}
        onOpenAuth={onOpenAuth}
        onOpenCashflow={onOpenCashflow}
        onLogout={onLogout}
      >
        <div className="va-studio">
          {!session ? (
            <div className="ws-callout is-accent">
              <WarningCircle size={19} weight="fill" aria-hidden="true" />
              <div className="ws-callout-body">
                <strong>Dự án này yêu cầu đăng nhập để mở lại.</strong>
                <span>Đăng nhập bằng tài khoản sở hữu dự án để tiếp tục làm việc.</span>
                <div className="ws-callout-actions">
                  <button
                    type="button"
                    className="ws-btn ws-btn-primary ws-btn-sm"
                    onClick={() => onOpenAuth('login')}
                  >
                    <SignIn size={15} weight="regular" aria-hidden="true" />
                    <span>Đăng nhập</span>
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <p role="status" className="va-section-note">
              Đang tải hồ sơ dự án…
            </p>
          )}
          {action.status}
          <div>
            <button
              type="button"
              className="ws-btn ws-btn-secondary ws-btn-sm"
              onClick={() => newProject()}
            >
              Về trang tạo dự án mới
            </button>
          </div>
        </div>
      </WorkspaceShell>
    );
  }

  const projectBase = project ? `/projects/${project.id}` : '';
  const base = experiment ? `${projectBase}/experiments/${experiment.id}` : '';
  const chooseView = (target: 'research' | 'validation' | 'tracking') => {
    if (project) navigate(project.id, target, experiment?.id, report?.id);
  };
  const running = Boolean(job && !terminal.includes(job.state));
  const inProjectHeaderMode = Boolean(project);

  return (
    <WorkspaceShell
      activeNav="venture"
      title="Tư vấn khởi nghiệp"
      subtitle="Nghiên cứu chuyên sâu (Deep Research) có trích dẫn nguồn, sau đó chọn trợ lý kiểm tra nhu cầu hoặc theo dõi kết quả thực tế."
      hidePageHeader={inProjectHeaderMode}
      breadcrumbCaseTitle={project?.title || null}
      loadedCasesForSearch={loadedCasesForSearch}
      session={session}
      onNavigate={onNavigate}
      onOpenAuth={onOpenAuth}
      onOpenCashflow={onOpenCashflow}
      onLogout={onLogout}
      topbarActions={
        <>
          <button
            type="button"
            className="ws-btn ws-btn-secondary ws-btn-sm"
            onClick={() => setHistoryOpen(true)}
          >
            <ClockCounterClockwise size={15} weight="regular" aria-hidden="true" />
            <span>
              Lịch sử dự án{session && projects.length > 0 ? ` (${projects.length})` : ''}
            </span>
          </button>
          <button
            type="button"
            className="ws-btn ws-btn-primary ws-btn-sm"
            onClick={() => newProject()}
          >
            <Plus size={15} weight="bold" aria-hidden="true" />
            <span>Dự án mới</span>
          </button>
        </>
      }
    >
      <div className="va-page va-studio">
        {/* Source project link banner when branching from changed_idea */}
        {(project?.source_project_id || (!project && sourceProject.current)) && (
          <div className="ws-callout is-accent">
            <GitBranch size={18} weight="bold" color="var(--ws-accent)" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>Ý tưởng mới được tách riêng khỏi lịch sử dự án trước.</strong>
              <div className="ws-callout-actions">
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={() =>
                    navigate(project?.source_project_id || sourceProject.current!, 'tracking')
                  }
                >
                  Xem lại dự án gốc
                </button>
              </div>
            </div>
          </div>
        )}

        {!online && (
          <div className="ws-callout is-warning" role="status">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>
                Đang ngoại tuyến. Nội dung bạn đang nhập vẫn được giữ trên thiết bị; kết nối lại để đồng bộ.
              </span>
            </div>
          </div>
        )}

        {/* Active Project Report Header matching /venture-advisor */}
        {project && (
          <header className="va-report-header">
            <div className="va-report-header-main">
              <div className="va-report-header-copy">
                <p className="va-report-eyebrow">
                  <span>Tư vấn khởi nghiệp</span>
                  <span aria-hidden="true">·</span>
                  <span>{project.archived ? 'Đã lưu trữ' : 'Đang triển khai'}</span>
                  <span aria-hidden="true">·</span>
                  <span className="ws-num">
                    Cập nhật {formatVietnamDateTime(project.updated_at)}
                  </span>
                </p>
                <h1 className="va-report-title">{project.title}</h1>
              </div>

              <div className="va-header-actions" role="toolbar" aria-label="Thao tác dự án">
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  aria-expanded={intakeOpen}
                  onClick={() => setIntakeOpen(!intakeOpen)}
                >
                  <PencilSimple size={15} weight="regular" aria-hidden="true" />
                  <span>{intakeOpen ? 'Ẩn khung sửa' : 'Sửa thông tin'}</span>
                </button>

                {intakeOpen && (
                  <button
                    type="button"
                    className="ws-btn ws-btn-primary ws-btn-sm"
                    disabled={action.busy}
                    onClick={() =>
                      void action.run(async () => {
                        await saveInput(input);
                      })
                    }
                  >
                    Lưu đầu vào
                  </button>
                )}

                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm"
                  onClick={() => setHistoryOpen(true)}
                >
                  <ClockCounterClockwise size={15} weight="regular" aria-hidden="true" />
                  <span>Lịch sử ({projects.length})</span>
                </button>

                <button
                  type="button"
                  className="ws-btn ws-btn-ghost ws-btn-sm"
                  disabled={action.busy}
                  onClick={() =>
                    void action.run(async () => {
                      setProject(
                        await call<ProjectV2>(
                          projectBase,
                          { expected_version: project.version, archived: !project.archived },
                          'PATCH'
                        )
                      );
                      await loadProjects();
                    })
                  }
                >
                  <Archive size={15} weight="regular" aria-hidden="true" />
                  <span>{project.archived ? 'Khôi phục' : 'Lưu trữ'}</span>
                </button>
              </div>
            </div>

            <div className="va-studio-meta-bar">
              <div className="va-studio-meta-left">
                <span className="va-studio-save-pill" role="status">
                  <CloudCheck size={16} weight="regular" aria-hidden="true" />
                  <span>{saved}</span>
                </span>
              </div>
              <div className="va-studio-meta-right">
                <button
                  type="button"
                  className="ws-btn ws-btn-tertiary ws-btn-sm"
                  onClick={() => newProject()}
                >
                  <Plus size={14} weight="bold" aria-hidden="true" />
                  <span>Tạo dự án mới</span>
                </button>
              </div>
            </div>
          </header>
        )}

        {action.status}

        {jobError && (
          <div className="ws-callout is-danger" role="alert">
            <WarningCircle size={18} weight="fill" aria-hidden="true" />
            <div className="ws-callout-body">
              <span>{jobError}</span>
            </div>
          </div>
        )}

        {/* Active background job banner when waiting dialog is minimized */}
        {running && job && (
          <div className="ws-callout is-accent" role="status">
            <span className="ws-spinner ws-spinner-sm" aria-hidden="true" />
            <div className="ws-callout-body">
              <strong>
                {job.type === 'research'
                  ? 'Đang thực hiện Deep Research'
                  : 'Trợ lý đang chuẩn bị kết quả'}
              </strong>
              <span>
                {job.stage === 'received'
                  ? 'Yêu cầu đang chờ xử lý trên máy chủ.'
                  : 'Đang tổng hợp dữ liệu. Bạn có thể đóng màn hình chờ và quay lại sau.'}
              </span>
              <div className="ws-callout-actions">
                <button
                  type="button"
                  className="ws-btn ws-btn-primary ws-btn-sm"
                  onClick={() => setWaiting(true)}
                >
                  Xem tiến trình
                </button>
                <button
                  type="button"
                  className="ws-btn ws-btn-danger-outline ws-btn-sm"
                  onClick={() =>
                    void action.run(async () => {
                      setJob(await call<JobV2>(`/jobs/${job.id}/cancel`, {}, 'POST'));
                      setWaiting(false);
                    })
                  }
                >
                  Hủy tác vụ
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Intake Wizard (shown for new projects, when editing input, or before report exists) */}
        {(!project || intakeOpen || (!report && !running)) && (
          <div className={project ? 'va-inline-intake-wrap' : undefined}>
            <VentureIntakeForm
              mode="v2"
              sampleIdeas={SAMPLE_IDEAS}
              archetypeLabels={{}}
              ideaText={input.idea_text}
              onChangeIdeaText={(v) => setField('idea_text', v)}
              capitalInput={input.capital_vnd.toLocaleString('vi-VN')}
              onChangeCapitalInput={(v) =>
                setField('capital_vnd', Number(v.replace(/\D/g, '')) || 0)
              }
              weeklyHours={input.weekly_hours}
              onChangeWeeklyHours={(v) => setField('weekly_hours', v)}
              minReserveMonths={input.minimum_reserve_months}
              onChangeMinReserveMonths={(v) => setField('minimum_reserve_months', v)}
              useSavedCashflow={input.use_saved_cashflow}
              onChangeUseSavedCashflow={(v) => setField('use_saved_cashflow', v)}
              includeWebSignals={true}
              onChangeIncludeWebSignals={() => {}}
              enableMarketWebSearch={true}
              onChangeEnableMarketWebSearch={() => {}}
              autoMemoAfterResult={false}
              onChangeAutoMemoAfterResult={() => {}}
              advancedOpen={advanced}
              onToggleAdvanced={() => setAdvanced(!advanced)}
              ovUnitCost={String(input.user_overrides[overrideKeys[0]] ?? '')}
              onChangeOvUnitCost={(v) => setOverride(overrideKeys[0], v)}
              ovExpectedPrice={String(input.user_overrides[overrideKeys[1]] ?? '')}
              onChangeOvExpectedPrice={(v) => setOverride(overrideKeys[1], v)}
              ovMonthlyUnits={String(input.user_overrides[overrideKeys[2]] ?? '')}
              onChangeOvMonthlyUnits={(v) => setOverride(overrideKeys[2], v)}
              ovDailyCustomers={String(input.user_overrides[overrideKeys[3]] ?? '')}
              onChangeOvDailyCustomers={(v) => setOverride(overrideKeys[3], v)}
              ovFixedRent={String(input.user_overrides[overrideKeys[4]] ?? '')}
              onChangeOvFixedRent={(v) => setOverride(overrideKeys[4], v)}
              ovCapex={String(input.user_overrides[overrideKeys[5]] ?? '')}
              onChangeOvCapex={(v) => setOverride(overrideKeys[5], v)}
              ovPromisedPct={String(input.user_overrides[overrideKeys[6]] ?? '')}
              onChangeOvPromisedPct={(v) => setOverride(overrideKeys[6], v)}
              benchmarksData={null}
              benchmarksLoading={false}
              benchmarksError={null}
              selectedBenchArchetype=""
              onSelectBenchArchetype={() => {}}
              onApplySampleIdea={(s) =>
                setInput({
                  ...input,
                  idea_text: s.ideaText,
                  capital_vnd: s.capitalVnd,
                  weekly_hours: s.weeklyHours,
                })
              }
              onApplyBenchmark={() => {}}
              hasSession={Boolean(session)}
              hasReport={Boolean(report)}
              isDirtyAfterReport={
                Boolean(project) && JSON.stringify(project?.current_input) !== JSON.stringify(input)
              }
              busy={action.busy || running}
              canSubmit={input.idea_text.trim().length >= 5}
              error={null}
              onCollapseIntake={() => setIntakeOpen(false)}
              onSubmit={(e) => void submit(e)}
            />
          </div>
        )}

        {/* Active Project Workspace: 3 Modes (Deep Research / Assistant 1 / Assistant 2) */}
        {project && (
          <>
            <nav className="va-mode-tabs" aria-label="Không gian làm việc dự án">
              <button
                type="button"
                className={`va-mode-tab ${view === 'research' ? 'is-active' : ''}`}
                aria-current={view === 'research' ? 'page' : undefined}
                onClick={() => chooseView('research')}
              >
                <BookOpenText size={17} weight={view === 'research' ? 'fill' : 'regular'} aria-hidden="true" />
                <span>Báo cáo Deep Research</span>
              </button>
              <button
                type="button"
                className={`va-mode-tab ${view === 'validation' ? 'is-active' : ''}`}
                aria-current={view === 'validation' ? 'page' : undefined}
                onClick={() => chooseView('validation')}
              >
                <ClipboardText size={17} weight={view === 'validation' ? 'fill' : 'regular'} aria-hidden="true" />
                <span>Trợ lý Kiểm tra nhu cầu</span>
              </button>
              <button
                type="button"
                className={`va-mode-tab ${view === 'tracking' ? 'is-active' : ''}`}
                aria-current={view === 'tracking' ? 'page' : undefined}
                onClick={() => chooseView('tracking')}
              >
                <ChartBar size={17} weight={view === 'tracking' ? 'fill' : 'regular'} aria-hidden="true" />
                <span>Trợ lý Theo dõi & Điều chỉnh</span>
              </button>
            </nav>

            {view === 'research' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
                {reports.length > 1 && (
                  <label className="ws-field" style={{ maxWidth: '380px' }}>
                    <span className="ws-label">Phiên bản báo cáo nghiên cứu</span>
                    <select
                      className="ws-select"
                      value={report?.id || ''}
                      onChange={(e) =>
                        navigate(project.id, 'research', experiment?.id, e.target.value)
                      }
                    >
                      {reports.map((r) => (
                        <option key={r.id} value={r.id}>
                          {new Date(r.created_at).toLocaleString('vi-VN')} · Đầu vào v{r.input_revision}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                {report && report.input_revision !== project.input_revision && (
                  <div className="ws-callout is-warning" role="status">
                    <WarningCircle size={18} weight="fill" aria-hidden="true" />
                    <div className="ws-callout-body">
                      <span>
                        Báo cáo đang xem dùng đầu vào v{report.input_revision}; dự án đã cập nhật lên v{project.input_revision}. Mở “Sửa thông tin” và bấm “Nghiên cứu lại” khi muốn cập nhật báo cáo mới.
                      </span>
                    </div>
                  </div>
                )}

                {report ? (
                  <ResearchReport report={report} sources={sources} onChoose={chooseView} />
                ) : (
                  !running && (
                    <div className="ws-empty-state">
                      <h3>Chưa có báo cáo Deep Research được lưu</h3>
                      <p>
                        Kiểm tra thông tin ý tưởng ở phía trên và bấm “Bắt đầu Deep Research” để hệ thống nghiên cứu thị trường.
                      </p>
                    </div>
                  )
                )}
              </div>
            )}

            {view !== 'research' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
                {/* Experiment Selector Toolbar */}
                <div className="va-exp-toolbar">
                  <label className="ws-field va-exp-select-wrap">
                    <span className="ws-label">Phép thử đang làm việc</span>
                    <select
                      className="ws-select"
                      value={experiment?.id || ''}
                      onChange={(e) => {
                        setKitDraft(null);
                        setNotePreview(null);
                        if (!e.target.value) {
                          setCreatingExperiment(true);
                          return;
                        }
                        setCreatingExperiment(false);
                        navigate(project.id, view, e.target.value, report?.id);
                      }}
                    >
                      <option value="">+ Tạo phép thử mới...</option>
                      {experiments.map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.hypothesis.slice(0, 100)}
                        </option>
                      ))}
                    </select>
                  </label>

                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm"
                    onClick={() => setCreatingExperiment(!creatingExperiment)}
                  >
                    <Plus size={14} weight="bold" aria-hidden="true" />
                    <span>{creatingExperiment ? 'Đóng form tạo phép thử' : 'Phép thử mới'}</span>
                  </button>
                </div>

                {/* Experiment Goal Setup Form */}
                {(!experiment || creatingExperiment) && (
                  <form
                    className="va-panel"
                    onSubmit={(e) => {
                      e.preventDefault();
                      void action.run(async () => {
                        const result = await call(
                          `${projectBase}/experiments`,
                          {
                            report_id: report?.id || null,
                            hypothesis: hypothesis.trim(),
                            segment: segment.trim(),
                            channel: channel.trim(),
                            offer: offer.trim(),
                            budget_cap: Math.max(0, Math.round(Number(budget) || 0)),
                            time_cap: Number(hours),
                            end_at: end ? new Date(end).toISOString() : null,
                            success_rule: success.trim(),
                            stop_rule: stop.trim(),
                            metric_definitions: [],
                          },
                          'POST',
                          keyV2()
                        );
                        setCreatingExperiment(false);
                        setHypothesis('');
                        setSegment('');
                        setOffer('');
                        navigate(project.id, view, result.id, report?.id);
                      });
                    }}
                  >
                    <div className="va-panel-head">
                      <div>
                        <h3>Đặt mục tiêu cho phép thử nhu cầu</h3>
                        <p className="va-panel-sub">
                          Xác định rõ giả thuyết, nhóm khách, giới hạn ngân sách và thời gian. Nếu bạn đã thử bán bên ngoài, vẫn có thể ghi mục tiêu rồi nhập kết quả ngay.
                        </p>
                      </div>
                    </div>

                    <div className="va-form-grid">
                      <label className="ws-field va-field-full">
                        <span className="ws-label">Giả thuyết cần kiểm chứng *</span>
                        <input
                          className="ws-input"
                          required
                          minLength={5}
                          placeholder="VD: Sinh viên KTX Khu A sẵn sàng đặt trước suất cơm 35.000đ qua form"
                          value={hypothesis}
                          onChange={(e) => setHypothesis(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Nhóm khách hàng cụ thể *</span>
                        <input
                          className="ws-input"
                          required
                          placeholder="VD: Sinh viên năm 1-2 ở KTX Khu A"
                          value={segment}
                          onChange={(e) => setSegment(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Kênh tiếp cận *</span>
                        <input
                          className="ws-input"
                          required
                          value={channel}
                          onChange={(e) => setChannel(e.target.value)}
                        />
                      </label>

                      <label className="ws-field va-field-full">
                        <span className="ws-label">Đề nghị bán / gói thử</span>
                        <input
                          className="ws-input"
                          placeholder="VD: Combo cơm trưa + nước 35.000đ, đặt trước 21h hôm trước"
                          value={offer}
                          onChange={(e) => setOffer(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">
                          Ngân sách tối đa (VNĐ) · Trần dự án:{' '}
                          {money(report?.constraints?.capital_cap_vnd ?? input.capital_vnd)}
                        </span>
                        <input
                          className="ws-input"
                          required
                          min="0"
                          step="1"
                          type="number"
                          value={budget}
                          onChange={(e) => setBudget(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">
                          Quỹ giờ / tuần (tối đa {input.weekly_hours} giờ)
                        </span>
                        <input
                          className="ws-input"
                          required
                          type="number"
                          min="0"
                          max={input.weekly_hours}
                          step="0.5"
                          value={hours}
                          onChange={(e) => setHours(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Hạn kết thúc phép thử</span>
                        <input
                          className="ws-input"
                          type="datetime-local"
                          value={end}
                          onChange={(e) => setEnd(e.target.value)}
                        />
                      </label>

                      <label className="ws-field">
                        <span className="ws-label">Điều kiện tiếp tục *</span>
                        <input
                          className="ws-input"
                          required
                          value={success}
                          onChange={(e) => setSuccess(e.target.value)}
                        />
                      </label>

                      <label className="ws-field va-field-full">
                        <span className="ws-label">Điều kiện dừng *</span>
                        <input
                          className="ws-input"
                          required
                          value={stop}
                          onChange={(e) => setStop(e.target.value)}
                        />
                      </label>
                    </div>

                    <div className="va-actions-row">
                      <button
                        type="submit"
                        className="ws-btn ws-btn-primary"
                        disabled={action.busy}
                      >
                        Lưu mục tiêu & mở trợ lý
                      </button>
                      {experiment && (
                        <button
                          type="button"
                          className="ws-btn ws-btn-ghost"
                          onClick={() => setCreatingExperiment(false)}
                        >
                          Hủy
                        </button>
                      )}
                    </div>
                  </form>
                )}

                {/* Active Assistant Workspace */}
                {experiment &&
                  (view === 'validation' ? (
                    <ValidationWorkspace
                      key={experiment.id}
                      call={call}
                      base={base}
                      experiment={experiment}
                      plan={plan}
                      projectBase={projectBase}
                      onReload={reload}
                      onJob={acceptJob}
                      draft={kitDraft}
                      onTracking={() => chooseView('tracking')}
                    />
                  ) : (
                    <TrackingWorkspace
                      key={experiment.id}
                      call={call}
                      base={base}
                      experiment={experiment}
                      plan={plan}
                      onReload={reload}
                      onJob={acceptJob}
                      notePreview={notePreview}
                      refreshKey={refreshKey}
                      onNewProject={() => newProject(project.id)}
                      onExport={handleExport}
                    />
                  ))}
              </div>
            )}

            {/* Plan Version History Disclosure */}
            {plans.length > 0 && (
              <details className="va-details-card">
                <summary>Lịch sử phiên bản kế hoạch ({plans.length})</summary>
                <div className="va-details-body">
                  <div className="va-list-stack">
                    {plans.map((p) => (
                      <div className="va-list-row" key={p.id}>
                        <div className="va-list-row-copy">
                          <strong>
                            Phiên bản v{p.version} · {p.change_reason}
                          </strong>
                          <span>{new Date(p.created_at).toLocaleString('vi-VN')}</span>
                        </div>
                        <StatusBadge tone={p.id === plan?.id ? 'positive' : 'neutral'}>
                          {p.id === plan?.id ? 'Hiện tại' : 'Lịch sử'}
                        </StatusBadge>
                      </div>
                    ))}
                  </div>
                </div>
              </details>
            )}
          </>
        )}

        {/* History Slide-Over Drawer matching VentureHistoryDrawer */}
        <WorkspaceDialog
          open={historyOpen}
          onClose={() => setHistoryOpen(false)}
          labelledBy="va-project-history-title"
          placement="drawer-right"
          panelClassName="wa-drawer"
        >
          <div className="wa-drawer-head">
            <div>
              <h2 id="va-project-history-title">Lịch sử dự án khởi nghiệp</h2>
              <p>Các dự án nghiên cứu và phép thử đã lưu theo tài khoản của bạn</p>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
              {session && (
                <button
                  type="button"
                  className="ws-btn-icon"
                  disabled={action.busy}
                  aria-label="Làm mới danh sách dự án"
                  onClick={() => void action.run(() => loadProjects())}
                >
                  <ArrowsClockwise size={17} weight="regular" aria-hidden="true" />
                </button>
              )}
              <button
                type="button"
                className="ws-btn-icon"
                aria-label="Đóng lịch sử"
                onClick={() => setHistoryOpen(false)}
              >
                <X size={17} weight="bold" aria-hidden="true" />
              </button>
            </div>
          </div>

          <div className="wa-drawer-body">
            {!session ? (
              <div className="ws-empty-state" style={{ padding: '16px 0' }}>
                <h3>Đăng nhập để lưu dự án khởi nghiệp</h3>
                <p>
                  Báo cáo Deep Research, bộ công cụ thử nhu cầu và kết quả theo dõi sẽ được lưu riêng theo tài khoản.
                </p>
                <button
                  type="button"
                  className="ws-btn ws-btn-primary ws-btn-sm"
                  onClick={() => {
                    setHistoryOpen(false);
                    onOpenAuth('login');
                  }}
                >
                  <SignIn size={15} weight="regular" aria-hidden="true" />
                  <span>Đăng nhập</span>
                </button>
              </div>
            ) : (
              <>
                <button
                  type="button"
                  className="ws-btn ws-btn-secondary ws-btn-sm ws-btn-full"
                  onClick={() => newProject()}
                >
                  <Plus size={15} weight="bold" aria-hidden="true" />
                  <span>Tạo dự án khởi nghiệp mới</span>
                </button>

                {projects.length === 0 ? (
                  <div className="ws-empty-state" style={{ padding: '16px 0' }}>
                    <h3>Chưa có dự án đã lưu</h3>
                    <p>
                      Sau khi chạy Deep Research cho một ý tưởng, dự án sẽ tự động xuất hiện tại đây.
                    </p>
                  </div>
                ) : (
                  <ul className="wa-drawer-conv-list">
                    {projects.map((p) => {
                      const isActive = p.id === project?.id;
                      return (
                        <li key={p.id} className="wa-drawer-conv-row">
                          <button
                            type="button"
                            className={`wa-drawer-conv-btn ${isActive ? 'is-active' : ''}`}
                            aria-current={isActive ? 'true' : undefined}
                            onClick={() => {
                              setKitDraft(null);
                              setNotePreview(null);
                              setIntakeOpen(false);
                              setHistoryOpen(false);
                              navigate(p.id, 'research');
                            }}
                          >
                            <span className="wa-drawer-conv-title">{p.title}</span>
                            <div className="wa-drawer-conv-meta">
                              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                                <StatusBadge tone={p.latest_report_id ? 'accent' : 'neutral'}>
                                  {p.latest_report_id ? 'Đã có báo cáo' : 'Bản nháp'}
                                </StatusBadge>
                                {p.archived && <StatusBadge tone="neutral">Lưu trữ</StatusBadge>}
                              </div>
                              <span className="ws-num">{formatVietnamDateTime(p.updated_at)}</span>
                            </div>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}

                {nextProjects && (
                  <button
                    type="button"
                    className="ws-btn ws-btn-secondary ws-btn-sm ws-btn-full"
                    disabled={action.busy}
                    onClick={() => void action.run(() => loadProjects(nextProjects))}
                  >
                    Tải thêm dự án cũ hơn
                  </button>
                )}
              </>
            )}
          </div>
        </WorkspaceDialog>

        {/* Server-driven Waiting Modal matching /venture-advisor */}
        {waiting && running && job && (
          <WorkspaceWaitingPanel
            open={true}
            title={
              job.type === 'research'
                ? 'Đang thực hiện Deep Research'
                : 'Trợ lý đang xử lý yêu cầu'
            }
            steps={
              job.type === 'research'
                ? stageSteps
                : [
                    stageSteps[0],
                    {
                      id: 'synthesize',
                      label: 'Trợ lý đang tổng hợp & đối chiếu bằng chứng',
                      speech:
                        'Trợ lý đang xây dựng nội dung trong đúng giới hạn vốn và quỹ thời gian của bạn.',
                      afterSeconds: 0,
                    },
                    stageSteps[4],
                  ]
            }
            controlledStepIndex={
              job.type === 'research'
                ? Math.max(
                    0,
                    stageSteps.findIndex((s) => s.id === job.stage)
                  )
                : job.stage === 'received'
                  ? 0
                  : job.stage === 'persist'
                    ? 2
                    : 1
            }
            onStopWaiting={() => setWaiting(false)}
          />
        )}
      </div>
    </WorkspaceShell>
  );
}
