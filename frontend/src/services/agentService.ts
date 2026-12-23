
import { apiRequest } from './apiClient'
import type { AgentResponse, AgentAction } from '../types/chat'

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

type StructuredAgentAction = Extract<
  AgentAction,
  'GET_MENU' | 'ADD_TO_CART'
>

export async function sendStructuredAgentAction(
  token: string,
  sessionId: string,
  action: StructuredAgentAction,
  arguments_: Record<string, unknown>,
) {
  return apiRequest<AgentResponse>('/api/agent/action', {
    method: 'POST',
    token,
    body: {
      session_id: sessionId,
      action,
      arguments: arguments_,
    },
  })
}
