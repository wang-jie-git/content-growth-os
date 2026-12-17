/**
 * Connector settings (ADR-0042 redline 7): what the workspace is allowed to reach.
 *
 * Three facts the page must never blur:
 * - a connector is off until someone turns it on;
 * - a stored key is reported as "exists", never echoed back;
 * - a place is chosen from real candidates, never guessed from a name.
 */

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Button, Card, Field, inputClass } from '../../components/ui/primitives'
import { request } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'

type Connector = {
  key: string
  label: string
  kind: string
  read_only: boolean
  enabled: boolean
  breaker_open: boolean
  kill_switch: boolean
  base_url: string | null
  default_base_url: string | null
  has_api_key: boolean
  location: { latitude: number; longitude: number; name?: string } | null
}

type Candidate = {
  name: string
  country: string | null
  admin1: string | null
  latitude: number
  longitude: number
  timezone: string | null
}

type GeocodeResult = { ok: boolean; message: string; candidates: Candidate[] }

type TryResult = { ok: boolean; error_kind: string | null; message: string; data: Record<string, unknown> }

const KIND_LABEL: Record<string, string> = { api: 'HTTP API', mcp: 'MCP', cli: '本地命令' }

export function ConnectorsPage() {
  const ws = useWorkspaceId()
  const { workspace } = useAuth()
  const qc = useQueryClient()
  const canEdit = workspace ? ['owner', 'admin'].includes(workspace.role) : false

  const list = useQuery({
    queryKey: ['connectors', ws],
    queryFn: () => request<Connector[]>(`/api/v1/workspaces/${ws}/connectors`),
  })

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ['connectors', ws] })
  }

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-lg font-medium text-mist-100">外部连接器</h1>
        <p className="mt-1 text-[13px] text-fg-muted">
          连接器默认全部关闭。打开一个，只是允许这一个；关掉或急停时本地画板与数据不受影响。
        </p>
      </div>

      {!canEdit ? (
        <Card className="p-4">
          <p className="text-[13px] text-fg-muted">只有 owner / admin 可以修改连接器配置。</p>
        </Card>
      ) : null}

      {list.isLoading ? <Card className="p-4 text-[13px] text-fg-muted">读取中…</Card> : null}
      {list.isError ? <Card className="p-4 text-[13px] text-ember-400">读取失败：{(list.error as Error).message}</Card> : null}

      <div className="space-y-3">
        {(list.data ?? []).map((c) => (
          <ConnectorCard key={c.key} connector={c} ws={ws} canEdit={canEdit} onChanged={invalidate} />
        ))}
      </div>
    </div>
  )
}

