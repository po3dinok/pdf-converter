# Идеи по рефакторингу PDF Converter

## 1. Разделение ответственности (Single Responsibility Principle)

**Текущая проблема**: Класс `PDFConverter` делает всё:
- Конвертация PDF → изображения
- Работа с OCR (Ollama)
- Постобработка текста
- Перевод
- Сохранение в разные форматы

**Предложение**: Разделить на отдельные классы:

```python
class PDFToImageConverter:
    def convert(self, pdf_path, dpi=200, split_mode='half') -> List[ImagePart]

class OCREngine:
    def __init__(self, model='glm-ocr:latest', prompt=None):
    def extract_text(self, image_path) -> str
    def extract_batch(self, image_paths) -> List[str]  # для параллельности

class TextPostProcessor:
    def __init__(self, use_deepseek=True, api_key=None):
    def process(self, text) -> str
    def process_batch(self, chunks) -> List[str]

class Translator:
    def __init__(self, source_lang='German', target_lang='Russian', api_key=None):
    def translate(self, text) -> str

class OutputFormatter:
    def save_markdown(self, text, output_path)
    def save_docx(self, text, output_path)
    def save_pdf(self, text, output_path)
    def save_txt(self, text, output_path)

class PDFConverterPipeline:  # Оркестратор
    def __init__(self, config: ConverterConfig):
    def run(self, pdf_path) -> OutputResult
```

## 2. Улучшение конфигурации

**Текущая проблема**: Конфигурация разбросана по аргументам конструктора и глобальным переменным.

**Предложение**: Использовать dataclass или pydantic модель:

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class ConverterConfig:
    # OCR настройки
    ocr_model: str = 'glm-ocr:latest'
    ocr_prompt: Optional[str] = None
    formula_mode: bool = False
    
    # Обработка изображений
    dpi: int = 200
    split_mode: str = 'half'  # none, half, thirds
    batch_size: int = 1
    
    # Постобработка и перевод
    use_deepseek: bool = True
    deepseek_api_key: Optional[str] = None
    enable_translation: bool = False
    source_lang: str = 'German'
    target_lang: str = 'Russian'
    
    # Выходные настройки
    output_format: str = 'docx'  # md, docx, txt, pdf
    output_dir: Path = Path.home() / "Desktop" / "pdf_converter_output"
    
    # Производительность
    max_workers: int = 4
    chunk_size_tokens: int = 500
```

## 3. Улучшение обработки ошибок

**Текущая проблема**: Базовые исключения, сложно понять причину ошибок.

**Предложение**: Создать иерархию исключений:

```python
class ConverterError(Exception):
    """Базовое исключение для конвертера"""

class PDFConversionError(ConverterError):
    """Ошибка конвертации PDF"""

class OCRError(ConverterError):
    """Ошибка OCR"""

class APIServiceError(ConverterError):
    """Ошибка API (DeepSeek, Ollama)"""

class TranslationError(APIServiceError):
    """Ошибка перевода"""

class PostProcessingError(APIServiceError):
    """Ошибка постобработки"""
```

## 4. Параллельная обработка

**Текущая проблема**: Страницы обрабатываются последовательно, что медленно.

**Предложение**: Использовать `concurrent.futures`:

```python
from concurrent.futures import ThreadPoolExecutor, as_completed

class ParallelProcessor:
    def __init__(self, max_workers=4):
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
    
    def process_pages(self, pages, process_func):
        futures = {}
        for page in pages:
            future = self.executor.submit(process_func, page)
            futures[future] = page
        
        results = []
        for future in as_completed(futures):
            try:
                result = future.result()
                results.append((futures[future], result))
            except Exception as e:
                logger.error(f"Error processing page: {e}")
        
        return sorted(results, key=lambda x: x[0])
```

## 5. Логирование вместо print

**Текущая проблема**: Используются print для отладки и прогресса.

**Предложение**: Использовать модуль logging:

```python
import logging
from logging.handlers import RotatingFileHandler

