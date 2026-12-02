/** Workspace model-routing shapes and pure form mapping (kept out of the component). */

export type AgentRoutingOverride = {
  tier: 'default' | 'fast'
  max_tokens?: number | null
  timeout_seconds?: number | null
}

export type AiRouting = {
  models: { default: string; fast: string }
  inherited_models: { default: string; fast: string }
  max_tokens: number
  timeout_seconds: number
  provider_mode: 'deployment' | 'mock'
  provider: { provider: string; base_url: string; has_api_key: boolean; deployment_mode: string }
  limits: { max_tokens: number; timeout_seconds: number }
  agent_overrides: Record<string, AgentRoutingOverride>
  agent_routing: Record<string, { tier: 'default' | 'fast'; model: string; source: string; max_tokens: number; timeout_seconds: number }>
  can_edit: boolean
}

export type AiRoutingBody = {
  models: { default: string; fast: string }
  max_tokens: number | null
  timeout_seconds: number | null
  provider_mode: 'deployment' | 'mock'
  agent_overrides: Record<string, AgentRoutingOverride>
}

/** Empty optional fields mean "follow deployment", never 0. */
export function routingBody(
  models: { default: string; fast: string },
  maxTokens: string,
  timeoutSeconds: string,
  providerMode: 'deployment' | 'mock',
  agentOverrides: Record<string, AgentRoutingOverride> = {},
): AiRoutingBody {
  return {
    models: { default: models.default.trim(), fast: models.fast.trim() },
    max_tokens: maxTokens.trim() === '' ? null : Number(maxTokens),
    timeout_seconds: timeoutSeconds.trim() === '' ? null : Number(timeoutSeconds),
    provider_mode: providerMode,
    agent_overrides: Object.fromEntries(
      Object.entries(agentOverrides).map(([key, value]) => [key, { tier: value.tier }]),
    ),
  }
}

export function routingForm(routing: AiRouting | undefined): {
  models: { default: string; fast: string }
  maxTokens: string
  timeoutSeconds: string
  providerMode: 'deployment' | 'mock'
  agentTiers: Record<string, '' | 'default' | 'fast'>
} {
  if (!routing)
    return {
      models: { default: '', fast: '' },
      maxTokens: '',
      timeoutSeconds: '',
      providerMode: 'deployment',
      agentTiers: {},
    }
  return {
    models: routing.models,
    maxTokens: routing.max_tokens === routing.limits.max_tokens ? '' : String(routing.max_tokens),
    timeoutSeconds:
      routing.timeout_seconds === routing.limits.timeout_seconds ? '' : String(routing.timeout_seconds),
    providerMode: routing.provider_mode,
    agentTiers: Object.fromEntries(
      Object.entries(routing.agent_overrides).map(([key, value]) => [key, value.tier]),
    ) as Record<string, '' | 'default' | 'fast'>,
  }
}

/** Saving a tier writes only tier overrides; per-Agent caps are intentionally not editable.
 * An inherited Agent is represented by absence, so choosing "继承" can remove an override. */
export function agentTierBody(tiers: Record<string, string>): Record<string, AgentRoutingOverride> {
  return Object.fromEntries(
    Object.entries(tiers)
      .filter(([, tier]) => tier === 'default' || tier === 'fast')
      .map(([key, tier]) => [key, { tier: tier as 'default' | 'fast' }]),
  )
}

export function routingSummary(routing: AiRouting | undefined): string {
  if (!routing) return '—'
  const overridden = Object.keys(routing.agent_overrides).length
  const agents = overridden ? ` · ${overridden} 个 Agent 已覆盖` : ''
  return `默认 ${routing.models.default} · 快速 ${routing.models.fast} · 上限 ${routing.max_tokens} tokens / ${routing.timeout_seconds}s${agents}`
}

export type AiProviderConnection = {
  provider: string
  base_url: string
  has_api_key: boolean
  default_model: string
  fast_model: string
  enabled: boolean
  source: 'deployment' | 'workspace'
  can_edit: boolean
}

export type AiProviderConnectionBody = {
  provider: 'openai_compatible'
  base_url: string
  api_key: string
  default_model: string
  fast_model: string
  enabled: boolean
}

export function providerConnectionBody(input: {
  baseUrl: string
  apiKey: string
  defaultModel: string
  fastModel: string
  enabled: boolean
}): AiProviderConnectionBody {
  return {
    provider: 'openai_compatible',
    base_url: input.baseUrl.trim(),
    api_key: input.apiKey,
    default_model: input.defaultModel.trim(),
    fast_model: input.fastModel.trim(),
    enabled: input.enabled,
  }
}
