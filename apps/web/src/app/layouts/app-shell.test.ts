import { describe, expect, it } from 'vitest'
import {
  isCompactViewport,
  isSidebarVisible,
  nextSidebarMode,
  clearSidebarMode,
  normalizeSidebarMode,
  readSidebarMode,
} from './app-shell'

describe('app shell sidebar mode', () => {
  it('normalizes unknown stored values and storage failures to adaptive mode', () => {
    expect(normalizeSidebarMode('collapsed')).toBe('collapsed')
    expect(normalizeSidebarMode('expanded')).toBe('expanded')
    expect(normalizeSidebarMode('auto_hidden')).toBe('auto_hidden')
    expect(normalizeSidebarMode(undefined)).toBe('auto_hidden')
    expect(normalizeSidebarMode('garbage')).toBe('auto_hidden')
    expect(readSidebarMode(undefined)).toBe('auto_hidden')
    expect(readSidebarMode({ getItem: () => { throw new Error('blocked') } } as never)).toBe('auto_hidden')
  })

  it('clears stale persisted modes without throwing when storage is unavailable', () => {
    const values = new Map<string, string>([['cgos.sidebar.mode', 'collapsed']])
    const storage = {
      getItem: (key: string) => values.get(key) ?? null,
      removeItem: (key: string) => void values.delete(key),
    } as Pick<Storage, 'getItem' | 'removeItem'>

    expect(readSidebarMode(storage)).toBe('collapsed')
    clearSidebarMode(storage)
    expect(readSidebarMode(storage)).toBe('auto_hidden')
    expect(() => clearSidebarMode(undefined)).not.toThrow()
    expect(() => clearSidebarMode({ removeItem: () => { throw new Error('blocked') } } as never)).not.toThrow()
  })

  it('treats phone width and narrow portrait as compact viewports', () => {
    expect(isCompactViewport(390, false)).toBe(true)
    expect(isCompactViewport(767, false)).toBe(true)
    expect(isCompactViewport(900, true)).toBe(true)
    expect(isCompactViewport(900, false)).toBe(false)
    expect(isCompactViewport(1280, false)).toBe(false)
    expect(isCompactViewport(1280, true)).toBe(false)
  })

  it('defaults to adaptive mode: expanded on desktop, collapsed on phone/portrait', () => {
    expect(readSidebarMode(undefined)).toBe('auto_hidden')
    expect(isSidebarVisible('auto_hidden', 1440, false)).toBe(true)
    expect(isSidebarVisible('auto_hidden', 1024, false)).toBe(true)
    expect(isSidebarVisible('auto_hidden', 900, false)).toBe(true)
    expect(isSidebarVisible('auto_hidden', 900, true)).toBe(false)
    expect(isSidebarVisible('auto_hidden', 390, false)).toBe(false)
    expect(isSidebarVisible('collapsed', 1600, false)).toBe(false)
    expect(isSidebarVisible('expanded', 390, true)).toBe(true)
  })

  it('toggles by what the user sees: visible collapses, hidden expands', () => {
    expect(nextSidebarMode('auto_hidden', 1440, false)).toBe('collapsed')
    expect(nextSidebarMode('expanded', 390, true)).toBe('collapsed')
    expect(nextSidebarMode('collapsed', 1440, false)).toBe('expanded')
    expect(nextSidebarMode('auto_hidden', 390, true)).toBe('expanded')
  })
})
