import logging
import os
import json
from datetime import datetime, timedelta
from typing import List, Optional
from enum import Enum

import google.generativeai as genai
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from pydantic import BaseModel, Field, EmailStr
from passlib.context import CryptContext

# Импорт ваших локальных модулей
from .database import Database
from .model import FakeNewsDetector
from .search_api import WebSearcher
from .utils import detect_language, preprocess_text

# --- 1. НАСТРОЙКА ---
load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)
app = FastAPI(title="TruthLens AI v2.3 - User Status Endpoint", version="2.3.0")

# Глобальные константы
ALGORITHM = "HS256"
DAILY_REQUEST_LIMIT = 30 # Глобальный лимит запросов в день на пользователя

origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

# --- 2. СХЕМЫ ДАННЫХ Pydantic ---

class AnalysisRequest(BaseModel):
    text: str

class VoteRequest(BaseModel):
    analysis_id: int
    vote: int

class Verdict(str, Enum):
    REAL = "real"
    FAKE = "fake"
    CONTROVERSIAL = "controversial"

class Source(BaseModel):
    title: str
    url: str
    description: str

class DetailedAnalysisResponse(BaseModel):
    bias_identification: str = Field(description="Краткий анализ предвзятости.")
    detailed_explanation: str = Field(description="Подробное объяснение вердикта.")
    sources: List[Source] = Field(description="Ключевые источники.")
    search_suggestions: List[str] = Field(description="Список поисковых запросов.")

class FullAnalysisResponse(DetailedAnalysisResponse):
    verdict: Verdict
    confidence: float
    original_statement: str
    analysis_id: Optional[int] = None

class Token(BaseModel):
    access_token: str
    token_type: str

class UserCreate(BaseModel):
    email: EmailStr
    password: str

# --- ДОБАВЛЕНА НОВАЯ МОДЕЛЬ ---
class UserStatusResponse(BaseModel):
    email: EmailStr
    requests_today: int
    daily_limit: int

# --- 3. ИНИЦИАЛИЗАЦИЯ ПРИ СТАРТЕ ---
@app.on_event("startup")
async def startup_event():
    logger.info("🚀 Запуск события startup...")
    try:
        app.state.db = Database()
        app.state.db.initialize()
        app.state.detector = FakeNewsDetector()
        app.state.searcher = WebSearcher()

        GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
        if not GEMINI_API_KEY:
            raise ValueError("❌ КРИТИЧЕСКАЯ ОШИБКА: GEMINI_API_KEY не найден в .env файле!")
        
        SECRET_KEY = os.getenv("SECRET_KEY")
        if not SECRET_KEY:
                raise ValueError("❌ КРИТИЧЕСКАЯ ОШИБКА: SECRET_KEY не найден в .env файле!")
        app.state.secret_key = SECRET_KEY

        genai.configure(api_key=GEMINI_API_KEY)
        
        generation_config = {
            "temperature": 0.3,
            "response_mime_type": "application/json",
        }
        
        MODEL_NAME = "gemini-2.5-flash"
        app.state.gemini_model = genai.GenerativeModel(
            model_name=MODEL_NAME,
            generation_config=generation_config
        )

        logger.info(f"✅ 'Экспертный Совет' успешно инициализирован. Модель: {MODEL_NAME}.")
    except Exception as e:
        logger.error(f"❌ КРИТИЧЕСКАЯ ОШИБКА ПРИ ЗАПУСКЕ: {e}", exc_info=True)
        app.state.db = app.state.detector = app.state.searcher = app.state.gemini_model = None

# --- 4. АУТЕНТИФИКАЦИЯ ---
def create_access_token(data: dict, expires_delta: timedelta):
    to_encode = data.copy()
    expire = datetime.utcnow() + expires_delta
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, app.state.secret_key, algorithm=ALGORITHM)

