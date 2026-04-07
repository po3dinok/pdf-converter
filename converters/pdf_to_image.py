# -*- coding: utf-8 -*-
"""Конвертер PDF в изображения."""
import os
import tempfile
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional
from contextlib import contextmanager

import fitz  # PyMuPDF
from PIL import Image

from ..interfaces.base import IImageConverter
from ..exceptions import PDFConversionError
from ..utils.logging import logger, LogContext


class PDFToImageConverter(IImageConverter):
    """Конвертирует PDF в изображения с различными режимами разделения."""
    
    def __init__(self, split_mode: str = 'none', dpi: int = 200):
        """
        Инициализирует конвертер.
        
        Args:
            split_mode: Режим разделения страниц:
                - 'none': полная страница
                - 'half': горизонтально на 2 части
                - 'quad': горизонтально на 4 части
            dpi: DPI для конвертации (по умолчанию 200)
        """
        self.split_mode = split_mode
        self.dpi = dpi
        self.temp_dir: Optional[Path] = None
    

    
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
            
        Raises:
            PDFConversionError: Если не удалось конвертировать PDF
        """
        with LogContext(logger, "convert_pdf_to_images", 
                       pdf_path=str(pdf_path), 
                       split_mode=self.split_mode):
            
            if not pdf_path.exists():
                raise PDFConversionError(f"PDF файл не найден: {pdf_path}")
            
            # Создаем временную директорию
            self.temp_dir = Path(tempfile.mkdtemp(prefix="pdf_ocr_"))
            logger.debug(f"Создана временная директория: {self.temp_dir}")
            
            try:
                return self._convert_pages(pdf_path, start_page, end_page)
            except Exception as e:
                logger.error(f"Ошибка конвертации PDF: {e}")
                self.cleanup()
                raise PDFConversionError(
                    f"Не удалось конвертировать PDF: {str(e)}",
                    details={'pdf_path': str(pdf_path), 'error': str(e)}
                )
    
    def _convert_pages(self, pdf_path: Path, start_page: int, 
                      end_page: Optional[int]) -> List[Dict[str, Any]]:
        """Конвертирует страницы PDF в изображения."""
        doc = None
        try:
            doc = fitz.open(str(pdf_path))
            total_pages = len(doc)
            
            # Нормализуем номера страниц
            end_page = end_page or total_pages
            start_page = max(1, start_page)
            end_page = min(total_pages, end_page)
            pages_to_process = end_page - start_page + 1
            
            logger.info(
                f"Конвертация {pages_to_process} страниц "
                f"(original DPI, split={self.split_mode})..."
            )
            
            page_dirs = []
            for page_num in range(start_page, end_page + 1):
                page_data = self._convert_single_page(doc, page_num - 1, page_num)
                page_dirs.append(page_data)
                
                logger.debug(f"Конвертирована страница {page_num}/{pages_to_process}")
            
            total_parts = sum(len(p) - 2 for p in page_dirs)  # вычитаем 'num' и 'dir'
            logger.info(f"Создано {total_parts} изображений")
            
            return page_dirs
            
        finally:
            if doc:
                doc.close()
    
    def _convert_single_page(self, doc: fitz.Document, page_index: int, 
                            page_num: int) -> Dict[str, Any]:
        """Конвертирует одну страницу PDF."""
        if self.temp_dir is None:
            raise PDFConversionError("Временная директория не создана")
        
        page = doc[page_index]
        # Используем матрицу масштабирования для заданного DPI
        # По умолчанию 72 DPI, поэтому умножаем на (dpi/72)
        scale = self.dpi / 72.0
        matrix = fitz.Matrix(scale, scale)
        pix = page.get_pixmap(matrix=matrix)
        
        # Создаем директорию для страницы
        page_dir = self.temp_dir / f"page_{page_num}"
        page_dir.mkdir(exist_ok=True)
        
        # Конвертируем в PIL Image
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        width, height = img.size
        
        # Разделяем изображение согласно режиму
        parts = self._split_image(img, page_dir)
        
        # Создаем структуру данных
        page_data = {'num': page_num, 'dir': str(page_dir)}
        page_data.update(parts)
        
        return page_data
    
    def _split_image(self, img: Image.Image, page_dir: Path) -> Dict[str, str]:
        """Сохраняет изображение согласно режиму разделения."""
        parts = {}
        width, height = img.size
        
        if self.split_mode == 'none':
            full_path = page_dir / "full.png"
            img.save(full_path, "PNG")
            parts['full'] = str(full_path)
        
        elif self.split_mode == 'half':
            half_height = height // 2
            top_img = img.crop((0, 0, width, half_height))
            bottom_img = img.crop((0, half_height, width, height))
            
            top_path = page_dir / "top.png"
            bottom_path = page_dir / "bottom.png"
            top_img.save(top_path, "PNG")
            bottom_img.save(bottom_path, "PNG")
            parts['top'] = str(top_path)
            parts['bottom'] = str(bottom_path)
        
        elif self.split_mode == 'quad':
            quarter_height = height // 4
            part1_img = img.crop((0, 0, width, quarter_height))
            part2_img = img.crop((0, quarter_height, width, 2 * quarter_height))
            part3_img = img.crop((0, 2 * quarter_height, width, 3 * quarter_height))
            part4_img = img.crop((0, 3 * quarter_height, width, height))
            
            part1_path = page_dir / "part1.png"
            part2_path = page_dir / "part2.png"
            part3_path = page_dir / "part3.png"
            part4_path = page_dir / "part4.png"
            
            part1_img.save(part1_path, "PNG")
            part2_img.save(part2_path, "PNG")
            part3_img.save(part3_path, "PNG")
            part4_img.save(part4_path, "PNG")
            
            parts['part1'] = str(part1_path)
            parts['part2'] = str(part2_path)
            parts['part3'] = str(part3_path)
            parts['part4'] = str(part4_path)
        
        else:
            raise ValueError(f"Неизвестный режим разделения: {self.split_mode}")
        
        return parts
    
    def cleanup(self):
        """Очищает временные ресурсы."""
        if self.temp_dir and self.temp_dir.exists():
            try:
                shutil.rmtree(self.temp_dir)
                logger.debug(f"Очищена временная директория: {self.temp_dir}")
            except Exception as e:
                logger.warning(f"Не удалось очистить временную директорию: {e}")
            finally:
                self.temp_dir = None


@contextmanager
def temporary_image_converter():
    """
    Контекстный менеджер для работы с конвертером изображений.
    Всегда использует оригинальное разрешение PDF.
        
    Yields:
        PDFToImageConverter
    """
    converter = None
    try:
        converter = PDFToImageConverter()
        yield converter
    finally:
        if converter:
            converter.cleanup()