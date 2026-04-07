# -*- coding: utf-8 -*-
"""Логирование для PDF Converter."""
import logging
import os
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

# Проверяем поддержку цветов
def supports_color():
    """Проверяет, поддерживает ли терминал цвета."""
    # Проверяем наличие colorama
    try:
        import colorama
        colorama.init()
        return True
    except ImportError:
        pass
    
    # Проверяем платформу
    if os.name == 'nt':  # Windows
        # Windows 10+ поддерживает ANSI
        return os.environ.get('ANSICON') is not None or \
               os.environ.get('WT_SESSION') is not None or \
               'ON' in os.environ.get('ConEmuANSI', '')
    
    # Unix-подобные системы обычно поддерживают цвета
    return sys.stdout.isatty()


# ANSI цветовые коды (используются только если цвета поддерживаются)
COLORS = {
    'DEBUG': '\033[36m',      # Cyan
    'INFO': '\033[32m',       # Green
    'WARNING': '\033[33m',    # Yellow
    'ERROR': '\033[31m',      # Red
    'CRITICAL': '\033[41m',   # Red background
    'RESET': '\033[0m',       # Reset,
}


class ColorFormatter(logging.Formatter):
    """Форматтер с цветным выводом."""
    
    def format(self, record):
        # Сохраняем оригинальный уровень
        levelname = record.levelname
        if levelname in COLORS:
            # Добавляем цвет к уровню
            record.levelname = f"{COLORS[levelname]}{levelname}{COLORS['RESET']}"
        
        # Форматируем сообщение
        result = super().format(record)
        
        # Восстанавливаем оригинальный уровень (для файлового лога)
        record.levelname = levelname
        
        return result


class TqdmStreamHandler(logging.StreamHandler):
    """StreamHandler совместимый с tqdm."""
    
    def emit(self, record):
        try:
            msg = self.format(record)
            # Используем tqdm.write если доступен
            try:
                from tqdm import tqdm
                tqdm.write(msg, file=self.stream)
            except ImportError:
                self.stream.write(msg + self.terminator)
            self.flush()
        except Exception:
            self.handleError(record)


def setup_logging(
    level: int = logging.INFO,
    log_file: Optional[Path] = None,
    max_bytes: int = 10 * 1024 * 1024,  # 10 MB
    backup_count: int = 5,
    use_colors: bool = True,
    simple_format: bool = False
) -> logging.Logger:
    """
    Настраивает логирование для приложения.
    
    Args:
        level: Уровень логирования
        log_file: Путь к файлу лога (None = только консоль)
        max_bytes: Максимальный размер файла лога
        backup_count: Количество бэкапов
        use_colors: Использовать цветной вывод
        simple_format: Использовать упрощенный формат (без времени)
        
    Returns:
        Настроенный логгер
    """
    logger = logging.getLogger('pdf_converter')
    logger.setLevel(level)
    
    # Удаляем существующие handlers чтобы избежать дублирования
    logger.handlers.clear()
    
    # Форматтер для консоли
    if simple_format:
        console_format = '%(levelname)s - %(message)s'
    else:
        console_format = '%(asctime)s - %(levelname)s - %(message)s'
    
    console_formatter = ColorFormatter(
        console_format,
        datefmt='%H:%M:%S'
    ) if use_colors else logging.Formatter(
        console_format,
        datefmt='%H:%M:%S'
    )
    
    # Форматтер для файла (всегда полный)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Консольный handler (совместимый с tqdm)
    console_handler = TqdmStreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    # Файловый handler (если указан файл)
    if log_file:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(logging.DEBUG)  # В файл пишем всё
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
    
    return logger


def get_logger(name: str = 'pdf_converter') -> logging.Logger:
    """
    Получает логгер по имени.
    
    Args:
        name: Имя логгера
        
    Returns:
        Логгер
    """
    return logging.getLogger(name)


# Логгер по умолчанию
logger = get_logger()


class LogContext:
    """Контекстный менеджер для логирования операций."""
    
    def __init__(self, logger: logging.Logger, operation: str, **kwargs):
        self.logger = logger
        self.operation = operation
        self.kwargs = kwargs
        self.start_time = None
    
    def __enter__(self):
        self.start_time = time.time()
        self.logger.info(f"Начало операции: {self.operation}", extra=self.kwargs)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time if self.start_time else 0
        if exc_type:
            self.logger.error(
                f"Ошибка операции: {self.operation} (время: {duration:.2f}с)",
                exc_info=True,
                extra=self.kwargs
            )
        else:
            self.logger.info(
                f"Завершено: {self.operation} (время: {duration:.2f}с)",
                extra=self.kwargs
            )