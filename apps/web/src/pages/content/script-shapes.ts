export const DRAFT_SHAPES = ['short_video', 'carousel', 'article', 'post'] as const

export type DraftShape = (typeof DRAFT_SHAPES)[number]

export const DRAFT_SHAPE_LABELS: Record<DraftShape, string> = {
  short_video: '短视频脚本',
  carousel: '图文 / Carousel',
  article: '文章 / 图文长内容',
  post: '短帖 / 通用',
}

export const DRAFT_SHAPE_HINTS: Record<DraftShape, string> = {
  short_video: '按秒数分段，包含口播、画面和屏幕文字。',
  carousel: '按页/卡片分段，包含页正文、画面建议和页标题。',
  article: '按文章结构生成：导语、小标题、正文段落、证据位置与行动号召。',
  post: '按短帖结构生成，不要求口播和拍摄信息。',
}
