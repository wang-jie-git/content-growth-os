/** API client: the only place that talks HTTP. Access token + workspace header handled here. */

export class ApiError extends Error {
  code: string
  details: Record<string, unknown>
  status: number
  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

const TOKEN_KEY = 'cgos.tokens'
const WS_KEY = 'cgos.workspace'

export type TokenPair = { access_token: string; refresh_token: string; expires_in: number }

export function getTokens(): TokenPair | null {
  const raw = localStorage.getItem(TOKEN_KEY)
  return raw ? (JSON.parse(raw) as TokenPair) : null
}

export function setTokens(tokens: TokenPair | null) {
  if (tokens) localStorage.setItem(TOKEN_KEY, JSON.stringify(tokens))
  else localStorage.removeItem(TOKEN_KEY)
}

export function getWorkspaceId(): string | null {
  return localStorage.getItem(WS_KEY)
}

export function setWorkspaceId(id: string | null) {
  if (id) localStorage.setItem(WS_KEY, id)
  else localStorage.removeItem(WS_KEY)
}

let refreshing: Promise<boolean> | null = null

async function tryRefresh(): Promise<boolean> {
  const tokens = getTokens()
  if (!tokens?.refresh_token) return false
  refreshing ??= (async () => {
    const res = await fetch('/api/v1/auth/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: tokens.refresh_token }),
    })
    if (!res.ok) {
      setTokens(null)
      return false
    }
    setTokens((await res.json()) as TokenPair)
    return true
  })()
  const ok = await refreshing
  refreshing = null
  return ok
}

type RequestOptions = {
  method?: string
  body?: unknown
  headers?: Record<string, string>
  workspaceId?: string | null
  raw?: boolean
  /** Query params. Always pass datetimes here: a raw "+00:00" in a URL string decodes
   *  to a space server-side and the request is rejected. */
  params?: Record<string, string | number | boolean | undefined>
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, headers = {}, workspaceId = getWorkspaceId(), raw, params } = options
  const target = params
    ? `${path}${path.includes('?') ? '&' : '?'}${new URLSearchParams(
        Object.entries(params)
          .filter(([, v]) => v !== undefined)
          .map(([k, v]) => [k, String(v)]),
      ).toString()}`
    : path
  const tokens = getTokens()
  const h: Record<string, string> = { ...headers }
  if (body !== undefined) h['Content-Type'] = 'application/json'
  if (tokens?.access_token) h.Authorization = `Bearer ${tokens.access_token}`
  if (workspaceId) h['X-Workspace-Id'] = workspaceId

  let res = await fetch(target, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) })

  if (res.status === 401 && tokens?.refresh_token) {
    const ok = await tryRefresh()
    if (ok) {
      const t2 = getTokens()
      if (t2) h.Authorization = `Bearer ${t2.access_token}`
      res = await fetch(path, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) })
    }
  }

  if (raw) {
    if (!res.ok) throw await toError(res)
    return undefined as T
  }

  if (!res.ok) throw await toError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

async function toError(res: Response): Promise<ApiError> {
  try {
    const data = await res.json()
    const err = data?.error ?? {}
    return new ApiError(res.status, err.code ?? 'HTTP_ERROR', err.message ?? res.statusText, err.details ?? {})
  } catch {
    return new ApiError(res.status, 'HTTP_ERROR', res.statusText || '请求失败')
  }
}

// ------------------------------------------------------------------ types
export type Page<T> = { items: T[]; next_cursor: string | null; total: number }
export type Workspace = { id: string; name: string; slug: string; timezone: string; created_at: string }
export type Membership = { workspace: Workspace; role: string }
export type Me = { user: { id: string; email: string; display_name: string | null }; memberships: Membership[] }
export type AiTask = {
  id: string
  task_type: string
  agent_key: string
  agent_version: string
  prompt_version: string
  status: 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled'
  input_json: Record<string, unknown>
  output_json: Record<string, unknown> | null
  artifact_type: string | null
  model_provider: string | null
  model_name: string | null
  attempts: number
  max_attempts: number
  error_code: string | null
  error_message: string | null
  warnings: string[]
  duration_ms: number | null
  prompt_tokens: number | null
  completion_tokens: number | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}
export type AiTaskAccepted = { task_id: string; status: string; poll_url: string }
export type TaskRun = {
  id: string
  attempt: number
  status: string
  context_snapshot: { sections: { key: string; status: string; note: string; summary: unknown }[] } | null
  output_json: Record<string, unknown> | null
  error_json: Record<string, unknown> | null
  validation_repair_attempted: boolean
  duration_ms: number | null
}
export type TaskEvent = { id: string; event_type: string; payload: Record<string, unknown>; created_at: string }
export type AgentCard = {
  agent_key: string
  name: string
  description: string
  category: string
  version: string
  task_types: string[]
  artifact_type: string
  allowed_tools: string[]
  human_review_policy: string
  default_max_tokens: number
  default_timeout_seconds: number
  enabled: boolean
}
export type ToolCard = { tool_key: string; name: string; description: string; category: string; risk: string; version: string }

