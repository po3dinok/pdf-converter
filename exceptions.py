# -*- coding: utf-8 -*-
"""Исключения для PDF Converter."""
from typing import Optional


class ConverterError(Exception):
    """Базовое исключение для конвертера."""
    
    def __init__(self, message: str, details: Optional[dict] = None):
        super().__init__(message)
        self.details = details if details is not None else {}


class PDFConversionError(ConverterError):
    """Ошибка конвертации PDF в изображения."""
    pass


class OCRError(ConverterError):
    """Ошибка OCR распознавания."""
    pass


class LoopDetectedError(OCRError):
    """Обнаружено зацикливание в генерации текста."""
    pass


class GGMLAssertError(OCRError):
    """Ошибка GGML_ASSERT в модели Ollama."""
    
    def __init__(self, message: str, partial_text: str = "", details: Optional[dict] = None):
        super().__init__(message, details)
        self.partial_text = partial_text


class APIServiceError(ConverterError):
    """Ошибка API сервиса (DeepSeek, Ollama)."""
    pass


class TranslationError(APIServiceError):
    """Ошибка перевода."""
    pass


class PostProcessingError(APIServiceError):
    """Ошибка постобработки."""
    pass


class OutputFormatError(ConverterError):
    """Ошибка формата вывода."""
    pass


class ConfigurationError(ConverterError):
    """Ошибка конфигурации."""
    pass


class CacheError(ConverterError):
    """Ошибка кэширования."""
    pass


class ResourceCleanupError(ConverterError):
    """Ошибка очистки ресурсов."""
    pass