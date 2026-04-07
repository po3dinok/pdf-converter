# -*- coding: utf-8 -*-
"""Основной пайплайн конвертации PDF."""
import time
import concurrent.futures
from pathlib import Path
from typing import Optional, Tuple, Dict, Any
from contextlib import contextmanager
from tqdm import tqdm

from .config import ConverterConfig, DEFAULT_CONFIG
from .exceptions import ConverterError
from .utils.logging import logger, LogContext
from .converters.pdf_to_image import PDFToImageConverter, temporary_image_converter
from .converters.ocr_engine import OllamaOCREngine, CachedOCREngine
from .converters.easyocr_engine import EasyOCREngine
from .converters.fallback_ocr_engine import FallbackOCREngine
from .processors.text_processor import (
    CompositeTextProcessor, 
    ChunkedTextProcessor,
    split_text_into_chunks,
    cleanup_tables,
    group_by_paragraphs
)
from .processors.translator import DeepSeekTranslator, ChunkedTranslator
from .formatters.output_formatter import get_output_formatter


class PDFConverterPipeline:
    """Пайплайн конвертации PDF в различные форматы."""
    
    def __init__(self, config: Optional[ConverterConfig] = None):
        """
        Инициализирует пайплайн.
        
        Args:
            config: Конфигурация (если None, используется дефолтная)
        """
        self.config = config or DEFAULT_CONFIG
        self._setup_components()
        logger.info(f"Инициализирован пайплайн с конфигурацией: {self.config}")
    
    def _setup_components(self):
        """Настраивает компоненты пайплайна."""
        # Конвертер PDF -> изображения
        self.image_converter = PDFToImageConverter(split_mode=self.config.split_mode, dpi=self.config.dpi)
        
        # OCR движок Ollama
        ollama_engine = OllamaOCREngine(
            model=self.config.ocr_model,
            prompt=self.config.ocr_prompt,
            formula_mode=self.config.formula_mode,
            stream_output=self.config.stream_output,
            reset_interval=self.config.ocr_reset_interval,
            cooldown_seconds=self.config.ocr_cooldown_seconds
        )
        
        # EasyOCR fallback
        easyocr_engine = EasyOCREngine(languages=['de', 'en'])
        
        # Fallback движок: сначала Ollama, при ошибке - EasyOCR
        fallback_engine = FallbackOCREngine(ollama_engine, easyocr_engine)
        
        # Кэшированный OCR движок
        self.ocr_engine = CachedOCREngine(fallback_engine)
        
        # Базовый процессор текста
        base_processor = CompositeTextProcessor(
            use_deepseek=self.config.use_deepseek,
            deepseek_api_key=self.config.deepseek_api_key,
            stream_output=self.config.stream_output
        )
        
        # Чанкованный процессор с функцией памяти
        self.text_processor = ChunkedTextProcessor(
            base_processor,
            chunk_size_tokens=self.config.chunk_size_tokens,
            chunk_separator=self.config.chunk_separator
        )
        
        # Переводчик
        translator = DeepSeekTranslator(self.config.deepseek_api_key, self.config.stream_output)
        self.translator = ChunkedTranslator(
            translator,
            chunk_size_tokens=self.config.chunk_size_tokens,
            chunk_separator=self.config.chunk_separator
        )
        
        # Форматер вывода
        self.output_formatter = get_output_formatter(
            pandoc_available=True,  # Предполагаем, что pandoc есть
            pandoc_path=self.config.pandoc_path
        )
        
        # Состояние
        self.raw_text = ""
        self.processed_text = ""
        self.output_file: Optional[Path] = None
    
    def convert(self, pdf_path: Path, start_page: int = 1, 
                end_page: Optional[int] = None) -> Dict[str, Any]:
        """
        Выполняет полный цикл конвертации.
        
        Args:
            pdf_path: Путь к PDF файлу
            start_page: Начальная страница (1-based)
            end_page: Конечная страница (None = до конца)
            
        Returns:
            Словарь с результатами
            
        Raises:
            ConverterError: При ошибке конвертации
        """
        start_time = time.time()
        
        try:
            with LogContext(logger, "pdf_conversion_pipeline", 
                           pdf_path=str(pdf_path), start_page=start_page, 
                           end_page=end_page or "all"):
                
                logger.info("=" * 60)
                logger.info("  PDF CONVERSION PIPELINE")
                logger.info("=" * 60)
                logger.info(f"  PDF: {pdf_path.name}")
                logger.info(f"  Pages: {start_page}-{end_page or 'all'}")
                logger.info(f"  Config: original DPI")
                logger.info("-" * 60)
                
                # 1. Конвертация PDF в изображения
                logger.info("Шаг 1/6: Конвертация PDF в изображения")
                images = self.image_converter.convert(pdf_path, start_page, end_page)
                
                # 2. OCR распознавание
                logger.info("Шаг 2/6: OCR распознавание")
                self._run_ocr_all(images)
                
                # 3. Группировка параграфов
                logger.info("Шаг 3/6: Группировка параграфов")
                self.raw_text = group_by_paragraphs(self.raw_text)
                
                # Сохраняем сырой текст
                raw_output = self.config.output_dir / (pdf_path.stem + "_raw.md")
                self._save_raw_text(raw_output)
                
                # 4. Постобработка
                if self.config.skip_postprocess:
                    logger.info("Шаг 4/6: Постобработка пропущена")
                    self.processed_text = self.raw_text
                else:
                    logger.info("Шаг 4/6: Постобработка текста")
                    self._postprocess_text()
                
                # Сохраняем обработанный текст (без перевода)
                self._save_processed_text(pdf_path)
                # 5. Перевод (если включен)
                if self.config.enable_translation:
                    logger.info("Шаг 5/6: Перевод текста")
                    self._translate_text()
                else:
                    logger.info("Шаг 5/6: Перевод пропущен")
                
                # 6. Сохранение результата
                logger.info("Шаг 6/6: Сохранение результата")
                self._save_output(pdf_path)
                
                # Вывод статистики
                elapsed = time.time() - start_time
                self._print_statistics(elapsed)
                
                return {
                    'success': True,
                    'output_file': self.output_file,
                    'raw_text_length': len(self.raw_text),
                    'processed_text_length': len(self.processed_text),
                    'elapsed_time': elapsed
                }
                
        except Exception as e:
            elapsed = time.time() - start_time
            logger.error(f"Ошибка пайплайна (время: {elapsed:.1f}с): {e}")
            raise ConverterError(
                f"Ошибка конвертации: {str(e)}",
                details={'pdf_path': str(pdf_path), 'elapsed_time': elapsed}
            )
        finally:
            # Очистка ресурсов
            self.image_converter.cleanup()
    
    def _run_ocr_all(self, images: list):
        """Выполняет OCR для всех изображений."""
        
        # Собираем все задачи OCR
        tasks = []
        for page_data in images:
            page_num = page_data['num']
            available_parts = [
                k for k in page_data.keys() 
                if k not in ('num', 'dir') and page_data[k]
            ]
            for part_name in available_parts:
                image_path = Path(page_data[part_name])
                tasks.append((page_num, part_name, image_path))
        
        if not tasks:
            self.raw_text = ""
            logger.warning("Нет изображений для OCR")
            return
        
        logger.info(f"Начало OCR: {len(tasks)} изображений, workers={self.config.max_workers}")
        
        # Функция для обработки одного изображения
        def process_one(task):
            page_num, part_name, image_path = task
            try:
                text = self.ocr_engine.extract_text(image_path)
                return (page_num, part_name, text)
            except Exception as e:
                logger.warning(f"Ошибка OCR для {part_name} страницы {page_num}: {e}")
                return (page_num, part_name, "")
        
        # Параллельная обработка
        all_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            # Используем tqdm для отображения прогресса с цветами
            futures = [executor.submit(process_one, task) for task in tasks]
            for future in tqdm(
                concurrent.futures.as_completed(futures),
                total=len(futures),
                desc="\033[32mOCR\033[0m",
                unit="img",
                bar_format='{l_bar}{bar:50}{r_bar}',
                colour='green'
            ):
                result = future.result()
                all_results.append(result)
        
        # Сортируем результаты по порядку страниц (для сохранения порядка)
        all_results.sort(key=lambda x: (x[0], x[1]))
        
        # Собираем текст
        all_text_parts = []
        for page_num, part_name, text in all_results:
            if text:
                all_text_parts.append(text)
        
        self.raw_text = '\n\n'.join(all_text_parts)
        logger.info(f"OCR завершен: {len(self.raw_text)} символов")
        
        # Выводим текст в терминал
        if self.raw_text:
            print("\n" + "="*60)
            print("РАСПОЗНАННЫЙ ТЕКСТ:")
            print("="*60)
            print(self.raw_text[:5000])  # Первые 5000 символов
            if len(self.raw_text) > 5000:
                print(f"\n... (всего {len(self.raw_text)} символов)")
            print("="*60 + "\n")
    
    def _save_raw_text(self, output_path: Path):
        """Сохраняет сырой текст."""
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(self.raw_text)
            logger.info(f"Сохранен сырой текст: {output_path}")
        except Exception as e:
            logger.warning(f"Не удалось сохранить сырой текст: {e}")
    
    def _save_processed_text(self, pdf_path: Path):
        """Сохраняет обработанный текст (без перевода)."""
        if not self.processed_text:
            logger.warning("Нет обработанного текста для сохранения")
            return
        
        try:
            suffix = "_processed"
            filename = pdf_path.stem + suffix + ".md"
            output_path = self.config.output_dir / filename
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(self.processed_text)
            logger.info(f"Сохранен обработанный текст: {output_path}")
        except Exception as e:
            logger.warning(f"Не удалось сохранить обработанный текст: {e}")
    
    def _postprocess_text(self):
        """Выполняет постобработку текста."""
        if not self.raw_text:
            logger.warning("Нет текста для постобработки")
            return
        
        # Используем text_processor напрямую - он сам разобьет на чанки
        # Передаем raw_text в process (не в process_batch), чтобы ChunkedTextProcessor
        # правильно обработал с функцией памяти
        self.processed_text = self.text_processor.process(self.raw_text)
        
        # Очистка таблиц
        self.processed_text = cleanup_tables(self.processed_text)
        
        logger.info(f"Постобработка завершена: {len(self.processed_text)} символов")
    
    def _translate_text(self):
        """Выполняет перевод текста."""
        if not self.processed_text:
            logger.warning("Нет текста для перевода")
            return
        
        logger.info(f"Перевод на {self.config.target_lang}")
        
        # Переводим через translator - он сам разобьет на чанки
        self.processed_text = self.translator.translate(
            self.processed_text,
            self.config.target_lang
        )
        logger.info(f"Перевод завершен: {len(self.processed_text)} символов")
    
    def _save_output(self, pdf_path: Path):
        """Сохраняет результат в указанном формате."""
        if not self.processed_text and not self.raw_text:
            raise ConverterError("Нет текста для сохранения")
        
        # Используем обработанный текст, если есть, иначе сырой
        text_to_save = self.processed_text if self.processed_text else self.raw_text
        
        # Генерируем имя файла
        suffix = "_processed" if self.processed_text else "_raw"
        if self.config.enable_translation:
            suffix += "_translated"
        
        filename = pdf_path.stem + suffix
        output_path = self.config.output_dir / filename
        
        # Сохраняем в указанном формате
        self.output_file = self.output_formatter.save(
            text_to_save,
            output_path,
            self.config.output_format
        )
        
        logger.info(f"Результат сохранен: {self.output_file}")
        
        # Автоматическая конвертация в Word только если включен перевод
        # Если перевод не включен, Word создается только если явно указан --output-format docx
        if (self.output_formatter.supports_format('docx') and 
                self.config.enable_translation and
                self.config.output_format != 'docx'):
            try:
                docx_file = self.output_formatter.save(
                    text_to_save,
                    output_path,
                    'docx'
                )
                logger.info(f"Автоматически сохранен переведенный Word документ: {docx_file}")
            except Exception as e:
                logger.warning(f"Не удалось сохранить переведенный Word документ: {e}")
    
    def _print_statistics(self, elapsed: float):
        """Выводит статистику выполнения."""
        logger.info("=" * 60)
        logger.info(f"  ВЫПОЛНЕНО! Время: {elapsed/60:.1f} мин")
        if self.output_file:
            logger.info(f"  → {self.output_file.name}")
        logger.info("=" * 60)
    
    def process_only(self, input_file: Path, is_raw: bool = True):
        """
        Только постобработка (без OCR).
        
        Args:
            input_file: Файл с текстом
            is_raw: True если сырой текст (OCR), False если уже обработанный
        """
        try:
            with open(input_file, 'r', encoding='utf-8') as f:
                if is_raw:
                    self.raw_text = f.read()
                    logger.info(f"Загружен сырой текст: {len(self.raw_text)} символов")
                    self._postprocess_text()
                    # Сохраняем обработанный текст (без перевода)
                    self._save_processed_text(input_file)
                else:
                    self.processed_text = f.read()
                    logger.info(f"Загружен обработанный текст: {len(self.processed_text)} символов")
            
            # Перевод если включен
            if self.config.enable_translation:
                self._translate_text()
            
            # Сохранение
            suffix = "_processed" if is_raw else "_translated"
            filename = input_file.stem + suffix
            output_path = self.config.output_dir / filename
            
            text_to_save = self.processed_text if self.processed_text else self.raw_text
            self.output_file = self.output_formatter.save(
                text_to_save,
                output_path,
                self.config.output_format
            )
            
            logger.info(f"Результат сохранен: {self.output_file}")
            
            # Автоматическая конвертация в Word только если включен перевод
            # Если перевод не включен, Word создается только если явно указан --output-format docx
            if (self.output_formatter.supports_format('docx') and 
                    self.config.enable_translation and
                    self.config.output_format != 'docx'):
                try:
                    docx_file = self.output_formatter.save(
                        text_to_save,
                        output_path,
                        'docx'
                    )
                    logger.info(f"Автоматически сохранен переведенный Word документ: {docx_file}")
                except Exception as e:
                    logger.warning(f"Не удалось сохранить переведенный Word документ: {e}")
            
        except Exception as e:
            raise ConverterError(
                f"Ошибка постобработки: {str(e)}",
                details={'input_file': str(input_file), 'is_raw': is_raw}
            )


@contextmanager
def temporary_pipeline(config: Optional[ConverterConfig] = None):
    """
    Контекстный менеджер для работы с пайплайном.
    
    Args:
        config: Конфигурация пайплайна
        
    Yields:
        PDFConverterPipeline
    """
    pipeline = None
    try:
        pipeline = PDFConverterPipeline(config)
        yield pipeline
    finally:
        # Пайплайн сам очищает ресурсы при выходе
        pass