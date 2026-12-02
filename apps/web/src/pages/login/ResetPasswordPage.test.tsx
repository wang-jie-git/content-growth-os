import { renderToStaticMarkup } from 'react-dom/server'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { ResetPasswordPage } from './ResetPasswordPage'

describe('reset password page', () => {
  it('renders password recovery request and confirmation stages', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/reset-password']}>
        <ResetPasswordPage />
      </MemoryRouter>,
    )
    expect(html).toContain('找回密码')
    expect(html).toContain('申请重置')
    expect(html).toContain('发送重置链接')
  })

  it('shows confirmation field when a reset token is present', () => {
    const html = renderToStaticMarkup(
      <MemoryRouter initialEntries={['/reset-password?token=abc123']}>
        <ResetPasswordPage />
      </MemoryRouter>,
    )
    expect(html).toContain('找回密码')
    expect(html).toContain('确认新密码')
  })
})
