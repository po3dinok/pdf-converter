# -*- coding: utf-8 -*-
import os
import sys
import subprocess
import tempfile
import shutil
from pathlib import Path
import time
import re
import argparse
import threading
import requests
import json

STREAM_TIMEOUT = 600
OCR_RETRIES = 3

if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    os.system('chcp 65001 >nul')

try:
    import fitz
    from PIL import Image
except ImportError:
    print("pip install pymupdf pillow")
    sys.exit(1)

try:
    import ollama
except ImportError:
    print("pip install ollama")
    sys.exit(1)

PANDOC_PATH = str(Path.home() / "Desktop" / "pandoc" / "pandoc-3.9" / "pandoc.exe")
if not os.path.exists(PANDOC_PATH):
    PANDOC_PATH = "pandoc"

OUTPUT_DIR = Path.home() / "Desktop" / "pdf_converter_output"
OUTPUT_DIR.mkdir(exist_ok=True)

DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "os.getenv("DEEPSEEK_API_KEY", "")")

CHUNK_MAX_TOKENS = 500
CHUNK_OVERLAP_LINES = 0


def stream_request(url: str, headers: dict, data: dict):
    """Отправляет запрос с стримингом и yields чанки"""
    try:
        resp = requests.post(url, headers=headers, json=data, stream=True, timeout=600)
        resp.raise_for_status()
        
        for line in resp.iter_lines():
            if line:
                line = line.decode('utf-8')
                if line.startswith('data: '):
                    data_str = line[6:]
                    if data_str == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data_str)
                        if 'choices' in chunk and chunk['choices']:
                            delta = chunk['choices'][0].get('delta', {})
                            if 'content' in delta:
                                yield delta['content']
                    except:
                        pass
    except Exception as e:
        yield f"[ERROR: {e}]"


def deepseek_postprocess(text: str) -> str:
    """Постобработка текста через DeepSeek API: восстановление Markdown, исправление OCR ошибок"""
    if not text.strip():
        return ""
    
    url = "https://api.deepseek.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }
    
    prompt = f"""Исправь ошибки OCR, грамматику и синтаксис в тексте ниже. Улучши markdown форматирование, но сохрани всё содержание без изменений.

Правила:
1. Исправь ошибки OCR: опечатки, слипшиеся слова, пропущенные знаки препинания
2. Проверь и исправь грамматику и синтаксис (немецкий и английский тексты)
3. Улучши форматирование:
   - Исправь структуру заголовков: проверь иерархию (#, ##, ###)
   - Разбей на абзацы для читаемости
   - Добавь списки (маркированные - и нумерованные 1., 2.) где уместно
   - Примени **жирный** и *курсив* для акцентов
   - Оформи код и цитаты в блоки (```code```, `inline code`, > цитата)
   - НЕ добавляй разделители ---
   - Исправь синтаксис ссылок и изображений
   - Удали лишние пробелы и переносы строк (визуальный мусор)
4. Сохрани все числа, формулы, технические термины, имена собственные
5. Удали служебную информацию: номера страниц, повторяющиеся колонтитулы
6. Не переформулируй текст, не меняй смысл, не добавляй новый контент
7. Сохрани оригинальные языки (немецкий, английский) без перевода
8. ВЫХОДНОЙ ФОРМАТ: только plain text с markdown разметкой, НЕ оборачивай в ```markdown блок

ВАЖНЫЕ ПРАВИЛА ДЛЯ ИЗОБРАЖЕНИЙ И ТАБЛИЦ:
- Сохраняй положение картинок и таблиц в тексте - НЕ перемещай их, сохраняй привязку к абзацам
- Форматируй подписи к рисункам как в примере: > **Рисунок X:** Название (Автор фото)
- Таблицы: адаптируй к нужному формату с сохранением смысла, не используй multicolumn если в оригинале его нет
- Форматируй таблицы в markdown (| и ---), сохрани структуру

ПРИМЕР ПРАВИЛЬНОГО ФОРМАТИРОВАНИЯ (Glasbau 2021):
```
# Nachhaltige Fassadensysteme – Beispiele aus Forschung und Praxis

Lucio Blandini¹,², Giulia Peretti³, Florian Starz²

¹ Institut für Leichtbau Entwerfen und Konstruieren (ILEK), Universität Stuttgart, Pfaffenwaldring 14, 70569 Stuttgart, Deutschland
² Werner Sobek AG, Albstraße 14, 70597 Stuttgart, Deutschland
³ Werner Sobek Green Technologies GmbH (WSGT), Albstraße 14, 70597 Stuttgart, Deutschland

**Abstract**

Glasfassaden spielen in der modernen Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen и bringen Tageslicht nach innen. Diese Transparenz bringt aber также различные bauphysikalische и energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist больше denn je zwingend erforderlich, что также das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten Ressourcenverbrauchs и für больше чем одна треть выбросов парниковых газов [1].

### 1.1 Simulation und Modellierung in der Planung

Immer präzisere и leistungsfähigere Modellierungs- und Simulationsprogramme unterstützen bei der Planung solcher Systemkombinationen и tragen zur Optimierung des Fassadenbereichs bei.

> **Bild 1:** Renderings des Demonstrator-Hochhauses (ILEK)
> *[Bildbeschreibung: Visualisierung eines futuristischen, schlanken Hochhauses mit einer hochgradig transparenten и modular wirkenden Fassade.]*

Vierzehn Institute der Universität Stuttgart aus den Fakultäten Architektur, Bauingenieurwesen, Maschinenbau, Informatik и Flugzeugbau haben sich zusammengeschlossen, um solche Systeme zu erforschen и in die baupraktische Anwendung zu bringen.
```
# Nachhaltige Fassadensysteme – Beispiele aus Forschung und Praxis

Lucio Blandini¹,², Giulia Peretti³, Florian Starz²

¹ Institut für Leichtbau Entwerfen und Konstruieren (ILEK), Universität Stuttgart, Pfaffenwaldring 14, 70569 Stuttgart, Deutschland
² Werner Sobek AG, Albstraße 14, 70597 Stuttgart, Deutschland
³ Werner Sobek Green Technologies GmbH (WSGT), Albstraße 14, 70597 Stuttgart, Deutschland

**Abstract**

Glasfassaden spielen in der modernen Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen und bringen Tageslicht nach innen. Diese Transparenz bringt aber auch verschiedene bauphysikalische und energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist mehr denn je zwingend erforderlich, dass auch das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten Ressourcenverbrauchs und für mehr als ein Drittel der Treibhausgasemissionen [1].

### 1.1 Simulation und Modellierung in der Planung

Immer präzisere und leistungsfähigere Modellierungs- und Simulationsprogramme unterstützen bei der Planung solcher Systemkombinationen und tragen zur Optimierung des Fassadenbereichs bei.

> **Bild 1:** Renderings des Demonstrator-Hochhauses (ILEK)
> *[Bildbeschreibung: Visualisierung eines futuristischen, schlanken Hochhauses mit einer hochgradig transparenten und modular wirkenden Fassade.]*

Vierzehn Institute der Universität Stuttgart aus den Fakultäten Architektur, Bauingenieurwesen, Maschinenbau, Informatik und Flugzeugbau haben sich zusammengeschlossen, um solche Systeme zu erforschen und in die baupraktische Anwendung zu bringen.
```

Текст для обработки:
{text}

Исправленный текст:"""
    
    messages = [
        {"role": "system", "content": "Ты эксперт по научным текстам и Markdown форматированию."},
        {"role": "user", "content": prompt}
    ]
    
    data = {"model": "deepseek-chat", "messages": messages, "temperature": 0.1, "stream": True}
    
    result = ""
    for chunk in stream_request(url, headers, data):
        print(chunk, end="", flush=True)
        result += chunk
    
    return result


