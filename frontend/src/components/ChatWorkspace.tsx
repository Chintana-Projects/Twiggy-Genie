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
  pendingConfirmation: { highValue: boolean } | null
  onConfirm: (highValue: boolean) => void
  userName?: string
}

export function ChatWorkspace({
  messages,
  onSubmit,
  onSuggestion,
  processing,
  sessionError,
  pendingConfirmation,
  onConfirm,
  userName,
}: ChatWorkspaceProps) {
  return (
   <main className="chat-layout" aria-label="Twiggy Genie chat">
      <section className="chat-column">
        {messages.length === 0 ? (
          <WelcomeScreen onSuggestion={onSuggestion} userName={userName} />
        ) : (
          <div className="message-list" role="log" aria-live="polite">
            {messages.map((message) => (
              <article
                className={`message-bubble message-${message.role}`}
                key={message.id}
              >
                <span>{message.role === 'user' ? 'You' : message.role === 'error' ? 'Message unavailable' : 'Twiggy Genie'}</span>
                {message.waitingForClarification
                  ? <span className="clarification-badge">Clarification needed</span>
                  : null}
                <p>{message.content}</p>
                {message.role === 'assistant' && message.action && message.toolResult !== undefined
                  ? (
                    <AgentResultRenderer
                      action={message.action}
                      toolName={message.toolName ?? null}
                      result={message.toolResult}
                    />
                  )
                  : null}
              </article>
            ))}
            {processing ? (
              <div className="activity-indicator" role="status" aria-live="polite">
                <span />
             Twiggy Genie is checking this
              </div>
            ) : null}
          </div>
        )}
        {sessionError ? (
          <div className="chat-error" role="alert">{sessionError}</div>
        ) : null}
        {pendingConfirmation ? (
          <div className="confirmation-bar" role="region" aria-label="Order confirmation">
            <div>
              <strong>{pendingConfirmation.highValue ? 'Additional confirmation required' : 'Confirm this order'}</strong>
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
              {pendingConfirmation.highValue ? 'Confirm ₹2,000+ order' : 'Confirm order'}
            </button>
          </div>
        ) : null}
        <ChatComposer onSubmit={onSubmit} processing={processing} />
        <p className="composer-note">
          Twiggy Genie can make mistakes. Confirm details before ordering.
        </p>
      </section>
    </main>
  )
}
