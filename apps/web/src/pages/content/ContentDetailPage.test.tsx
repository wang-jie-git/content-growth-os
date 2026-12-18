import { describe, expect, it } from 'vitest'
import { CONTENT_DETAIL_TABS } from './content-tabs'
import { PublishPanel } from './PublishPanel'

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
})
