# -*- coding: utf-8 -*-
"""Базовые интерфейсы PDF Converter."""
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from pathlib import Path


class IImageConverter(ABC):
    """Интерфейс конвертера PDF в изображения."""
    
    @abstractmethod
    def convert(self, pdf_path: Path, start_page: int = 1, 
                end_page: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Конвертирует PDF в изображения.
        
        Args:
            pdf_path: Путь к PDF файлу
            start_page: Начальная страница (1-based)
            end_page: Конечная страница (None = до конца)
            
        Returns:
            Список словарей с информацией о страницах и частях изображений
        """
        pass
    
    @abstractmethod
    def cleanup(self):
        """Очищает временные ресурсы."""
        pass


class IOCREngine(ABC):
    """Интерфейс OCR движка."""
    
    @abstractmethod
    def extract_text(self, image_path: Path) -> str:
        """
        Извлекает текст из изображения.
        
        Args:
            image_path: Путь к изображению
            
        Returns:
            Распознанный текст
        """
        pass
    
    @abstractmethod
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """
        Извлекает текст из нескольких изображений.
        
        Args:
            image_paths: Список путей к изображениям
            
        Returns:
            Список распознанных текстов
        """
        pass
    
    @abstractmethod
    def supports_batch(self) -> bool:
        """
        Поддерживает ли движок пакетную обработку.
        
        Returns:
            True если поддерживает
        """
        pass


class ITextProcessor(ABC):
    """Интерфейс процессора текста (постобработка)."""
    
    @abstractmethod
    def process(self, text: str, context: Optional[Dict] = None) -> str:
        """
        Обрабатывает текст (исправление OCR, форматирование).
        
        Args:
            text: Исходный текст
            context: Дополнительный контекст
            
        Returns:
            Обработанный текст
        """
        pass
    
    @abstractmethod
    def process_batch(self, texts: List[str], 
                     context: Optional[Dict] = None) -> List[str]:
        """
        Обрабатывает несколько текстов.
        
        Args:
            texts: Список текстов
            context: Дополнительный контекст
            
        Returns:
            Список обработанных текстов
        """
        pass


class ITranslator(ABC):
    """Интерфейс переводчика."""
    
    @abstractmethod
    def translate(self, text: str, target_lang: str) -> str:
        """
        Переводит текст.
        
        Args:
            text: Исходный текст
            target_lang: Целевой язык
            
        Returns:
            Переведенный текст
        """
        pass
    
    @abstractmethod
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
        pass


class IOutputFormatter(ABC):
    """Интерфейс форматера вывода."""
    
    @abstractmethod
    def save(self, text: str, output_path: Path, 
            format_type: str = 'md') -> Path:
        """
        Сохраняет текст в указанном формате.
        
        Args:
            text: Текст для сохранения
            output_path: Путь для сохранения (без расширения)
            format_type: Тип формата ('md', 'docx', 'txt', 'pdf')
            
        Returns:
            Путь к сохраненному файлу
        """
        pass
    
    @abstractmethod
    def supports_format(self, format_type: str) -> bool:
        """
        Проверяет поддержку формата.
        
        Args:
            format_type: Тип формата
            
        Returns:
            True если формат поддерживается
        """
        pass