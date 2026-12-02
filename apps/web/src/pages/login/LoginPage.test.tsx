import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { AuthContext } from '../../lib/auth'
import { LoginPage } from './LoginPage'

describe('login page', () => {
  vi.stubGlobal('localStorage', {
    getItem: () => null,
    setItem: () => undefined,
    removeItem: () => undefined,
  })

  it('offers a password recovery link instead of a reset form', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <AuthContext.Provider
          value={{
            me: null,
            loading: false,
            workspace: null,
            memberships: [],
            login: async () => undefined,
            register: async () => undefined,
            logout: async () => undefined,
            refreshMe: async () => undefined,
            selectWorkspace: () => undefined,
          }}
        >
          <LoginPage />
        </AuthContext.Provider>
      </MemoryRouter>,
    )
    expect(html).toContain('找回密码？')
    expect(html).toContain('href="/reset-password"')
    expect(html).not.toContain('重置密码')
  })
})
