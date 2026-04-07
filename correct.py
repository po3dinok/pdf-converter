#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Text Corrector - Исправление OCR текста через AI
Исправляет ошибки OCR, таблицы, формулы, пунктуацию
"""
import os
import sys
import argparse
import re
import threading
import time
from pathlib import Path

STREAM_TIMEOUT = 600
CHUNK_MAX_TOKENS = 500
CORRECTION_RETRIES = 3

try:
    import ollama
except ImportError:
    print("Install: pip install ollama")
    sys.exit(1)


DEFAULT_PROMPT = """Исправь ошибки OCR, грамматику и синтаксис в тексте ниже. Улучши markdown форматирование, но сохрани всё содержание без изменений.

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
² Werner Sobek AG, Albstraße 14, 70597 Stuttgart, Германия
³ Werner Sobek Green Technologies GmbH (WSGT), Albstraße 14, 70597 Stuttgart, Германия

**Abstract**

Glasfassaden spielen in der modernen Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen и bringen Tageslicht nach innen. Diese Transparenz bringt aber также различные bauphysikalische и energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist mehr denn je zwingend erforderlich, dass также das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten ресурсопотребления и для более чем одной трети выбросов парниковых газов [1].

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

Es ist mehr denn je zwingend erforderlich, dass auch das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten ресурсопотребления и для более чем одной трети выбросов парниковых газов [1].

### 1.1 Simulation und Modellierung in der Planung

Immer präzisere und leistungsfähigere Modellierungs- und Simulationsprogramme unterstützen bei der Planung solcher Systemkombinationen und tragen zur Optimierung des Fassadenbereichs bei.

> **Bild 1:** Renderings des Demonstrator-Hochhauses (ILEK)
> *[Bildbeschreibung: Visualisierung eines futuristischen, schlanken Hochhauses mit einer hochgradig transparenten und modular wirkenden Fassade.]*

