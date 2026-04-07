# -*- coding: utf-8 -*-
"""CLI интерфейс для PDF Converter."""
import argparse
import sys
import os
import logging
from pathlib import Path
from typing import Optional

# Fix console encoding for Windows
if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    os.system('chcp 65001 >nul')

from .utils.logging import setup_logging, logger
from .config import ConverterConfig
from .pipeline import PDFConverterPipeline
from .exceptions import ConverterError


def parse_args():
    """Парсит аргументы командной строки."""
    parser = argparse.ArgumentParser(
        description='PDF Scan to Word Converter',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:
  # Конвертация PDF с настройками по умолчанию
  python -m pdf_converter.cli document.pdf
  
  # Конвертация определенных страниц
  python -m pdf_converter.cli document.pdf -p 1-5
  
  # С кастомным DPI и выходным форматом
  python -m pdf_converter.cli document.pdf --dpi 300 --output-format pdf
  
  # Только постобработка существующего текста
  python -m pdf_converter.cli --postprocess-only raw_text.txt
  
  # Только перевод
  python -m pdf_converter.cli --translate-only processed.md
  
  # Загрузка сырого OCR текста
  python -m pdf_converter.cli --load-raw raw.txt document.pdf
        """
    )
    
    # Основные аргументы
    parser.add_argument('pdf', nargs='?', help='Путь к PDF файлу')
    parser.add_argument('-p', '--pages', type=str, default='1-end', 
                       help='Страницы для обработки (например, "1-5" или "1" или "all", по умолчанию: 1-end)')
    
    # Пропуск шагов
    parser.add_argument('--skip-postprocess', action='store_true',
                       help='Пропустить постобработку')
    
    # Загрузка существующих файлов
    parser.add_argument('--load-raw', type=str, default=None,
                       help='Загрузить сырой OCR текст из файла вместо выполнения OCR')
    parser.add_argument('--postprocess-only', type=str, default=None,
                       help='Загрузить сырой текст из файла и выполнить только постобработку (пропустить OCR)')
    parser.add_argument('--translate-only', type=str, default=None,
                       help='Загрузить обработанный текст из файла и выполнить только перевод (пропустить OCR и постобработку)')
    
    # Имя выходного файла
    parser.add_argument('-o', '--output', type=str, default=None,
                       help='Имя выходного файла (без расширения)')
    
    # OCR настройки
    parser.add_argument('-m', '--model', type=str, default='glm-ocr:latest',
                       help='Модель Ollama для OCR (по умолчанию: glm-ocr:latest)')
    parser.add_argument('--formula-mode', action='store_true',
                       help='Использовать улучшенный промпт для математических формул')
    parser.add_argument('--prompt', type=str, default=None,
                       help='Кастомный промпт для OCR (переопределяет formula-mode)')
    parser.add_argument('--ocr-reset-interval', type=int, default=20,
                       help='Через сколько изображений сбрасывать память модели (0 = никогда, по умолчанию: 20)')
    parser.add_argument('--ocr-cooldown', type=int, default=15,
                       help='Пауза в секундах при сбросе памяти модели (по умолчанию: 15)')
    
    # API настройки
    parser.add_argument('--deepseek-key', type=str, default=None,
                       help='DeepSeek API ключ (по умолчанию: env DEEPSEEK_API_KEY или хардкод)')
    parser.add_argument('--no-deepseek', action='store_false', dest='use_deepseek',
                       help='Отключить DeepSeek API для постобработки (использовать Ollama вместо этого)')
    
    # Перевод (включен по умолчанию)
    parser.add_argument('--translate', action='store_true', default=True,
                       help='Включить перевод на русский (по умолчанию: да)')
    parser.add_argument('--no-translate', dest='translate', action='store_false',
                       help='Отключить перевод')
    parser.add_argument('--target-lang', type=str, default='Russian',
                       help='Целевой язык для перевода (по умолчанию: Russian)')
    
    # Обработка изображений
    parser.add_argument('--output-dir', type=str, default=None,
                       help='Кастомная директория вывода (по умолчанию: ~/Desktop/pdf_converter_output)')
    parser.add_argument('--batch-size', type=int, default=1,
                       help='Количество страниц для параллельной обработки (по умолчанию: 1, последовательно)')
    parser.add_argument('--dpi', type=int, default=150,
                       help='DPI для конвертации PDF в изображения (по умолчанию: 150)')
    parser.add_argument('--split-mode', type=str, default='none', choices=['none', 'half', 'quad'],
                       help='Режим разделения страниц: none - полная страница, half - 2 части по горизонтали, quad - 4 части (по умолчанию: none)')
    parser.add_argument('--chunk-size', type=int, default=800,
                       help='Размер чанка для постобработки/перевода в токенах (по умолчанию: 800)')
    parser.add_argument('--chunk-separator', type=str, default=None,
                       help='Пользовательский разделитель для разбиения текста на чанки (если указан, игнорируется chunk-size)')
    parser.add_argument('--chunksep', type=str, default=None, choices=['chunk', 'page', 'doublepage'],
                       help='Предопределенный разделитель: chunk - $$CHUNK$$, page - $$PAGE$$, doublepage - $$DOUBLEPAGE$$')
    
    # Выходной формат
    parser.add_argument('--output-format', type=str, default='md', 
                       choices=['md', 'docx', 'txt', 'pdf'],
                       help='Формат вывода: md (Markdown), docx (Word), txt (plain text), pdf (PDF) (по умолчанию: md)')
    parser.add_argument('--pandoc-path', type=str, default=None,
                       help='Путь к pandoc.exe (по умолчанию: автоматический поиск)')
    
    # Логирование
    parser.add_argument('--log-level', type=str, default='INFO',
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       help='Уровень логирования (по умолчанию: INFO)')
    parser.add_argument('--log-file', type=str, default=None,
                       help='Файл для сохранения логов (по умолчанию: только консоль)')
    
    # Стриминг
    parser.add_argument('--no-stream-output', action='store_false', dest='stream_output', default=True,
                       help='Отключить вывод текста по мере генерации (стриминг)')
    
    return parser.parse_args()


def parse_page_range(pages_arg: str, total_pages: Optional[int] = None) -> tuple:
    """
    Парсит строку с диапазоном страниц.
    
    Args:
        pages_arg: Строка диапазона (например, "1-5", "all", "1")
        total_pages: Общее количество страниц (для 'all' и 'end')
        
    Returns:
        Кортеж (start_page, end_page)
    """
    pages_arg = pages_arg.lower()
    
    if pages_arg == 'all' or pages_arg == '1-end':
        return (1, None)
    elif '-' in pages_arg:
        parts = pages_arg.split('-')
        start = int(parts[0])
        end = int(parts[1]) if parts[1] and parts[1] != 'end' else None
        if total_pages and end:
            end = min(end, total_pages)
        return (start, end)
    else:
        page = int(pages_arg)
        return (page, page)


def main():
    """Основная функция CLI."""
    args = parse_args()
    
    # Настройка логирования
    log_level = getattr(logging, args.log_level)
    log_file = Path(args.log_file) if args.log_file else None
    setup_logging(level=log_level, log_file=log_file, use_colors=True, simple_format=False)
    
    logger.info("Запуск PDF Converter")
    logger.debug(f"Аргументы: {args}")
    
    # Определяем режим работы
    mode = "full"
    input_file = None
    
    if args.translate_only:
        mode = "translate_only"
        input_file = Path(args.translate_only)
    elif args.postprocess_only:
        mode = "postprocess_only"
        input_file = Path(args.postprocess_only)
    elif args.load_raw:
        mode = "load_raw"
        input_file = Path(args.load_raw)
    
    # Проверяем обязательные аргументы
    if mode == "full" and not args.pdf:
        logger.error("Для полной конвертации требуется указать PDF файл")
        print("\nИспользование: python -m pdf_converter.cli <pdf_file> [опции]")
        print("Используйте --help для просмотра всех опций")
        sys.exit(1)
    
    if mode in ["translate_only", "postprocess_only", "load_raw"] and not input_file:
        logger.error(f"Для режима {mode} требуется указать входной файл")
        sys.exit(1)
    
    # Создаем конфигурацию
    config_dict = {
        'ocr_model': args.model,
        'ocr_prompt': args.prompt,
        'formula_mode': args.formula_mode,
        'ocr_reset_interval': args.ocr_reset_interval,
        'ocr_cooldown_seconds': args.ocr_cooldown,
        'batch_size': args.batch_size,
        'dpi': args.dpi,
        'split_mode': args.split_mode,
        'chunk_size_tokens': args.chunk_size,
        'chunk_separator': args.chunk_separator,
        'use_deepseek': args.use_deepseek,
        'deepseek_api_key': args.deepseek_key,
        'enable_translation': args.translate,
        'skip_postprocess': args.skip_postprocess,
        'target_lang': args.target_lang,
        'output_format': args.output_format,
        'pandoc_path': args.pandoc_path,
        'output_dir': args.output_dir,
        'stream_output': args.stream_output,
    }
    
    # Преобразуем chunksep в chunk_separator
    if args.chunksep:
        chunksep_map = {
            'chunk': '$$CHUNK$$',
            'page': '$$PAGE$$',
            'doublepage': '$$DOUBLEPAGE$$'
        }
        config_dict['chunk_separator'] = chunksep_map.get(args.chunksep, args.chunksep)
    
    # Убираем None значения
    config_dict = {k: v for k, v in config_dict.items() if v is not None}
    
    # Отладочный вывод для проверки separator
    logger.debug(f"args.chunk_separator = {repr(args.chunk_separator)}")
    logger.debug(f"config_dict before cleanup: {config_dict}")
    
    config = ConverterConfig.from_dict(config_dict)
    
    try:
        pipeline = PDFConverterPipeline(config)
        
        if mode == "full":
            # Полная конвертация PDF
            pdf_file = Path(args.pdf)
            if not pdf_file.exists():
                logger.error(f"PDF файл не найден: {pdf_file}")
                sys.exit(1)
            
            # Парсим диапазон страниц
            start_page, end_page = parse_page_range(args.pages)
            
            # Запускаем конвертацию
            result = pipeline.convert(pdf_file, start_page, end_page)
            

            
            logger.info(f"Конвертация завершена успешно: {result['output_file']}")
            
        elif mode == "translate_only":
            # Только перевод
            assert input_file is not None
            pipeline.process_only(input_file, is_raw=False)
            
        elif mode == "postprocess_only":
            # Только постобработка
            assert input_file is not None
            pipeline.process_only(input_file, is_raw=True)
            
        elif mode == "load_raw":
            # Загрузка сырого текста
            assert input_file is not None
            with open(input_file, 'r', encoding='utf-8') as f:
                raw_text = f.read()
            
            pipeline.raw_text = raw_text
            logger.info(f"Загружен сырой текст: {len(raw_text)} символов")
            
            # Постобработка
            if not args.skip_postprocess:
                pipeline._postprocess_text()
            
            # Перевод если включен
            if config.enable_translation:
                pipeline._translate_text()
            
            # Сохранение
            pipeline._save_output(input_file)
            
            logger.info(f"Обработка завершена: {pipeline.output_file}")
        
        logger.info("Готово!")
        
    except ConverterError as e:
        logger.error(f"Ошибка конвертации: {e}")
        if e.details:
            logger.debug(f"Детали: {e.details}")
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("Прервано пользователем")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Неожиданная ошибка: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    # Импорт logging для getattr
    import logging
    main()