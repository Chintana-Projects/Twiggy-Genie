
import { apiRequest, API_BASE_URL, ApiError } from './apiClient'
import type { AgentResponse, AgentAction } from '../types/chat'

export type CreateAgentSessionResponse = {
  success: boolean
  session_id: string
  message: string
}

export type AgentStreamEvent = {
  type: 'tool_start' | 'tool_complete'
  tool_name: string
  success: boolean | null
  error?: string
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

export async function sendAgentMessageStream(
  token: string,
  sessionId: string,
  message: string,
  onToolEvent: (event: AgentStreamEvent) => void,
): Promise<AgentResponse> {
  let response: Response

  try {
    response = await fetch(`${API_BASE_URL}/api/agent/chat/stream`, {
      method: 'POST',
      headers: {
        Accept: 'text/event-stream',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        session_id: sessionId,
        message,
      }),
    })
  } catch {
    throw new ApiError(
      'Unable to reach the server. Check your connection and try again.',
      0,
    )
  }

  if (!response.ok) {
    let detail = 'The agent request could not be completed.'

    try {
      const payload = await response.json()
      if (typeof payload?.detail === 'string') {
        detail = payload.detail
      }
    } catch {
      // Keep the safe fallback message.
    }

    if (response.status === 401) {
      throw new ApiError(
        'Your session is no longer valid. Please sign in again.',
        401,
      )
    }

    throw new ApiError(detail, response.status)
  }

  if (!response.body) {
    throw new ApiError('Streaming response is unavailable.', 0)
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()

  let buffer = ''
  let finalResult: AgentResponse | null = null

  const processBlock = (block: string) => {
    let eventName = 'message'
    const dataLines: string[] = []

    for (const line of block.split(/\r?\n/)) {
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim()
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart())
      }
    }

    if (dataLines.length === 0) return

    const payload = JSON.parse(dataLines.join('\n'))

    if (eventName === 'tool') {
      onToolEvent(payload as AgentStreamEvent)
    } else if (eventName === 'final') {
      finalResult = payload as AgentResponse
    } else if (eventName === 'error') {
      throw new Error(
        typeof payload?.message === 'string'
          ? payload.message
          : 'The agent request could not be completed safely.',
      )
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read()

      if (done) break

      buffer += decoder.decode(value, { stream: true })

      const blocks = buffer.split(/\r?\n\r?\n/)
      buffer = blocks.pop() ?? ''

      for (const block of blocks) {
        processBlock(block)
      }
    }

    buffer += decoder.decode()

    if (buffer.trim()) {
      processBlock(buffer)
    }
  } catch (error) {
    if (error instanceof ApiError) throw error

    if (error instanceof Error) {
      throw error
    }

    throw new ApiError('The streaming request failed.', 0)
  } finally {
    reader.releaseLock()
  }

  if (!finalResult) {
    throw new ApiError(
      'The agent stream ended without a final response.',
      0,
    )
  }

  return finalResult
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
