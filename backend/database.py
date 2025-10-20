import os
import json
import logging
from typing import Dict, Optional, List
from datetime import datetime
from dotenv import load_dotenv

import psycopg2
import psycopg2.extras
import bcrypt  # безопасное хеширование

load_dotenv()
logger = logging.getLogger(__name__)

class Database:
    """
    Класс для управления подключением к PostgreSQL и выполнения операций.
    """

    def __init__(self):
        self.db_url = os.getenv("DATABASE_URL")
        if not self.db_url:
            raise ValueError("DATABASE_URL не найден в .env! Убедитесь, что он задан.")

    def _get_connection(self):
        """Создает и возвращает новое соединение."""
        try:
            return psycopg2.connect(self.db_url, connect_timeout=10)
        except psycopg2.OperationalError as e:
            logger.error(f"❌ Ошибка подключения к PostgreSQL: {e}")
            raise RuntimeError("Соединение с базой данных недоступно.") from e

    # -----------------------------------------------------------------------
    # ИНИЦИАЛИЗАЦИЯ ТАБЛИЦ
    # -----------------------------------------------------------------------
    def initialize(self):
        """Создает таблицы, если они не существуют."""
        commands = (
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                requests_today INTEGER DEFAULT 0,
                last_request_date DATE DEFAULT CURRENT_DATE
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS analyses (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                full_response JSONB NOT NULL,
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS user_votes (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                analysis_id INTEGER NOT NULL,
                vote INTEGER NOT NULL, -- 1 = согласен, -1 = не согласен
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (analysis_id) REFERENCES analyses (id) ON DELETE CASCADE,
                UNIQUE (user_id, analysis_id)
            );
            """
        )
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    for command in commands:
                        cur.execute(command)
                conn.commit()
                logger.info("✅ Таблицы 'users', 'analyses', 'user_votes' проверены/созданы.")
        except Exception as e:
            logger.error(f"❌ Ошибка при инициализации БД: {e}", exc_info=True)
            raise

    # -----------------------------------------------------------------------
    # ПОЛЬЗОВАТЕЛИ
    # -----------------------------------------------------------------------
    def create_user(self, email: str, password: str) -> Optional[int]:
        """Создает нового пользователя."""
        try:
            with self._get_connection() as conn:
                password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
                sql = "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id;"
                with conn.cursor() as cur:
                    cur.execute(sql, (email, password_hash))
                    user_id = cur.fetchone()[0]
                conn.commit()
                return user_id
        except psycopg2.IntegrityError:
            logger.info(f"⚠️ Пользователь с email {email} уже существует.")
            return None
        except Exception as e:
            logger.error(f"❌ Ошибка при создании пользователя: {e}", exc_info=True)
            return None

    def verify_user(self, email: str, password: str) -> Optional[Dict]:
        """Проверяет логин/пароль."""
        try:
            with self._get_connection() as conn:
                sql = "SELECT id, email, password_hash FROM users WHERE email = %s;"
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(sql, (email,))
                    row = cur.fetchone()
                    if row:
                        stored_hash = row["password_hash"].encode('utf-8')
                        if bcrypt.checkpw(password.encode('utf-8'), stored_hash):
                            return {"id": row["id"], "email": row["email"]}
            return None
        except Exception as e:
            logger.error(f"❌ Ошибка проверки пользователя: {e}", exc_info=True)
            return None

    def get_user_by_email(self, email: str) -> Optional[Dict]:
        """Возвращает пользователя по email."""
        try:
            with self._get_connection() as conn:
                sql = "SELECT id, email, password_hash FROM users WHERE email = %s;"
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(sql, (email,))
                    row = cur.fetchone()
                    return dict(row) if row else None
        except Exception as e:
            logger.error(f"❌ Ошибка get_user_by_email: {e}", exc_info=True)
            return None

    def get_user_status(self, user_id: int) -> Optional[Dict]:
        """Возвращает email и текущее количество запросов пользователя."""
        # Этот запрос сначала обновляет счетчик, если наступил новый день,
        # а затем возвращает актуальные данные.
        sql = """
            WITH updated AS (
                UPDATE users
                SET requests_today = 0, last_request_date = CURRENT_DATE
                WHERE id = %s AND last_request_date < CURRENT_DATE
                RETURNING id
            )
            SELECT email, requests_today FROM users WHERE id = %s;
        """
        try:
            with self._get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(sql, (user_id, user_id))
                    row = cur.fetchone()
                conn.commit() # Сохраняем сброс счетчика, если он произошел
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"❌ Ошибка get_user_status: {e}", exc_info=True)
            return None

    # -----------------------------------------------------------------------
    # АНАЛИЗЫ
    # -----------------------------------------------------------------------
    def save_analysis(self, user_id: int, text: str, verdict: str, confidence: float, full_response: dict) -> Optional[int]:
        """Сохраняет результат анализа и возвращает его ID."""
        sql = "INSERT INTO analyses (user_id, text, verdict, confidence, full_response) VALUES (%s, %s, %s, %s, %s) RETURNING id;"
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, (user_id, text, verdict, confidence, json.dumps(full_response)))
                    analysis_id = cur.fetchone()[0]
                conn.commit()
            logger.info(f"✅ Анализ {analysis_id} для пользователя {user_id} сохранен.")
            return analysis_id
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения анализа: {e}", exc_info=True)
            return None

    def get_user_history(self, user_id: int, limit: int = 10) -> List[Dict]:
        """Возвращает историю анализов."""
        sql = "SELECT id, text, verdict, confidence, created_at, full_response FROM analyses WHERE user_id = %s ORDER BY created_at DESC LIMIT %s;"
        try:
            with self._get_connection() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute(sql, (user_id, limit))
                    return [dict(row) for row in cur.fetchall()]
        except Exception as e:
            logger.error(f"❌ Ошибка получения истории: {e}", exc_info=True)
            return []
            
    # -----------------------------------------------------------------------
    # ГОЛОСОВАНИЯ
    # -----------------------------------------------------------------------
    def save_vote(self, user_id: int, analysis_id: int, vote: int) -> bool:
        """Сохраняет или обновляет голос пользователя за анализ."""
        sql = "INSERT INTO user_votes (user_id, analysis_id, vote) VALUES (%s, %s, %s) ON CONFLICT (user_id, analysis_id) DO UPDATE SET vote = EXCLUDED.vote;"
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, (user_id, analysis_id, vote))
                conn.commit()
            logger.info(f"✅ Голос от пользователя {user_id} за анализ {analysis_id} сохранён.")
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка сохранения голоса: {e}", exc_info=True)
            return False

    # -----------------------------------------------------------------------
    # ОГРАНИЧЕНИЕ ЗАПРОСОВ (RATE LIMITING)
    # -----------------------------------------------------------------------
    def check_and_update_rate_limit(self, user_id: int, limit: int = 30) -> bool:
        """
        --- ИСПРАВЛЕННАЯ ВЕРСИЯ ---
        Атомарно проверяет и обновляет лимит запросов для пользователя.
        Возвращает True, если запрос разрешен, иначе False.
        """
        # Этот один сложный запрос делает все атомарно: сбрасывает счетчик, если нужно,
        # или увеличивает его. И сразу возвращает новое значение.
        sql = """
            UPDATE users
            SET 
                requests_today = CASE
                    WHEN last_request_date < CURRENT_DATE THEN 1
                    ELSE requests_today + 1
                END,
                last_request_date = CURRENT_DATE
            WHERE id = %s
            RETURNING requests_today;
        """
        
        try:
            with self._get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(sql, (user_id,))
                    result = cur.fetchone()
                    
                    # --- ГЛАВНОЕ ИСПРАВЛЕНИЕ ---
                    # Мы должны СОХРАНИТЬ (закоммитить) транзакцию, иначе
                    # все изменения откатятся назад после закрытия соединения.
                    conn.commit()
                    
                    if not result:
                        logger.warning(f"Попытка проверить лимит для несуществующего user_id: {user_id}")
                        return False

                    new_requests_count = result[0]
                    
                    if new_requests_count > limit:
                        logger.warning(f"Превышен лимит ({limit}) для user_id {user_id}. Текущий счет: {new_requests_count}.")
                        return False
            
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка при проверке лимита запросов: {e}", exc_info=True)
            # В случае ошибки лучше запретить действие, чем разрешить лишний запрос
            return False

