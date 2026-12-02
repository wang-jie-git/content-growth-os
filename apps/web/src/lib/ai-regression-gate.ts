/** Workspace regression-gate shapes and pure form mapping. */

export type AiRegressionGate = {
  enabled: boolean
  agent_key: string | null
  baseline_evaluation_id: string | null
  candidate_evaluation_id: string | null
  can_edit: boolean
  baseline_version_id: string | null
  candidate_version_id: string | null
  last_status: string | null
  last_reason: string | null
}

export type AiRegressionGateBody = {
  enabled: boolean
  agent_key: string | null
  baseline_evaluation_id: string | null
  candidate_evaluation_id: string | null
}

export function regressionGateForm(gate: AiRegressionGate | undefined): AiRegressionGateBody {
  if (!gate) {
    return {
      enabled: false,
      agent_key: null,
      baseline_evaluation_id: null,
      candidate_evaluation_id: null,
    }
  }
  return {
    enabled: gate.enabled,
    agent_key: gate.agent_key,
    baseline_evaluation_id: gate.baseline_evaluation_id,
    candidate_evaluation_id: gate.candidate_evaluation_id,
  }
}

export function regressionGateBody(draft: AiRegressionGateBody): AiRegressionGateBody {
  return {
    enabled: draft.enabled,
    agent_key: draft.agent_key?.trim() ? draft.agent_key.trim() : null,
    baseline_evaluation_id: draft.baseline_evaluation_id?.trim() ? draft.baseline_evaluation_id.trim() : null,
    candidate_evaluation_id: draft.candidate_evaluation_id?.trim() ? draft.candidate_evaluation_id.trim() : null,
  }
}

const STATUS_LABELS: Record<string, string> = {
  disabled: '未启用',
  not_applicable: '不适用',
  invalid: '证据不可核实',
  unchanged: '无变化',
  changed: '有变化',
  regressed: '发现退化',
}

export function regressionGateStatusLabel(status: string | null | undefined): string {
  if (!status) return '尚未形成比较证据'
  return STATUS_LABELS[status] ?? status
}

/** Surface the exact evidence IDs and reason so the setting is auditable without DevTools. */
export function regressionGateSummary(gate: AiRegressionGate | undefined): string {
  if (!gate || !gate.enabled) return '未启用'
  const scope = gate.agent_key ?? '所有 Agent'
  const status = regressionGateStatusLabel(gate.last_status)
  const baseline = gate.baseline_evaluation_id ? gate.baseline_evaluation_id.slice(0, 8) : '—'
  const candidate = gate.candidate_evaluation_id ? gate.candidate_evaluation_id.slice(0, 8) : '—'
  const reason = gate.last_reason ? ` · ${gate.last_reason}` : ''
  return `${scope} · ${status} · ${baseline} → ${candidate}${reason}`
}
