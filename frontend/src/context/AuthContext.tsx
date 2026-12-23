
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { setUnauthorizedHandler } from '../services/apiClient'
import {
  getAuthenticatedProfile,
  login as loginRequest,
  signup as signupRequest,
  updateAuthenticatedProfile,
  type ProfileUpdateRequest,
} from '../services/authService'
import type {
  LoginRequest,
  SignupRequest,
  UserProfile,
} from '../types/auth'

type AuthContextValue = {
  user: UserProfile | null
  isAuthenticated: boolean
  isLoading: boolean
  getAccessToken: () => string | null
  login: (request: LoginRequest) => Promise<void>
  signup: (request: SignupRequest) => Promise<void>
  updateProfile: (request: ProfileUpdateRequest) => Promise<UserProfile>
  refreshProfile: () => Promise<UserProfile>
  logout: () => void
  clearUnauthorizedSession: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const tokenRef = useRef<string | null>(null)
  const [user, setUser] = useState<UserProfile | null>(null)
  const [isLoading, setIsLoading] = useState(false)

  const clearAuthentication = useCallback(() => {
    tokenRef.current = null
    setUser(null)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(clearAuthentication)
    return () => setUnauthorizedHandler(null)
  }, [clearAuthentication])

  const login = useCallback(async (request: LoginRequest) => {
    setIsLoading(true)
    try {
      const response = await loginRequest(request)
      tokenRef.current = response.token
      const profile = await getAuthenticatedProfile(response.token)
      setUser(profile)
    } finally {
      setIsLoading(false)
    }
  }, [])

  const signup = useCallback(async (request: SignupRequest) => {
    setIsLoading(true)
    try {
      const response = await signupRequest(request)
      tokenRef.current = response.token
      if (response.user) {
        setUser(response.user)
      } else {
        setUser(await getAuthenticatedProfile(response.token))
      }
    } finally {
      setIsLoading(false)
    }
  }, [])

  const refreshProfile = useCallback(async () => {
    const token = tokenRef.current
    if (!token) throw new Error('Please sign in again.')

    const profile = await getAuthenticatedProfile(token)
    setUser(profile)
    return profile
  }, [])

  const updateProfile = useCallback(async (request: ProfileUpdateRequest) => {
    const token = tokenRef.current
    if (!token) throw new Error('Please sign in again.')

    const profile = await updateAuthenticatedProfile(token, request)
    setUser(profile)
    return profile
  }, [])

  const value = useMemo<AuthContextValue>(() => ({
    user,
    isAuthenticated: Boolean(user),
    isLoading,
    getAccessToken: () => tokenRef.current,
    login,
    signup,
    updateProfile,
    refreshProfile,
    logout: clearAuthentication,
    clearUnauthorizedSession: clearAuthentication,
  }), [
    clearAuthentication,
    isLoading,
    login,
    signup,
    updateProfile,
    refreshProfile,
    user,
  ])

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
