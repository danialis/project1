// frontend/src/hooks/useAuth.tsx
// --- НОВАЯ ВЕРСИЯ ДЛЯ РАБОТЫ С FastAPI ---

import { useState, useEffect, useContext, createContext, ReactNode } from 'react';

const API_URL = 'http://localhost:8000';

interface User {
  email: string;
}

interface AuthContextType {
  user: User | null;
  loading: boolean;
  signIn: (email: string, password: string) => Promise<{ error?: string }>;
  signUp: (email: string, password: string) => Promise<{ error?: string }>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // При загрузке приложения проверяем, есть ли токен в хранилище
    const token = localStorage.getItem('accessToken');
    if (token) {
      // В будущем здесь можно будет делать запрос на /users/me для проверки токена
      // А пока просто считаем пользователя вошедшим
      // Можно извлечь email из токена, если он там есть
      setUser({ email: 'user@example.com' }); // Заглушка
    }
    setLoading(false);
  }, []);

  const signIn = async (email: string, password: string) => {
    try {
      // Для входа отправляем Form Data ("письмо в конверте")
      const params = new URLSearchParams();
      params.append('username', email);
      params.append('password', password);

      const response = await fetch(`${API_URL}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: params,
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Ошибка входа');
      }

      localStorage.setItem('accessToken', data.access_token);
      setUser({ email: email });
      return {}; // Успех
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Не удалось войти';
      return { error: message };
    }
  };

  const signUp = async (email: string, password: string) => {
    try {
      // Для регистрации отправляем JSON ("посылка в коробке")
      const response = await fetch(`${API_URL}/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      });

      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.detail || 'Ошибка регистрации');
      }
      return {}; // Успех
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Не удалось создать аккаунт';
      return { error: message };
    }
  };

  const signOut = () => {
    localStorage.removeItem('accessToken');
    setUser(null);
  };

  const value = { user, loading, signIn, signUp, signOut };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// Этот хук позволяет другим компонентам легко получать доступ к функциям авторизации
export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};