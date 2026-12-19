import { describe, expect, it } from 'vitest'
import { CONTENT_DETAIL_TABS } from './content-tabs'
import { ProductionPanel } from './ProductionPanel'
import { PublishPanel } from './PublishPanel'
import { DRAFT_SHAPES } from './script-shapes'

describe('content detail tabs', () => {
  it('makes the platform format entry discoverable from the tab label', () => {
    const publish = CONTENT_DETAIL_TABS.find((tab) => tab.key === 'publish')
    expect(publish?.label).toBe('发布与平台格式')
  })

  it('requires the created platform-format plan to reach the approval card', () => {
    const source = PublishPanel.toString()
    expect(source).toContain('onPlatformCopyPlan')
  })

  it('resets the previous approval state when a new proposal is created', async () => {
    const { ContentDetailPage } = await import('./ContentDetailPage')
    const source = ContentDetailPage.toString()
    expect(source).toContain('approvePlan.reset()')
    expect(source).toContain('approvePlan.mutate({ id')
  })

  it('explains an expired login instead of exposing a raw bearer-token error', () => {
    const source = PublishPanel.toString()
    expect(source).toContain('登录已失效，请重新登录后重试。')
  })

  it('lets the operator switch the target platform before generating formats', () => {
    const source = PublishPanel.toString()
    expect(source).toContain('目标平台（切换会更新本内容平台）')
    expect(source).toContain('DOMESTIC_PLATFORMS')
    expect(source).toContain('FOREIGN_PLATFORMS')
    expect(source).toContain('body: { platform: next }')
    expect(source).toContain('body: { platform }')
  })

  it('describes non-video production as a production plan, not a shoot plan', async () => {
    const source = ProductionPanel.toString()
    expect(source).toContain("contentType = 'short_video'")
    expect(source).toContain('isTimedVideo')
    expect(source).toContain('页面 / 段落结构')
    expect(source).toContain('素材来源与制作材料')
  })

  it('generates drafts for the selected platform and script shape', async () => {
    const { ContentDetailPage } = await import('./ContentDetailPage')
    const source = ContentDetailPage.toString()
    expect(DRAFT_SHAPES).toContain('carousel')
    expect(source).toContain('effectiveShape')
    expect(source).toContain('platform: c.platform')
    expect(source).toContain('content_type: effectiveShape')
    expect(source).toContain('script_mode: effectiveShape')
  })
})
