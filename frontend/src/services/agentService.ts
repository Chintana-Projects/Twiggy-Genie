import { apiRequest } from './apiClient'
import type { AgentResponse } from '../types/chat'

export type CreateAgentSessionResponse = {
  success: boolean
  session_id: string
  message: string
}

export async function createAgentSession(token: string) {
  return apiRequest<CreateAgentSessionResponse>('/api/agent/sessions', {
    method: 'POST',
    token,
  })
}

export async function sendAgentMessage(
  token: string,
  sessionId: string,
  message: string,
) {
  return apiRequest<AgentResponse>('/api/agent/chat', {
    method: 'POST',
    body: {
      session_id: sessionId,
      message,
    },
    token,
  })
}
