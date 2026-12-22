import { useState, type FormEvent } from 'react'

type ChatComposerProps = {
  onSubmit: (message: string) => void
  processing: boolean
}

export function ChatComposer({ onSubmit, processing }: ChatComposerProps) {
  const [message, setMessage] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = message.trim()
    if (!trimmed || processing) return
    onSubmit(trimmed)
    setMessage('')
  }

  return (
    <form className="composer" onSubmit={submit}>
     <label className="sr-only" htmlFor="chat-message">Message Twiggy Genie</label>
      <textarea
        id="chat-message"
        rows={1}
        value={message}
        onChange={(event) => setMessage(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault()
            const trimmed = message.trim()
            if (trimmed && !processing) onSubmit(trimmed)
            setMessage('')
          }
        }}
        placeholder="Ask about restaurants, dishes or orders..."
        autoComplete="off"
      />
      <button type="submit" disabled={!message.trim() || processing} aria-label="Send message">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
      </button>
    </form>
  )
}
