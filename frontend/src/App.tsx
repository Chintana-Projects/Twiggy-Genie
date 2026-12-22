import { HomePage } from './components/HomePage'
import { useEffect, useRef, useState } from 'react'
import { AppHeader } from './components/AppHeader'
import { Sidebar } from './components/Sidebar'
import { ChatWorkspace } from './components/ChatWorkspace'
import { AuthScreen } from './components/AuthScreen'
import { useAuth } from './context/AuthContext'
import type { ChatMessage } from './types/chat'
import { createAgentSession, sendAgentMessage } from './services/agentService'
import { ApiError } from './services/apiClient'
import { CartPanel } from './components/CartPanel'
import { useCart } from './context/CartContext'
import { PrimaryNavigation } from './components/PrimaryNavigation'
import type { AppView } from './components/PrimaryNavigation'
function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [activeView, setActiveView] = useState<AppView>('home')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [processing, setProcessing] = useState(false)
  const [sessionError, setSessionError] = useState('')
  const [pendingConfirmation, setPendingConfirmation] = useState<{
    highValue: boolean
  } | null>(null)
  const sessionCreationRef = useRef(false)
  const sessionCreationPromiseRef = useRef<Promise<string> | null>(null)
  const submissionLockRef = useRef(false)
  const activeRequestSessionRef = useRef<string | null>(null)
  const activeUserIdRef = useRef<number | null>(null)
  const requestGenerationRef = useRef(0)
  const { isAuthenticated, user, logout, getAccessToken } = useAuth()
  const { openCart, refreshCart, clearCart } = useCart()

  const ensureSession = async (token: string, forceNew = false): Promise<string> => {
    if (!forceNew && sessionId) {
      activeRequestSessionRef.current = sessionId
      return sessionId
    }
    if (sessionCreationPromiseRef.current) {
      return sessionCreationPromiseRef.current
    }

    sessionCreationRef.current = true
    const creation = createAgentSession(token)
      .then((result) => result.session_id)
      .finally(() => {
        sessionCreationRef.current = false
        sessionCreationPromiseRef.current = null
      })
    sessionCreationPromiseRef.current = creation
    const createdSessionId = await creation
    activeRequestSessionRef.current = createdSessionId
    return createdSessionId
  }

  useEffect(() => {
    if (!isAuthenticated || !user) {
      requestGenerationRef.current += 1
      setSessionId(null)
      setMessages([])
      setPendingConfirmation(null)
      sessionCreationPromiseRef.current = null
      sessionCreationRef.current = false
      activeRequestSessionRef.current = null
      activeUserIdRef.current = null
      return
    }

    if (activeUserIdRef.current !== user.id) {
      requestGenerationRef.current += 1
      activeUserIdRef.current = user.id
      setSessionId(null)
      setMessages([])
      setPendingConfirmation(null)
      sessionCreationPromiseRef.current = null
      sessionCreationRef.current = false
    }

    if (sessionId || sessionCreationRef.current) return
    const token = getAccessToken()
    if (!token) return

    sessionCreationRef.current = true
    setSessionError('')
    const generation = requestGenerationRef.current
    ensureSession(token)
      .then((createdSessionId) => {
        if (
          generation !== requestGenerationRef.current
          || activeUserIdRef.current !== user.id
        ) return
        setSessionId(createdSessionId)
      })
      .catch((error) => {
        if (generation !== requestGenerationRef.current) return
        setSessionError(
          error instanceof ApiError
            ? error.message
            : 'Could not start a conversation.',
        )
      })
      .finally(() => {
        sessionCreationRef.current = false
        sessionCreationPromiseRef.current = null
      })
  }, [isAuthenticated, user, getAccessToken, sessionId])

  if (!isAuthenticated || !user) {
    return <AuthScreen />
  }

  const handleLogout = () => {
    requestGenerationRef.current += 1
    clearCart()
    setMessages([])
    setSidebarOpen(false)
    setSessionId(null)
    setPendingConfirmation(null)
    setSessionError('')
    sessionCreationRef.current = false
    sessionCreationPromiseRef.current = null
    activeRequestSessionRef.current = null
    submissionLockRef.current = false
    setProcessing(false)
    logout()
  }

  const startNewConversation = async () => {
    if (processing || submissionLockRef.current) return
    requestGenerationRef.current += 1
    setMessages([])
    setPendingConfirmation(null)
    setSessionError('')
    setSessionId(null)
    activeRequestSessionRef.current = null
    const token = getAccessToken()
    if (!token) return
    try {
      const createdSessionId = await ensureSession(token, true)
      setSessionId(createdSessionId)
      activeRequestSessionRef.current = createdSessionId
    } catch (error) {
      setSessionError(
        error instanceof ApiError
          ? error.message
          : 'Could not start a conversation.',
      )
    }
  }

  const submitMessage = async (content: string) => {
    const trimmed = content.trim()
    if (!trimmed || submissionLockRef.current) return

    submissionLockRef.current = true
    setProcessing(true)

    const generation = requestGenerationRef.current
    const submitUserId = user?.id
    let activeSessionId: string | null = null

    try {
      if (!submitUserId) {
        setSessionError('Please sign in again.')
        return
      }

      const token = getAccessToken()
      if (!token) {
        setSessionError('Please sign in again.')
        return
      }

      try {
        activeSessionId = await ensureSession(token)
        if (
          generation !== requestGenerationRef.current
          || activeUserIdRef.current !== submitUserId
        ) return

        setSessionId(activeSessionId)
        activeRequestSessionRef.current = activeSessionId
      } catch (error) {
        if (generation === requestGenerationRef.current) {
          setSessionError(
            error instanceof ApiError
              ? error.message
              : 'Could not start a conversation.',
          )
        }
        return
      }

      setMessages((current) => [
        ...current,
        { id: crypto.randomUUID(), role: 'user', content: trimmed },
      ])
      setSessionError('')

      const response = await sendAgentMessage(token, activeSessionId, trimmed)

      if (
        generation !== requestGenerationRef.current
        || activeUserIdRef.current !== submitUserId
        || activeRequestSessionRef.current !== activeSessionId
      ) {
        return
      }

      if (!response.success && !response.waiting_for_confirmation && response.error) {
        setPendingConfirmation(null)
      }

      const highValue =
        typeof response.tool_result === 'object'
        && response.tool_result !== null
        && 'requires_extra_confirmation' in response.tool_result
        && (response.tool_result as { requires_extra_confirmation?: unknown }).requires_extra_confirmation === true

      setPendingConfirmation(
        response.waiting_for_confirmation
          ? { highValue }
          : null,
      )

      if (
        response.success
        && (
          response.action === 'ADD_TO_CART'
          || response.action === 'VIEW_CART'
          || response.action === 'PREVIEW_ORDER'
          || response.action === 'PLACE_ORDER'
          || response.action === 'CANCEL_ORDER'
        )
      ) {
        if (response.action === 'PLACE_ORDER') {
          clearCart()
        } else if (response.action === 'CANCEL_ORDER') {
          void refreshCart()
        } else {
          void refreshCart()
        }
      }

      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: response.success ? 'assistant' : 'error',
          content: response.success
            ? response.response
            : response.error || 'The request could not be completed.',
          action: response.action,
          toolName: response.tool_name ?? undefined,
          toolResult: response.tool_result,
          waitingForConfirmation: response.waiting_for_confirmation,
          waitingForClarification: response.waiting_for_clarification,
        },
      ])
    } catch (error) {
      if (
        generation === requestGenerationRef.current
        && activeUserIdRef.current === submitUserId
      ) {
        if (error instanceof ApiError && error.status === 404) {
          setSessionId(null)
          activeRequestSessionRef.current = null
          sessionCreationPromiseRef.current = null
          sessionCreationRef.current = false
          setPendingConfirmation(null)
          setSessionError(
            'The previous conversation expired. The message was preserved above; start a new conversation before resending it.',
          )
        } else {
          setSessionError(
            error instanceof ApiError
              ? error.message
              : 'Unable to reach the agent service.',
          )
        }
      }
    } finally {
      submissionLockRef.current = false
      setProcessing(false)
    }
  }
