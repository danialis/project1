# backend/utils.py (ФИНАЛЬНАЯ ВЕРСИЯ)
import re
from typing import List, Dict, Set
from langdetect import detect, DetectorFactory
import logging
from datetime import datetime
import dateutil.parser as parser

DetectorFactory.seed = 0
logger = logging.getLogger(__name__)

# --- НОВЫЕ ФУНКЦИИ ПРОВЕРКИ ФАКТОВ ---

def extract_numbers(text: str) -> Set[int]:
    """Извлекает из текста все числа (включая года)."""
    numbers = set()
    # Находит числа, например "45", "1991"
    found_numbers = re.findall(r'\b\d+\b', text)
    for num_str in found_numbers:
        # Игнорируем слишком большие числа, которые не могут быть годами или датами
        if len(num_str) <= 4:
            numbers.add(int(num_str))
            
    # Ищем относительные даты, "XX лет назад"
    years_ago_match = re.search(r'(\d+)\s+лет\s+назад', text, re.IGNORECASE)
    if years_ago_match:
        try:
            years = int(years_ago_match.group(1))
            calculated_year = datetime.now().year - years
            numbers.add(calculated_year)
        except:
            pass # Игнорируем, если не получилось
            
    return numbers

def check_numerical_consistency(query_text: str, sources: List[Dict]) -> bool:
    """Проверяет, совпадают ли числа в запросе и в источниках."""
    query_numbers = extract_numbers(query_text)
    
    # Если в запросе нет чисел для проверки, считаем, что все в порядке
    if not query_numbers:
        return True

    for source in sources[:3]: # Проверяем топ-3 источника
        source_text = source.get("title", "") + " " + source.get("snippet", "")
        source_numbers = extract_numbers(source_text)
        
        # Если в источнике есть хоть одно число из запроса, считаем это совпадением
        if query_numbers.intersection(source_numbers):
            return True
            
    # Если мы прошли все источники и не нашли ни одного совпадения чисел
    return False

# --- СТАРЫЕ ФУНКЦИИ (С НЕБОЛЬШИМИ ИЗМЕНЕНИЯМИ) ---

def detect_language(text: str) -> str:
    # ... (код этой функции остается без изменений) ...
    try:
        kazakh_chars = re.findall(r'[әіңғүұқөһӘІҢҒҮҰҚӨҺ]', text)
        if len(kazakh_chars) > 3: return "kz"
        detected = detect(text)
        lang_map = {"en": "en", "ru": "ru", "kk": "kz", "uk": "ru", "be": "ru"}
        return lang_map.get(detected, "en")
    except:
        return "en"

def preprocess_text(text: str) -> str:
    # ... (код этой функции остается без изменений) ...
    try:
        text = re.sub(r'http\S+|www\S+', '', text)
        text = re.sub(r'\s+', ' ', text).strip()
        return text
    except:
        return text

def get_final_verdict(prediction: dict, sources: list, original_text: str) -> dict:
    # --- НОВЫЙ ШАГ: ПРОВЕРКА ЧИСЕЛ ---
    if sources and not check_numerical_consistency(original_text, sources):
        return {
            "classification": "fake", 
            "confidence": 0.95, 
            "explanation_key": "fake_fact_contradiction"
        }

    # --- Остальная логика без изменений ---
    # ... (весь остальной код этой функции) ...
    CONFIDENCE_THRESHOLD = 0.75
    strong_contradiction = next((s for s in sources[:3] if s.get("relevance", 0) < -0.6), None)
    if strong_contradiction:
        return {"classification": "fake", "confidence": 0.9 + abs(strong_contradiction["relevance"]) / 10, "explanation_key": "fake_contradicted"}

    strong_entailment = next((s for s in sources[:3] if s.get("relevance", 0) > 0.7), None)
    if strong_entailment:
         return {"classification": "real", "confidence": strong_entailment["relevance"], "explanation_key": "real_supported"}

    real_prob, fake_prob = prediction["real_prob"], prediction["fake_prob"]
    if real_prob > CONFIDENCE_THRESHOLD:
        return {"classification": "real", "confidence": real_prob, "explanation_key": "real_high_conf"}
    elif fake_prob > CONFIDENCE_THRESHOLD:
        return {"classification": "fake", "confidence": fake_prob, "explanation_key": "fake_high_conf"}
    else:
        classification = "real" if real_prob > fake_prob else "fake"
        confidence = max(real_prob, fake_prob)
        return {"classification": classification, "confidence": confidence, "explanation_key": "uncertain"}


def generate_explanation(verdict: dict, language: str) -> str:
    explanations = {
        "en": {
            "uncertain": "Low confidence classification...",
            "fake_contradicted": "Fake News Detected. The claim is directly contradicted by information found in reliable web sources.",
            "real_supported": "Verified Information. The claim is supported by findings from reliable web sources.",
            "fake_high_conf": "Likely Fake. The text shows stylistic patterns of misinformation...",
            "real_high_conf": "Likely Real. The text's style aligns with verified reports...",
            "fake_fact_contradiction": "Fake News Detected. Numerical data (like dates or numbers) in the claim does not match information from web sources."
        },
        "ru": {
            "uncertain": "Низкая уверенность в классификации...",
            "fake_contradicted": "Обнаружен фейк. Утверждение прямо противоречит информации из веб-источников.",
            "real_supported": "Информация подтверждена. Утверждение подкрепляется данными из веб-источников.",
            "fake_high_conf": "Вероятно, фейк. Текст демонстрирует признаки дезинформации...",
            "real_high_conf": "Вероятно, правда. Стиль текста соответствует проверенным сообщениям...",
            "fake_fact_contradiction": "Обнаружен фейк. Числовые данные (например, даты или количество) в утверждении не совпадают с информацией из веб-источников."
        },
        # ... (добавьте казахские переводы)
    }
    lang_explanations = explanations.get(language, explanations["en"])
    return lang_explanations.get(verdict["explanation_key"], lang_explanations["uncertain"])