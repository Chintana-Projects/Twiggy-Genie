
import { apiRequest } from './apiClient'
import type {
  AuthTokenResponse,
  LoginRequest,
  SignupRequest,
  UserProfile,
} from '../types/auth'

export type ProfileUpdateRequest = Partial<
  Pick<
    UserProfile,
    'name' | 'city' | 'address' | 'diet' | 'allergens' | 'budget'
  >
>

export async function signup(request: SignupRequest) {
  return apiRequest<AuthTokenResponse & { user: UserProfile }>(
    '/api/auth/signup',
    {
      method: 'POST',
      body: request,
    },
  )
}

export async function login(request: LoginRequest) {
  return apiRequest<AuthTokenResponse>('/api/auth/login', {
    method: 'POST',
    body: request,
  })
}

export async function getAuthenticatedProfile(token: string) {
  return apiRequest<UserProfile>('/api/auth/me', {
    method: 'GET',
    token,
  })
}

export async function updateAuthenticatedProfile(
  token: string,
  request: ProfileUpdateRequest,
) {
  const response = await apiRequest<{
    message: string
    profile: UserProfile
  }>('/api/auth/me', {
    method: 'PATCH',
    token,
    body: request,
  })

  return response.profile
}
