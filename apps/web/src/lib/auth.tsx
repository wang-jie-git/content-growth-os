import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  getTokens,
  getWorkspaceId,
  request,
  setTokens,
  setWorkspaceId,
  type Me,
  type Membership,
  type TokenPair,
} from './api-client'

type AuthState = {
  me: Me | null
  loading: boolean
  workspace: Membership | null
  memberships: Membership[]
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, displayName: string) => Promise<void>
  logout: () => Promise<void>
  refreshMe: () => Promise<void>
  selectWorkspace: (id: string) => void
}

export const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)
  const [activeWorkspaceId, setActiveWorkspaceId] = useState<string | null>(getWorkspaceId())

  const refreshMe = useCallback(async () => {
    if (!getTokens()) {
      setMe(null)
      setLoading(false)
      return
    }
    try {
      const data = await request<Me>('/api/v1/auth/me')
      setMe(data)
      const stored = getWorkspaceId()
      const exists = data.memberships.some((m) => m.workspace.id === stored)
      const next = exists ? stored : (data.memberships[0]?.workspace.id ?? null)
      setWorkspaceId(next)
      setActiveWorkspaceId(next)
    } catch {
      setTokens(null)
      setMe(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refreshMe()
  }, [refreshMe])

  const login = useCallback(
    async (email: string, password: string) => {
      const tokens = await request<TokenPair>('/api/v1/auth/login', { method: 'POST', body: { email, password } })
      setTokens(tokens)
      await refreshMe()
    },
    [refreshMe],
  )

  const register = useCallback(
    async (email: string, password: string, displayName: string) => {
      const tokens = await request<TokenPair>('/api/v1/auth/register', {
        method: 'POST',
        body: { email, password, display_name: displayName },
      })
      setTokens(tokens)
      await refreshMe()
    },
    [refreshMe],
  )

  const logout = useCallback(async () => {
    const tokens = getTokens()
    if (tokens?.refresh_token) {
      await request('/api/v1/auth/logout', {
        method: 'POST',
        body: { refresh_token: tokens.refresh_token },
        raw: true,
      }).catch(() => undefined)
    }
    setTokens(null)
    setWorkspaceId(null)
    setMe(null)
  }, [])

  const selectWorkspace = useCallback((id: string) => {
    setWorkspaceId(id)
    setActiveWorkspaceId(id)
    window.location.reload()
  }, [])

  const memberships = me?.memberships ?? []
  const workspace = memberships.find((m) => m.workspace.id === activeWorkspaceId) ?? memberships[0] ?? null

  const value = useMemo(
    () => ({ me, loading, workspace, memberships, login, register, logout, refreshMe, selectWorkspace }),
    [me, loading, workspace, memberships, login, register, logout, refreshMe, selectWorkspace],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

export function useWorkspaceId(): string {
  const { workspace } = useAuth()
  if (!workspace) throw new Error('no workspace selected')
  return workspace.workspace.id
}
