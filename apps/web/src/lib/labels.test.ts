import { describe, expect, it } from 'vitest'
import { AGENT_LABELS, DOMESTIC_PLATFORMS, FOREIGN_PLATFORMS, PLATFORM_LABELS, SKILL_LABELS, agentLabel, platformLabel, skillLabel } from './labels'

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

describe('agent and skill labels', () => {
  it('translates platform format advisor and creation skills without changing keys', () => {
    expect(agentLabel('platform_format_advisor')).toBe('平台格式顾问')
    expect(skillLabel('tiktok-short-video-creation')).toBe('TikTok 短视频创作')
    expect(skillLabel('website-seo-article')).toBe('官网 SEO 文章创作')
    for (const key of Object.keys(SKILL_LABELS)) {
      expect(SKILL_LABELS[key]).toBeTruthy()
      expect(skillLabel(key)).toBe(SKILL_LABELS[key])
    }
    expect(AGENT_LABELS.platform_format_advisor).toBe('平台格式顾问')
  })
})
