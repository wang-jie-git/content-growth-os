import { StatusPill } from '../../components/ui/primitives'

const MAP: Record<string, { tone: string; label: string }> = {
  approved: { tone: 'succeeded', label: '正式版本' },
  draft: { tone: 'queued', label: '草稿' },
  superseded: { tone: 'cancelled', label: '已被取代' },
}

export function ProfileBadge({ status }: { status: string }) {
  const m = MAP[status] ?? { tone: 'queued', label: status }
  return <StatusPill status={m.tone} label={m.label} />
}
