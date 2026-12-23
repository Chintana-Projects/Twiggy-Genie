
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

function formatToolName(toolName: string) {
  return toolName
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

function ToolExecutionTrace({ message }: { message: ChatMessage }) {
  if (!message.toolName) return null

  const successful = message.role === 'assistant'
  const status = successful ? 'Completed' : 'Failed'

  return (
    <details className={`mcp-trace ${successful ? 'mcp-trace-success' : 'mcp-trace-error'}`}>
      <summary className="mcp-trace-summary">
        <span className="mcp-trace-indicator" aria-hidden="true" />
        <span className="mcp-trace-label">MCP TOOL EXECUTION</span>
        <span className="mcp-trace-name">
          {formatToolName(message.toolName)}
        </span>
        <span className="mcp-trace-status">{status}</span>
        <span className="mcp-trace-chevron" aria-hidden="true">⌄</span>
      </summary>

      <div className="mcp-trace-details">
        <div className="mcp-trace-detail-row">
          <span>Tool</span>
          <strong>{message.toolName}</strong>
        </div>
        <div className="mcp-trace-detail-row">
          <span>Execution status</span>
          <strong>{status}</strong>
        </div>
        <div className="mcp-trace-detail-row">
          <span>Result received</span>
          <strong>{message.toolResult != null ? 'Yes' : 'No'}</strong>
        </div>
        <p>
          {successful
            ? 'The backend returned a successful response.'
            : 'The backend reported that this request could not be completed.'}
        </p>
      </div>
    </details>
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
  return (
    <main className="chat-layout" aria-label="Twiggy Genie chat">
      <section className="chat-column">
        {messages.length === 0 ? (
          <WelcomeScreen
            onSuggestion={onSuggestion}
            userName={userName}
          />
        ) : (
          <div className="message-list" role="log" aria-live="polite">
            {messages.map((message) => (
              <article
                className={`message-bubble message-${message.role}`}
                key={message.id}
              >
                <span>
                  {message.role === 'user'
                    ? 'You'
                    : message.role === 'error'
                      ? 'Message unavailable'
                      : 'Twiggy Genie'}
                </span>

                {message.waitingForClarification ? (
                  <span className="clarification-badge">
                    Clarification needed
                  </span>
                ) : null}

                <p>{message.content}</p>

                <ToolExecutionTrace message={message} />

                {message.role === 'assistant'
                  && message.action
                  && message.toolResult !== undefined ? (
                    <AgentResultRenderer
                      action={message.action}
                      onStructuredAction={onStructuredAction}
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

        <ChatComposer
          onSubmit={onSubmit}
          processing={processing}
        />

        <p className="composer-note">
          Twiggy Genie can make mistakes. Confirm details before ordering.
        </p>
      </section>
    </main>
  )
}
