
import { HomePage } from './components/HomePage'
import { useEffect, useRef, useState } from 'react'
import { AppHeader } from './components/AppHeader'
import { ProfileView } from './components/ProfileView'
import { SettingsView } from './components/SettingsView'
import { Sidebar } from './components/Sidebar'
import { ChatWorkspace } from './components/ChatWorkspace'
import { AuthScreen } from './components/AuthScreen'
import { MenuPage } from './components/MenuPage'
import { GroupOrderPage } from './components/GroupOrderPage'
import { useAuth } from './context/AuthContext'
import type { ChatMessage } from './types/chat'
import {
  createAgentSession,
  sendAgentMessageStream,
  sendStructuredAgentAction,
} from './services/agentService'
import { apiRequest, ApiError } from './services/apiClient'
import { CartPanel } from './components/CartPanel'
import { useCart } from './context/CartContext'

import type { AppView } from './components/PrimaryNavigation'

function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [activeView, setActiveView] = useState<AppView>('home')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [processing, setProcessing] = useState(false)
  const [sessionError, setSessionError] = useState('')
  const [discoverModalOpen, setDiscoverModalOpen] = useState(false)
  const [discoverPrompt, setDiscoverPrompt] = useState('')
  const [activeQuickPick, setActiveQuickPick] = useState(0)

  const quickPickSuggestions = [
    {
      label: 'Spicy',
      prompt: 'Find something spicy for me',
    },
    {
      label: 'Healthy',
      prompt: 'Suggest healthy meals for me',
    },
    {
      label: 'Desserts',
      prompt: 'Show me some delicious desserts',
    },
  ]

  useEffect(() => {
    if (activeView !== 'discover') return

    const interval = window.setInterval(() => {
      setActiveQuickPick((current) => (current + 1) % 3)
    }, 3000)

    return () => window.clearInterval(interval)
  }, [activeView])

  const discoverInputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    if (activeView !== 'discover' || discoverModalOpen) return

    const timer = window.setTimeout(() => {
      discoverInputRef.current?.focus()
    }, 100)

    return () => window.clearTimeout(timer)
  }, [activeView, discoverModalOpen])

  useEffect(() => {
    if (activeView !== 'discover') return

    const alreadyShown = sessionStorage.getItem('twiggy-discover-welcome')

    if (!alreadyShown) {
      const timer = window.setTimeout(() => {
        setDiscoverModalOpen(true)
        sessionStorage.setItem('twiggy-discover-welcome', 'true')
      }, 700)

      return () => window.clearTimeout(timer)
    }
  }, [activeView])

  const startDiscoverChat = (message?: string) => {
    const prompt = (message ?? discoverPrompt).trim()

    if (!prompt) {
      setActiveView('assistant')
      setDiscoverModalOpen(false)
      return
    }

    setDiscoverModalOpen(false)
    setDiscoverPrompt('')
    setActiveView('assistant')
    void submitMessage(prompt)
  }

  const [cartToast, setCartToast] = useState('')
  const cartToastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const [pendingConfirmation, setPendingConfirmation] = useState<{
    highValue: boolean
  } | null>(null)

  const [trackingOrder, setTrackingOrder] = useState<{
    orderId: number
    userId: number
    lastStatus: string
  } | null>(null)

  const sessionCreationRef = useRef(false)
  const sessionCreationPromiseRef = useRef<Promise<string> | null>(null)
  const submissionLockRef = useRef(false)
  const activeRequestSessionRef = useRef<string | null>(null)
  const activeUserIdRef = useRef<number | null>(null)
  const requestGenerationRef = useRef(0)

  // Tracks responses already spoken across navigation between app views.
  const spokenMessageIdsRef = useRef(new Set<string>())
  const previousProcessingRef = useRef(false)

  useEffect(() => {
    const justCompleted = previousProcessingRef.current && !processing
    previousProcessingRef.current = processing

    if (!justCompleted || !("speechSynthesis" in window)) return

    const latestMessage = messages[messages.length - 1]

    if (
      !latestMessage ||
      latestMessage.role !== "assistant" ||
      latestMessage.waitingForClarification ||
      latestMessage.waitingForConfirmation ||
      spokenMessageIdsRef.current.has(latestMessage.id)
    ) {
      return
    }

    const speechText = latestMessage.content.trim()
    if (!speechText || speechText === "Connecting to Twiggy Genie...") return

    spokenMessageIdsRef.current.add(latestMessage.id)

    const utterance = new SpeechSynthesisUtterance(speechText)
    utterance.lang = "en-IN"
    utterance.rate = 1
    utterance.pitch = 1
    window.speechSynthesis.speak(utterance)
  }, [processing, messages])

  const { isAuthenticated, user, logout, getAccessToken } = useAuth()
  const { openCart, refreshCart, clearCart } = useCart()

  const ensureSession = async (
    token: string,
    forceNew = false,
  ): Promise<string> => {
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

  // G3: Track the latest successfully placed order.
  useEffect(() => {
    if (
      !trackingOrder ||
      !isAuthenticated ||
      !user ||
      user.id !== trackingOrder.userId
    ) {
      return
    }

    let lastStatus = trackingOrder.lastStatus
    let requestInFlight = false
    let cancelled = false


    const pollOrderStatus = async () => {
      if (requestInFlight || cancelled) return

      const token = getAccessToken()
      if (!token) return

      requestInFlight = true

      try {

        const result = await apiRequest<{
          order_id: number
          status: string
          updated_at: string
          is_final: boolean
        }>(
        `/api/orders/${trackingOrder.orderId}/track`,
{ token },
        )

        if (
          cancelled ||
          activeUserIdRef.current !== trackingOrder.userId
        ) {
          return
        }

        if (result.status !== lastStatus) {
          const previousStatus = lastStatus
          lastStatus = result.status

          setTrackingOrder((current) =>
            current?.orderId === trackingOrder.orderId
              ? { ...current, lastStatus: result.status }
              : current,
          )

          setMessages((current) => [
            ...current,
            {
              id: `tracking-${trackingOrder.orderId}-${Date.now()}`,
              role: 'assistant',
              content: `Order #${trackingOrder.orderId} status updated: ${previousStatus} → ${result.status}.`,
            },
          ])
        }

        if (
          result.is_final ||
          result.status === 'DELIVERED' ||
          result.status === 'CANCELLED'
        ) {
          setTrackingOrder(null)
        }
      } catch {
        // A temporary tracking failure should not interrupt chat.
      } finally {
        requestInFlight = false
      }
    }

    // Check once immediately, then continue polling every 15 seconds.
    void pollOrderStatus()

    const interval = window.setInterval(
      () => void pollOrderStatus(),
      15000,
    )

    return () => {
      cancelled = true
      window.clearInterval(interval)
    }
  }, [trackingOrder, isAuthenticated, user, getAccessToken])

  // Authentication and conversation session management.
  useEffect(() => {
    if (!isAuthenticated || !user) {
      requestGenerationRef.current += 1
      setSessionId(null)
      setTrackingOrder(null)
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
      setTrackingOrder(null)
      setMessages([])
      setPendingConfirmation(null)
      sessionCreationPromiseRef.current = null
      sessionCreationRef.current = false
      activeRequestSessionRef.current = null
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
          generation !== requestGenerationRef.current ||
          activeUserIdRef.current !== user.id
        ) {
          return
        }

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
    setTrackingOrder(null)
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

  const handleStructuredAction = async (
    action: 'GET_MENU' | 'ADD_TO_CART',
    arguments_: Record<string, unknown>,
  ) => {
    if (submissionLockRef.current) {
      console.warn(
        '[Twiggy] Structured action ignored: another request is processing.',
        action,
        arguments_,
      )
      return
    }

    console.info(
      '[Twiggy] Structured action started:',
      action,
      arguments_,
    )

    submissionLockRef.current = true
    setProcessing(true)

    const generation = requestGenerationRef.current
    const submitUserId = user.id

    try {
      const token = getAccessToken()

      if (!token) {
        setSessionError('Please sign in again.')
        return
      }

      const activeSessionId = await ensureSession(token)

      if (
        generation !== requestGenerationRef.current ||
        activeUserIdRef.current !== submitUserId
      ) {
        return
      }

      setSessionId(activeSessionId)
      activeRequestSessionRef.current = activeSessionId

      const response = await sendStructuredAgentAction(
        token,
        activeSessionId,
        action,
        arguments_,
      )

      console.info(
        '[Twiggy] Structured action response:',
        response,
      )

      if (
        generation !== requestGenerationRef.current ||
        activeUserIdRef.current !== submitUserId ||
        activeRequestSessionRef.current !== activeSessionId
      ) {
        return
      }

      if (response.success && response.action === 'ADD_TO_CART') {
        await refreshCart()

        setCartToast('Item added to cart successfully')

        if (cartToastTimerRef.current) {
          clearTimeout(cartToastTimerRef.current)
        }

        cartToastTimerRef.current = setTimeout(() => {
          setCartToast('')
          cartToastTimerRef.current = null
        }, 1000)

        return
      }

      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: response.success ? 'assistant' : 'error',
          content: response.success
            ? response.response
            : response.error || 'The action could not be completed.',
          action: response.action,
          toolName: response.tool_name ?? undefined,
          toolResult: response.tool_result,
          waitingForConfirmation: response.waiting_for_confirmation,
          waitingForClarification: response.waiting_for_clarification,
        },
      ])
    } catch (error) {
      console.error(
        '[Twiggy] Structured action failed:',
        error,
      )

      if (
        generation === requestGenerationRef.current &&
        activeUserIdRef.current === submitUserId
      ) {
        setSessionError(
          error instanceof ApiError
            ? error.message
            : 'Unable to complete the requested action.',
        )
      }
    } finally {
      submissionLockRef.current = false
      setProcessing(false)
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
    let assistantMessageId: string | null = null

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
          generation !== requestGenerationRef.current ||
          activeUserIdRef.current !== submitUserId
        ) {
          return
        }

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

      assistantMessageId = crypto.randomUUID()

      setMessages((current) => [
        ...current,
        {
          id: crypto.randomUUID(),
          role: 'user',
          content: trimmed,
        },
        {
          id: assistantMessageId!,
          role: 'assistant',
          content: 'Connecting to Twiggy Genie...',
          toolTrace: [],
        },
      ])

      setSessionError('')

      const response = await sendAgentMessageStream(
        token,
        activeSessionId,
        trimmed,
        (event) => {
          if (
            generation !== requestGenerationRef.current ||
            activeUserIdRef.current !== submitUserId ||
            activeRequestSessionRef.current !== activeSessionId ||
            !assistantMessageId
          ) {
            return
          }

          setMessages((current) =>
            current.map((message) => {
              if (message.id !== assistantMessageId) return message

              const trace = [...(message.toolTrace ?? [])]

              if (event.type === 'tool_start') {
                trace.push({
                  id: crypto.randomUUID(),
                  toolName: event.tool_name,
                  status: 'running',
                })
              } else {
                let runningIndex = -1

                for (let i = trace.length - 1; i >= 0; i--) {
                  if (
                    trace[i].toolName === event.tool_name &&
                    trace[i].status === 'running'
                  ) {
                    runningIndex = i
                    break
                  }
                }

                if (runningIndex >= 0) {
                  trace[runningIndex] = {
                    ...trace[runningIndex],
                    status:
                      event.error === 'Please select an order to cancel.'
                        ? 'clarification'
                        : event.success === false
                          ? 'failed'
                          : 'completed',
                    ...(event.error ? { error: event.error } : {}),
                  }
                } else {
                  trace.push({
                    id: crypto.randomUUID(),
                    toolName: event.tool_name,
                    status:
                      event.error === 'Please select an order to cancel.'
                        ? 'clarification'
                        : event.success === false
                          ? 'failed'
                          : 'completed',
                    ...(event.error ? { error: event.error } : {}),
                  })
                }
              }

              return {
                ...message,
                content:
                  event.type === 'tool_start'
                    ? `Using ${event.tool_name.replace(/_/g, ' ')}...`
                    : 'Processing your request...',
                toolTrace: trace,
              }
            }),
          )
        },
      )

      if (
        generation !== requestGenerationRef.current ||
        activeUserIdRef.current !== submitUserId ||
        activeRequestSessionRef.current !== activeSessionId
      ) {
        return
      }

      const rawToolResult =
        typeof response.tool_result === 'object' &&
        response.tool_result !== null
          ? response.tool_result as Record<string, unknown>
          : null

      const nestedResult = rawToolResult?.result

      const previewResult =
        typeof nestedResult === 'object' && nestedResult !== null
          ? nestedResult as Record<string, unknown>
          : rawToolResult

      const previewToolSucceeded =
        previewResult?.success !== false &&
        typeof previewResult?.confirmation_id === 'string' &&
        previewResult.confirmation_id.trim().length > 0 &&
        typeof previewResult.total_amount === 'number' &&
        Array.isArray(previewResult.items) &&
        previewResult.items.length > 0

      const highValue =
        previewResult?.requires_extra_confirmation === true

      const previewSucceeded =
        response.success === true &&
        response.action === 'PREVIEW_ORDER' &&
        response.waiting_for_confirmation === true &&
        previewToolSucceeded

      setPendingConfirmation(
        previewSucceeded ? { highValue } : null,
      )

      const actionSucceeded =
        response.success === true &&
        (
          response.action !== 'PREVIEW_ORDER' ||
          previewSucceeded
        )

      // G3: Start tracking after a successful order placement.
      if (
        actionSucceeded &&
        response.action === 'PLACE_ORDER'
      ) {
        const placedOrder =
          response.tool_result as {
            order_id?: unknown
            status?: unknown
          } | null

        const orderId = Number(placedOrder?.order_id)

        if (Number.isSafeInteger(orderId) && orderId > 0) {
          setTrackingOrder({
            orderId,
            userId: submitUserId,
            lastStatus:
              typeof placedOrder?.status === 'string'
                ? placedOrder.status
                : 'PLACED',
          })
        }
      }
            // G3: Also start tracking when the user manually tracks an order.
      if (
        actionSucceeded &&
        response.action === 'TRACK_ORDER'
      ) {
        const trackedOrder =
          response.tool_result as {
            order_id?: unknown
            status?: unknown
            is_final?: unknown
          } | null

        const orderId = Number(trackedOrder?.order_id)

        if (
  trackedOrder !== null &&
  Number.isSafeInteger(orderId) &&
  orderId > 0 &&
  trackedOrder.is_final !== true
) {
          setTrackingOrder({
            orderId,
            userId: submitUserId,
            lastStatus:
              typeof trackedOrder.status === 'string'
                ? trackedOrder.status
                : 'PLACED',
          })
        }
      }

      if (
        actionSucceeded &&
        (
          response.action === 'ADD_TO_CART' ||
          response.action === 'VIEW_CART' ||
          response.action === 'PREVIEW_ORDER' ||
          response.action === 'PLACE_ORDER' ||
          response.action === 'CANCEL_ORDER'
        )
      ) {
        if (response.action === 'PLACE_ORDER') {
          clearCart()
        } else {
          void refreshCart()
        }
      }

      const previewError =
        response.action === 'PREVIEW_ORDER' && !previewSucceeded
          ? String(
              previewResult?.error ||
              rawToolResult?.error ||
              response.error ||
              'Your order preview could not be generated. Please check your cart and try again.',
            )
          : null

      setMessages((current) =>
        current.map((message) =>
          message.id === assistantMessageId
            ? {
                ...message,
                role: actionSucceeded ? 'assistant' : 'error',
                content: actionSucceeded
                  ? response.response
                  : previewError ||
                    response.error ||
                    'The request could not be completed.',
                action: response.action,
                toolName: response.tool_name ?? undefined,
                toolResult: response.tool_result,
                waitingForConfirmation: previewSucceeded,
                waitingForClarification:
                  response.waiting_for_clarification,
              }
            : message,
        ),
      )
    } catch (error) {
      if (
        generation === requestGenerationRef.current &&
        activeUserIdRef.current === submitUserId
      ) {
        const errorMessage =
          error instanceof ApiError
            ? error.message
            : error instanceof Error
              ? error.message
              : 'Unable to reach the agent service.'

        if (assistantMessageId) {
          setMessages((current) =>
            current.map((message) =>
              message.id === assistantMessageId
                ? {
                    ...message,
                    role: 'error',
                    content: errorMessage,
                  }
                : message,
            ),
          )
        }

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
          setSessionError(errorMessage)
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
        activeView={activeView}
        onNavigate={setActiveView}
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

        <div className="app-view-content">
            {activeView === 'home' && (
              <HomePage
                userName={user.name}
                getAccessToken={getAccessToken}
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
                onStructuredAction={handleStructuredAction}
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
              <div className="discover-food-layer">
                <button
                  type="button"
                  className="discover-dish dish-one"
                  onClick={() => setDiscoverPrompt('Show me pizza near me')}
                  aria-label="Find pizza"
                >
                  <img
                    src="https://images.unsplash.com/photo-1513104890138-7c749659a591?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Pizza</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-two"
                  onClick={() => setDiscoverPrompt('Show me burgers near me')}
                  aria-label="Find burgers"
                >
                  <img
                    src="https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Burger</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-three"
                  onClick={() => setDiscoverPrompt('Show me sushi near me')}
                  aria-label="Find sushi"
                >
                  <img
                    src="https://images.unsplash.com/photo-1579871494447-9811cf80d66c?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Sushi</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-four"
                  onClick={() => setDiscoverPrompt('Show me pasta near me')}
                  aria-label="Find pasta"
                >
                  <img
                    src="https://images.unsplash.com/photo-1473093295043-cdd812d0e601?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Pasta</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-five"
                  onClick={() => setDiscoverPrompt('Show me healthy bowls near me')}
                  aria-label="Find healthy bowls"
                >
                  <img
                    src="https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Healthy Bowl</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-six"
                  onClick={() => setDiscoverPrompt('Show me biryani near me')}
                  aria-label="Find biryani"
                >
                  <img
                    src="https://images.unsplash.com/photo-1589302168068-964664d93dc0?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Biryani</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-seven"
                  onClick={() => setDiscoverPrompt('Show me dumplings near me')}
                  aria-label="Find dumplings"
                >
                  <img
                    src="https://images.unsplash.com/photo-1601050690597-df0568f70950?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Dumplings</span>
                </button>

                <button
                  type="button"
                  className="discover-dish dish-eight"
                  onClick={() => setDiscoverPrompt('Show me desserts near me')}
                  aria-label="Find desserts"
                >
                  <img
                    src="https://images.unsplash.com/photo-1563805042-7684c019e1cb?w=700"
                    alt=""
                  />
                  <span className="discover-dish-label">Desserts</span>
                </button>
              </div>
            )}

            {activeView === 'discover' && (
              <section className="discover-center-hero">
                <div className="discover-hero-content">
                  <span className="discover-eyebrow">
                    ✦ YOUR PERSONAL AI FOOD COMPANION
                  </span>

                  <h1>
                    Let Genie pick <span>for you.</span>
                  </h1>

                  <p className="discover-hero-subtitle">
                    Cravings? Preferences? Budget?
                    Tell Genie what you want. We'll find your perfect meal.
                  </p>

                  <form
                    className="discover-prompt-box"
                    onSubmit={(event) => {
                      event.preventDefault()
                      if (discoverPrompt.trim()) {
                        startDiscoverChat(discoverPrompt)
                      }
                    }}
                  >
                    <input
                      ref={discoverInputRef}
                      value={discoverPrompt}
                      onChange={(event) => setDiscoverPrompt(event.target.value)}
                      placeholder="I'm craving something delicious..."
                      aria-label="Tell Genie what you want to eat"
                    />

                    <button type="submit" disabled={!discoverPrompt.trim()}>
                      Ask Genie <span>↗</span>
                    </button>
                  </form>

                  <div className="discover-quick-picks">
                    <span>TRY SOMETHING</span>

                    <button
                      key={activeQuickPick}
                      type="button"
                      className="discover-rotating-chip"
                      onClick={() =>
                        setDiscoverPrompt(
                          quickPickSuggestions[activeQuickPick].prompt,
                        )
                      }
                    >
                      {quickPickSuggestions[activeQuickPick].label}
                    </button>

                    <button
                      type="button"
                      onClick={() =>
                        setDiscoverPrompt('Find delicious food under ₹300')
                      }
                    >
                      Under ₹300
                    </button>
                  </div>

                  <div className="discover-hero-footer">
                    <span>✦</span> DISCOVER. DECIDE. DINE.
                  </div>
                </div>
              </section>
            )}

            {activeView === 'menu' && (
  <MenuPage
    city={user?.city ?? "Bengaluru"}
    onSelectDish={(query) => {
      setActiveView('assistant')
      void submitMessage(query)
    }}
  />
)}

            {activeView === 'group-order' && (
              <GroupOrderPage getAccessToken={getAccessToken} user={user} />
            )}

            {activeView === 'profile' && (
              <ProfileView />
            )}

            {activeView === 'settings' && (
              <SettingsView
                onLogout={handleLogout}
                onOpenProfile={() => setActiveView('profile')}
              />
            )}
                  </div>
        </div>

      {activeView === 'discover' && (
        <>
          {discoverModalOpen && (
            <div
              className="genie-welcome-backdrop"
              onClick={() => setDiscoverModalOpen(false)}
            >
              <div
                className="genie-welcome-modal"
                onClick={(event) => event.stopPropagation()}
              >
                <button
                  className="genie-modal-close"
                  onClick={() => setDiscoverModalOpen(false)}
                  aria-label="Close welcome popup"
                >
                  ×
                </button>

                <div className="genie-modal-icon">✦</div>

                <span className="genie-modal-eyebrow">
                  YOUR PERSONAL FOOD ASSISTANT
                </span>

                <h2>
                  Hungry for something <span>amazing?</span>
                </h2>

                <p>
                  Hey there! I'm Twiggy Genie. Tell me what you're craving,
                  and I'll find something delicious for you.
                </p>

                <form
                  className="genie-modal-form"
                  onSubmit={(event) => {
                    event.preventDefault()
                    startDiscoverChat()
                  }}
                >
                  <input
                    autoFocus
                    value={discoverPrompt}
                    onChange={(event) => setDiscoverPrompt(event.target.value)}
                    placeholder="What are you craving today?"
                  />

                  <button type="submit">
                    <span>Start chatting</span>
                    <span>↗</span>
                  </button>
                </form>

                <div className="genie-quick-label">
                  OR TRY SOMETHING LIKE
                </div>

                <div className="genie-quick-chips">
                  {['Spicy food', 'Healthy meals', 'Under ₹300', 'Desserts'].map(
                    (item) => (
                      <button
                        key={item}
                        type="button"
                        onClick={() => startDiscoverChat(item)}
                      >
                        {item}
                      </button>
                    ),
                  )}
                </div>

                <button
                  className="genie-browse-button"
                  onClick={() => setDiscoverModalOpen(false)}
                >
                  No thanks, let me browse
                </button>
              </div>
            </div>
          )}
        </>
      )}

      <CartPanel />

      {cartToast && (
        <div className="cart-success-toast" role="status">
          <span>✓</span>
          {cartToast}
        </div>
      )}
    </div>
  )
}

export default App