def deepseek_translate(text: str, target_lang: str = "Russian") -> str:
    """Перевод текста через DeepSeek API с сохранением Markdown форматирования (язык определяется автоматически)"""
    if not text.strip():
        return ""
    
    url = "https://api.deepseek.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        "Content-Type": "application/json"
    }
    
    prompt = f"""Переведи текст на {target_lang}, сохраняя ВСЁ Markdown форматирование и стандарт научных статей. Язык исходного текста определи автоматически.

СТАНДАРТ ФОРМАТИРОВАНИЯ НАУЧНЫХ СТАТЕЙ (сохрани точно):
1. ЗАГОЛОВОК СТАТЬИ: # Название статьи (не переводи если это название научной работы, только если указано иначе)
2. АВТОРЫ: не переводи имена авторов, сохрани сноски цифрами: Автор¹, Соавтор²,³
3. АБСТРАКТ: **Abstract** (оставь как есть), переведи текст абстракта
4. КЛЮЧЕВЫЕ СЛОВА: **Schlagwörter:** и **Keywords:** (оставь эти заголовки), переведи только списки слов
5. РАЗДЕЛЫ: ## 1 Einleitung → ## 1 Введение (сохрани номер и структуру ##, переведи только название)
6. ПОДРАЗДЕЛЫ: ### 2.1 Unser Neues Haus 2.0, Wien → ### 2.1 Наш новый дом 2.0, Вена (сохрани номер ###, переведи название)
7. ПОДПИСИ К КАРТИНКАМ: строго сохрани формат:
   > **Bild X:** Название (Автор фото) → > **Рисунок X:** Название (Автор фото)  
   > *[Bildbeschreibung: описание картинки]*
   (переведи "Bild" → "Рисунок" или "Изображение", переведи название и описание, сохрани жирный ** и курсив *)
8. ВЫДЕЛЕНИЕ ТЕРМИНОВ: сохрани **жирное выделение** для важных терминов
9. ФОРМУЛЫ: не переводи формулы, математические обозначения, LaTeX нотацию
10. ПРОФЕССИОНАЛЬНАЯ ТИПОГРАФИКА: сохрани точные кавычки, тире, специальные символы

ВАЖНЫЕ ПРАВИЛА ПЕРЕВОДА:
1. Сохрани всю разметку: заголовки (##, ###), списки (-, *), таблицы (| и ---), формулы ($...$ inline, $$...$$ block), жирный (**), курсив (*)
2. Переводи ТОЛЬКО текстовое содержимое, не трогай разметку, формулы, технические обозначения
3. Числа, даты, единицы измерения оставь без изменений
4. Технические термины переведи адекватно, если нет точного перевода — оставь оригинал в скобках
5. Сохрани структуру документа точно
6. НИКОГДА не сокращай и не удаляй никакие части текста — переводи ВЕСЬ текст полностью без пропусков
7. Если текст длинный, выдавай полный перевод, не обрывай на полуслове

Исходный текст:
{text}

Перевод:"""
    
    messages = [
        {"role": "system", "content": "Ты профессиональный переводчик научной литературы."},
        {"role": "user", "content": prompt}
    ]
    
    data = {"model": "deepseek-chat", "messages": messages, "temperature": 0.2, "stream": True}
    
    result = ""
    for chunk in stream_request(url, headers, data):
        print(chunk, end="", flush=True)
        result += chunk
    
    return result


