# -*- coding: utf-8 -*-
"""Клиент для работы с API (DeepSeek, Ollama)."""
import json
import sys
import time
from typing import Dict, Any, Iterator, Optional

import requests

from ..exceptions import APIServiceError
from ..utils.logging import logger
from ..config import STREAM_TIMEOUT


def stream_request(url: str, headers: Dict[str, str], data: Dict[str, Any]) -> Iterator[str]:
    """
    Отправляет запрос с стримингом и возвращает чанки.
    
    Args:
        url: URL API
        headers: HTTP заголовки
        data: Данные запроса
        
    Yields:
        Текстовые чанки
        
    Raises:
        APIServiceError: При ошибке API
    """
    try:
        resp = requests.post(url, headers=headers, json=data, stream=True, timeout=600)
        resp.raise_for_status()
        
        for line in resp.iter_lines():
            if line:
                line_text = line.decode('utf-8')
                if line_text.startswith('data: '):
                    data_str = line_text[6:]
                    if data_str == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data_str)
                        if 'choices' in chunk and chunk['choices']:
                            delta = chunk['choices'][0].get('delta', {})
                            if 'content' in delta:
                                yield delta['content']
                    except json.JSONDecodeError:
                        logger.warning(f"Невалидный JSON чанк: {data_str[:100]}")
                    except Exception as e:
                        logger.warning(f"Ошибка обработки чанка: {e}")
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка запроса к API: {e}")
        raise APIServiceError(f"Ошибка запроса к API: {e}")
    except Exception as e:
        logger.error(f"Неожиданная ошибка стриминга: {e}")
        raise APIServiceError(f"Неожиданная ошибка стриминга: {e}")


