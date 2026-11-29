/** Production types — mirrors apps/api/app/domains/production/schemas.py (blueprint §7.12) */

export type Shot = {
  shot: string
  duration: number
  dialogue: string
  visual: string
  framing: string
  b_roll: string
}

export type PlanJson = {
  shoot_mode: string
  estimated_duration: number
  locations: string[]
  props: string[]
  shot_list: Shot[]
  b_roll: string[]
  edit_notes: string
  subtitle_notes: string
  cover_idea: string
}

export type ChecklistItem = {
  id: string
  label: string
  details: string | null
  sort_order: number
  is_done: boolean
  completed_at: string | null
}

export type PlanReadiness = {
  ready: boolean
  blockers: string[]
  warnings: string[]
  shot_count: number
  total_duration: number
}

export type ProductionPlan = {
  id: string
  content_id: string
  version: number
  plan_json: PlanJson
  status: string
  updated_at: string
}

export type PlanDetail = {
  plan: ProductionPlan
  checklist: ChecklistItem[]
  readiness: PlanReadiness
  conflicts: string[]
  script_duration: number
}

export const PLAN_STATUS_LABELS: Record<string, string> = {
  draft: '草稿',
  ready: '待拍',
  in_progress: '拍摄中',
  completed: '已完成',
}

export const EMPTY_PLAN: PlanJson = {
  shoot_mode: '',
  estimated_duration: 0,
  locations: [],
  props: [],
  shot_list: [],
  b_roll: [],
  edit_notes: '',
  subtitle_notes: '',
  cover_idea: '',
}