async def get_current_user(request: Request, token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Не удалось проверить учетные данные",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, request.app.state.secret_key, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None: raise credentials_exception
    except (JWTError, AttributeError):
        raise credentials_exception
    user = request.app.state.db.get_user_by_email(email=email)
    if user is None: raise credentials_exception
    return user

@app.post("/register", status_code=status.HTTP_201_CREATED, tags=["Authentication"])
async def register_user(user: UserCreate, request: Request):
    db: Database = request.app.state.db
    if not db: raise HTTPException(status_code=503, detail="База данных недоступна")
    
    if len(user.password.encode('utf-8')) > 72:
        raise HTTPException(status_code=400, detail="Пароль слишком длинный (макс. 72 байта).")

    user_id = db.create_user(user.email, user.password)
    if user_id is None: raise HTTPException(status_code=400, detail="Пользователь с таким email уже существует")
    return {"message": "Пользователь успешно зарегистрирован"}

@app.post("/login", response_model=Token, tags=["Authentication"])
async def login_for_access_token(request: Request, form_data: OAuth2PasswordRequestForm = Depends()):
    db: Database = request.app.state.db
    if not db: raise HTTPException(status_code=503, detail="База данных недоступна")
    user = db.verify_user(email=form_data.username, password=form_data.password)
    if not user: raise HTTPException(status_code=401, detail="Неверный email или пароль")
    access_token = create_access_token(data={"sub": user["email"]}, expires_delta=timedelta(minutes=60))
    return {"access_token": access_token, "token_type": "bearer"}

# --- 5. ЛОГИКА АНАЛИЗА ---
def get_gemini_prompt(language: str, text: str, model_verdict: str, sources_text: str, is_conflict: bool) -> str:
    prompts = {
        "en": {
            "role": "You are an 'Expert Council' tasked with verifying facts based on evidence.",
            "task": "You are given a statement, a preliminary verdict, and a list of sources. Some may be irrelevant.",
            "conflict_instruction": "\nIMPORTANT: Your final analysis contradicts the preliminary verdict. In your 'detailed_explanation', you MUST explain why you disagree, based on the evidence."
        },
        "ru": {
            "role": "Вы — 'Экспертный Совет', ваша задача — верификация фактов на основе доказательств.",
            "task": "Вам дано утверждение, предварительный вердикт и список источников. Некоторые могут быть нерелевантны.",
            "conflict_instruction": "\nВАЖНО: Ваш вердикт противоречит предварительному. В 'detailed_explanation' вы ДОЛЖНЫ объяснить, почему вы не согласны, основываясь на источниках."
        }
    }
    lang_pack = prompts.get(language, prompts["en"])
    conflict_text = lang_pack["conflict_instruction"] if is_conflict else ""
    schema_json = json.dumps(DetailedAnalysisResponse.model_json_schema())
    
    return f"""{lang_pack['role']}
{lang_pack['task']}
STATEMENT: "{text}"
PRELIMINARY VERDICT: "{model_verdict}"
SOURCES (analyze their relevance):
---
{sources_text}
---
INSTRUCTIONS:
Your response must be in a strict JSON format matching the schema for these fields:
1.  **bias_identification**: Determine if the statement is emotionally charged or biased.
2.  **detailed_explanation**: Write a detailed explanation using ONLY relevant sources.
3.  **sources**: Create a list of Source objects ONLY for the sources you used.
4.  **search_suggestions**: Suggest 3 new search queries.
{conflict_text}
JSON SCHEMA: {schema_json}
"""

@app.post("/analyze", response_model=FullAnalysisResponse, tags=["Analysis"])
async def analyze_text(req_body: AnalysisRequest, request: Request, current_user: dict = Depends(get_current_user)):
    detector, searcher, gemini_model, db = (
        request.app.state.detector, request.app.state.searcher, 
        request.app.state.gemini_model, request.app.state.db
    )
    if not all([detector, searcher, gemini_model, db]):
        raise HTTPException(status_code=503, detail="Сервис временно недоступен.")
        
    logger.info(f"Анализ для пользователя: {current_user.get('email')}")

    user_id = current_user.get('id')
    is_limit_ok = db.check_and_update_rate_limit(user_id=user_id) 
    
    if not is_limit_ok:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Дневной лимит запросов исчерпан. Пожалуйста, попробуйте завтра."
        )

    try:
        language = detect_language(req_body.text)
        clean_text = preprocess_text(req_body.text)
        initial_prediction = detector.predict(clean_text, language)
        
        search_results = searcher.search(clean_text, language, max_results=7)
        top_sources = detector.rank_sources_nli(clean_text, search_results)
        sources_for_prompt = "\n".join([f"- Title: {s.get('title', 'N/A')}\n  URL: {s.get('url', 'N/A')}" for s in top_sources])

        preliminary_prompt = f"Is the statement '{req_body.text}' more likely 'real' or 'fake'? Answer with one word."
        preliminary_response = await app.state.gemini_model.generate_content_async(
            preliminary_prompt,
            generation_config={"response_mime_type": "text/plain", "temperature": 0.1}
        )
        gemini_prelim_verdict = preliminary_response.text.strip().lower()
        is_conflict = initial_prediction['classification'] not in gemini_prelim_verdict

        final_prompt = get_gemini_prompt(
            language=language, text=req_body.text, 
            model_verdict=initial_prediction['classification'],
            sources_text=sources_for_prompt, is_conflict=is_conflict
        )

        response_gemini = await gemini_model.generate_content_async(final_prompt)
        analysis_data = json.loads(response_gemini.text)

        final_verdict = Verdict.CONTROVERSIAL if is_conflict else Verdict(initial_prediction['classification'])
        if is_conflict:
            logger.warning(f"ОБНАРУЖЕН КОНФЛИКТ: Модель = {initial_prediction['classification']}, Gemini = {gemini_prelim_verdict}")

        response_data = {
            "verdict": final_verdict,
            "confidence": initial_prediction['confidence'],
            "original_statement": req_body.text,
            **analysis_data
        }

        analysis_id = db.save_analysis(
            user_id=user_id, text=req_body.text, verdict=final_verdict.value,
            confidence=initial_prediction['confidence'], full_response=response_data
        )
        
        response_data["analysis_id"] = analysis_id
        return FullAnalysisResponse(**response_data)
        
    except Exception as e:
        logger.error(f"❌ КРИТИЧЕСКАЯ ОШИБКА в /analyze: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Произошла внутренняя ошибка.")

