# -*- coding: utf-8 -*-
"""Переводчик текста."""
from typing import List, Optional, Dict, Any

from ..interfaces.base import ITranslator
from ..exceptions import TranslationError
from ..utils.logging import logger, LogContext
from ..utils.api_client import DeepSeekClient, get_deepseek_client
from ..config import CHUNK_MAX_TOKENS
from .text_processor import split_text_into_chunks


class DeepSeekTranslator(ITranslator):
    """Переводчик на основе DeepSeek API."""
    
    def __init__(self, api_key: Optional[str] = None, stream_output: bool = True):
        """
        Инициализирует переводчик.
        
        Args:
            api_key: API ключ DeepSeek
            stream_output: Выводить текст по мере генерации
        """
        self.client = DeepSeekClient(api_key, stream_output)
        logger.debug(f"Инициализирован DeepSeekTranslator (stream_output={stream_output})")
    
    def translate(self, text: str, target_lang: str) -> str:
        """
        Переводит текст.
        
        Args:
            text: Исходный текст
            target_lang: Целевой язык
            
        Returns:
            Переведенный текст
            
        Raises:
            TranslationError: При ошибке перевода
        """
        if not text.strip():
            return ""
        
        with LogContext(logger, "deepseek_translate", 
                       target_lang=target_lang,
                       text_length=len(text)):
            
            try:
                translated = self.client.translate_text(text, target_lang)
                if translated.strip():
                    return translated.strip()
                else:
                    logger.warning("Пустой результат перевода, возвращаю оригинал")
                    return text
            except Exception as e:
                logger.error(f"Ошибка DeepSeek API при переводе: {e}")
                raise TranslationError(
                    f"Ошибка перевода через DeepSeek: {str(e)}",
                    details={
                        'target_lang': target_lang,
                        'text_length': len(text),
                        'error': str(e)
                    }
                )
    
    def translate_batch(self, texts: List[str], 
                        target_lang: str) -> List[str]:
        """
        Переводит несколько текстов.
        
        Args:
            texts: Список текстов
            target_lang: Целевой язык
            
        Returns:
            Список переведенных текстов
        """
        results = []
        
        with LogContext(logger, "deepseek_translate_batch",
                       target_lang=target_lang,
                       total=len(texts)):
            
            for idx, text in enumerate(texts, 1):
                try:
                    logger.info(f"Перевод чанка {idx}/{len(texts)}")
                    translated = self.translate(text, target_lang)
                    results.append(translated)
                except Exception as e:
                    logger.error(f"Ошибка перевода чанка {idx}: {e}")
                    results.append(text)  # Возвращаем оригинал при ошибке
        
        return results


class ChunkedTranslator(ITranslator):
    """
    Переводчик с разбивкой на чанки.
    Полезен для больших текстов, которые превышают лимиты API.
    """
    
    def __init__(self, translator: ITranslator, 
                 chunk_size_tokens: int = CHUNK_MAX_TOKENS,
                 chunk_separator: Optional[str] = None):
        """
        Инициализирует чанкованный переводчик.
        
        Args:
            translator: Базовый переводчик
            chunk_size_tokens: Размер чанка в токенах
            chunk_separator: Пользовательский разделитель для разбиения текста
        """
        self.translator = translator
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_separator = chunk_separator
        logger.debug(f"Инициализирован ChunkedTranslator (chunk_size={chunk_size_tokens}, separator={chunk_separator})")
    
    def _split_text(self, text: str) -> List[str]:
        """Разделяет текст на чанки."""
        return split_text_into_chunks(
            text, 
            max_tokens=self.chunk_size_tokens, 
            separator=self.chunk_separator
        )
    
    def translate(self, text: str, target_lang: str) -> str:
        """
        Переводит текст с разбивкой на чанки.
        
        Args:
            text: Исходный текст
            target_lang: Целевой язык
            
        Returns:
            Переведенный текст
        """
        if not text.strip():
            return ""
        
        chunks = self._split_text(text)
        logger.info(f"Текст разбит на {len(chunks)} чанков для перевода")
        
        if len(chunks) == 1:
            return self.translator.translate(text, target_lang)
        
        translated_chunks = []
        for idx, chunk in enumerate(chunks, 1):
            try:
                logger.info(f"Перевод чанка {idx}/{len(chunks)}")
                translated = self.translator.translate(chunk, target_lang)
                translated_chunks.append(translated)
            except Exception as e:
                logger.error(f"Ошибка перевода чанка {idx}: {e}")
                translated_chunks.append(chunk)
        
        result = '\n\n'.join(translated_chunks)
        logger.debug(f"Перевод завершен: {len(result)} символов")
        return result
    
    def translate_batch(self, texts: List[str], 
                        target_lang: str) -> List[str]:
        """
        Переводит несколько текстов.
        
        Args:
            texts: Список текстов
            target_lang: Целевой язык
            
        Returns:
            Список переведенных текстов
        """
        results = []
        
        for idx, text in enumerate(texts, 1):
            try:
                logger.info(f"Перевод текста {idx}/{len(texts)}")
                translated = self.translate(text, target_lang)
                results.append(translated)
            except Exception as e:
                logger.error(f"Ошибка перевода текста {idx}: {e}")
                results.append(text)
        
        return results