def split_text_into_chunks(text, max_tokens=CHUNK_MAX_TOKENS, separator=None):
    # Если задан разделитель - разбиваем по нему
    if separator is not None:
        chunks = [chunk.strip() for chunk in text.split(separator) if chunk.strip()]
        return chunks
    
    paragraphs = text.split('\n\n')
    chunks = []
    current_chunk = []
    current_size = 0
    
    for para in paragraphs:
        para_size = len(para.split())
        if current_size + para_size > max_tokens and current_chunk:
            chunks.append('\n\n'.join(current_chunk))
            current_chunk = []
            current_size = 0
        
        current_chunk.append(para)
        current_size += para_size
    
    if current_chunk:
        chunks.append('\n\n'.join(current_chunk))
    
    return chunks


class Spinner:
    def __init__(self):
        self.frames = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏']
        self.idx = 0
    
    def next(self):
        f = self.frames[self.idx % len(self.frames)]
        self.idx += 1
        return f


class ProgressBar:
    def __init__(self, total, desc=""):
        self.total = total
        self.current = 0
        self.desc = desc
        self.start_time = time.time()
        self.spinner = Spinner()
    
    def update(self, n=1, text=""):
        self.current += n
        self.render(text)
    
    def render(self, extra=""):
        if self.total == 0:
            pct = 100
        else:
            pct = int(100 * self.current / self.total)
        
        bar_len = 30
        filled = int(bar_len * self.current / self.total) if self.total > 0 else bar_len
        bar = '█' * filled + '░' * (bar_len - filled)
        
        elapsed = time.time() - self.start_time
        if self.current > 0:
            eta = elapsed * (self.total - self.current) / self.current
            eta_str = f"{int(eta//60)}m {int(eta%60)}s"
        else:
            eta_str = "--"
        
        spin = self.spinner.next()
        line = f"\r{spin} [{bar}] {pct}% | {self.current}/{self.total} | ETA: {eta_str} {extra}"
        print(line, end='\r')
    
    def finish(self):
        self.current = self.total
        self.render("DONE")
        print()


class LiveDisplay:
    def __init__(self):
        self.lines = []
        self.max_lines = 15
    
    def add(self, text):
        self.lines.append(text)
        if len(self.lines) > self.max_lines:
            self.lines.pop(0)
    
    def clear_screen(self):
        if sys.platform == 'win32':
            os.system('cls')
        else:
            os.system('clear')
    
    def render(self, progress_info=""):
        self.clear_screen()
        print("=" * 60)
        print("  PDF SCAN → WORD CONVERTER")
        print("=" * 60)
        if progress_info:
            print(progress_info)
        print("-" * 60)
        for line in self.lines[-self.max_lines:]:
            print(line)
        print("-" * 60)


