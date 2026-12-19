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
    expect(source).toContain('contentType = "short_video"')
    expect(source).toContain('isTimedVideo')
    expect(source).toContain('页面 / 段落结构')
    expect(source).toContain('素材来源与制作材料')
    expect(source).toContain('待制作')
    expect(source).toContain('制作中')
    expect(source).toContain('第 ')
  })

  it('uses production completion wording for non-video content', async () => {
    const source = await import('./ContentDetailPage.tsx?raw').then((m) => m.default as string)
    expect(source).toContain("n.to === 'production_ready' && !isTimedVideo")
    expect(source).toContain("label: '制作完成'")
  })

  it('opens a large version detail dialog when clicking a version', async () => {
    const source = await import('./ContentDetailPage.tsx?raw').then((m) => m.default as string)
    expect(source).toContain('setDetailOpen(true)')
    expect(source).toContain('createPortal(')
    expect(source).toContain('document.body')
    expect(source).toContain('role="dialog"')
    expect(source).toContain('max-w-5xl')
    expect(source).toContain('aria-modal="true"')
    expect(source).toContain('这一版相对上一版改了什么')
    expect(source).toContain('恢复此版本')
  })

  it('opens the versions tab and marks the saved version after manual save', async () => {
    const { ContentDetailPage } = await import('./ContentDetailPage')
    const source = ContentDetailPage.toString()
    expect(source).toContain('setSavedVersionId(v.id)')
    expect(source).toContain("setTab(\"versions\")")
    const contentSource = await import('./ContentDetailPage?raw').then((m) => m.default as string).catch(() => '')
    if (!contentSource) {
      expect(source).toContain('focusVersionId: savedVersionId')
      expect(source).toContain('sectionImageCount')
    } else {
      expect(contentSource).toContain('刚保存')
      expect(contentSource).toContain('含图片')
    }
  })

  it('lets article and carousel sections insert images from the asset center', async () => {
    const { ScriptEditor } = await import('./ScriptEditor')
    const source = ScriptEditor.toString()
    expect(source).toContain('插入图片')
    expect(source).toContain("asset_type: \"image\"")
    expect(source).toContain('/download-url')
    expect(source).toContain('保存为新版本后生效')
    expect(source).toContain('imageUrls[image.asset_id]')
    expect(source).toContain("window.open(imageUrls[image.asset_id], \"_blank\"")
    expect(source).toContain('移除图片')
    expect(source).toContain('顺序（辅助）')
    expect(source).toContain('页序（辅助）')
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
