// Этот URL должен соответствовать адресу вашего запущенного FastAPI бэкенда.
const API_BASE_URL = 'http://localhost:8000'; 

export interface Source {
    title: string;
    url: string;
    description: string;
}

export interface DetailedAnalysisResult {
    verdict: 'real' | 'fake' | 'controversial';
    confidence: number;
    original_statement: string;
    bias_identification: string;
    detailed_explanation: string;
    sources: Source[];
    search_suggestions: string[];
    analysis_id: number;
}

export const checkText = async (text: string): Promise<DetailedAnalysisResult> => {
    const endpoint = `${API_BASE_URL}/analyze`;
    const token = localStorage.getItem('accessToken');

    if (!token) {
        throw new Error("Пользователь не авторизован. Пожалуйста, войдите в систему.");
    }

    try {
        const response = await fetch(endpoint, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({ text }),
        });

        if (!response.ok) {
            const errorData = await response.json();
            // Выбрасываем ошибку с сообщением от бэкенда (из 'detail')
            throw new Error(errorData.detail || `Ошибка сервера: ${response.status}`);
        }

        return await response.json();

    } catch (error) {
        console.error("Ошибка при вызове API анализа:", error);
        throw error; // Пробрасываем ошибку дальше, чтобы компонент мог её обработать
    }
};

export const submitVote = async (analysis_id: number, vote: 1 | -1): Promise<{ message: string }> => {
    const endpoint = `${API_BASE_URL}/vote`;
    const token = localStorage.getItem('accessToken');

    if (!token) {
        throw new Error("Пользователь не авторизован для голосования.");
    }

    try {
        const response = await fetch(endpoint, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({ analysis_id, vote }),
        });

        if (!response.ok) {
            const errorData = await response.json();
            throw new Error(errorData.detail || `Ошибка сервера: ${response.status}`);
        }

        return await response.json();
    } catch (error) {
        console.error("Ошибка при отправке голоса:", error);
        throw error;
    }
};

// --- НАЧАЛО ИЗМЕНЕНИЙ: НОВАЯ ФУНКЦИЯ И ИНТЕРФЕЙС ---

/**
 * Определяет структуру данных о статусе пользователя, получаемых с API.
 */
export interface UserStatus {
  email: string;
  requests_today: number;
  daily_limit: number;
}

/**
 * Асинхронно запрашивает статус текущего аутентифицированного пользователя.
 * @param token - JWT токен пользователя для аутентификации.
 * @returns Промис, который разрешается объектом UserStatus.
 * @throws Ошибку, если токен отсутствует или запрос завершился неудачно.
 */
export const getUserStatus = async (token: string | null): Promise<UserStatus> => {
  if (!token) {
    // Эта проверка важна, чтобы не отправлять заведомо неудачный запрос
    throw new Error("Пользователь не аутентифицирован.");
  }

  const response = await fetch(`${API_BASE_URL}/users/me/status`, {
    method: 'GET',
    headers: {
      'Authorization': `Bearer ${token}`,
    },
  });

  const responseData = await response.json();

  if (!response.ok) {
    // Если ответ не "ok" (например, статус 401, 404, 500), выбрасываем ошибку
    throw new Error(responseData.detail || `Ошибка сервера: ${response.status}`);
  }

  return responseData;
};
// --- КОНЕЦ ИЗМЕНЕНИЙ ---