def setup_logging(level=logging.INFO):
    logger = logging.getLogger('pdf_converter')
    logger.setLevel(level)
    
    # Консольный handler
    console = logging.StreamHandler()
    console.setLevel(level)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    console.setFormatter(formatter)
    logger.addHandler(console)
    
    # Файловый handler
    file_handler = RotatingFileHandler(
        'pdf_converter.log', maxBytes=10*1024*1024, backupCount=5
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    return logger
```

## 6. Управление временными файлами

**Текущая проблема**: Временные файлы создаются, но нет гарантии очистки.

**Предложение**: Использовать контекстные менеджеры:

```python
from contextlib import contextmanager
import tempfile

@contextmanager
def temporary_image_files(pdf_path, dpi=200, split_mode='half'):
    """Создает временные изображения и автоматически очищает"""
    temp_dir = tempfile.mkdtemp(prefix='pdf_ocr_')
    try:
        converter = PDFToImageConverter(dpi=dpi, split_mode=split_mode)
        images = converter.convert(pdf_path, temp_dir)
        yield images
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
```

## 7. Кэширование результатов

**Предложение**: Добавить кэширование для ускорения повторной обработки:

```python
import hashlib
import pickle
from functools import lru_cache

class OCRCache:
    def __init__(self, cache_dir='.ocr_cache'):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
    
    def get_cache_key(self, image_path, model, prompt):
        """Создает ключ кэша на основе содержимого изображения и настроек"""
        with open(image_path, 'rb') as f:
            content = f.read()
        key_data = f"{content}{model}{prompt}".encode()
        return hashlib.md5(key_data).hexdigest()
    
    def get(self, key):
        cache_file = self.cache_dir / f"{key}.pkl"
        if cache_file.exists():
            with open(cache_file, 'rb') as f:
                return pickle.load(f)
        return None
    
    def set(self, key, value):
        cache_file = self.cache_dir / f"{key}.pkl"
        with open(cache_file, 'wb') as f:
            pickle.dump(value, f)
```

## 8. Абстракции и плагины

**Предложение**: Создать интерфейсы для легкой замены компонентов:

```python
from abc import ABC, abstractmethod

class IOCREngine(ABC):
    @abstractmethod
    def extract_text(self, image_path: str) -> str:
        pass
    
    @abstractmethod
    def supports_batch(self) -> bool:
        pass

class ITextProcessor(ABC):
    @abstractmethod
    def process(self, text: str, context: dict = None) -> str:
        pass

class ITranslator(ABC):
    @abstractmethod
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        pass

# Реализации
class OllamaOCREngine(IOCREngine):
    ...

class DeepSeekOCREngine(IOCREngine):
    ...

class TesseractOCREngine(IOCREngine):
    ...
```

## 9. Улучшение CLI интерфейса

**Текущая проблема**: Один большой файл с парсингом аргументов.

**Предложение**: Разделить на модули:

```
pdf_converter/
├── __init__.py
├── cli.py           # Парсинг аргументов
├── config.py        # Конфигурация
├── pipeline.py      # Основной пайплайн
├── converters/      # Конвертеры
│   ├── pdf_to_image.py
│   ├── ocr_engine.py
│   ├── postprocessor.py
│   └── translator.py
├── formatters/      # Форматеры вывода
│   ├── markdown.py
│   ├── word.py
│   └── pdf.py
├── utils/           # Утилиты
│   ├── logging.py
│   ├── cache.py
│   └── parallel.py
└── tests/           # Тесты
```

## 10. Добавление прогресс-бара

**Предложение**: Использовать библиотеку tqdm для лучшего отображения прогресса:

```python
from tqdm import tqdm

class ProgressTracker:
    def __init__(self, total, desc="Processing"):
        self.pbar = tqdm(total=total, desc=desc, unit="page")
    
    def update(self, n=1):
        self.pbar.update(n)
    
    def set_description(self, desc):
        self.pbar.set_description(desc)
    
    def close(self):
        self.pbar.close()
```

## 11. Конфигурация через YAML/JSON

**Предложение**: Поддержка конфигурационных файлов:

```yaml
# config.yaml
ocr:
  model: glm-ocr:latest
  prompt: "Extract text with formulas"
  formula_mode: true

processing:
  dpi: 300
  split_mode: half
  batch_size: 4

postprocessing:
  use_deepseek: true
  api_key: ${DEEPSEEK_API_KEY}

translation:
  enabled: true
  source: German
  target: Russian

output:
  format: docx
  directory: ./output
```

## 12. Метрики и мониторинг

**Предложение**: Сбор метрик для анализа производительности:

```python
import time
from collections import defaultdict

class MetricsCollector:
    def __init__(self):
        self.metrics = defaultdict(list)
    
    def measure(self, name):
        return Timer(self, name)
    
    def record(self, name, duration):
        self.metrics[name].append(duration)
    
    def get_report(self):
        report = {}
        for name, durations in self.metrics.items():
            report[name] = {
                'count': len(durations),
                'total': sum(durations),
                'avg': sum(durations) / len(durations),
                'min': min(durations),
                'max': max(durations)
            }
        return report

class Timer:
    def __init__(self, collector, name):
        self.collector = collector
        self.name = name
        self.start = None
    
    def __enter__(self):
        self.start = time.time()
        return self
    
    def __exit__(self, *args):
        duration = time.time() - self.start
        self.collector.record(self.name, duration)
```

## Приоритеты рефакторинга

1. **Высокий приоритет**:
   - Разделение ответственности
   - Логирование вместо print
   - Улучшение обработки ошибок
   - Параллельная обработка

2. **Средний приоритет**:
   - Конфигурация через dataclass
   - Управление временными файлами
   - Прогресс-бар с tqdm

3. **Низкий приоритет**:
   - Кэширование
   - Конфигурационные файлы
   - Плагинная архитектура
   - Метрики и мониторинг

## Преимущества рефакторинга

1. **Улучшение читаемости** – код будет проще понимать и поддерживать
2. **Упрощение тестирования** – каждый компонент можно тестировать отдельно
3. **Повышение надежности** – лучшая обработка ошибок
4. **Увеличение скорости** – параллельная обработка страниц
5. **Расширяемость** – легко добавлять новые форматы и движки
6. **Удобство отладки** – структурированное логирование