// ---------------------------------------------------------------- V1.1 Agent console
export type EvalSuite = { key: string; task_type: string; rubric_version: string }
export type AgentVersion = {
  id: string
  agent_key: string
  task_type: string
  version_label: string
  prompt_version: string
  prompt_sha256: string
  output_schema_name: string
  output_schema_sha256: string
  config_sha256: string
  fingerprint: string
  source: string
  created_at: string
}
export type AgentEvaluation = {
  id: string
  agent_version_id: string
  agent_key: string
  task_type: string
  suite_key: string
  suite_sha256: string
  rubric_version: string
  runner: string
  provider: string
  model: string
  status: 'running' | 'succeeded' | 'failed'
  case_count: number
  passed_count: number
  failed_count: number
  average_score: number | null
  error_message: string | null
  started_at: string | null
  finished_at: string | null
  created_at: string
}
export type EvalCaseResult = {
  case_key: string
  passed: boolean
  score: number
  checks: { check: string; passed: boolean; detail?: string }[]
  error?: string
}
export type AgentEvaluationDetail = AgentEvaluation & { case_results: EvalCaseResult[] }
export type AgentSkill = {
  id: string
  skill_key: string
  version: number
  title: string
  output_schema_name: string
  content_sha256: string
  created_at: string
  updated_at: string
}
export type AgentSkillDetail = AgentSkill & {
  instruction: string
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  rubric: Record<string, unknown>
  examples: Record<string, unknown>[]
}
export type AgentSkillBinding = {
  id: string
  agent_key: string
  skill_id: string
  skill_key: string
  skill_version: number
  skill_content_sha256: string
  enabled: boolean
  created_at: string
  updated_at: string
}
export type FeedbackSummaryGroup = {
  agent_key: string
  agent_version_id: string | null
  version_label: string | null
  total: number
  useful_count: number
  not_useful_count: number
  useful_rate: number | null
  outcomes: { outcome: string; count: number }[]
  tags: { tag: string; count: number }[]
}
export type FeedbackSummary = { items: FeedbackSummaryGroup[]; total: number; next_cursor: string | null }

// V1.1 Phase 29 — human judgement about citations shown in a task run (ADR-0033).
export type CitationDecision = 'used' | 'not_used' | 'uncertain'
export type CitationFeedback = {
  id: string
  task_id: string
  citation_id: string
  citation_title: string
  source_type: 'knowledge' | 'memory'
  agent_key: string
  agent_version_id: string | null
  decision: CitationDecision
  note: string | null
  created_by: string
  created_at: string
  updated_at: string
}
export type CitationFeedbackCreate = { citation_id: string; decision: CitationDecision; note?: string | null }
export type CitationSummaryGroup = {
  agent_key: string
  agent_version_id: string | null
  version_label: string | null
  total: number
  used: number
  not_used: number
  uncertain: number
  used_rate: number | null
  decisions: { decision: CitationDecision; count: number }[]
}
export type CitationSummary = { items: CitationSummaryGroup[]; total: number; next_cursor: string | null }

// V1.1 Phase 5 — controlled Director proposals (ADR-0013)
export type DirectorAction = {
  key: string
  label: string
  workflow_key: string
  needs_project: boolean
  needs_content: boolean
}

export type DirectorProposal = {
  plan_id: string
  status: string
  workflow_key: string
  workflow_template_version: number
  workflow_template_sha256: string
  detail_url: string
  project_id: string | null
  auto_revision_at: string | null
  auto_revision_estimate: string | null
}
export type RegressionStatus = 'unchanged' | 'changed' | 'regressed'
export type RegressionCaseStatus = 'unchanged' | 'improved' | 'regressed' | 'added' | 'removed'
export type RegressionCheckStatus = 'passed' | 'failed' | 'added' | 'removed'
export type RegressionParticipant = {
  evaluation_id: string
  agent_version_id: string
  version_label: string
  fingerprint: string
  passed_count: number
  failed_count: number
  case_count: number
  average_score: number | null
  finished_at: string | null
}
export type RegressionCase = {
  case_key: string
  status: RegressionCaseStatus
  baseline_passed: boolean | null
  candidate_passed: boolean | null
  baseline_score: number | null
  candidate_score: number | null
  score_delta: number | null
  checks: { check: string; baseline_status: RegressionCheckStatus | null; candidate_status: RegressionCheckStatus | null }[]
}
export type RegressionComparison = {
  agent_key: string
  task_type: string
  suite_key: string
  suite_sha256: string
  rubric_version: string
  status: RegressionStatus
  baseline: RegressionParticipant
  candidate: RegressionParticipant
  passed_delta: number
  failed_delta: number
  average_score_delta: number | null
  cases: RegressionCase[]
}

/** Download an authenticated binary endpoint as a Blob without exposing tokens in a URL. */
export async function downloadFile(path: string, fallbackName: string, workspaceId = getWorkspaceId()): Promise<void> {
  const h: Record<string, string> = {}
  const tokens = getTokens()
  if (tokens?.access_token) h.Authorization = `Bearer ${tokens.access_token}`
  if (workspaceId) h['X-Workspace-Id'] = workspaceId
  let res = await fetch(path, { headers: h })
  if (res.status === 401 && tokens?.refresh_token && (await tryRefresh())) {
    const refreshed = getTokens()
    if (refreshed) h.Authorization = `Bearer ${refreshed.access_token}`
    res = await fetch(path, { headers: h })
  }
  if (!res.ok) throw await toError(res)
  const disposition = res.headers.get('Content-Disposition') ?? ''
  const match = /filename="?([^";]+)"?/.exec(disposition)
  const name = match?.[1] ?? fallbackName
  const url = URL.createObjectURL(await res.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = name
  anchor.click()
  URL.revokeObjectURL(url)
}
