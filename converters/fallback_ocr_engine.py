# -*- coding: utf-8 -*-
"""Fallback OCR движок - использует EasyOCR при ошибках GLM."""
from pathlib import Path
from typing import List

from ..interfaces.base import IOCREngine
from ..exceptions import OCRError
from ..utils.logging import logger
from .easyocr_engine import EasyOCREngine


class FallbackOCREngine(IOCREngine):
    """
    OCR движок с fallback на EasyOCR при ошибках GLM.
    Сначала пытается использовать основной движок, при GGML_ASSERT - EasyOCR.
    """
    
    def __init__(self, primary_engine: IOCREngine, fallback_engine: EasyOCREngine):
        """
        Инициализирует fallback движок.
        
        Args:
            primary_engine: Основной OCR движок (Ollama)
            fallback_engine: Fallback движок (EasyOCR)
        """
        self.primary_engine = primary_engine
        self.fallback_engine = fallback_engine
        logger.debug("Инициализирован FallbackOCREngine (Ollama -> EasyOCR)")
    
    def extract_text(self, image_path: Path) -> str:
        """
        Извлекает текст из изображения.
        Сначала пробует основной движок, при GGML_ASSERT использует fallback.
        
        Args:
            image_path: Путь к изображению
            
        Returns:
            Распознанный текст
        """
        # Пробуем основной движок
        try:
            text = self.primary_engine.extract_text(image_path)
            if text and text.strip():
                logger.debug(f"Основной OCR успешно обработал: {len(text)} символов")
                return text
        except Exception as e:
            error_msg = str(e)
            if "GGML_ASSERT" in error_msg or "an error was encountered while running the model" in error_msg:
                logger.warning(f"GGML_ASSERT ошибка в основном OCR, используем EasyOCR fallback")
            else:
                logger.warning(f"Ошибка основного OCR: {e}, пробуем fallback")
        
        # Fallback на EasyOCR
        logger.info(f"Используем EasyOCR fallback для: {image_path.name}")
        try:
            text = self.fallback_engine.extract_text(image_path)
            logger.debug(f"EasyOCR fallback обработал: {len(text)} символов")
            return text
        except Exception as e:
            logger.error(f"Ошибка EasyOCR fallback: {e}")
            return ""
    
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """Извлекает текст из нескольких изображений."""
        results = []
        
        for image_path in image_paths:
            try:
                text = self.extract_text(image_path)
                results.append(text)
            except Exception as e:
                logger.error(f"Ошибка для {image_path}: {e}")
                results.append("")
        
        return results
    
    def supports_batch(self) -> bool:
        """Наследует поддержку пакетной обработки."""
        return self.primary_engine.supports_batch()
