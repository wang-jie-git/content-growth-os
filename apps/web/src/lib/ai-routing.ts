/** Workspace model-routing shapes and pure form mapping (kept out of the component). */

export type AiRouting = {
  models: { default: string; fast: string }
  inherited_models: { default: string; fast: string }
  max_tokens: number
  timeout_seconds: number
  provider_mode: 'deployment' | 'mock'
  provider: { provider: string; base_url: string; has_api_key: boolean; deployment_mode: string }
  limits: { max_tokens: number; timeout_seconds: number }
  can_edit: boolean
}

export type AiRoutingBody = {
  models: { default: string; fast: string }
  max_tokens: number | null
  timeout_seconds: number | null
  provider_mode: 'deployment' | 'mock'
}

/** Empty optional fields mean "follow deployment", never 0. */
export function routingBody(
  models: { default: string; fast: string },
  maxTokens: string,
  timeoutSeconds: string,
  providerMode: 'deployment' | 'mock',
): AiRoutingBody {
  return {
    models: { default: models.default.trim(), fast: models.fast.trim() },
    max_tokens: maxTokens.trim() === '' ? null : Number(maxTokens),
    timeout_seconds: timeoutSeconds.trim() === '' ? null : Number(timeoutSeconds),
    provider_mode: providerMode,
  }
}

export function routingForm(routing: AiRouting | undefined): {
  models: { default: string; fast: string }
  maxTokens: string
  timeoutSeconds: string
  providerMode: 'deployment' | 'mock'
} {
  if (!routing) return { models: { default: '', fast: '' }, maxTokens: '', timeoutSeconds: '', providerMode: 'deployment' }
  return {
    models: routing.models,
    maxTokens: routing.max_tokens === routing.limits.max_tokens ? '' : String(routing.max_tokens),
    timeoutSeconds:
      routing.timeout_seconds === routing.limits.timeout_seconds ? '' : String(routing.timeout_seconds),
    providerMode: routing.provider_mode,
  }
}

export function routingSummary(routing: AiRouting | undefined): string {
  if (!routing) return '—'
  return `默认 ${routing.models.default} · 快速 ${routing.models.fast} · 上限 ${routing.max_tokens} tokens / ${routing.timeout_seconds}s`
}
