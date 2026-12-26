
import { useEffect, useRef, useState } from 'react'

type HomePageProps = {
  userName?: string
  onExplore: (message: string) => void
}

type SpeechRecognitionLike = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((event: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>
  }) => void) | null
  onerror: (() => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

type SpeechWindow = Window & {
  SpeechRecognition?: new () => SpeechRecognitionLike
  webkitSpeechRecognition?: new () => SpeechRecognitionLike
}

const examplePrompts = [
  'Find spicy vegetarian food under ₹300',
  'Best South Indian restaurants near me',
  'Show me popular dishes',
]

const heroSubtitles = [
  'Craving something spicy?',
  'Vegetarian near you?',
  'Ready to discover your next favourite meal?',
]

export function HomePage({ userName, onExplore }: HomePageProps) {
  const firstName = userName?.trim().split(/\s+/)[0]

  const [subtitleIndex, setSubtitleIndex] = useState(0)
  const [message, setMessage] = useState('')
  const [listening, setListening] = useState(false)

  const recognitionRef = useRef<SpeechRecognitionLike | null>(null)

  useEffect(() => {
    const interval = window.setInterval(() => {
      setSubtitleIndex((current) => (current + 1) % heroSubtitles.length)
    }, 3500)

    return () => window.clearInterval(interval)
  }, [])

  const submitMessage = (value: string) => {
    const trimmed = value.trim()
    if (!trimmed) return

    recognitionRef.current?.stop()
    setListening(false)

    onExplore(trimmed)
    setMessage('')
  }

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
      alert('Voice input is not supported. Please use Chrome or Edge.')
      return
    }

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

    recognition.onerror = () => {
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
    }
  }

  return (
    <main className="home-page">
      <section className="home-hero home-hero-chat-layout">
        <img
          className="home-hero-image"
          src="https://www.pbhealth.com/_next/image?q=75&url=https%3A%2F%2Fcdn.pbhealth.com%2Fblogs%2FSouth_Indian_Meal_Plans_4b50c7ef42.webp&w=3840"
          alt="Traditional Indian vegetarian feast"
        />

        <div className="home-hero-overlay" />

        <div className="home-hero-status">
          <span className="home-status-dot" />
          <span>TWIGGY GENIE</span>
        </div>

        <div className="home-hero-content home-chat-content">
          <div className="home-hero-text-panel">
            <p className="home-eyebrow">
              {firstName
                ? `A LITTLE MAGIC FOR YOU, ${firstName.toUpperCase()}`
                : 'A LITTLE MAGIC FOR YOU'}
            </p>

            <h1>
              It Looks Like Art.
              <br />
              But It Tastes Like <span>Magic.</span>
            </h1>

            <p className="home-hero-description">
              Discover extraordinary flavours in seconds.
              <br />
              {heroSubtitles[subtitleIndex]}
            </p>
          </div>

          <div className="home-hero-chatbox">
            <form
              className="home-hero-chat-form"
              onSubmit={(event) => {
                event.preventDefault()
                submitMessage(message)
              }}
            >
              <input
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Ask Twiggy Genie anything about food..."
                aria-label="Ask Twiggy Genie"
                autoComplete="off"
              />

              <button
                type="button"
                className={`home-mic-button ${
                  listening ? 'is-listening' : ''
                }`}
                onClick={toggleVoice}
                aria-label={
                  listening ? 'Stop voice input' : 'Start voice input'
                }
                title={listening ? 'Stop listening' : 'Speak your order'}
              >
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M12 15a3 3 0 0 0 3-3V6a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3Z" />
                  <path d="M19 11a7 7 0 0 1-14 0M12 18v4m-4 0h8" />
                </svg>
              </button>

              <button
                type="submit"
                disabled={!message.trim()}
                aria-label="Send message"
              >
                →
              </button>

              <p>
                Twiggy Genie can make mistakes. Confirm details before ordering.
              </p>
            </form>

            {listening && (
              <p className="home-voice-status">
                Listening... Speak now.
              </p>
            )}

            <div className="home-hero-suggestions">
              <span>TRY ASKING</span>

              {examplePrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => submitMessage(prompt)}
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        </div>

        <p className="home-hero-tagline">
          GOOD FOOD. GREAT MOMENTS. ALWAYS.
        </p>
      </section>

      <footer className="home-footer">
        <span>TG. TWIGGY GENIE</span>
        <span>MADE FOR THE LOVE OF GOOD FOOD.</span>
      </footer>
    </main>
  )
}
