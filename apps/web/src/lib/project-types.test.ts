import { describe, expect, it } from 'vitest'
import { objectiveLabel } from './project-types'

describe('objectiveLabel', () => {
  it('translates stable objective codes into Chinese', () => {
    expect(objectiveLabel('awareness')).toBe('认知')
    expect(objectiveLabel('engagement')).toBe('互动')
    expect(objectiveLabel('leads')).toBe('线索')
    expect(objectiveLabel('SALES')).toBe('销售')
  })

  it('keeps already readable Chinese strategy prose', () => {
    expect(objectiveLabel('建立信任')).toBe('建立信任')
    expect(objectiveLabel('提升私信咨询')).toBe('提升私信咨询')
  })

  it('falls back to objective code when prose is empty', () => {
    expect(objectiveLabel('', 'community')).toBe('社群')
    expect(objectiveLabel(null, 'other')).toBe('其他')
    expect(objectiveLabel()).toBe('—')
  })
})
