# PDF to Word Converter

Конвертер PDF сканов в Word документы с использованием OCR и AI.

## Установка зависимостей

```bash
pip install pymupdf pillow ollama
```

Также требуется:
- **Ollama** с моделями `glm-ocr:latest` и `translategemma:27b`
- **Pandoc** (автоматически ищется в папке скрипта или в системе)

## Модули

### 1. pdf_to_images.py
Конвертирует PDF в изображения (300 DPI), разделяя каждую страницу на верхнюю/нижнюю части.

```bash
python pdf_to_images.py <pdf> [опции]

Опции:
  -o, --output DIR     Папка для изображений
  -p, --pages STR     Диапазон страниц: 1-10 или 5 или all (по умолчанию: all)
  --no-split          Не разделять страницу пополам
  --dpi INT           DPI (по умолчанию: 300)
  -q, --quiet         Минимальный вывод
```

Примеры:
```bash
# Все страницы
python pdf_to_images.py doc.pdf

# Страницы 1-10 в папку images
python pdf_to_images.py doc.pdf -o images/ -p 1-10

# Остраница 5, DPI 150
python pdf_to_images.py doc.pdf -p 5 --dpi 150
```

---

### 2. ocr.py
Распознаёт текст с изображений через Ollama (GLM-OCR).

```bash
python ocr.py <input> [опции]

Опции:
  -o, --output FILE   Выходной markdown файл
  -m, --model STR     Модель Ollama (по умолчанию: glm-ocr:latest)
  -p, --prompt FILE   Путь к файлу с промптом
  -t, --timeout INT   Таймаут стрима в секундах (по умолчанию: 60)
  -r, --retries INT   Количество попыток (по умолчанию: 3)
  -q, --quiet         Минимальный вывод
```

Примеры:
```bash
# OCR папки с изображениями
python ocr.py images/ -o raw.md

# OCR одного изображения
python ocr.py page_001/top.png

# Другая модель, больше timeout
python ocr.py images/ -m llava -t 120
```

---

### 3. correct.py
Исправляет OCR ошибки, таблицы, формулы через AI.

```bash
python correct.py <input> [опции]

Опции:
  -o, --output FILE    Выходной файл
  -m, --model STR     Модель Ollama (по умолчанию: translategemma:27b)
  -p, --prompt FILE   Путь к файлу с промптом
  -c, --chunk-size N  Размер чанка в токенах (по умолчанию: 500)
  -t, --timeout INT   Таймаут стрима в секундах (по умолчанию: 60)
  -r, --retries INT   Количество попыток (по умолчанию: 3)
  --no-cleanup       Пропустить очистку таблиц
  -q, --quiet        Минимальный вывод
```

Примеры:
```bash
# Исправить текст
python correct.py raw.md

# Свое имя вывода
python correct.py raw.md -o fixed.md

# Больший чанк
python correct.py raw.md -c 1000
```

---

### 4. md2docx.py
Конвертирует Markdown в Word через Pandoc.

```bash
python md2docx.py <input> [опции]

Опции:
  -o, --output FILE/DIR  Выходной файл или папка
  --no-standalone       Без standalone режима
  -q, --quiet          Минимальный вывод
```

Примеры:
```bash
# Конвертировать в Word
python md2docx.py fixed.md

# Свое имя вывода
python md2docx.py fixed.md -o result.docx

# Все md файлы в папку
python md2docx.py *.md -o docs/
```

---

## Полный цикл конвертации

```bash
# 1. PDF → Images
python pdf_to_images.py scan.pdf -o images/

# 2. Images → Text (OCR)
python ocr.py images/ -o raw.md

# 3. Text → Corrected
python correct.py raw.md -o fixed.md

# 4. MD → Word
python md2docx.py fixed.md -o result.docx
```

Или всё в одну команду (если установлен pandoc):
```bash
python pdf_to_images.py scan.pdf -o temp_img && \
python ocr.py temp_img/ -o temp_raw.md && \
python correct.py temp_raw.md -o temp_fixed.md && \
python md2docx.py temp_fixed.md -o result.docx
```

## Структура папок

```
pdf_converter/
├── pdf_to_images.py   # PDF → Images
├── ocr.py             # Images → Text  
├── correct.py         # Fix OCR errors
├── md2docx.py        # MD → Word
├── README.md          # Этот файл
└── pandoc/            # Pandoc (опционально)
```

## Требования

- Python 3.10+
- pymupdf
- pillow
- ollama
- pandoc

Модели Ollama:
```bash
ollama pull glm-ocr:latest
ollama pull translategemma:27b
```
