import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Button, Card, EmptyState, ErrorState, Field, Skeleton, formatTime, inputClass } from '../../components/ui/primitives'
import { downloadFile, request, type Page } from '../../lib/api-client'
import { useAuth, useWorkspaceId } from '../../lib/auth'
import { providerLabel, roleLabel } from '../../lib/labels'
import { APP_VERSION } from '../../lib/version'

type Health = { status: string; db: string; provider: string; env: string; version: string }
type Workspace = { id: string; name: string; slug: string; timezone: string }
type Account = { id: string; email: string; display_name: string | null }
type Member = { user_id: string; email: string; display_name: string | null; role: string }
type AuditEvent = {
  id: string
  actor_user_id: string | null
  actor_kind: string
  action: string
  entity_type: string
  entity_id: string | null
  metadata: Record<string, unknown>
  created_at: string
}

export function SettingsPage() {
  const ws = useWorkspaceId()
  const { workspace, me, refreshMe } = useAuth()
  const qc = useQueryClient()
  const health = useQuery({ queryKey: ['health'], queryFn: () => request<Health>('/healthz') })
  const detail = useQuery({ queryKey: ['ws', ws], queryFn: () => request<Workspace>(`/api/v1/workspaces/${ws}`) })

  const [name, setName] = useState('')
  const [timezone, setTimezone] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const passwordMismatch = newPassword !== confirmPassword

  useEffect(() => {
    if (detail.data) {
      setName(detail.data.name)
      setTimezone(detail.data.timezone)
    }
  }, [detail.data])

  useEffect(() => {
    if (me) setDisplayName(me.user.display_name ?? '')
  }, [me])

  const saveProfile = useMutation({
    mutationFn: () => request<Account>('/api/v1/auth/me', { method: 'PATCH', body: { display_name: displayName.trim() } }),
    onSuccess: () => void refreshMe(),
  })

  const changePassword = useMutation({
    mutationFn: () =>
      request<{ message: string }>('/api/v1/auth/change-password', {
        method: 'POST',
        body: { current_password: currentPassword, new_password: newPassword },
      }),
    onSuccess: () => {
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
    },
  })

  const save = useMutation({
    mutationFn: () => request<Workspace>(`/api/v1/workspaces/${ws}`, { method: 'PATCH', body: { name, timezone } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['ws', ws] })
      void refreshMe()
    },
  })
  const exportData = useMutation({
    mutationFn: () => downloadFile(`/api/v1/workspaces/${ws}/export`, `content-growth-os-export-${ws}.json`, ws),
  })

  return (
    <div className="mx-auto max-w-3xl space-y-6 px-8 py-10">
      <div>
        <h1 className="mt-1 font-display text-[28px] text-mist-100">设置</h1>
      </div>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">个人资料</h2>
        <div className="mt-4 space-y-4">
          <Field label="邮箱" hint="登录邮箱暂不支持自助修改">
            <input className={inputClass} value={me?.user.email ?? ''} disabled />
          </Field>
          <Field label="显示名称">
            <input
              className={inputClass}
              value={displayName}
              maxLength={160}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="你的称呼"
            />
          </Field>
          <div className="flex items-center gap-3">
            <Button onClick={() => saveProfile.mutate()} loading={saveProfile.isPending}>
              保存资料
            </Button>
            {saveProfile.isSuccess ? <span className="text-[12.5px] text-moss-400">已保存</span> : null}
            {saveProfile.isError ? (
              <span className="text-[12.5px] text-ember-400">{(saveProfile.error as Error).message}</span>
            ) : null}
          </div>
        </div>
      </Card>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">修改密码</h2>
        <p className="mt-1 text-[12.5px] text-fg-muted">修改密码会撤销其他设备的刷新令牌；当前访问令牌在自然过期前仍可能可用，如需立即失效请退出后重新登录。</p>
        <div className="mt-4 space-y-4">
          <Field label="当前密码">
            <input
              className={inputClass}
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
            />
          </Field>
          <Field label="新密码" hint="至少 8 位">
            <input
              className={inputClass}
              type="password"
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
            />
          </Field>
          <Field label="确认新密码" hint="请再次输入新密码">
            <input
              className={inputClass}
              type="password"
              minLength={8}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
            />
          </Field>
          {confirmPassword && passwordMismatch ? (
            <p className="text-[12.5px] text-ember-400">两次输入的新密码不一致</p>
          ) : null}
          <div className="flex items-center gap-3">
            <Button
              onClick={() => {
                if (!passwordMismatch) changePassword.mutate()
              }}
              loading={changePassword.isPending}
              disabled={!currentPassword || newPassword.length < 8 || passwordMismatch}
            >
              修改密码
            </Button>
            {changePassword.isSuccess ? (
              <span className="text-[12.5px] text-moss-400">{changePassword.data.message}</span>
            ) : null}
            {changePassword.isError ? (
              <span className="text-[12.5px] text-ember-400">{(changePassword.error as Error).message}</span>
            ) : null}
          </div>
        </div>
      </Card>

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
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">API 版本</dt>
            <dd className="text-mist-200">{health.data?.version ?? '—'}</dd>
          </div>
          <div className="flex justify-between border-b border-ink-800 pb-2">
            <dt className="text-fg-muted">前端版本</dt>
            <dd className="text-mist-200">{APP_VERSION}</dd>
          </div>
        </dl>
        <p className="mt-4 text-[12px] leading-relaxed text-fg-muted">
          API 密钥只存在服务端环境变量中，永远不会下发到前端。模型与部署级路由通过 .env 管理；工作区可按 Agent 覆盖模型并配置 AI 预算（AI 团队 → AI 设置）。
        </p>
      </Card>

      {workspace && ['owner', 'admin'].includes(workspace.role) ? (
        <MembersPanel ws={ws} role={workspace.role} ownUserId={me?.user.id ?? null} />
      ) : null}

      {workspace && ['owner', 'admin'].includes(workspace.role) ? <AuditTrail ws={ws} /> : null}

      {workspace && ['owner', 'admin'].includes(workspace.role) ? (
        <Card className="p-6">
          <h2 className="font-display text-lg text-mist-100">数据导出</h2>
          <p className="mt-2 text-[12.5px] leading-relaxed text-fg-muted">
            下载当前工作区的业务数据 JSON 快照：品牌与 DNA、项目、选题、内容与版本、拍摄、素材元数据、发布记录、指标、洞察、审核与知识库。不含凭据、成员邮箱、AI 任务快照或素材文件本体；每次导出写入审计日志。
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="outline" disabled={exportData.isPending} onClick={() => exportData.mutate()}>
              {exportData.isPending ? '正在生成…' : '导出工作区数据（JSON）'}
            </Button>
            <span className="text-[12px] text-fg-muted">
              {exportData.isSuccess ? '导出已生成' : exportData.isError ? '导出失败，请重试' : '仅 owner / admin 可导出'}
            </span>
          </div>
          <p className="mt-3 text-[12px] text-fg-muted">此导出用于带走业务数据，不能替代 PostgreSQL 整库备份与恢复演练。</p>
        </Card>
      ) : null}

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">已可使用</h2>
        <ul className="mt-3 space-y-1.5 text-[12.5px] text-mist-300">
          <li>· 资产上传与下载：本地磁盘或 S3 兼容对象存储，签名链接 15 分钟有效（资产页）</li>
          <li>· 数据导入：平台导出预览 → 人工确认；单条内容指标可手工录入（增长分析页）</li>
          <li>· 数据备份与恢复演练：运维脚本，见 docs/BACKUP-AND-DEPLOY.md</li>
          <li>· 每个账号注册时自动创建独立工作区，角色权限由后端校验</li>
        </ul>
      </Card>

      <Card className="p-6">
        <h2 className="font-display text-lg text-mist-100">已知限制</h2>
        <ul className="mt-3 space-y-1.5 text-[12.5px] text-mist-300">
          <li>· 素材存储由部署配置选择本地磁盘或 S3（AWS S3 / MinIO / R2）；桶不可达或凭据错误时服务拒绝启动，不会静默回退</li>
          <li>· 登录/注册/刷新与 AI 任务创建已由 API 按 Redis 共享窗口限流；网关层仍建议配置连接级防护</li>
          <li>· 团队管理仅可添加已注册账号；邮件邀请、成员移除与 owner 转让尚未实现</li>
          <li>· 部署级模型路由与凭据仍通过服务端 .env 管理；工作区只可切换已登记模型层级和预算，不可自建 provider 或凭据</li>
        </ul>
      </Card>
    </div>
  )
}


