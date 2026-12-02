import { describe, expect, it } from 'vitest'
import {
  isSidebarVisible,
  nextSidebarMode,
  normalizeSidebarMode,
  readSidebarMode,
  writeSidebarMode,
} from './app-shell'

describe('app shell sidebar mode', () => {
  it('normalizes unknown stored values and storage failures', () => {
    expect(normalizeSidebarMode('collapsed')).toBe('collapsed')
    expect(normalizeSidebarMode('auto_hidden')).toBe('auto_hidden')
    expect(normalizeSidebarMode(undefined)).toBe('auto_hidden')
    expect(normalizeSidebarMode('garbage')).toBe('auto_hidden')
    expect(readSidebarMode(undefined)).toBe('auto_hidden')
    expect(readSidebarMode({ getItem: () => { throw new Error('blocked') } } as never)).toBe('auto_hidden')
  })

  it('persists sidebar mode without throwing when storage is unavailable', () => {
    const values = new Map<string, string>()
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => void values.set(key, value),
    } as Pick<Storage, 'getItem' | 'setItem'>

    writeSidebarMode(storage, 'collapsed')
    expect(readSidebarMode(storage)).toBe('collapsed')
    expect(() => writeSidebarMode(undefined, 'expanded')).not.toThrow()
    expect(() => writeSidebarMode({ setItem: () => { throw new Error('blocked') } } as never, 'expanded')).not.toThrow()
  })

  it('auto hides only on narrow viewports', () => {
    expect(isSidebarVisible('auto_hidden', 900)).toBe(false)
    expect(isSidebarVisible('auto_hidden', 1280)).toBe(true)
    expect(isSidebarVisible('collapsed', 1600)).toBe(false)
    expect(isSidebarVisible('expanded', 900)).toBe(true)
  })

  it('cycles expanded, collapsed and adaptive modes', () => {
    expect(nextSidebarMode('expanded')).toBe('collapsed')
    expect(nextSidebarMode('collapsed')).toBe('auto_hidden')
    expect(nextSidebarMode('auto_hidden')).toBe('expanded')
  })
})
