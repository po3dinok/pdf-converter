# -*- coding: utf-8 -*-
"""EasyOCR движок как fallback для проблемных страниц."""
import os
from pathlib import Path
from typing import List

import easyocr

from ..interfaces.base import IOCREngine
from ..exceptions import OCRError
from ..utils.logging import logger, LogContext


class EasyOCREngine(IOCREngine):
    """OCR движок на основе EasyOCR (без нейросетей, для fallback)."""
    
    def __init__(self, languages: List[str] = ['de', 'en']):
        """
        Инициализирует EasyOCR движок.
        
        Args:
            languages: Список языков для распознавания
        """
        self.languages = languages
        self._reader = None
        logger.debug(f"Инициализирован EasyOCR движок: languages={languages}")
    
    def _get_reader(self):
        """Ленивая инициализация reader."""
        if self._reader is None:
            logger.info(f"Инициализация EasyOCR reader для языков: {self.languages}")
            self._reader = easyocr.Reader(self.languages, gpu=True, verbose=False)
        return self._reader
    
    def extract_text(self, image_path: Path) -> str:
        """
        Извлекает текст из изображения.
        
        Args:
            image_path: Путь к изображению
            
        Returns:
            Распознанный текст
        """
        with LogContext(logger, "easyocr_extract_text", image_path=str(image_path)):
            
            if not image_path.exists():
                raise OCRError(f"Изображение не найдено: {image_path}")
            
            try:
                reader = self._get_reader()
                
                # Читаем текст с изображения
                results = reader.readtext(str(image_path))
                
                # Собираем текст
                text_lines = []
                for bbox, text, confidence in results:
                    if text.strip():
                        text_lines.append(text.strip())
                
                full_text = '\n'.join(text_lines)
                logger.debug(f"EasyOCR распознано: {len(full_text)} символов")
                
                return full_text
                
            except Exception as e:
                logger.error(f"Ошибка EasyOCR: {e}")
                raise OCRError(f"Не удалось распознать текст: {str(e)}")
    
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """
        Извлекает текст из нескольких изображений.
        
        Args:
            image_paths: Список путей к изображениям
            
        Returns:
            Список распознанных текстов
        """
        results = []
        total = len(image_paths)
        
        for idx, image_path in enumerate(image_paths, 1):
            try:
                logger.info(f"Обработка изображения {idx}/{total}: {image_path.name}")
                text = self.extract_text(image_path)
                results.append(text)
            except Exception as e:
                logger.error(f"Ошибка EasyOCR для {image_path}: {e}")
                results.append("")
        
        return results
    
    def supports_batch(self) -> bool:
        """EasyOCR поддерживает пакетную обработку."""
        return True
