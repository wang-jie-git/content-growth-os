import { describe, expect, it } from 'vitest'
import { shootAdvice, type ForecastDay } from './weather'

function day(overrides: Partial<ForecastDay> = {}): ForecastDay {
  return { date: '2026-12-18', temp_max_c: 12, temp_min_c: 4, precip_probability_max: 10, weather_code: 1, ...overrides }
}

describe('shoot advice', () => {
  it('calls a dry day good and says why', () => {
    const a = shootAdvice(day())
    expect(a.tone).toBe('good')
    expect(a.label).toBe('可拍外景')
    expect(a.reason).toContain('10%')
  })

  it('flags heavy weather codes even with low rain probability', () => {
    const a = shootAdvice(day({ weather_code: 95, precip_probability_max: 5 }))
    expect(a.tone).toBe('bad')
    expect(a.reason).toContain('95')
  })

  it('treats 50% as the hard line', () => {
    expect(shootAdvice(day({ precip_probability_max: 50 })).tone).toBe('bad')
    expect(shootAdvice(day({ precip_probability_max: 49 })).tone).toBe('caution')
  })

  it('treats 30% as the caution line', () => {
    expect(shootAdvice(day({ precip_probability_max: 30 })).tone).toBe('caution')
    expect(shootAdvice(day({ precip_probability_max: 29 })).tone).toBe('good')
  })

  it('never invents a verdict when the provider gave nothing', () => {
    const a = shootAdvice({ date: '2026-12-18', temp_max_c: null, temp_min_c: null, precip_probability_max: null, weather_code: null })
    expect(a.tone).toBe('unknown')
    expect(a.label).toBe('无数据')
  })
})