class DeepSeekClient:
    """Клиент для DeepSeek API."""
    
    def __init__(self, api_key: Optional[str] = None, stream_output: bool = True):
        """
        Инициализирует клиент.
        
        Args:
            api_key: API ключ DeepSeek (если None, берется из окружения)
            stream_output: Выводить текст по мере генерации
        """
        from ..config import DEEPSEEK_API_KEY
        self.api_key = api_key or DEEPSEEK_API_KEY
        self.stream_output = stream_output
        self.base_url = "https://api.deepseek.com/v1/chat/completions"
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        if not self.api_key:
            logger.warning("API ключ DeepSeek не установлен")
    
    def postprocess_text(self, text: str) -> str:
        """
        Постобработка текста через DeepSeek API.
        
        Args:
            text: Исходный текст
            
        Returns:
            Обработанный текст
            
        Raises:
            APIServiceError: При ошибке API
        """
        if not text.strip():
            return ""
        
        prompt = f"""Исправь OCR ошибки и улучши markdown форматирование текста ниже.

ПРАВИЛА:
1. Заголовки - через # (## ###). Названия статей - # (главный заголовок)
2. Исправь опечатки, грамматику
3. Формулы и символы: $...$ для inline, $$...$$ для block
4. Используй **жирный** и *курсив* для ключевых слов и акцентов (ситуативно)
5. Сохрани все числа, формулы, технические термины
6. Удали номера страниц, колонтитулы
7. НЕ меняй смысл, НЕ добавляй контент
8. ВЫХОД: plain text с markdown, НЕ в ```markdown блоке
9. Повторяющийся текст - удали дубликаты

Изображения и таблицы:
- Сохрани положение в тексте
- Подписи: > **Рисунок X:** Название
- Таблицы: markdown (| и ---)

Текст:
{text}

Результат:"""
        
        messages = [
            {"role": "system", "content": "Ты исправляешь ошибки OCR в текстах, сохраняя всё содержание без изменений."},
            {"role": "user", "content": prompt}
        ]
        
        data = {
            "model": "deepseek-chat",
            "messages": messages,
            "temperature": 0.1,
            "stream": True,
            "max_tokens": 8192
        }
        
        return self._stream_request(data)
    
    def postprocess_text_with_context(self, text: str, previous_chunk: str, chunk_index: int, total_chunks: int) -> str:
        """
        Постобработка текста через DeepSeek API с контекстом предыдущего чанка.
        
        Args:
            text: Исходный текст текущего чанка
            previous_chunk: Предыдущий обработанный чанк (для согласованности стиля)
            chunk_index: Номер текущего чанка
            total_chunks: Общее количество чанков
            
        Returns:
            Обработанный текст
        """
        if not text.strip():
            return ""
        
        prompt = f"""Исправь OCR ошибки и улучши markdown форматирование текста ниже.

ПРАВИЛА:
1. Заголовки - через # (## ###). Названия статей - # (главный заголовок)
2. Исправь опечатки, грамматику
3. Формулы и символы: $...$ для inline, $$...$$ для block
4. Используй **жирный** и *курсив* для ключевых слов и акцентов (ситуативно)
5. Сохрани все числа, формулы, технические термины
6. Удали номера страниц, колонтитулы
7. НЕ меняй смысл, НЕ добавляй контент
8. ВЫХОД: plain text с markdown, НЕ в ```markdown блоке
9. Повторяющийся текст - удали дубликаты

Изображения и таблицы:
- Сохрани положение в тексте
- Подписи: > **Рисунок X:** Название
- Таблицы: markdown (| и ---)

Текст:
{text}

Результат:"""
        
        messages = [
            {"role": "system", "content": "Ты исправляешь ошибки OCR в текстах, сохраняя всё содержание без изменений и согласованный стиль форматирования между чанками."},
            {"role": "user", "content": prompt}
        ]
        
        data = {
            "model": "deepseek-chat",
            "messages": messages,
            "temperature": 0.1,
            "stream": True,
            "max_tokens": 8192
        }
        
        return self._stream_request(data)
    
    def translate_text(self, text: str, target_lang: str = "Russian") -> str:
        """
        Переводит текст через DeepSeek API (язык определяется автоматически).
        
        Args:
            text: Исходный текст
            target_lang: Целевой язык
            
        Returns:
            Переведенный текст
            
        Raises:
            APIServiceError: При ошибке API
        """
        if not text.strip():
            return ""
        
        prompt = f"""Переведи текст на {target_lang}, сохранив всё форматирование и смысл. Переведи ВЕСЬ текст полностью, НЕ сокращай, НЕ опускай информацию, НЕ добавляй комментарии.

Текст:
{text}

Перевод:"""
        
        messages = [
            {"role": "system", "content": "Ты профессиональный переводчик технической литературы."},
            {"role": "user", "content": prompt}
        ]
        
        data = {
            "model": "deepseek-chat",
            "messages": messages,
            "temperature": 0.2,
            "stream": True,
            "max_tokens": 8192
        }
        
        return self._stream_request(data)
    
    def _stream_request(self, data: Dict[str, Any], max_retries: int = 3) -> str:
        """Выполняет стриминговый запрос и собирает результат с повторными попытками."""
        last_exception = None
        
        for attempt in range(max_retries):
            result = ""
            start_time = time.time()
            
            try:
                logger.debug(f"Попытка API запроса {attempt + 1}/{max_retries}")
                for chunk in stream_request(self.base_url, self.headers, data):
                    # Логируем прогресс (можно отключить в production)
                    logger.debug(f"Получен чанк: {len(chunk)} символов")
                    if self.stream_output:
                        sys.stdout.write(chunk)
                        sys.stdout.flush()
                    result += chunk
                    
                    # Проверяем таймаут
                    if time.time() - start_time > STREAM_TIMEOUT:
                        logger.warning(f"Превышен таймаут стриминга: {STREAM_TIMEOUT}с")
                        break
                
                # Проверяем, что ответ не пустой и не обрезан (базовая проверка)
                if not result.strip():
                    logger.warning(f"Пустой ответ от API (попытка {attempt + 1})")
                    continue
                    
                # Проверяем, что ответ не слишком короткий относительно ожидаемого
                # (грубая проверка: если ответ < 10% от исходного текста, возможно обрыв)
                if 'messages' in data and len(data['messages']) > 0:
                    user_content = data['messages'][-1]['content']
                    input_length = len(user_content)
                    if input_length > 1000 and len(result) < input_length * 0.1:
                        logger.warning(f"Ответ слишком короткий ({len(result)} символов vs входных {input_length}), возможен обрыв")
                        continue
                
                logger.debug(f"Завершен стриминговый запрос: {len(result)} символов (попытка {attempt + 1})")
                return result
                
            except APIServiceError as e:
                last_exception = e
                logger.warning(f"Ошибка API (попытка {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    wait_time = 2 ** attempt  # экспоненциальная задержка
                    logger.info(f"Ждем {wait_time} секунд перед повторной попыткой...")
                    time.sleep(wait_time)
                continue
            except Exception as e:
                last_exception = e
                logger.error(f"Неожиданная ошибка (попытка {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)
                continue
        
        # Если все попытки не удались
        error_msg = f"Все {max_retries} попытки API запроса не удались"
        if last_exception:
            error_msg += f": {last_exception}"
        logger.error(error_msg)
        raise APIServiceError(
            error_msg,
            details={'api_url': self.base_url, 'max_retries': max_retries, 'last_error': str(last_exception)}
        )


# Глобальный экземпляр клиента
_default_client: Optional[DeepSeekClient] = None

def get_deepseek_client(api_key: Optional[str] = None) -> DeepSeekClient:
    """
    Возвращает экземпляр клиента DeepSeek.
    
    Args:
        api_key: API ключ (если None, используется существующий)
        
    Returns:
        Экземпляр DeepSeekClient
    """
    global _default_client
    
    if api_key is not None:
        # Создаем новый клиент с указанным ключом
        return DeepSeekClient(api_key)
    
    if _default_client is None:
        _default_client = DeepSeekClient()
    
    return _default_client