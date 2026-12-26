
import { useEffect, useRef } from 'react'
import { ChatComposer } from './ChatComposer'
import { WelcomeScreen } from './WelcomeScreen'
import { AgentResultRenderer } from './AgentResultRenderer'
import type { ChatMessage } from '../types/chat'

type ChatWorkspaceProps = {
  messages: ChatMessage[]
  onSubmit: (message: string) => void
  onSuggestion: (message: string) => void
  processing: boolean
  sessionError: string
  onStructuredAction: (
    action: 'GET_MENU' | 'ADD_TO_CART',
    arguments_: Record<string, unknown>,
  ) => void | Promise<void>
  pendingConfirmation: { highValue: boolean } | null
  onConfirm: (highValue: boolean) => void
  userName?: string
}

function ToolExecutionTrace({ message }: { message: ChatMessage }) {
  const traces = message.toolTrace ?? []

  if (traces.length === 0 && !message.toolName) {
    return null
  }

  const displayTraces =
    traces.length > 0
      ? traces
      : [
          {
            id: 'legacy-tool-trace',
            toolName: message.toolName!,
            status:
              message.role === 'assistant'
                ? ('completed' as const)
                : ('failed' as const),
            error: undefined,
          },
        ]

  return (
    <div className="mcp-trace-list">
      {displayTraces.map((trace, index) => {
        const running = trace.status === 'running'
        const successful = trace.status === 'completed'

        const statusLabel = running
          ? 'Running'
          : successful
            ? 'Completed'
            : 'Failed'

        return (
          <details
            className={`mcp-trace ${
              running
                ? 'mcp-trace-running'
                : successful
                  ? 'mcp-trace-success'
                  : 'mcp-trace-error'
            }`}
            key={trace.id}
            open={running}
          >
            <summary>
              <span className="mcp-trace-indicator">
                {running ? '◌' : successful ? '✓' : '✕'}
              </span>

              <span className="mcp-trace-title">
                MCP TOOL {index + 1}: {trace.toolName.replace(/_/g, ' ')}
              </span>

              <span className="mcp-trace-status">
                {statusLabel}
              </span>
            </summary>

            <div className="mcp-trace-details">
              <p>
                <strong>Tool:</strong> {trace.toolName}
              </p>
              <p>
                <strong>Status:</strong> {statusLabel}
              </p>

              {running && <p>Waiting for the tool response...</p>}

              {trace.error && (
                <p className="mcp-trace-error-message">
                  {trace.error}
                </p>
              )}
            </div>
          </details>
        )
      })}
    </div>
  )
}

export function ChatWorkspace({
  messages,
  onSubmit,
  onSuggestion,
  processing,
  sessionError,
  pendingConfirmation,
  onStructuredAction,
  onConfirm,
  userName,
}: ChatWorkspaceProps) {
  const messageListRef = useRef<HTMLDivElement>(null)
const latestMessageRef = useRef<HTMLElement>(null)
  const spokenMessageIdsRef = useRef<Set<string>>(new Set())

  // Speak each completed assistant response once.
  useEffect(() => {
    if (!('speechSynthesis' in window)) return

    const latestMessage = messages[messages.length - 1]

    if (
      !latestMessage ||
      latestMessage.role !== 'assistant' ||
      processing ||
      latestMessage.waitingForClarification ||
      latestMessage.waitingForConfirmation ||
      spokenMessageIdsRef.current.has(latestMessage.id)
    ) {
      return
    }

    const text = latestMessage.content.trim()
    if (!text) return

    spokenMessageIdsRef.current.add(latestMessage.id)

    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = 'en-IN'
    utterance.rate = 1
    utterance.pitch = 1

    window.speechSynthesis.speak(utterance)

    return () => {
      // Do not cancel speech when the component updates.
    }
  }, [messages, processing])
const suppressAutoScrollRef = useRef(false)

  // Scroll to the latest message whenever chat content changes.
  // Scroll to the beginning of the latest message.
useEffect(() => {
  if (suppressAutoScrollRef.current) {
    if (!processing) {
      suppressAutoScrollRef.current = false
    }
    return
  }

  const container = messageListRef.current
  const latestMessage = latestMessageRef.current

  if (!container || !latestMessage) return

  const targetPosition =
    latestMessage.getBoundingClientRect().top -
    container.getBoundingClientRect().top +
    container.scrollTop

  container.scrollTo({
    top: targetPosition,
    behavior: 'smooth',
  })
}, [messages, processing, pendingConfirmation, sessionError])
const handleStructuredAction = (
  action: 'GET_MENU' | 'ADD_TO_CART',
  arguments_: Record<string, unknown>,
) => {
  if (action === 'ADD_TO_CART') {
    suppressAutoScrollRef.current = true
  }

  return onStructuredAction(action, arguments_)
}
  return (
    <main className="chat-layout" aria-label="Twiggy Genie chat">
      <section className="chat-column">
        {messages.length === 0 ? (
          <WelcomeScreen
            onSuggestion={onSuggestion}
            userName={userName}
          />
        ) : (
          <div
            className="message-list"
            role="log"
            aria-live="polite"
            ref={messageListRef}
          >
            {messages.map((message, index) => (
  <article
    ref={index === messages.length - 1 ? latestMessageRef : null}
    className={`message-bubble message-${message.role}`}
    key={message.id}
  >
                <span>
                  {message.role === 'user' ? 'You' : 'Twiggy Genie'}
                </span>

                {message.waitingForClarification ? (
                  <span className="clarification-badge">
                    Clarification needed
                  </span>
                ) : null}

                <p>{message.content}</p>

                <ToolExecutionTrace message={message} />

                {message.role === 'assistant' &&
                message.action &&
                message.toolResult !== undefined ? (
                  <AgentResultRenderer
                    action={message.action}
                    onStructuredAction={handleStructuredAction}
                    toolName={message.toolName ?? null}
                    result={message.toolResult}
                  />
                ) : null}
              </article>
            ))}

            {processing ? (
              <div
                className="genie-thinking"
                role="status"
                aria-live="polite"
              >
                <div className="genie-thinking-avatar">✦</div>

                <div className="genie-thinking-content">
                  <span className="genie-thinking-title">
                    Twiggy Genie is thinking
                  </span>

                  <div className="genie-thinking-dots" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        )}

        {sessionError ? (
          <div className="chat-error" role="alert">
            {sessionError}
          </div>
        ) : null}

        {pendingConfirmation ? (
          <div
            className="confirmation-bar"
            role="region"
            aria-label="Order confirmation"
          >
            <div>
              <strong>
                {pendingConfirmation.highValue
                  ? 'Additional confirmation required'
                  : 'Confirm this order'}
              </strong>

              <span>
                {pendingConfirmation.highValue
                  ? 'This preview exceeds ₹2,000.'
                  : 'Place the order only after reviewing the preview.'}
              </span>
            </div>

            <button
              type="button"
              disabled={processing}
              onClick={() => onConfirm(pendingConfirmation.highValue)}
            >
              {pendingConfirmation.highValue
                ? 'Confirm ₹2,000+ order'
                : 'Confirm order'}
            </button>
          </div>
        ) : null}

        <div className="chat-composer-inner">
  <ChatComposer
    onSubmit={onSubmit}
    processing={processing}
  />
  <p className="composer-note">
    Confirm restaurant and order details before ordering.
  </p>
</div>
      </section>
    </main>
  )
}