Vierzehn Institute der Universität Stuttgart aus den Fakultäten Architektur, Bauingenieurwesen, Maschinenbau, Informatik und Flugzeugbau haben sich zusammengeschlossen, um solche Systeme zu erforschen und in die baupraktische Anwendung zu bringen.
```

Текст:
{text}

Исправленный текст:"""


def split_text_into_chunks(text, max_tokens=CHUNK_MAX_TOKENS, separator=None):
    """Разбивает текст на чанки по абзацам или по пользовательскому разделителю"""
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


class Corrector:
    def __init__(self, model="translategemma:27b"):
        self.model = model
        self.stream_timeout = STREAM_TIMEOUT
    
    def correct_chunk(self, text, prompt=None, show_progress=True):
        """Исправляет один чанк текста"""
        if not text.strip():
            return text
        
        if prompt is None:
            prompt = DEFAULT_PROMPT
        
        prompt = prompt.format(text=text)
        
        for attempt in range(1, CORRECTION_RETRIES + 1):
            try:
                result_container = [""]
                last_chunk_time = [time.time()]
                stopped = [False]
                
                def generate():
                    try:
                        full_text = ""
                        for response in ollama.generate(
                            model=self.model,
                            prompt=prompt,
                            stream=True
                        ):
                            if stopped[0]:
                                break
                            last_chunk_time[0] = time.time()
                            if show_progress:
                                print(response['response'], end='', flush=True)
                            full_text += response['response']
                        result_container[0] = full_text
                    except Exception as e:
                        if show_progress:
                            print(f"Error: {e}")
                
                thread = threading.Thread(target=generate)
                thread.daemon = True
                thread.start()
                
                while thread.is_alive():
                    thread.join(5)
                    if time.time() - last_chunk_time[0] > self.stream_timeout:
                        if show_progress:
                            print(f"\nStream stalled, retrying ({attempt}/{CORRECTION_RETRIES})...")
                        stopped[0] = True
                        time.sleep(2)
                        break
                
                if stopped[0]:
                    continue
                
                full_text = result_container[0] or ""
                
                if full_text.strip():
                    if show_progress:
                        print()
                    return full_text.strip()
                else:
                    if show_progress:
                        print(f"\nEmpty result, retrying ({attempt}/{CORRECTION_RETRIES})...")
                    time.sleep(1)
                    
            except Exception as e:
                if show_progress:
                    print(f"\nError: {e}, retrying ({attempt}/{CORRECTION_RETRIES})...")
        
        return text
    
    def correct_text(self, text, prompt=None, show_progress=True, separator=None):
        """Исправляет весь текст, разбивая на чанки"""
        chunks = split_text_into_chunks(text, CHUNK_MAX_TOKENS, separator=separator)
        
        if show_progress:
            print(f"Processing {len(chunks)} chunks...")
        
        all_results = []
        
        for chunk_idx, chunk_text in enumerate(chunks):
            if show_progress:
                print(f"\n--- Chunk {chunk_idx + 1}/{len(chunks)} ---")
            
            corrected = self.correct_chunk(chunk_text, prompt, show_progress)
            all_results.append(corrected)
        
        result = '\n\n'.join(all_results)
        result = self.cleanup_tables(result)
        
        return result
    
    def cleanup_tables(self, text):
        """Очищает таблицы от мусора"""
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


def main():
    global CHUNK_MAX_TOKENS, CORRECTION_RETRIES
    parser = argparse.ArgumentParser(
        description="Correct: Исправляет OCR текст через AI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python correct.py input.md                     Исправить и сохранить
  python correct.py raw.txt -o fixed.md         Свое имя вывода
  python correct.py text.txt --no-cleanup       Без очистки таблиц
  python correct.py text.txt -m llama3         Другая модель
  python correct.py text.txt -t 120            Timeout 120 сек
  python correct.py text.txt -c 1000           Чанк 1000 токенов
        """
    )
    parser.add_argument('input', help='Входной текстовый/markdown файл')
    parser.add_argument('-o', '--output', help='Выходной файл')
    parser.add_argument('-m', '--model', default='translategemma:27b',
                        help='Модель Ollama (по умолчанию: translategemma:27b)')
    parser.add_argument('-p', '--prompt', help='Путь к файлу с промптом')
    parser.add_argument('--no-cleanup', action='store_true',
                        help='Пропустить очистку таблиц')
    parser.add_argument('-c', '--chunk-size', type=int, default=CHUNK_MAX_TOKENS,
                         help=f'Размер чанка в токенах (по умолчанию: {CHUNK_MAX_TOKENS})')
    parser.add_argument('--chunk-separator', type=str, default=None,
                         help='Пользовательский разделитель для разбиения текста на чанки (если указан, игнорируется chunk-size)')
    parser.add_argument('-t', '--timeout', type=int, default=60,
                        help='Таймаут стрима в секундах (по умолчанию: 60)')
    parser.add_argument('-r', '--retries', type=int, default=3,
                        help='Количество попыток при ошибке (по умолчанию: 3)')
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='Минимальный вывод')
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    
    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        sys.exit(1)
    
    with open(input_path, 'r', encoding='utf-8') as f:
        text = f.read()
    
    if not args.quiet:
        print(f"Input: {input_path}")
        print(f"Chars: {len(text)}")
        print(f"Model: {args.model}")
        print(f"Timeout: {args.timeout}s")
        print("-" * 40)
    
    prompt = None
    if args.prompt:
        prompt_path = Path(args.prompt)
        if prompt_path.exists():
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt = f.read()
            if not args.quiet:
                print(f"Prompt: {prompt_path.name}")
    
    corrector = Corrector(model=args.model)
    corrector.stream_timeout = args.timeout
    CORRECTION_RETRIES = args.retries
    
    if args.chunk_size != CHUNK_MAX_TOKENS:
        CHUNK_MAX_TOKENS = args.chunk_size
    
    corrected_text = corrector.correct_text(text, prompt=prompt, show_progress=not args.quiet, separator=args.chunk_separator)
    
    if not args.no_cleanup:
        corrected_text = corrector.cleanup_tables(corrected_text)
    
    if args.output:
        output_path = Path(args.output)
    else:
        output_path = input_path.parent / f"{input_path.stem}_corrected{input_path.suffix}"
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(corrected_text)
    
    if args.quiet:
        print(output_path)
    else:
        print(f"\n[OK] Saved: {output_path}")
        print(f"Chars: {len(corrected_text)}")


if __name__ == "__main__":
    main()
