import { describe, expect, it } from 'vitest'
import { DOMESTIC_PLATFORMS, FOREIGN_PLATFORMS, PLATFORM_LABELS, platformLabel } from './labels'

describe('platform labels', () => {
  it('separates domestic and foreign platform choices', () => {
    expect(DOMESTIC_PLATFORMS).toContain('shipinhao')
    expect(DOMESTIC_PLATFORMS).not.toContain('tiktok')
    expect(FOREIGN_PLATFORMS).toContain('tiktok')
    expect(FOREIGN_PLATFORMS).not.toContain('shipinhao')
  })

  it('labels all platform choices in Chinese-facing UI', () => {
    for (const key of [...DOMESTIC_PLATFORMS, ...FOREIGN_PLATFORMS]) {
      expect(PLATFORM_LABELS[key]).toBeTruthy()
      expect(platformLabel(key)).toBe(PLATFORM_LABELS[key])
    }
  })
})