function ConnectorCard({
  connector,
  ws,
  canEdit,
  onChanged,
}: {
  connector: Connector
  ws: string
  canEdit: boolean
  onChanged: () => void
}) {
  const [baseUrl, setBaseUrl] = useState(connector.base_url ?? '')
  const [apiKey, setApiKey] = useState('')
  const [city, setCity] = useState('')
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [note, setNote] = useState<string | null>(null)

  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) =>
      request<Connector>(`/api/v1/workspaces/${ws}/connectors/${connector.key}`, { method: 'PUT', body }),
    onSuccess: () => {
      setApiKey('')
      setNote('已保存')
      onChanged()
    },
    onError: (e: Error) => setNote(e.message),
  })

  const geocode = useMutation({
    mutationFn: (q: string) =>
      request<GeocodeResult>(`/api/v1/workspaces/${ws}/connectors/geocode/search?q=${encodeURIComponent(q)}`),
    onSuccess: (r) => {
      setCandidates(r.candidates)
      setNote(r.ok ? null : r.message)
    },
    onError: (e: Error) => setNote(e.message),
  })

  const trial = useMutation({
    mutationFn: () =>
      request<TryResult>(`/api/v1/workspaces/${ws}/connectors/${connector.key}/try`, {
        method: 'POST',
        body: { params: {} },
      }),
    onSuccess: (r) =>
      setNote(r.ok ? `试跑成功：${JSON.stringify(r.data).slice(0, 120)}` : `试跑失败（${r.error_kind}）：${r.message}`),
    onError: (e: Error) => setNote(e.message),
  })

  const isWeather = connector.key === 'weather'

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-[14px] font-medium text-mist-100">{connector.label}</span>
          <span className="rounded border border-ink-700 px-1.5 py-0.5 text-[11px] text-fg-muted">
            {KIND_LABEL[connector.kind] ?? connector.kind}
          </span>
          {connector.read_only ? (
            <span className="rounded border border-ink-700 px-1.5 py-0.5 text-[11px] text-fg-muted">只读</span>
          ) : null}
          {connector.breaker_open ? (
            <span className="rounded border border-gold-400/40 bg-gold-400/10 px-1.5 py-0.5 text-[11px] text-gold-400">
              熔断中
            </span>
          ) : null}
        </div>
        <label className="flex items-center gap-2 text-[12.5px] text-mist-200">
          <input
            type="checkbox"
            checked={connector.enabled}
            disabled={!canEdit || save.isPending}
            onChange={(e) => save.mutate({ enabled: e.target.checked })}
          />
          启用
        </label>
      </div>

      {connector.kill_switch ? (
        <p className="mt-2 text-[12px] text-gold-400">
          部署级急停已开启，所有连接器都不会执行；这是运维开关，页面无法覆盖。
        </p>
      ) : null}

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <Field
          label="API 地址（可选）"
          hint={connector.default_base_url ? '留空即使用上面的默认端点' : '这类连接器没有默认地址，必须填写'}
        >
          <input
            className={inputClass}
            placeholder={connector.default_base_url ?? '（该连接器无默认地址）'}
            value={baseUrl}
            disabled={!canEdit}
            onChange={(e) => setBaseUrl(e.target.value)}
          />
        </Field>
        <Field
          label={connector.has_api_key ? 'API Key（已保存）' : 'API Key'}
          hint={connector.has_api_key ? '留空表示不修改；填写新值才会覆盖' : '仅加密存储后端子服务端，读取时只返回"是否存在"'}
        >
          <input
            className={inputClass}
            type="password"
            placeholder={connector.has_api_key ? '••••••••（已保存）' : 'sk-…'}
            value={apiKey}
            disabled={!canEdit}
            onChange={(e) => setApiKey(e.target.value)}
          />
        </Field>
      </div>

      {isWeather ? (
        <div className="mt-3 rounded-lg border border-ink-700 bg-ink-900/40 p-3">
          <p className="text-[12.5px] text-mist-200">
            默认位置：
            {connector.location
              ? `${connector.location.name ?? '已保存'}（${connector.location.latitude.toFixed(2)}, ${connector.location.longitude.toFixed(2)}）`
              : '未设置'}
          </p>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <input
              className={inputClass}
              placeholder="输入城市名，例如 上海 / Hangzhou"
              value={city}
              disabled={!canEdit}
              onChange={(e) => setCity(e.target.value)}
            />
            <Button
              size="sm"
              variant="outline"
              disabled={!canEdit || !city.trim() || geocode.isPending}
              onClick={() => geocode.mutate(city.trim())}
            >
              {geocode.isPending ? '查询中…' : '查坐标'}
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={!canEdit}
              onClick={() => {
                if (!navigator.geolocation) {
                  setNote('这个浏览器不支持定位')
                  return
                }
                navigator.geolocation.getCurrentPosition(
                  (pos) => {
                    const { latitude, longitude } = pos.coords
                    save.mutate({ location: { latitude, longitude, name: '当前位置' } })
                  },
                  (err) => setNote(`定位失败：${err.message}（可改用城市名查询）`),
                  { timeout: 8000 },
                )
              }}
            >
              用当前位置
            </Button>
          </div>
          {candidates.length > 0 ? (
            <div className="mt-2 space-y-1">
              <p className="text-[11.5px] text-fg-muted">系统不会替你选，请点选正确的那一个：</p>
              {candidates.map((c) => (
                <button
                  key={`${c.name}-${c.admin1}-${c.latitude}`}
                  className="block w-full rounded border border-ink-700 px-2 py-1 text-left text-[12.5px] text-mist-200 hover:border-gold-400/40"
                  onClick={() => {
                    save.mutate({ location: { latitude: c.latitude, longitude: c.longitude, name: c.name } })
                    setCandidates([])
                  }}
                >
                  {c.name}
                  {c.admin1 ? ` · ${c.admin1}` : ''}
                  {c.country ? ` · ${c.country}` : ''}
                  <span className="text-fg-faint">
                    {' '}
                    ({c.latitude.toFixed(2)}, {c.longitude.toFixed(2)})
                  </span>
                </button>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}

      <div className="mt-3 flex items-center gap-2">
        <Button
          size="sm"
          disabled={!canEdit || save.isPending}
          onClick={() => save.mutate({ base_url: baseUrl, ...(apiKey ? { api_key: apiKey } : {}) })}
        >
          保存配置
        </Button>
        <Button size="sm" variant="outline" disabled={trial.isPending} onClick={() => trial.mutate()}>
          {trial.isPending ? '试跑中…' : '试跑一次'}
        </Button>
        {note ? <span className="text-[12px] text-fg-muted">{note}</span> : null}
      </div>
    </Card>
  )
}