class PDFConverter:
    def __init__(self, ocr_model='glm-ocr:latest', ocr_prompt=None, formula_mode=False,
                 deepseek_api_key=None, use_deepseek=True, translate=False,
                 target_lang="Russian",
                 dpi=200, split_mode='half', batch_size=1, output_format='docx', output_dir=None,
                 chunk_separator=None):
        self.pdf_path = None
        self.images = []
        self.temp_dir = None
        self.raw_text = ""
        self.processed_text = ""
        self.output_md = None
        self.output_docx = None
        self.output_pdf = None
        self.output_file = None
        self.total_pages = 0
        self.pages_to_process = 0
        self.live = LiveDisplay()
        self.progress = None
        self.ocr_model = ocr_model
        self.formula_mode = formula_mode
        self.use_deepseek = use_deepseek
        self.enable_translation = translate
        self.target_lang = target_lang
        self.chunk_separator = chunk_separator
        self.deepseek_api_key = deepseek_api_key or DEEPSEEK_API_KEY
        self.dpi = dpi
        self.split_mode = split_mode
        self.batch_size = batch_size
        self.output_format = output_format
        self.output_dir = Path(output_dir) if output_dir else OUTPUT_DIR
        self.output_dir.mkdir(exist_ok=True)
        if ocr_prompt:
            self.ocr_prompt = ocr_prompt
        else:
            self.ocr_prompt = self._get_default_prompt()
    
    def _get_default_prompt(self):
        if self.formula_mode:
            return '''Extract ALL text from this image in MARKDOWN format. 
Preserve: tables (use | and --- for markdown tables - NO empty lines between header and body), 
mathematical formulas (use $...$ for inline, $$...$$ for block equations), 
line breaks within paragraphs only. 
Return ONLY the extracted text with NO separators, page markers, or comments.'''
        else:
            return '''Extract ALL text from this image in MARKDOWN format. 
Preserve: tables (use | and --- for markdown tables - NO empty lines between header and body), 
formulas (use $...$ for inline, $$...$$ for block), 
line breaks within paragraphs only. 
Return ONLY the extracted text with NO separators, page markers, or comments.'''
    
    def log(self, msg):
        print(f"  → {msg}")
    
    def convert_pdf_to_images(self, pdf_path, start_page=1, end_page=None):
        self.pdf_path = pdf_path
        
        self.temp_dir = tempfile.mkdtemp(prefix="pdf_ocr_")
        
        try:
            doc = fitz.open(str(self.pdf_path))
            self.total_pages = len(doc)
            
            end_page = end_page or self.total_pages
            start_page = max(1, start_page)
            end_page = min(self.total_pages, end_page)
            self.pages_to_process = end_page - start_page + 1
            
            print(f"Converting {self.pages_to_process} pages to images (dpi={self.dpi}, split={self.split_mode})...")
            
            page_dirs = []
            for page_num in range(start_page, end_page + 1):
                page = doc[page_num - 1]
                pix = page.get_pixmap(dpi=self.dpi)
                
                page_dir = os.path.join(self.temp_dir, f"page_{page_num}")
                os.makedirs(page_dir, exist_ok=True)
                
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                width, height = img.size
                
                parts = {}
                if self.split_mode == 'none':
                    full_path = os.path.join(page_dir, "full.png")
                    img.save(full_path, "PNG")
                    parts['full'] = full_path
                elif self.split_mode == 'half':
                    half_height = height // 2
                    top_img = img.crop((0, 0, width, half_height))
                    bottom_img = img.crop((0, half_height, width, height))
                    top_path = os.path.join(page_dir, "top.png")
                    bottom_path = os.path.join(page_dir, "bottom.png")
                    top_img.save(top_path, "PNG")
                    bottom_img.save(bottom_path, "PNG")
                    parts['top'] = top_path
                    parts['bottom'] = bottom_path
                elif self.split_mode == 'thirds':
                    third_height = height // 3
                    top_img = img.crop((0, 0, width, third_height))
                    middle_img = img.crop((0, third_height, width, 2 * third_height))
                    bottom_img = img.crop((0, 2 * third_height, width, height))
                    top_path = os.path.join(page_dir, "top.png")
                    middle_path = os.path.join(page_dir, "middle.png")
                    bottom_path = os.path.join(page_dir, "bottom.png")
                    top_img.save(top_path, "PNG")
                    middle_img.save(middle_path, "PNG")
                    bottom_img.save(bottom_path, "PNG")
                    parts['top'] = top_path
                    parts['middle'] = middle_path
                    parts['bottom'] = bottom_path
                
                page_data = {'num': page_num, 'dir': page_dir}
                page_data.update(parts)
                page_dirs.append(page_data)
                
                print(f"  Converted page {page_num}/{self.pages_to_process}")
                pix = None
            
            doc.close()
            self.images = page_dirs
            total_parts = sum(len(p) - 2 for p in page_dirs)  # subtract 'num' and 'dir'
            print(f"Created {total_parts} images")
            return True
            
        except Exception as e:
            self.log(f"Error: {e}")
            return False
    
    def run_ocr(self, image_path, page_num=0, part=""):
        if not os.path.exists(image_path):
            return ""
        
        for attempt in range(1, OCR_RETRIES + 1):
            try:
                result_container = [None]
                last_chunk_time = [time.time()]
                stopped = [False]
                
                def generate():
                    try:
                        full_text = ""
                        for response in ollama.generate(
                            model=self.ocr_model,
                            prompt=self.ocr_prompt,
                            images=[image_path],
                            stream=True
                        ):
                            if stopped[0]:
                                break
                            last_chunk_time[0] = time.time()
                            print(response['response'], end='', flush=True)
                            full_text += response['response']
                        result_container[0] = full_text
                    except:
                        pass
                
                thread = threading.Thread(target=generate)
                thread.daemon = True
                thread.start()
                
                while thread.is_alive():
                    thread.join(5)
                    if time.time() - last_chunk_time[0] > STREAM_TIMEOUT:
                        print(f"\nStream stalled, retrying ({attempt}/{OCR_RETRIES})...")
                        stopped[0] = True
                        time.sleep(2)
                        break
                
                if stopped[0]:
                    continue
                
                full_text = result_container[0] or ""
                
                if full_text and len(full_text.strip()) > 10:
                    print()
                    return full_text.strip()
                else:
                    print(f"\nEmpty/low quality result, retrying ({attempt}/{OCR_RETRIES})...")
                    time.sleep(1)
                    
            except Exception as e:
                print(f"\nOCR error: {e}, retrying ({attempt}/{OCR_RETRIES})...")
        
        print(f"\nFailed after {OCR_RETRIES} attempts")
        return ""
    
    def run_ocr_all(self, part="both"):
        if not self.images:
            self.log("Error: no images!")
            return
        
        self.raw_text = ""
        
        for page_data in self.images:
            page_num = page_data['num']
            print(f"\n>>> Page {page_num}/{self.pages_to_process}")
            
            available_parts = [k for k in page_data.keys() if k not in ('num', 'dir')]
            
            if part == 'both':
                parts_to_process = available_parts
            elif part in available_parts:
                parts_to_process = [part]
            else:
                print(f"  Warning: part '{part}' not available, skipping")
                continue
            
            for part_name in parts_to_process:
                text = self.run_ocr(page_data[part_name], page_num, part_name)
                if self.raw_text and not self.raw_text.endswith('\n'):
                    self.raw_text += '\n'
                self.raw_text += text
    
    def postprocess(self):
        if not self.raw_text:
            self.log("Error: no text to process!")
            return
        
        chunks = split_text_into_chunks(self.raw_text, CHUNK_MAX_TOKENS, separator=self.chunk_separator)
        print(f"\nPost-processing: {len(chunks)} chunks")
        print(f"Using: {'DeepSeek API' if self.use_deepseek else 'Ollama (translategemma:27b)'}")
        
        all_results = []
        
        for chunk_idx, chunk_text in enumerate(chunks):
            print(f"\n--- Chunk {chunk_idx + 1}/{len(chunks)} ---")
            
            if self.use_deepseek:
                try:
                    processed = deepseek_postprocess(chunk_text)
                    if processed.strip():
                        all_results.append(processed.strip())
                        print()
                    else:
                        print(f"\nEmpty result from DeepSeek, using original")
                        all_results.append(chunk_text)
                except Exception as e:
                    print(f"\nDeepSeek error: {e}, using original")
                    all_results.append(chunk_text)
            else:
                chunk_prompt = f"""Исправь ошибки OCR, грамматику и синтаксис в тексте ниже. Улучши markdown форматирование, но сохрани всё содержание без изменений.

Правила:
1. Исправь ошибки OCR: опечатки, слипшиеся слова, пропущенные знаки препинания
2. Проверь и исправь грамматику и синтаксис (немецкий и английский тексты)
3. Улучши форматирование:
   - Исправь структуру заголовков: проверь иерархию (#, ##, ###)
   - Разбей на абзацы для читаемости
   - Добавь списки (маркированные - и нумерованные 1., 2.) где уместно
   - Примени **жирный** и *курсив* для акцентов
   - Оформи код и цитаты в блоки (```code```, `inline code`, > цитата)
   - НЕ добавляй разделители ---
   - Исправь синтаксис ссылок и изображений
   - Удали лишние пробелы и переносы строк (визуальный мусор)
4. Сохрани все числа, формулы, технические термины, имена собственные
5. Удали служебную информацию: номера страниц, повторяющиеся колонтитулы
6. Форматируй подписи к рисункам и таблицам в markdown
7. Не переформулируй текст, не меняй смысл, не добавляй новый контент
8. Сохрани оригинальные языки (немецкий, английский) без перевода
9. ВЫХОДНОЙ ФОРМАТ: только plain text с markdown разметкой, НЕ оборачивай в ```markdown блок
10. ВАЖНО: Сохраняй положение картинок и таблиц в тексте - НЕ перемещай их, сохраняй привязку к абзацам

ПРИМЕР ПРАВИЛЬНОГО ФОРМАТИРОВАНИЯ (Glasbau 2021):
```
# Nachhaltige Fassadensysteme – Beispiele aus Forschung und Praxis

Lucio Blandini¹,², Giulia Peretti³, Florian Starz²

¹ Institut für Leichtbau Entwerfen und Konstruieren (ILEK), Universität Stuttgart, Pfaffenwaldring 14, 70569 Stuttgart, Deutschland
² Werner Sobek AG, Albstraße 14, 70597 Stuttgart, Deutschland
³ Werner Sobek Green Technologies GmbH (WSGT), Albstraße 14, 70597 Stuttgart, Deutschland

**Abstract**

Glasfassaden spielen in der modernen Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen und bringen Tageslicht nach innen. Diese Transparenz bringt aber auch verschiedene bauphysikalische und energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist mehr denn je zwingend erforderlich, dass auch das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten Ressourcenverbrauchs und für mehr als ein Drittel der Treibhausgasemissionen [1].

### 1.1 Simulation und Modellierung in der Planung

Immer präzisere und leistungsfähigere Modellierungs- und Simulationsprogramme unterstützen bei der Planung solcher Systemkombinationen und tragen zur Optimierung des Fassadenbereichs bei.

> **Bild 1:** Renderings des Demonstrator-Hochhauses (ILEK)
> *[Bildbeschreibung: Visualisierung eines futuristischen, schlanken Hochhauses mit einer hochgradig transparenten und modular wirkenden Fassade.]*

Vierzehn Institute der Universität Stuttgart aus den Fakultäten Architektur, Bauingenieurwesen, Maschinenbau, Informatik und Flugzeugbau haben sich zusammengeschlossen, um solche Systeme zu erforschen und in die baupraktische Anwendung zu bringen.
```

Текст:
{chunk_text}

Исправленный текст:"""
                
                for attempt in range(1, OCR_RETRIES + 1):
                    try:
                        result_container = [""]
                        last_chunk_time = [time.time()]
                        stopped = [False]
                        
                        def generate():
                            try:
                                full_text = ""
                                for response in ollama.generate(
                                    model='translategemma:27b',
                                    prompt=chunk_prompt,
                                    stream=True
                                ):
                                    if stopped[0]:
                                        break
                                    last_chunk_time[0] = time.time()
                                    print(response['response'], end='', flush=True)
                                    full_text += response['response']
                                result_container[0] = full_text
                            except:
                                pass
                        
                        thread = threading.Thread(target=generate)
                        thread.daemon = True
                        thread.start()
                        
                        while thread.is_alive():
                            thread.join(5)
                            if time.time() - last_chunk_time[0] > STREAM_TIMEOUT:
                                print(f"\nStream stalled on chunk {chunk_idx + 1}, retrying ({attempt}/{OCR_RETRIES})...")
                                stopped[0] = True
                                time.sleep(2)
                                break
                        
                        if stopped[0]:
                            continue
                        
                        full_text = result_container[0] or ""
                        
                        if full_text.strip():
                            all_results.append(full_text.strip())
                            print()
                            break
                        else:
                            print(f"\nEmpty result on chunk {chunk_idx + 1}, retrying ({attempt}/{OCR_RETRIES})...")
                            time.sleep(1)
                            
                    except Exception as e:
                        print(f"\nError on chunk {chunk_idx + 1}: {e}, retrying ({attempt}/{OCR_RETRIES})...")
                
                else:
                    print(f"\nFailed chunk {chunk_idx + 1} - using original")
                    all_results.append(chunk_text)
        
        self.processed_text = '\n\n'.join(all_results)
        self.processed_text = self._cleanup_tables(self.processed_text)
        print(f"\nPost-processing complete")
    
    def translate(self):
        if not self.processed_text:
            self.log("Error: no text to translate!")
            return
        
        print(f"\nTranslation: Auto-detected → {self.target_lang}")
        print(f"Using: DeepSeek API")
        
        chunks = split_text_into_chunks(self.processed_text, CHUNK_MAX_TOKENS, separator=self.chunk_separator)
        print(f"Translating: {len(chunks)} chunks")
        
        all_results = []
        
        for chunk_idx, chunk_text in enumerate(chunks):
            print(f"\n--- Translate chunk {chunk_idx + 1}/{len(chunks)} ---")
            
            try:
                translated = deepseek_translate(
                    chunk_text, 
                    target_lang=self.target_lang
                )
                if translated.strip():
                    all_results.append(translated.strip())
                    print()
                else:
                    print(f"\nEmpty translation, using original")
                    all_results.append(chunk_text)
            except Exception as e:
                print(f"\nTranslation error: {e}, using original")
                all_results.append(chunk_text)
        
        self.processed_text = '\n\n'.join(all_results)
        print(f"\nTranslation complete")
        print(f"Translated text length: {len(self.processed_text)}")
    
    def _cleanup_tables(self, text):
        blocks = text.split('\n\n')
        unique_blocks = []
        seen_blocks = set()
        
        for block in blocks:
            block_stripped = block.strip()
            if block_stripped and block_stripped not in seen_blocks:
                seen_blocks.add(block_stripped)
                unique_blocks.append(block)
        
        text = '\n\n'.join(unique_blocks)
        
        text = re.sub(r'```\s*\|', '|', text)
        text = re.sub(r'\|```', '', text)
        text = re.sub(r'```\n*', '', text)
        text = re.sub(r'\n*```', '', text)
        text = re.sub(r'(\|[-]+\|)\n+(\|[^|])', r'\1\n\2', text)
        return text
    
    def _group_by_paragraphs(self, text):
        text = re.sub(r'\.\n\n+', '.\n\n', text)
        text = re.sub(r'(\S)\n(\S)', r'\1 \2', text)
        return text
            
    def save_md(self, filename=None):
        if not self.processed_text and not self.raw_text:
            self.log("Error: no text to save!")
            return
        
        if self.processed_text:
            text = self.processed_text
            fname = filename or (self.pdf_path.stem + "_processed.md" if self.pdf_path else "output.md")
        else:
            text = self.raw_text
            fname = filename or (self.pdf_path.stem + "_raw.md" if self.pdf_path else "output.md")
        
        if not fname.endswith('.md'):
            fname += '.md'
        
        self.output_md = self.output_dir / fname
        
        text = self._cleanup_tables(text)
        
        with open(self.output_md, 'w', encoding='utf-8') as f:
            f.write(text)
        
        self.log(f"Saved: {self.output_md.name}")
    
    def convert_to_word(self):
        if not self.output_md or not os.path.exists(self.output_md):
            self.log("MD not found!")
            return
        
        import time
        timestamp = time.strftime("%H%M%S")
        default_name = f"{self.output_md.stem}_{timestamp}.docx"
        self.output_docx = self.output_dir / default_name
        
        try:
            cmd = [
                PANDOC_PATH, 
                str(self.output_md), 
                "-o", 
                str(self.output_docx),
                "--wrap=none",
                "--standalone",
                "--mathml",
                "-f", "markdown+raw_tex"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and os.path.exists(self.output_docx):
                print(f"\n✓ Word saved: {self.output_docx.name}")
                self.open_file(self.output_docx)
            else:
                print(f"\n✗ Pandoc error: {result.stderr}")
                
        except Exception as e:
            self.log(f"Error: {e}")
    
    def open_file(self, filepath):
        if not os.path.exists(filepath):
            return
        try:
            if sys.platform == 'win32':
                os.startfile(filepath)
            elif sys.platform == 'darwin':
                subprocess.run(['open', filepath])
            else:
                subprocess.run(['xdg-open', filepath])
        except Exception as e:
            self.log(f"Could not open file: {e}")
    
    def save_output(self, filename=None):
        if not self.processed_text and not self.raw_text:
            self.log("Error: no text to save!")
            return
        
        self.save_md(filename)
        
        if self.output_format == 'md':
            self.output_file = self.output_md
            print(f"  MD saved: {self.output_file.name}")
        elif self.output_format == 'txt':
            txt_path = self.output_dir / (self.output_md.stem + ".txt")
            text = self.processed_text if self.processed_text else self.raw_text
            with open(txt_path, 'w', encoding='utf-8') as f:
                f.write(text)
            self.output_file = txt_path
            print(f"  TXT saved: {self.output_file.name}")
            self.open_file(txt_path)
        elif self.output_format == 'docx':
            self.convert_to_word()
            self.output_file = self.output_docx
        elif self.output_format == 'pdf':
            self._convert_to_pdf()
            self.output_file = self.output_pdf
        else:
            print(f"  Unknown output format: {self.output_format}, defaulting to MD")
            self.output_file = self.output_md
    
    def _convert_to_pdf(self):
        if not self.output_md or not os.path.exists(self.output_md):
            self.log("MD not found!")
            return
        
        import time
        timestamp = time.strftime("%H%M%S")
        pdf_name = f"{self.output_md.stem}_{timestamp}.pdf"
        pdf_path = self.output_dir / pdf_name
        
        try:
            cmd = [
                PANDOC_PATH,
                str(self.output_md),
                "-o",
                str(pdf_path),
                "--wrap=none",
                "--standalone",
                "--mathml",
                "-f", "markdown+raw_tex",
                "--pdf-engine=xelatex"
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and os.path.exists(pdf_path):
                self.output_pdf = pdf_path
                print(f"\n✓ PDF saved: {self.output_pdf.name}")
                self.open_file(self.output_pdf)
            else:
                print(f"\n✗ Pandoc PDF error: {result.stderr}")
        except Exception as e:
            self.log(f"Error converting to PDF: {e}")
    
    def run_full_cycle(self, pdf_path, page_range=None, skip_postprocess=False):
        print("\n" + "=" * 50)
        print("  PDF SCAN → WORD CONVERTER")
        print("=" * 50)
        
        start = time.time()
        
        if page_range:
            start_page, end_page = page_range
        else:
            start_page, end_page = 1, None
        
        print(f"\n  PDF: {pdf_path.name}")
        print(f"  Pages: {start_page}-{end_page or 'all'}")
        print("-" * 50)
        
        self.convert_pdf_to_images(pdf_path, start_page, end_page)
        
        print("\n--- [2/6] OCR ---")
        self.run_ocr_all("both")
        
        print("\n--- [3/6] Group paragraphs ---")
        self.raw_text = self._group_by_paragraphs(self.raw_text)
        
        raw_output = self.output_dir / (pdf_path.stem + "_raw.md")
        with open(raw_output, 'w', encoding='utf-8') as f:
            f.write(self.raw_text)
        print(f"  Saved raw: {raw_output.name}")
        
        if skip_postprocess:
            print("\n--- [4/6] Post-process ---")
            print("  (skipped)")
            self.processed_text = self.raw_text
        else:
            print("\n--- [4/6] Post-process ---")
            self.postprocess()
        
        if self.enable_translation:
            print("\n--- [5/6] Translation ---")
            self.translate()
        else:
            print("\n--- [5/6] Translation ---")
            print("  (skipped)")
        
        print(f"\n--- [6/6] Save → {self.output_format.upper()} ---")
        self.save_output()
        
        elapsed = time.time() - start
        
        print("\n" + "=" * 50)
        print(f"  DONE! Time: {elapsed/60:.1f} min")
        if self.output_file:
            print(f"  → {self.output_file.name}")
        print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description='PDF Scan to Word Converter')
    parser.add_argument('pdf', nargs='?', help='Path to PDF file')
    parser.add_argument('-p', '--pages', type=str, default='1-end', 
                        help='Pages to process (e.g., "1-5" or "1" or "all", default: 1-end)')
    parser.add_argument('--skip-postprocess', action='store_true',
                        help='Skip post-processing step')
    parser.add_argument('--load-raw', type=str, default=None,
                        help='Load raw OCR text from file instead of running OCR')
    parser.add_argument('-o', '--output', type=str, default=None,
                        help='Output filename')
    parser.add_argument('-m', '--model', type=str, default='glm-ocr:latest',
                        help='Ollama model for OCR (default: glm-ocr:latest)')
    parser.add_argument('--formula-mode', action='store_true',
                        help='Use enhanced prompt for mathematical formulas')
    parser.add_argument('--prompt', type=str, default=None,
                        help='Custom prompt for OCR (overrides formula-mode)')
    parser.add_argument('--deepseek-key', type=str, default=None,
                        help='DeepSeek API key (default: env DEEPSEEK_API_KEY or hardcoded)')
    parser.add_argument('--no-deepseek', action='store_false', dest='use_deepseek',
                        help='Disable DeepSeek API for post-processing (use Ollama instead)')
    parser.add_argument('--translate', action='store_true',
                        help='Enable translation to Russian')
    parser.add_argument('--target-lang', type=str, default='Russian',
                        help='Target language for translation (default: Russian)')
    parser.add_argument('--output-dir', type=str, default=None,
                        help='Custom output directory (default: ~/Desktop/pdf_converter_output)')
    parser.add_argument('--batch-size', type=int, default=1,
                        help='Number of pages to process in parallel (default: 1, sequential)')
    parser.add_argument('--postprocess-only', type=str, default=None,
                        help='Load raw OCR text from file and run only post-processing (skip OCR)')
    parser.add_argument('--translate-only', type=str, default=None,
                        help='Load processed text from file and run only translation (skip OCR and post-processing)')
    parser.add_argument('--output-format', type=str, default='docx', choices=['md', 'docx', 'txt', 'pdf'],
                        help='Output format: md (Markdown), docx (Word), txt (plain text), pdf (PDF) (default: docx)')
    
    args = parser.parse_args()
    
    # Import new pipeline (lazy import to avoid dependency if not used)
    from pdf_converter.config import ConverterConfig
    from pdf_converter.pipeline import PDFConverterPipeline
    from pdf_converter.utils.logging import setup_logging
    import logging
    
    # Setup logging
    setup_logging(level=logging.INFO)
    
    # Map arguments to config
    config_dict = {
        'ocr_model': args.model,
        'ocr_prompt': args.prompt,
        'formula_mode': args.formula_mode,
        'dpi': args.dpi,
        'split_mode': args.split_mode,
        'batch_size': args.batch_size,
        'use_deepseek': args.use_deepseek,
        'deepseek_api_key': args.deepseek_key,
        'enable_translation': args.translate,
        'skip_postprocess': args.skip_postprocess,
        'target_lang': args.target_lang,
        'output_format': args.output_format,
        'output_dir': args.output_dir,
    }
    # Remove None values
    config_dict = {k: v for k, v in config_dict.items() if v is not None}
    config = ConverterConfig.from_dict(config_dict)
    
    # Determine mode
    if args.translate_only:
        mode = "translate_only"
        input_file = Path(args.translate_only)
    elif args.postprocess_only:
        mode = "postprocess_only"
        input_file = Path(args.postprocess_only)
    elif args.load_raw:
        mode = "load_raw"
        input_file = Path(args.load_raw)
    else:
        mode = "full"
        input_file = None
    
    # Validate
    if mode == "full" and not args.pdf:
        pdf_file = Path.home() / "Desktop" / "Савицкий скан.pdf"
        print(f"No PDF specified, using default: {pdf_file}")
        if not pdf_file.exists():
            print(f"File not found: {pdf_file}")
            print("Please specify a PDF file.")
            sys.exit(1)
    else:
        pdf_file = Path(args.pdf) if args.pdf else None
    
    pipeline = PDFConverterPipeline(config)
    
    try:
        if mode == "full":
            if not pdf_file.exists():
                print(f"File not found: {pdf_file}")
                sys.exit(1)
            
            # Parse page range
            def parse_page_range(pages_arg, total_pages=None):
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
            
            start_page, end_page = parse_page_range(args.pages)
            
            result = pipeline.convert(pdf_file, start_page, end_page)
            print(f"Conversion completed: {result['output_file']}")
            
        elif mode == "translate_only":
            pipeline.process_only(input_file, is_raw=False)
            print(f"Translation completed: {pipeline.output_file}")
        elif mode == "postprocess_only":
            pipeline.process_only(input_file, is_raw=True)
            print(f"Post-processing completed: {pipeline.output_file}")
        elif mode == "load_raw":
            with open(input_file, 'r', encoding='utf-8') as f:
                raw_text = f.read()
            pipeline.raw_text = raw_text
            print(f"Loaded raw text: {len(raw_text)} chars")
            if not args.skip_postprocess:
                pipeline._postprocess_text()
            if config.enable_translation:
                pipeline._translate_text()
            pipeline._save_output(input_file)
            print(f"Processing completed: {pipeline.output_file}")
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
