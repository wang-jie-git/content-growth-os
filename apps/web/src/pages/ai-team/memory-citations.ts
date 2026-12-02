export type MemoryCitation = {
  id?: unknown
  title?: unknown
  scope_type?: unknown
  category?: unknown
  confidence?: unknown
  source_type?: unknown
  memory_type?: unknown
  approved_at?: unknown
  expires_at?: unknown
}

export type MemoryCitationView = {
  items: MemoryCitation[]
  total_available?: number
  not_included?: number | null
  truncated?: boolean
  ranking_query?: string | null
  retrieval?: string
}

/** Parse only known fields; the snapshot is stored JSON and may come from older runs. */
export function parseMemoryCitation(value: unknown): MemoryCitationView | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null
  const raw = value as Record<string, unknown>
  if (!Array.isArray(raw.items)) return null
  return {
    items: raw.items
      .filter((item): item is MemoryCitation => Boolean(item) && typeof item === 'object' && !Array.isArray(item))
      .map((item) => {
        if (typeof item.memory_type === 'string') return item
        // Older snapshots used the knowledge category; production/performance map
        // back to their durable memory type without pretending it was labelled so.
        const inferred = item.category === 'production' || item.category === 'performance' ? item.category : undefined
        return inferred ? { ...item, memory_type: inferred } : item
      }),
    total_available: typeof raw.total_available === 'number' ? raw.total_available : undefined,
    not_included: typeof raw.not_included === 'number' ? raw.not_included : raw.truncated === true ? null : undefined,
    truncated: raw.truncated === true,
    ranking_query: typeof raw.ranking_query === 'string' ? raw.ranking_query : null,
    retrieval: typeof raw.retrieval === 'string' ? raw.retrieval : undefined,
  }
}