function AuditTrail({ ws }: { ws: string }) {
  const [offset, setOffset] = useState(0)
  const pageSize = 20
  const events = useQuery({
    queryKey: ['audit-events', ws, offset],
    queryFn: () =>
      request<Page<AuditEvent>>(`/api/v1/workspaces/${ws}/audit-events`, { params: { limit: pageSize, offset } }),
  })
  const total = events.data?.total ?? 0
  return (
    <Card className="p-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="font-display text-lg text-mist-100">审计日志</h2>
          <p className="mt-1 text-[12px] text-fg-muted">工作区内有记录的变更。只读；仅 owner/admin 可见。</p>
        </div>
        {total > 0 ? <span className="text-[11.5px] text-fg-muted">共 {total} 条</span> : null}
      </div>
      {events.isLoading ? <Skeleton className="mt-4 h-32" /> : null}
      {events.isError ? <ErrorState error={events.error} /> : null}
      {events.data && events.data.items.length === 0 ? (
        <div className="mt-3">
          <EmptyState title="暂无审计记录" body="创建品牌、修改内容或审批计划后，这里会记录操作。" />
        </div>
      ) : null}
      {events.data && events.data.items.length > 0 ? (
        <div className="mt-3 divide-y divide-ink-800">
          {events.data.items.map((e) => (
            <div key={e.id} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-2 text-[12px]">
              <span className="font-mono text-mist-200">{e.action}</span>
              <span className="text-fg-muted">{e.entity_type}</span>
              <span className="text-fg-muted">{e.actor_kind === 'agent' ? 'Agent' : '成员'}</span>
              <span className="ml-auto text-[11.5px] text-fg-muted">{formatTime(e.created_at)}</span>
            </div>
          ))}
        </div>
      ) : null}
      {total > pageSize ? (
        <div className="mt-3 flex items-center gap-3 text-[12px]">
          <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>
            上一页
          </Button>
          <Button
            variant="outline"
            size="sm"
            disabled={!events.data?.next_cursor}
            onClick={() => setOffset(offset + pageSize)}
          >
            下一页
          </Button>
        </div>
      ) : null}
    </Card>
  )
}


