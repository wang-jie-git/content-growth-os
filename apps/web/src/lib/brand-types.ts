/** Brand Center types — mirrors apps/api/app/domains/brands/schemas.py */

export type SectionStatus = {
  key: string
  label: string
  hint: string
  essential: boolean
  filled: boolean
}

export type Completeness = {
  sections: SectionStatus[]
  score: number
  filled: number
  total: number
  essential_missing: string[]
  ready: boolean
}

export type Brand = {
  id: string
  name: string
  description: string | null
  industry: string | null
  website: string | null
  status: string
  facts: Record<string, unknown>
  created_at: string
}

export type BrandListItem = Brand & {
  current_version: number | null
  latest_version: number | null
  completeness_score: number | null
  essential_missing: string[]
}

export type Dna = {
  brand_name: string
  positioning: string
  audience: string
  value_proposition: string
  brand_voice: string[]
  pain_points: string[]
  products_services: string[]
  content_style: string[]
  proof_points: string[]
  constraints: string[]
  goals: string[]
  platform_preferences: string[]
  identity: Record<string, string>
  unknowns: string[]
}

export type BrandProfile = {
  id: string
  brand_id: string
  version: number
  profile_json: { dna: Dna; meta: Record<string, unknown> }
  summary: string | null
  completeness: Completeness
  status: 'draft' | 'approved' | 'superseded'
  source: 'manual' | 'ai' | 'restored'
  task_id: string | null
  restored_from_id: string | null
  created_at: string
  approved_at: string | null
}

export type BrandDetail = {
  brand: Brand
  current_profile: BrandProfile | null
  latest_profile: BrandProfile | null
  profiles_count: number
  completeness: Completeness | null
  interview_progress: { answered: number; total: number; status: string }
}

export type Interview = {
  id: string
  status: string
  questions: { key: string; label: string; hint: string }[]
  answers: { key: string; answer: string; answered_at: string }[]
  answered: number
  total: number
}

export type DiffItem = { key: string; label: string; before: unknown; after: unknown }

/** identity 内部的子字段（模型按固定键返回，显示时翻成中文）。 */
export const IDENTITY_LABELS: Record<string, string> = {
  brand_name: '品牌名',
  industry: '行业',
  location: '城市',
  main_category: '主营品类',
  audience_scale: '经营规模',
}

export function identityLabel(key: string): string {
  return IDENTITY_LABELS[key] ?? key
}

export const SECTION_LABELS: Record<keyof Dna, string> = {
  brand_name: '品牌名',
  positioning: '定位',
  audience: '目标受众',
  value_proposition: '价值主张',
  brand_voice: '品牌语气',
  pain_points: '用户痛点',
  products_services: '产品与服务',
  content_style: '内容风格',
  proof_points: '可信凭据',
  constraints: '边界与禁区',
  goals: '经营目标',
  platform_preferences: '平台偏好',
  identity: '身份信息',
  unknowns: '待确认项',
}

export const EMPTY_DNA: Dna = {
  brand_name: '',
  positioning: '',
  audience: '',
  value_proposition: '',
  brand_voice: [],
  pain_points: [],
  products_services: [],
  content_style: [],
  proof_points: [],
  constraints: [],
  goals: [],
  platform_preferences: [],
  identity: {},
  unknowns: [],
}