return (
  <div className="app-shell">
    <AppHeader
      onMenuToggle={() => setSidebarOpen((open) => !open)}
      sidebarOpen={sidebarOpen}
      userName={user.name}
      onLogout={handleLogout}
      onCartToggle={openCart}
    />

    <div className="app-body">
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNewConversation={startNewConversation}
        processing={processing}
        userName={user.name}
        onLogout={handleLogout}
      />

      {sidebarOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          aria-label="Close navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <div className="app-main-content">
        <PrimaryNavigation
          activeView={activeView}
          onNavigate={setActiveView}
        />

        <div className="app-view-content">
          {activeView === 'home' && (
  <HomePage
    userName={user.name}
    onExplore={(message) => {
      setActiveView('assistant')
      void submitMessage(message)
    }}
  />
)}

          {activeView === 'assistant' && (
            <ChatWorkspace
              messages={messages}
              onSubmit={submitMessage}
              onSuggestion={submitMessage}
              processing={processing}
              sessionError={sessionError}
              pendingConfirmation={pendingConfirmation}
              userName={user.name}
              onConfirm={(highValue) =>
                submitMessage(
                  highValue
                    ? 'Yes, confirm the additional ₹2,000 charge'
                    : 'Yes, place the order',
                )
              }
            />
          )}

          {activeView === 'discover' && (
            <section className="coming-soon-view">
              <span>01 / DISCOVER</span>
              <h1>Find your next favourite.</h1>
              <p>Discover restaurants and food through Twiggy Genie.</p>
              <button onClick={() => setActiveView('assistant')}>
                Explore with AI <span>→</span>
              </button>
            </section>
          )}

          {activeView === 'menu' && (
            <section className="coming-soon-view">
              <span>02 / MENU</span>
              <h1>Something delicious awaits.</h1>
              <p>Explore menus and dishes through your AI food assistant.</p>
              <button onClick={() => setActiveView('assistant')}>
                Explore menus <span>→</span>
              </button>
            </section>
          )}
        </div>
      </div>
    </div>

    <CartPanel />
  </div>
)
}

export default App
