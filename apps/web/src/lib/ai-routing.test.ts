import { describe, expect, it } from 'vitest'
import { routingBody, routingForm, routingSummary, type AiRouting } from './ai-routing'

function sample(overrides: Partial<AiRouting> = {}): AiRouting {
  return {
    models: { default: 'primary', fast: 'fast' },
    inherited_models: { default: 'deploy-primary', fast: 'deploy-fast' },
    max_tokens: 4096,
    timeout_seconds: 120,
    provider_mode: 'deployment',
    provider: { provider: 'openai_compatible', base_url: 'https://example.invalid/v1', has_api_key: true, deployment_mode: 'deployment' },
    limits: { max_tokens: 4096, timeout_seconds: 120 },
    can_edit: true,
    ...overrides,
  }
}

describe('workspace model routing form', () => {
  it('maps blank optional bounds to null (inherit) instead of zero', () => {
    expect(routingBody({ default: ' a ', fast: 'b' }, '', ' ', 'deployment')).toEqual({
      models: { default: 'a', fast: 'b' },
      max_tokens: null,
      timeout_seconds: null,
      provider_mode: 'deployment',
    })
  })

  it('leaves an inherited deployment cap blank but exposes an explicit pin', () => {
    expect(routingForm(sample()).maxTokens).toBe('')
    expect(routingForm(sample({ max_tokens: 1024 })).maxTokens).toBe('1024')
  })

  it('summarizes the effective defaults rather than an empty string', () => {
    expect(routingSummary(sample())).toContain('默认 primary')
    expect(routingSummary(undefined)).toBe('—')
  })
})
