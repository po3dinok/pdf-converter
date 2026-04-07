# -*- coding: utf-8 -*-
"""Форматер вывода (Markdown, Word, PDF, TXT)."""
import subprocess
import time
from pathlib import Path
from typing import Optional

from ..interfaces.base import IOutputFormatter
from ..exceptions import OutputFormatError
from ..utils.logging import logger, LogContext
from ..config import PANDOC_PATH


class PandocOutputFormatter(IOutputFormatter):
    """Форматер вывода на основе Pandoc."""
    
    def __init__(self, pandoc_path: Optional[str] = None):
        """
        Инициализирует форматер.
        
        Args:
            pandoc_path: Путь к pandoc (если None, используется из конфига)
        """
        self.pandoc_path = pandoc_path or PANDOC_PATH
        self._verify_pandoc()
        logger.debug(f"Инициализирован PandocOutputFormatter: pandoc={self.pandoc_path}")
    
    def _verify_pandoc(self):
        """Проверяет доступность pandoc."""
        try:
            result = subprocess.run(
                [self.pandoc_path, "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                logger.info(f"Pandoc найден: {result.stdout.splitlines()[0]}")
            else:
                logger.warning(f"Pandoc не работает: {result.stderr}")
        except Exception as e:
            logger.warning(f"Не удалось проверить pandoc: {e}")
    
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
            
        Raises:
            OutputFormatError: При ошибке сохранения
        """
        with LogContext(logger, "save_output", 
                       format_type=format_type, output_path=str(output_path)):
            
            if not text.strip():
                raise OutputFormatError("Пустой текст для сохранения")
            
            # Добавляем расширение если нужно
            if not any(output_path.name.endswith(ext) for ext in ['.md', '.docx', '.txt', '.pdf']):
                output_path = output_path.with_suffix(f'.{format_type}')
            
            # Сохраняем Markdown как основу
            md_path = output_path.with_suffix('.md')
            self._save_markdown(text, md_path)
            
            # Конвертируем в нужный формат
            if format_type == 'md':
                logger.info(f"Сохранен Markdown: {md_path}")
                return md_path
            elif format_type == 'txt':
                txt_path = output_path.with_suffix('.txt')
                self._save_text(text, txt_path)
                return txt_path
            elif format_type == 'docx':
                docx_path = output_path.with_suffix('.docx')
                self._convert_to_docx(md_path, docx_path)
                return docx_path
            elif format_type == 'pdf':
                pdf_path = output_path.with_suffix('.pdf')
                self._convert_to_pdf(md_path, pdf_path)
                return pdf_path
            else:
                raise OutputFormatError(f"Неподдерживаемый формат: {format_type}")
    
    def _save_markdown(self, text: str, output_path: Path):
        """Сохраняет текст как Markdown."""
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text)
            logger.debug(f"Сохранен Markdown файл: {output_path}")
        except Exception as e:
            raise OutputFormatError(
                f"Не удалось сохранить Markdown: {str(e)}",
                details={'output_path': str(output_path), 'error': str(e)}
            )
    
    def _save_text(self, text: str, output_path: Path):
        """Сохраняет текст как plain text."""
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text)
            logger.debug(f"Сохранен TXT файл: {output_path}")
        except Exception as e:
            raise OutputFormatError(
                f"Не удалось сохранить TXT: {str(e)}",
                details={'output_path': str(output_path), 'error': str(e)}
            )
    
    def _convert_to_docx(self, md_path: Path, docx_path: Path):
        """Конвертирует Markdown в Word (.docx)."""
        try:
            cmd = [
                self.pandoc_path,
                str(md_path),
                "-o",
                str(docx_path),
                "--wrap=none",
                "--standalone",
                "--mathml",
                "-f", "markdown+raw_tex"
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and docx_path.exists():
                logger.info(f"Создан Word документ: {docx_path}")
            else:
                error_msg = result.stderr or "Неизвестная ошибка"
                raise OutputFormatError(
                    f"Ошибка pandoc при конвертации в DOCX: {error_msg}",
                    details={
                        'md_path': str(md_path),
                        'docx_path': str(docx_path),
                        'pandoc_error': error_msg
                    }
                )
        except Exception as e:
            raise OutputFormatError(
                f"Ошибка конвертации в DOCX: {str(e)}",
                details={
                    'md_path': str(md_path),
                    'docx_path': str(docx_path),
                    'error': str(e)
                }
            )
    
    def _convert_to_pdf(self, md_path: Path, pdf_path: Path):
        """Конвертирует Markdown в PDF."""
        try:
            cmd = [
                self.pandoc_path,
                str(md_path),
                "-o",
                str(pdf_path),
                "--wrap=none",
                "--standalone",
                "--mathml",
                "-f", "markdown+raw_tex",
                "--pdf-engine=xelatex"
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and pdf_path.exists():
                logger.info(f"Создан PDF документ: {pdf_path}")
            else:
                error_msg = result.stderr or "Неизвестная ошибка"
                raise OutputFormatError(
                    f"Ошибка pandoc при конвертации в PDF: {error_msg}",
                    details={
                        'md_path': str(md_path),
                        'pdf_path': str(pdf_path),
                        'pandoc_error': error_msg
                    }
                )
        except Exception as e:
            raise OutputFormatError(
                f"Ошибка конвертации в PDF: {str(e)}",
                details={
                    'md_path': str(md_path),
                    'pdf_path': str(pdf_path),
                    'error': str(e)
                }
            )
    
    def supports_format(self, format_type: str) -> bool:
        """
        Проверяет поддержку формата.
        
        Args:
            format_type: Тип формата
            
        Returns:
            True если формат поддерживается
        """
        supported_formats = {'md', 'txt', 'docx', 'pdf'}
        return format_type in supported_formats


class SimpleOutputFormatter(IOutputFormatter):
    """
    Простой форматер вывода без зависимостей.
    Поддерживает только Markdown и TXT.
    """
    
    def save(self, text: str, output_path: Path, 
            format_type: str = 'md') -> Path:
        """
        Сохраняет текст в указанном формате.
        
        Args:
            text: Текст для сохранения
            output_path: Путь для сохранения (без расширения)
            format_type: Тип формата ('md', 'txt')
            
        Returns:
            Путь к сохраненному файлу
        """
        if format_type not in {'md', 'txt'}:
            raise OutputFormatError(
                f"Неподдерживаемый формат для SimpleOutputFormatter: {format_type}"
            )
        
        # Добавляем расширение
        if not any(output_path.name.endswith(ext) for ext in ['.md', '.txt']):
            output_path = output_path.with_suffix(f'.{format_type}')
        
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(text)
            logger.info(f"Сохранен файл: {output_path}")
            return output_path
        except Exception as e:
            raise OutputFormatError(
                f"Не удалось сохранить файл: {str(e)}",
                details={'output_path': str(output_path), 'error': str(e)}
            )
    
    def supports_format(self, format_type: str) -> bool:
        """Поддерживает только MD и TXT."""
        return format_type in {'md', 'txt'}


def get_output_formatter(pandoc_available: bool = True, 
                        pandoc_path: Optional[str] = None) -> IOutputFormatter:
    """
    Возвращает подходящий форматер вывода.
    
    Args:
        pandoc_available: Доступен ли pandoc
        pandoc_path: Путь к pandoc
        
    Returns:
        Экземпляр IOutputFormatter
    """
    if pandoc_available:
        try:
            return PandocOutputFormatter(pandoc_path)
        except Exception as e:
            logger.warning(f"Не удалось инициализировать PandocOutputFormatter: {e}")
    
    logger.info("Используется SimpleOutputFormatter (без pandoc)")
    return SimpleOutputFormatter()