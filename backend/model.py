# backend/model.py (ФИНАЛЬНАЯ ВЕРСИЯ С ПОДДЕРЖКОЙ НЕСКОЛЬКИХ МОДЕЛЕЙ)

import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from typing import Dict, List
import logging
import os

logger = logging.getLogger(__name__)

class FakeNewsDetector:
    """
    Класс-менеджер для управления моделями.
    Загружает все доступные языковые модели-"специалисты"
    и выбирает нужную в зависимости от языка текста.
    """
    def __init__(self, device: str = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        logger.info(f"Используется устройство: {self.device}")

        self.classifier_models = {}
        self.classifier_tokenizers = {}
        models_base_path = "backend/models"

        # --- ШАГ 1: АВТОМАТИЧЕСКАЯ ЗАГРУЗКА ВСЕХ МОДЕЛЕЙ-"СПЕЦИАЛИСТОВ" ---
        # Код сканирует папку /models и загружает все модели, которые находит.
        # Например, truthlens_en_model, truthlens_ru_model и т.д.
        try:
            for model_dir in os.listdir(models_base_path):
                model_path = os.path.join(models_base_path, model_dir)
                if os.path.isdir(model_path) and "config.json" in os.listdir(model_path):
                    # Извлекаем код языка из имени папки (например, 'en' из 'truthlens_en_model')
                    lang_code = model_dir.split('_')[1]
                    logger.info(f"Найдена модель для языка '{lang_code}'. Загрузка из: {model_path}")
                    
                    tokenizer = AutoTokenizer.from_pretrained(model_path)
                    model = AutoModelForSequenceClassification.from_pretrained(model_path)
                    model.to(self.device)
                    model.eval() # Переводим модель в режим оценки (важно для производительности)

                    self.classifier_models[lang_code] = model
                    self.classifier_tokenizers[lang_code] = tokenizer
                    logger.info(f"✅ Модель для языка '{lang_code}' успешно загружена.")

            if not self.classifier_models:
                logger.warning("Не найдено ни одной обученной модели в 'backend/models/'. Анализ будет неточным.")

            # --- ШАГ 2: ЗАГРУЗКА NLI МОДЕЛИ ДЛЯ РАНЖИРОВАНИЯ ИСТОЧНИКОВ ---
            nli_model_name = "joeddav/xlm-roberta-large-xnli"
            logger.info(f"Загрузка NLI модели: {nli_model_name}")
            self.nli_tokenizer = AutoTokenizer.from_pretrained(nli_model_name)
            self.nli_model = AutoModelForSequenceClassification.from_pretrained(nli_model_name)
            self.nli_model.to(self.device)
            self.nli_model.eval()
            logger.info("✅ NLI модель успешно загружена.")

        except Exception as e:
            logger.error(f"❌ Критическая ошибка при загрузке моделей: {e}", exc_info=True)
            raise

    def predict(self, text: str, language: str) -> Dict:
        """
        Предсказывает класс текста, используя модель для конкретного языка.
        """
        # --- ШАГ 3: ВЫБОР НУЖНОГО "СПЕЦИАЛИСТА" ---
        model = self.classifier_models.get(language)
        tokenizer = self.classifier_tokenizers.get(language)

        if not model or not tokenizer:
            logger.warning(f"Модель для языка '{language}' не найдена. Невозможно выполнить точный анализ.")
            # Возвращаем нейтральный результат, если нет нужной модели
            return {"classification": "uncertain", "confidence": 0.5}

        try:
            inputs = tokenizer(text, return_tensors="pt", truncation=True, padding=True, max_length=512)
            inputs = {k: v.to(self.device) for k, v in inputs.items()}

            with torch.no_grad():
                outputs = model(**inputs)
                probabilities = torch.softmax(outputs.logits, dim=-1)[0]
            
            # Предполагаем, что 0 = REAL, 1 = FAKE (стандарт для Hugging Face)
            # Убедитесь, что ваш config.json в папке с моделью содержит id2label
            fake_prob = probabilities[1].item() 
            
            return {
                "classification": "fake" if fake_prob > 0.5 else "real",
                "confidence": fake_prob if fake_prob > 0.5 else 1 - fake_prob,
            }
        except Exception as e:
            logger.error(f"Ошибка предсказания для языка '{language}': {e}", exc_info=True)
            # Возвращаем ошибку, чтобы главный `app.py` мог ее обработать
            raise

    # Функция rank_sources_nli остается без изменений
    def rank_sources_nli(self, query_text: str, search_results: List[Dict]) -> List[Dict]:
        """Ранжирует источники с помощью NLI модели."""
        if not search_results:
            return []
        
        ranked_results = []
        # ... (код этой функции остается таким же, как в предыдущей версии)
        for result in search_results:
            snippet = result.get("snippet", "")
            if len(snippet) < 15: continue

            premise, hypothesis = snippet, query_text
            
            try:
                inputs = self.nli_tokenizer(premise, hypothesis, return_tensors="pt", truncation=True, max_length=256).to(self.device)
                
                with torch.no_grad():
                    outputs = self.nli_model(**inputs)
                    probabilities = torch.softmax(outputs.logits, dim=-1)[0]
                
                entailment_score = self.nli_model.config.label2id.get('entailment', 2)
                contradiction_score = self.nli_model.config.label2id.get('contradiction', 0)

                relevance = probabilities[entailment_score].item() - probabilities[contradiction_score].item()
                
                result_copy = result.copy()
                result_copy["relevance"] = relevance
                ranked_results.append(result_copy)
            except Exception:
                continue
        
        ranked_results.sort(key=lambda x: x["relevance"], reverse=True)
        return ranked_results