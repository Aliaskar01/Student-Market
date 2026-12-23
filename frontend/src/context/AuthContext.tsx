import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  apiFetch,
  clearTokens,
  getStoredRefreshToken,
  refreshAccessToken,
  saveTokens,
} from '../lib/api';
import type {
  AuthConfig,
  AuthResponse,
  ChatUnreadCountResponse,
  RegisterCodeResponse,
  User,
} from '../types';

export interface RegisterRequestCodePayload {
  full_name: string;
  university_email: string;
  university: string;
  password: string;
  confirm_password: string;
  telegram_handle?: string;
  phone_number?: string;
  remember_me?: boolean;
}

export interface VerifyCodePayload {
  university_email: string;
  code: string;
  remember_me?: boolean;
}

export interface PasswordResetConfirmPayload {
  university_email: string;
  code: string;
  new_password: string;
  confirm_password: string;
}

interface LoginPayload {
  university_email: string;
  password: string;
  remember_me?: boolean;
}

interface AuthContextValue {
  user: User | null;
  authConfig: AuthConfig | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  unreadChatCount: number;
  refreshUnreadChatCount: () => Promise<void>;
  login: (payload: LoginPayload) => Promise<User>;
  requestRegistrationCode: (
    payload: RegisterRequestCodePayload
  ) => Promise<RegisterCodeResponse>;
  verifyRegistrationCode: (payload: VerifyCodePayload) => Promise<User>;
  resendRegistrationCode: (universityEmail: string) => Promise<RegisterCodeResponse>;
  requestPasswordResetCode: (universityEmail: string) => Promise<RegisterCodeResponse>;
  resendPasswordResetCode: (universityEmail: string) => Promise<RegisterCodeResponse>;
  confirmPasswordReset: (
    payload: PasswordResetConfirmPayload
  ) => Promise<{ status: string; message: string }>;
  logout: () => Promise<void>;
  logoutAll: () => Promise<void>;
  refreshUser: () => Promise<User | null>;
  setUser: React.Dispatch<React.SetStateAction<User | null>>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [unreadChatCount, setUnreadChatCount] = useState(0);

  const refreshUnreadChatCount = useCallback(async () => {
    try {
      const data = await apiFetch<ChatUnreadCountResponse>('/api/chats/unread-count');
      setUnreadChatCount(data.unread_count || 0);
    } catch {
      // Ignore transient unread-count polling errors
    }
  }, []);

  const bootstrapAuth = useCallback(async () => {
    setIsLoading(true);
    try {
      const cfg = await apiFetch<AuthConfig>('/api/auth/config', { skipAuth: true });
      setAuthConfig(cfg);
    } catch {
      setAuthConfig({
        provider: 'keycloak',
        allow_registration: true,
        require_email_verification: true,
        password_min_length: 8,
        allowed_email_examples: ['@kbtu.kz', '@nu.edu.kz', '@sdu.edu.kz', '.edu', '.edu.kz'],
        keycloak: null,
      });
    }

    const storedRefresh = getStoredRefreshToken();
    if (!storedRefresh) {
      setUser(null);
      setUnreadChatCount(0);
      setIsLoading(false);
      return;
    }

    try {
      const token = await refreshAccessToken();
      if (!token) {
        setUser(null);
        setUnreadChatCount(0);
        return;
      }
      const me = await apiFetch<User>('/api/auth/me');
      setUser(me);
    } catch {
      clearTokens();
      setUser(null);
      setUnreadChatCount(0);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    bootstrapAuth();
  }, [bootstrapAuth]);

  useEffect(() => {
    if (!user) {
      setUnreadChatCount(0);
      return;
    }
    refreshUnreadChatCount();
    const interval = window.setInterval(refreshUnreadChatCount, 15000);
    return () => window.clearInterval(interval);
  }, [user, refreshUnreadChatCount]);

  const login = useCallback(async (payload: LoginPayload): Promise<User> => {
    const data = await apiFetch<AuthResponse>('/api/auth/login', {
      method: 'POST',
      skipAuth: true,
      body: JSON.stringify(payload),
    });
    saveTokens(data.access_token, data.refresh_token, payload.remember_me ?? true);
    setUser(data.user);
    return data.user;
  }, []);

  const requestRegistrationCode = useCallback(
    async (payload: RegisterRequestCodePayload): Promise<RegisterCodeResponse> => {
      return apiFetch<RegisterCodeResponse>('/api/auth/register/request-code', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify(payload),
      });
    },
    []
  );

  const verifyRegistrationCode = useCallback(
    async (payload: VerifyCodePayload): Promise<User> => {
      const data = await apiFetch<AuthResponse>('/api/auth/register/verify-code', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify(payload),
      });
      saveTokens(data.access_token, data.refresh_token, payload.remember_me ?? true);
      setUser(data.user);
      return data.user;
    },
    []
  );

  const resendRegistrationCode = useCallback(
    async (universityEmail: string): Promise<RegisterCodeResponse> => {
      return apiFetch<RegisterCodeResponse>('/api/auth/register/resend-code', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify({ university_email: universityEmail }),
      });
    },
    []
  );

  const requestPasswordResetCode = useCallback(
    async (universityEmail: string): Promise<RegisterCodeResponse> => {
      return apiFetch<RegisterCodeResponse>('/api/auth/password-reset/request-code', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify({ university_email: universityEmail }),
      });
    },
    []
  );

  const resendPasswordResetCode = useCallback(
    async (universityEmail: string): Promise<RegisterCodeResponse> => {
      return apiFetch<RegisterCodeResponse>('/api/auth/password-reset/resend-code', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify({ university_email: universityEmail }),
      });
    },
    []
  );

  const confirmPasswordReset = useCallback(
    async (
      payload: PasswordResetConfirmPayload
    ): Promise<{ status: string; message: string }> => {
      return apiFetch<{ status: string; message: string }>(
        '/api/auth/password-reset/confirm',
        {
          method: 'POST',
          skipAuth: true,
          body: JSON.stringify(payload),
        }
      );
    },
    []
  );

  const logout = useCallback(async () => {
    const refreshToken = getStoredRefreshToken();
    try {
      await apiFetch('/api/auth/logout', {
        method: 'POST',
        skipAuth: true,
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      // Clear local session regardless of network errors
    } finally {
      clearTokens();
      setUser(null);
      setUnreadChatCount(0);
    }
  }, []);

  const logoutAll = useCallback(async () => {
    try {
      await apiFetch('/api/auth/logout-all', { method: 'POST' });
    } finally {
      clearTokens();
      setUser(null);
      setUnreadChatCount(0);
    }
  }, []);

  const refreshUser = useCallback(async (): Promise<User | null> => {
    try {
      const me = await apiFetch<User>('/api/auth/me');
      setUser(me);
      return me;
    } catch {
      return null;
    }
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        authConfig,
        isLoading,
        isAuthenticated: Boolean(user),
        unreadChatCount,
        refreshUnreadChatCount,
        login,
        requestRegistrationCode,
        verifyRegistrationCode,
        resendRegistrationCode,
        requestPasswordResetCode,
        resendPasswordResetCode,
        confirmPasswordReset,
        logout,
        logoutAll,
        refreshUser,
        setUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
