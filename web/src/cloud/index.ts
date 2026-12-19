/** Cloud adapter for BaraatDispatch web shell (Cognito config, API transport, scoped people calls). */

import type { Board, Transport } from '../shell'

export const cloudConfig = {
  apiBaseUrl: (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? '',
  cognitoUserPoolId: (import.meta.env.VITE_COGNITO_USER_POOL_ID as string | undefined) ?? '',
  cognitoClientId: (import.meta.env.VITE_COGNITO_CLIENT_ID as string | undefined) ?? '',
  region: (import.meta.env.VITE_AWS_REGION as string | undefined) ?? 'ap-southeast-2',
}

export function isCloudConfigured(): boolean {
  return Boolean(cloudConfig.apiBaseUrl)
}

export function createCloudTransport(getToken?: () => string | null): Transport {
  return {
    async loadBoard(weddingId: string): Promise<Board> {
      if (!cloudConfig.apiBaseUrl) {
        throw new Error('VITE_API_BASE_URL is not configured')
      }
      const token = getToken?.()
      const headers: Record<string, string> = { 'Content-Type': 'application/json' }
      if (token) headers.Authorization = `Bearer ${token}`
      const res = await fetch(`${cloudConfig.apiBaseUrl}/v1/weddings/${encodeURIComponent(weddingId)}/board`, {
        method: 'GET',
        headers,
      })
      if (!res.ok) {
        throw new Error(`Board fetch failed with status ${res.status}`)
      }
      return (await res.json()) as Board
    },
  }
}

export async function exchangeInviteToken(inviteToken: string): Promise<{
  sessionToken: string
  role: string
  actorId: string
  weddingId: string
  expiresAt: number
}> {
  const res = await fetch(`${cloudConfig.apiBaseUrl}/v1/sessions/exchange`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token: inviteToken }),
  })
  if (!res.ok) {
    throw new Error(`Session exchange failed with status ${res.status}`)
  }
  return res.json()
}