function MembersPanel({ ws, role, ownUserId }: { ws: string; role: string; ownUserId: string | null }) {
  const qc = useQueryClient()
  const [email, setEmail] = useState('')
  const [newRole, setNewRole] = useState<'editor' | 'viewer' | 'admin'>('editor')
  const members = useQuery({
    queryKey: ['members', ws],
    queryFn: () => request<Page<Member>>(`/api/v1/workspaces/${ws}/members`),
  })
  const add = useMutation({
    mutationFn: () =>
      request<Member>(`/api/v1/workspaces/${ws}/members`, {
        method: 'POST',
        body: { email: email.trim(), role: newRole },
      }),
    onSuccess: () => {
      setEmail('')
      void qc.invalidateQueries({ queryKey: ['members', ws] })
      void qc.invalidateQueries({ queryKey: ['audit-events', ws] })
    },
  })
  const change = useMutation({
    mutationFn: ({ userId, nextRole }: { userId: string; nextRole: string }) =>
      request<Member>(`/api/v1/workspaces/${ws}/members/${userId}`, { method: 'PATCH', body: { role: nextRole } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['members', ws] })
      void qc.invalidateQueries({ queryKey: ['audit-events', ws] })
    },
  })

  return (
    <Card className="p-6">
      <h2 className="font-display text-lg text-mist-100">团队与权限</h2>
      <p className="mt-1 text-[12px] leading-relaxed text-fg-muted">
        添加已注册的账号并分配角色。owner 可授予 admin；admin 只能管理 editor/viewer。每次变更写审计日志。
      </p>
      {members.isLoading ? <Skeleton className="mt-4 h-28" /> : null}
      {members.isError ? <ErrorState error={members.error} /> : null}
      {members.data ? (
        <div className="mt-4 divide-y divide-ink-800">
          {members.data.items.map((m) => {
            const assignable = m.role !== 'owner' && !(role === 'admin' && m.role === 'admin')
            return (
              <div key={m.user_id} className="flex flex-wrap items-center gap-3 py-2 text-[12.5px]">
                <div className="min-w-0 flex-1">
                  <div className="truncate text-mist-200">{m.display_name || m.email}</div>
                  <div className="truncate text-[11.5px] text-fg-muted">
                    {m.email}
                    {m.user_id === ownUserId ? ' · 你' : ''}
                  </div>
                </div>
                {assignable ? (
                  <select
                    className={inputClass}
                    value={m.role}
                    disabled={change.isPending}
                    onChange={(e) => change.mutate({ userId: m.user_id, nextRole: e.target.value })}
                  >
                    <option value="viewer">viewer</option>
                    <option value="editor">editor</option>
                    {role === 'owner' ? <option value="admin">admin</option> : null}
                  </select>
                ) : (
                  <span className="rounded border border-ink-700 px-2 py-1 text-[11.5px] text-fg-muted">owner</span>
                )}
              </div>
            )
          })}
        </div>
      ) : null}
      <div className="mt-5 grid gap-3 border-t border-ink-800 pt-4 sm:grid-cols-[1fr_140px_auto] sm:items-end">
        <Field label="添加已注册账号">
          <input
            className={inputClass}
            type="email"
            value={email}
            placeholder="member@example.com"
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="角色">
          <select className={inputClass} value={newRole} onChange={(e) => setNewRole(e.target.value as typeof newRole)}>
            <option value="viewer">viewer</option>
            <option value="editor">editor</option>
            {role === 'owner' ? <option value="admin">admin</option> : null}
          </select>
        </Field>
        <Button onClick={() => add.mutate()} loading={add.isPending} disabled={!email.trim()}>
          添加成员
        </Button>
      </div>
      {add.isSuccess ? <div className="mt-2 text-[12px] text-moss-400">已添加 {add.data.email}</div> : null}
      {add.isError ? <div className="mt-2 text-[12px] text-ember-400">{(add.error as Error).message}</div> : null}
      {change.isError ? <div className="mt-2 text-[12px] text-ember-400">{(change.error as Error).message}</div> : null}
    </Card>
  )
}
