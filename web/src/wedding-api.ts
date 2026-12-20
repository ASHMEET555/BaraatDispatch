import {cloudConfig} from './cloud'
import type {Wedding} from './wedding-plan'

export type Workspace = {wedding: Wedding; revision: number}
export const cloudEnabled = Boolean(cloudConfig.apiBaseUrl && cloudConfig.cognitoClientId)
let token = ''

export async function signIn(email: string, password: string) {
  const response = await fetch(`https://cognito-idp.${cloudConfig.region}.amazonaws.com/`, {
    method: 'POST',
    headers: {'Content-Type': 'application/x-amz-json-1.1', 'X-Amz-Target': 'AWSCognitoIdentityProviderService.InitiateAuth'},
    body: JSON.stringify({AuthFlow: 'USER_PASSWORD_AUTH', ClientId: cloudConfig.cognitoClientId, AuthParameters: {USERNAME: email, PASSWORD: password}}),
  })
  const result = await response.json()
  if (!response.ok || !result.AuthenticationResult?.IdToken) throw Error('Sign-in failed. Use a coordinator account with a permanent password.')
  token = result.AuthenticationResult.IdToken
}

export async function cloudWorkspace(id: string, update?: Workspace): Promise<Workspace> {
  const response = await fetch(`${cloudConfig.apiBaseUrl.replace(/\/$/, '')}/v1/weddings/${encodeURIComponent(id)}/${update ? 'imports' : 'board'}`, {
    method: update ? 'POST' : 'GET', cache: 'no-store',
    headers: {Authorization: `Bearer ${token}`, ...(update ? {'Content-Type': 'application/json'} : {})},
    body: update ? JSON.stringify({kind: 'custom-workspace', ...update}) : undefined,
  })
  if (response.status === 409) throw Error('A newer cloud revision exists. Load it before editing again.')
  if (!response.ok) throw Error(`Cloud workspace request failed (${response.status}). Check your sign-in and workspace access.`)
  const result = await response.json()
  if (!result.wedding || !Number.isInteger(result.revision)) throw Error('The API has not enabled custom workspaces.')
  return result
}

export async function createRoleLink(id: string, role: 'Driver' | 'Guest', actor: string) {
  const response = await fetch(`${cloudConfig.apiBaseUrl.replace(/\/$/, '')}/v1/weddings/${encodeURIComponent(id)}/workspace-links`, {
    method: 'POST', cache: 'no-store', headers: {Authorization: `Bearer ${token}`, 'Content-Type': 'application/json'},
    body: JSON.stringify({role, actor}),
  })
  if (!response.ok) throw Error('Could not create a pickup link. Save the wedding and verify your cloud access.')
  const grant = await response.json()
  if (typeof grant.token !== 'string') throw Error('The API did not return a pickup link.')
  return `${location.origin}/pickup#key=${encodeURIComponent(grant.token)}`
}

export async function workspaceAction<T>(id: string, action: 'arrival-check' | 'road', input: object): Promise<T> {
  const response = await fetch(cloudConfig.apiBaseUrl.replace(/\/$/,'') + '/v1/weddings/' + encodeURIComponent(id) + '/' + action, {
    method: 'POST', cache: 'no-store',
    headers: {Authorization: 'Bearer ' + token, 'Content-Type':'application/json'},
    body: JSON.stringify(input),
  })
  const result = await response.json()
  if (!response.ok) throw Error(result.message || result.error?.message || 'Request unavailable.')
  return result as T
}
