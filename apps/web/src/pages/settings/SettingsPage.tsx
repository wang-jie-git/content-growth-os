import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Button, Card, ErrorState, Field, Skeleton, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { providerLabel, roleLabel } from '../../lib/labels'

type Health = { status: string; db: string; provider: string; env: string; version: string }
type Workspace = { id: string; name: string; slug: string; timezone: string }

export function SettingsPage() {
  const ws = useWorkspaceId()
  const { workspace, refreshMe } = useAuth()
  const qc = useQueryClient()
  const health = useQuery({ queryKey: ['health'], queryFn: () => request<Health>('/healthz') })
  const detail = useQuery({ queryKey: ['ws', ws], queryFn: () => request<Workspace>(`/api/v1/workspaces/${ws}`) })

  const [name, setName] = useState('')
  const [timezone, setTimezone] = useState('')

  useEffect(() => {
    if (detail.data) {
      setName(detail.data.name)
      setTimezone(detail.data.timezone)
    }
  }, [detail.data])

  const save = useMutation({
    mutationFn: () => request<Workspace>(`/api/v1/workspaces/${ws}`, { method: 'PATCH', body: { name, timezone } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ws', ws] })
      void refreshMe()
    },
  })

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-8 py-10">
      <div>
        <h1 className="mt-1 font-display text-[28px] text-mist-100">设置</h1>
      </div>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">工作区</h2>
        {detail.isLoading ? (
          <Skeleton className="mt-4 h-24" />
        ) : detail.isError ? (
          <ErrorState error={detail.error} />
        ) : (
          <div className="mt-4 space-y-4">
            <Field label="名称">
              <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="时区" hint="用于日历与发布时间显示">
              <input className={inputClass} value={timezone} onChange={(e) => setTimezone(e.target.value)} />
            </Field>
            <div className="flex items-center gap-3">
              <Button onClick={() => save.mutate()} loading={save.isPending}>
                保存
              </Button>
              {save.isSuccess ? <span className="text-[12.5px] text-moss-400">已保存</span> : null}
              {save.isError ? <span className="text-[12.5px] text-ember-400">{(save.error as Error).message}</span> : null}
              <span className="ml-auto text-[11.5px] text-fg-muted">
                角色 {roleLabel(workspace?.role)}
              </span>
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">系统状态</h2>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-[13px]">
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">服务</dt>
            <dd className={health.data?.status === 'ok' ? 'text-moss-400' : 'text-ember-400'}>{health.data?.status ?? '—'}</dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">数据库</dt>
            <dd className="text-mist-200">{health.data?.db ?? '—'}</dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">模型供应商</dt>
            <dd className="text-mist-200">
              <span title={health.data?.provider}>{providerLabel(health.data?.provider)}</span>
            </dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">环境</dt>
            <dd className="text-mist-200">{health.data?.env ?? '—'}</dd>
          </div>
        </dl>
        <p className="mt-4 text-[12px] leading-relaxed text-fg-muted">
          API 密钥只存在服务端环境变量中，永远不会下发到前端。模型、路由与预算配置通过 .env 管理（Phase 1 口径）。
        </p>
      </Card>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">尚未交付的配置项</h2>
        <ul className="mt-3 space-y-1.5 text-[12.5px] text-mist-300">
          <li>· 模型路由策略可视化编辑（Phase 9）</li>
          <li>· 资产存储与上传（Phase 7）</li>
          <li>· 数据导出与备份（Phase 9）</li>
          <li>· 团队成员邀请与角色管理（V1.1）</li>
        </ul>
      </Card>
    </div>
  )
}
