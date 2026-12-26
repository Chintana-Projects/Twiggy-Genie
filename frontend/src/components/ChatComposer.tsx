
import { useRef, useState, type FormEvent } from 'react'

type ChatComposerProps = {
  onSubmit: (message: string) => void
  processing: boolean
}

type SpeechRecognitionLike = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>
  }) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike
  webkitSpeechRecognition?: new () => SpeechRecognitionLike
}

export function ChatComposer({ onSubmit, processing }: ChatComposerProps) {
  const [message, setMessage] = useState('')
  const [listening, setListening] = useState(false)
  const [voiceError, setVoiceError] = useState('')

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)

  const toggleVoice = () => {
    if (listening) {
      recognitionRef.current?.stop()
      setListening(false)
      return
    }

    const speechWindow = window as SpeechWindow
    const SpeechRecognition =
      speechWindow.SpeechRecognition ||
      speechWindow.webkitSpeechRecognition

    if (!SpeechRecognition) {
      setVoiceError('Voice input is not supported. Try Chrome or Edge.')
      return
    }

    setVoiceError('')

    const recognition = new SpeechRecognition()
    recognition.lang = 'en-IN'
    recognition.continuous = false
    recognition.interimResults = true

    recognition.onresult = (event) => {
  const transcript = Array.from(event.results)
    .map((result) => result[0]?.transcript ?? '')
    .join('')

  setMessage(transcript.trim())
}

    recognition.onerror = (event) => {
      setVoiceError(
        event.error === 'not-allowed'
          ? 'Microphone permission denied. Allow microphone access.'
          : `Voice input error: ${event.error}`,
      )
      setListening(false)
    }

    recognition.onend = () => {
      setListening(false)
    }

    recognitionRef.current = recognition

    try {
      recognition.start()
      setListening(true)
    } catch {
      setListening(false)
      setVoiceError('Could not start the microphone. Please try again.')
    }
  }

  const sendMessage = () => {
    const trimmed = message.trim()
    if (!trimmed || processing) return

    recognitionRef.current?.stop()
    onSubmit(trimmed)
    setMessage('')
    setVoiceError('')
  }

  const submit = (event: FormEvent) => {
    event.preventDefault()
    sendMessage()
  }

  return (
    <div>
      <form className="composer" onSubmit={submit}>
        <label className="sr-only" htmlFor="chat-message">
          Message Twiggy Genie
        </label>

        <textarea
          id="chat-message"
          rows={1}
          value={message}
          onChange={(event) => setMessage(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey) {
              event.preventDefault()
              sendMessage()
            }
          }}
          placeholder="Ask about restaurants, dishes or orders..."
          autoComplete="off"
        />

        <button
          type="button"
          className={`mic-button ${listening ? 'is-listening' : ''}`}
          onClick={toggleVoice}
          disabled={processing}
          aria-label={listening ? 'Stop voice input' : 'Start voice input'}
          title={listening ? 'Stop listening' : 'Speak your order'}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Z" />
            <path d="M19 11a7 7 0 0 1-14 0M12 18v4m-4 0h8" />
          </svg>
        </button>

        <button
          type="submit"
          disabled={!message.trim() || processing}
          aria-label="Send message"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M5 12h14M13 6l6 6-6 6" />
          </svg>
        </button>
      </form>

      {listening && (
        <p className="voice-status">Listening... Speak now.</p>
      )}

      {voiceError && (
        <p className="voice-error" role="alert">{voiceError}</p>
      )}
    </div>
  )
}
