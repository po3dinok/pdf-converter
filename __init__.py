# -*- coding: utf-8 -*-
"""PDF Converter - Конвертер PDF в различные форматы с OCR и переводом."""
__version__ = "1.0.0"

from .config import ConverterConfig, DEFAULT_CONFIG
from .pipeline import PDFConverterPipeline, temporary_pipeline
from .exceptions import (
    ConverterError,
    PDFConversionError,
    OCRError,
    APIServiceError,
    TranslationError,
    PostProcessingError,
    OutputFormatError
)

__all__ = [
    # Основные классы
    'PDFConverterPipeline',
    'ConverterConfig',
    
    # Утилиты
    'temporary_pipeline',
    
    # Исключения
    'ConverterError',
    'PDFConversionError',
    'OCRError',
    'APIServiceError',
    'TranslationError',
    'PostProcessingError',
    'OutputFormatError',
    
    # Константы
    'DEFAULT_CONFIG',
]