# --- 6. ЭНДПОИНТЫ ПОЛЬЗОВАТЕЛЯ (СТАТУС, ГОЛОСОВАНИЕ, ИСТОРИЯ) ---

# --- ДОБАВЛЕН НОВЫЙ ЭНДПОИНТ ---
@app.get("/users/me/status", response_model=UserStatusResponse, tags=["User"])
async def read_users_me_status(request: Request, current_user: dict = Depends(get_current_user)):
    """
    Возвращает информацию о текущем пользователе, включая его лимиты запросов.
    """
    db: Database = request.app.state.db
    if not db:
        raise HTTPException(status_code=503, detail="База данных недоступна")

    user_id = current_user.get('id')
    if not user_id:
        raise HTTPException(status_code=400, detail="ID пользователя не найден в токене")

    # Предполагается, что у вас будет метод get_user_status в классе Database
    # Он должен возвращать словарь с ключами 'email' и 'requests_today'
    user_status = db.get_user_status(user_id)
    
    if not user_status:
        raise HTTPException(status_code=404, detail="Пользователь не найден в базе данных.")

    # Добавляем общий лимит в ответ из глобальной константы
    user_status['daily_limit'] = DAILY_REQUEST_LIMIT
    
    return user_status

@app.post("/vote", status_code=status.HTTP_200_OK, tags=["User"])
async def submit_vote(vote_req: VoteRequest, request: Request, current_user: dict = Depends(get_current_user)):
    db: Database = request.app.state.db
    if not db:
        raise HTTPException(status_code=503, detail="База данных недоступна")

    user_id = current_user.get('id')
    if not user_id:
        raise HTTPException(status_code=400, detail="ID пользователя не найден")

    if vote_req.vote not in [1, -1]:
        raise HTTPException(status_code=422, detail="Неверное значение для голоса. Допустимо 1 или -1.")

    success = db.save_vote(user_id=user_id, analysis_id=vote_req.analysis_id, vote=vote_req.vote)

    if not success:
        raise HTTPException(status_code=500, detail="Не удалось сохранить голос.")

    return {"message": "Спасибо за ваш отзыв!"}

@app.get("/history", response_model=List[dict], tags=["User"])
async def get_history(request: Request, current_user: dict = Depends(get_current_user)):
    db: Database = request.app.state.db
    if not db: raise HTTPException(status_code=503, detail="БД недоступна")
    user_id = current_user.get('id')
    if not user_id: raise HTTPException(status_code=400, detail="ID пользователя не найден")
    
    history = db.get_user_history(user_id=user_id)
    return [
        {
            "id": item["id"],
            "text": item["text"],
            "verdict": item["verdict"],
            "confidence": item["confidence"],
            "created_at": item["created_at"].isoformat(),
            "analysis_details": item["full_response"]
        }
        for item in history
    ]

