# -*- coding: utf-8 -*-
"""Процессор текста (постобработка OCR)."""
import re
import sys
import time
import threading
from typing import List, Optional, Dict, Any

import ollama

from ..interfaces.base import ITextProcessor
from ..exceptions import PostProcessingError
from ..utils.logging import logger, LogContext
from ..utils.api_client import DeepSeekClient, get_deepseek_client
from ..config import OCR_RETRIES, STREAM_TIMEOUT, CHUNK_MAX_TOKENS


def split_text_into_chunks(text: str, max_tokens: int = CHUNK_MAX_TOKENS, separator: Optional[str] = None) -> List[str]:
    """
    Разделяет текст на чанки по токенам (приблизительно по словам) или по пользовательскому разделителю.
    Умная логика: если текст < 20K токенов - обрабатывать целиком,
    иначе разбивать на чанки по max_tokens.
    
    Args:
        text: Исходный текст
        max_tokens: Максимальное количество токенов в чанке
        separator: Пользовательский разделитель для разбиения текста (если None - разбиение по токенам)
        
    Returns:
        Список чанков
    """
    # Если задан разделитель - разбиваем по нему
    if separator is not None:
        # Убираем возможные окружающие кавычки из разделителя (bash может передать "'$$CHUNK$$'")
        original_separator = separator
        if (separator.startswith("'") and separator.endswith("'")) or (separator.startswith('"') and separator.endswith('"')):
            separator = separator[1:-1]
            logger.debug(f"Убраны кавычки вокруг разделителя: '{original_separator}' -> '{separator}'")
        
        logger.debug(f"split_text_into_chunks: separator = {repr(separator)}")
        logger.debug(f"split_text_into_chunks: separator length = {len(separator)}")
        # Проверим, есть ли разделитель в тексте
        if separator in text:
            logger.debug(f"Разделитель найден в тексте")
            # Дополнительная отладка: сколько раз встречается
            count = text.count(separator)
            logger.debug(f"Разделитель встречается {count} раз")
        else:
            logger.debug(f"Разделитель НЕ найден в тексте")
            # Попробуем найти похожие подстроки
            if 'CHUNK' in text:
                logger.debug(f"Но 'CHUNK' найден в тексте")
                # Найдем контекст
                pos = text.find('CHUNK')
                if pos >= 0:
                    logger.debug(f"Контекст вокруг 'CHUNK': {repr(text[max(0, pos-5):min(len(text), pos+10)])}")
        chunks = [chunk.strip() for chunk in text.split(separator) if chunk.strip()]
        logger.debug(f"Разбито по разделителю на {len(chunks)} чанков")
        return chunks
    
    # Оцениваем размер текста в токенах (приблизительно: 1 токен ≈ 1.5 слова для латышского техтекста)
    word_count = len(text.split())
    estimated_tokens = int(word_count * 1.5)  # Консервативная оценка для латышского техтекста
    
    # Если текст маленький (< max_tokens * 2) - обрабатываем целиком, иначе разбиваем на чанки
    # DeepSeek API может не справиться с большими чанками (> 800 токенов)
    if estimated_tokens < max_tokens * 2:
        logger.debug(f"Текст маленький ({estimated_tokens} токенов, {word_count} слов), обрабатываем целиком")
        return [text]
    
    # Иначе разбиваем на чанки
    logger.debug(f"Текст большой ({estimated_tokens} токенов, {word_count} слов), разбиваем на чанки по {max_tokens} токенов")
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
    
    logger.debug(f"Разбито на {len(chunks)} чанков")
    return chunks


def cleanup_tables(text: str) -> str:
    """
    Очищает таблицы в тексте.
    
    Args:
        text: Исходный текст
        
    Returns:
        Очищенный текст
    """
    # Удаляем дублирующиеся блоки
    blocks = text.split('\n\n')
    unique_blocks = []
    seen_blocks = set()
    
    for block in blocks:
        block_stripped = block.strip()
        if block_stripped and block_stripped not in seen_blocks:
            seen_blocks.add(block_stripped)
            unique_blocks.append(block)
    
    text = '\n\n'.join(unique_blocks)
    
    # Чистка Markdown таблиц
    text = re.sub(r'```\s*\|', '|', text)
    text = re.sub(r'\|```', '', text)
    text = re.sub(r'```\n*', '', text)
    text = re.sub(r'\n*```', '', text)
    text = re.sub(r'(\|[-]+\|)\n+(\|[^|])', r'\1\n\2', text)
    
    return text


def group_by_paragraphs(text: str) -> str:
    """
    Группирует текст в параграфы.
    
    Args:
        text: Исходный текст
        
    Returns:
        Сгруппированный текст
    """
    text = re.sub(r'\.\n\n+', '.\n\n', text)
    text = re.sub(r'(\S)\n(\S)', r'\1 \2', text)
    return text


class DeepSeekTextProcessor(ITextProcessor):
    """Процессор текста на основе DeepSeek API."""
    
    def __init__(self, api_key: Optional[str] = None, stream_output: bool = True):
        """
        Инициализирует процессор.
        
        Args:
            api_key: API ключ DeepSeek
            stream_output: Выводить текст по мере генерации
        """
        self.client = DeepSeekClient(api_key, stream_output)
        logger.debug(f"Инициализирован DeepSeekTextProcessor (stream_output={stream_output})")
    
    def process(self, text: str, context: Optional[Dict] = None) -> str:
        """
        Обрабатывает текст (исправление OCR, форматирование).
        
        Args:
            text: Исходный текст
            context: Дополнительный контекст (может содержать 'previous_chunk' для согласованности стиля)
            
        Returns:
            Обработанный текст
        """
        if not text.strip():
            return ""
        
        with LogContext(logger, "deepseek_postprocess", text_length=len(text)):
            try:
                # Если есть контекст с предыдущим чанком, используем его для согласованности стиля
                if context and 'previous_chunk' in context:
                    previous_chunk = context['previous_chunk']
                    chunk_index = context.get('chunk_index', 1)
                    total_chunks = context.get('total_chunks', 1)
                    
                    processed = self.client.postprocess_text_with_context(text, previous_chunk, chunk_index, total_chunks)
                else:
                    processed = self.client.postprocess_text(text)
                
                if processed.strip():
                    return processed.strip()
                else:
                    logger.warning("Пустой результат от DeepSeek, возвращаю оригинал")
                    return text
            except Exception as e:
                logger.error(f"Ошибка DeepSeek API: {e}")
                raise PostProcessingError(
                    f"Ошибка постобработки через DeepSeek: {str(e)}",
                    details={'text_length': len(text), 'error': str(e)}
                )
    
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
        results = []
        
        with LogContext(logger, "deepseek_postprocess_batch", total=len(texts)):
            for idx, text in enumerate(texts, 1):
                try:
                    logger.info(f"Обработка чанка {idx}/{len(texts)}")
                    processed = self.process(text, context)
                    results.append(processed)
                except Exception as e:
                    logger.error(f"Ошибка обработки чанка {idx}: {e}")
                    results.append(text)  # Возвращаем оригинал при ошибке
        
        return results


class ChunkedTextProcessor(ITextProcessor):
    """
    Процессор текста с разбивкой на чанки и функцией памяти.
    Сохраняет предыдущий обработанный чанк для согласованности стиля форматирования.
    """
    
    def __init__(self, processor: ITextProcessor, 
                 chunk_size_tokens: int = CHUNK_MAX_TOKENS,
                 chunk_separator: Optional[str] = None):
        """
        Инициализирует чанкованный процессор.
        
        Args:
            processor: Базовый процессор текста
            chunk_size_tokens: Размер чанка в токенах
            chunk_separator: Пользовательский разделитель для разбиения текста
        """
        self.processor = processor
        self.chunk_size_tokens = chunk_size_tokens
        self.chunk_separator = chunk_separator
        logger.debug(f"Инициализирован ChunkedTextProcessor (chunk_size={chunk_size_tokens}, separator={repr(chunk_separator)})")
    
    def _split_text(self, text: str) -> List[str]:
        """Разделяет текст на чанки."""
        return split_text_into_chunks(
            text, 
            max_tokens=self.chunk_size_tokens, 
            separator=self.chunk_separator
        )
    
    def process(self, text: str, context: Optional[Dict] = None) -> str:
        """
        Обрабатывает текст с разбивкой на чанки.
        Сохраняет предыдущий обработанный чанк для согласованности стиля.
        
        Args:
            text: Исходный текст
            context: Дополнительный контекст
            
        Returns:
            Обработанный текст
        """
        if not text.strip():
            return ""
        
        chunks = self._split_text(text)
        logger.info(f"Текст разбит на {len(chunks)} чанков для постобработки")
        
        if len(chunks) == 1:
            return self.processor.process(text, context)
        
        processed_chunks = []
        previous_chunk = None
        
        for idx, chunk in enumerate(chunks, 1):
            try:
                import sys
                print(f"Постобработка чанка {idx}/{len(chunks)}", flush=True)
                sys.stdout.flush()
                logger.info(f"Постобработка чанка {idx}/{len(chunks)}")
                
                # Просто обрабатываем чанк (без контекста - используем один промт)
                processed = self.processor.process(chunk, context)
                
                processed_chunks.append(processed)
                previous_chunk = processed  # Сохраняем для следующего чанка
                import sys
                print(f"Чанк {idx} обработан, результат: {len(processed)} символов", flush=True)
                
            except Exception as e:
                import sys
                print(f"Ошибка чанка {idx}: {e}", flush=True)
                logger.error(f"Ошибка постобработки чанка {idx}: {e}")
                processed_chunks.append(chunk)  # Возвращаем оригинал при ошибке
                # Не обновляем previous_chunk при ошибке
        
        result = '\n\n'.join(processed_chunks)
        import sys
        print(f"Все чанки обработаны, всего: {len(result)} символов", flush=True)
        logger.debug(f"Постобработка завершена: {len(result)} символов")
        return result
    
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
        results = []
        
        for idx, text in enumerate(texts, 1):
            try:
                logger.info(f"Обработка текста {idx}/{len(texts)}")
                processed = self.process(text, context)
                results.append(processed)
            except Exception as e:
                logger.error(f"Ошибка обработки текста {idx}: {e}")
                results.append(text)
        
        return results


class OllamaTextProcessor(ITextProcessor):
    """Процессор текста на основе Ollama (fallback)."""
    
    def __init__(self, model: str = 'translategemma:27b', stream_output: bool = True):
        """
        Инициализирует процессор.
        
        Args:
            model: Модель Ollama для постобработки
            stream_output: Выводить текст по мере генерации
        """
        self.model = model
        self.stream_output = stream_output
        logger.debug(f"Инициализирован OllamaTextProcessor: модель={model}, stream_output={stream_output}")
    
    def process(self, text: str, context: Optional[Dict] = None) -> str:
        """
        Обрабатывает текст через Ollama.
        
        Args:
            text: Исходный текст
            context: Дополнительный контекст (может содержать 'previous_chunk' для согласованности стиля)
            
        Returns:
            Обработанный текст
        """
        if not text.strip():
            return ""
        
        # Если есть контекст с предыдущим чанком, создаем промпт с контекстом
        if context and 'previous_chunk' in context:
            previous_chunk = context['previous_chunk']
            chunk_index = context.get('chunk_index', 1)
            total_chunks = context.get('total_chunks', 1)
            
            chunk_prompt = f"""Продолжи исправление ошибок OCR следующего чанка текста, сохраняя тот же стиль форматирования что в предыдущем чанке.

ПРЕДЫДУЩИЙ ЧАНК (для справки по стилю):
```
{previous_chunk}
```

ТЕКУЩИЙ ЧАНК ДЛЯ ОБРАБОТКИ (чанк {chunk_index} из {total_chunks}):
```
{text}
```

Правила:
1. Сохрани тот же стиль форматирования что в предыдущем чанке
2. Исправь ошибки OCR: опечатки, слипшиеся слова, пропущенные знаки препинания
3. Проверь и исправь грамматику и синтаксис (немецкий и английский тексты)
4. Улучши форматирование, используя те же правила что в предыдущем чанке
5. Сохрани все числа, формулы, технические термины, имена собственные
6. Удали служебную информацию: номера страниц, повторяющиеся колонтитулы
7. Не переформулируй текст, не меняй смысл, не добавляй новый контент
8. Сохрани оригинальные языки (немецкий, английский) без перевода
9. ВЫХОДНОЙ ФОРМАТ: только plain text с markdown разметкой, НЕ оборачивай в ```markdown блок
10. НЕ добавляй разделители ---
11. Не добавляй пояснений о продолжении - просто обработай текст
12. Удали повторяющиеся фрагменты текста (если один и тот же абзац или предложение повторяется несколько раз подряд, оставь только одно вхождение)

ВАЖНЫЕ ПРАВИЛА ДЛЯ ИЗОБРАЖЕНИЙ И ТАБЛИЦ:
- Сохраняй положение картинок и таблиц в тексте - НЕ перемещай их, сохраняй привязку к абзацам
- Форматируй подписи к рисункам как в предыдущем чанке: > **Рисунок X:** Название (Автор фото)
- Таблицы: адаптируй к нужному формату с сохранением смысла, не используй multicolumn если в оригинале его нет
- Форматируй таблицы в markdown (| и ---), сохрани структуру

Исправленный текст:"""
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
6. Не переформулируй текст, не меняй смысл, не добавляй новый контент
7. Сохрани оригинальные языки (немецкий, английский) без перевода
8. ВЫХОДНОЙ ФОРМАТ: только plain text с markdown разметкой, НЕ оборачивай в ```markdown блок
9. Удали повторяющиеся фрагменты текста (если один и тот же абзац или предложение повторяется несколько раз подряд, оставь только одно вхождение)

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

Glasfassaden spielen в der modernен Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen и bringen Tageslicht nach innen. Diese Transparenz bringt aber auch verschiedene bauphysikalische и energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist mehr denn je zwingend erforderlich, dass auch das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten Ressourcenverbrauchs и für больше чем одна треть выбросов парниковых газов [1].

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

Glasfassaden spielen in der modernен Architektur eine zentrale Rolle. Sie öffnen den Blick nach außen und bringen Tageslicht nach innen. Diese Transparenz bringt aber auch verschiedene bauphysikalische und energetische Herausforderungen mit sich, denen man auf unterschiedliche Weise begegnen kann.

**Sustainable facades: case studies in research and praxis.** Glass facades play an important role in modern architecture; they open the view to the outside and let natural light inside. Their transparency entails certain energetic challenges, which can be addressed in different ways.

**Schlagwörter:** Ressourcioneffizienz, energetische Performance, Adaptivität
**Keywords:** resource efficiency, energetic performance, adaptivity

## 1 Einleitung

Es ist mehr denn je zwingend erforderlich, dass auch das Bauwesen sorgfältiger mit den verfügbaren Ressourcen umgeht als bisher: Unsere gebaute Umwelt steht für mehr als die Hälfte des weltweiten Ressourcenverbrauchs und für больше чем одна треть выбросов парниковых газов [1].

### 1.1 Simulation und Modellierung in der Planung

Immer präzisere und leistungsfähigere Modellierungs- und Simulationsprogramme unterstützen bei der Planung solcher Systemkombinationen und tragen zur Optimierung des Fassadenbereichs bei.

> **Bild 1:** Renderings des Demonstrator-Hochhauses (ILEK)
> *[Bildbeschreibung: Visualisierung eines futuristischen, schlanken Hochhauses mit einer hochgradig transparenten и modular wirkenden Fassade.]*

Vierzehn Institute der Universität Stuttgart aus den Fakultäten Architektur, Bauingenieurwesen, Maschinenbau, Informatik und Flugzeugbau haben sich zusammengeschlossen, um solche Systeme zu erforschen und in die baupraktische Anwendung zu bringen.
```

Текст:
{text}

Исправленный текст:"""
        
        for attempt in range(1, OCR_RETRIES + 1):
            try:
                return self._extract_with_retry(chunk_prompt, attempt)
            except Exception as e:
                logger.warning(f"Ошибка Ollama постобработки (попытка {attempt}/{OCR_RETRIES}): {e}")
                if attempt < OCR_RETRIES:
                    time.sleep(1)
        
        logger.error(f"Не удалось обработать текст после {OCR_RETRIES} попыток")
        return text
    
    def _extract_with_retry(self, prompt: str, attempt: int) -> str:
        """Пытается обработать текст с обработкой таймаутов."""
        result_container = [""]
        last_chunk_time = [time.time()]
        stopped = [False]
        
        def generate():
            """Генерирует текст через Ollama."""
            try:
                full_text = ""
                for response in ollama.generate(
                    model=self.model,
                    prompt=prompt,
                    stream=True,
                    options={'temperature': 0.7}
                ):
                    if stopped[0]:
                        break
                    last_chunk_time[0] = time.time()
                    chunk = response['response']
                    if self.stream_output:
                        sys.stdout.write(chunk)
                        sys.stdout.flush()
                    full_text += chunk
                result_container[0] = full_text
            except Exception as e:
                logger.error(f"Ошибка в потоке генерации: {e}")
                result_container[0] = ""
        
        thread = threading.Thread(target=generate)
        thread.daemon = True
        thread.start()
        
        while thread.is_alive():
            thread.join(5)
            if time.time() - last_chunk_time[0] > STREAM_TIMEOUT:
                logger.warning(f"Таймаут потока, повтор (попытка {attempt}/{OCR_RETRIES})")
                stopped[0] = True
                time.sleep(2)
                break
        
        if stopped[0]:
            thread.join(10)
        
        return result_container[0] or ""
    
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
        results = []
        
        for idx, text in enumerate(texts, 1):
            try:
                logger.info(f"Обработка чанка {idx}/{len(texts)} через Ollama")
                processed = self.process(text, context)
                results.append(processed)
            except Exception as e:
                logger.error(f"Ошибка обработки чанка {idx}: {e}")
                results.append(text)
        
        return results


class CompositeTextProcessor(ITextProcessor):
    """
    Композитный процессор текста.
    Использует DeepSeek по умолчанию, Ollama как fallback.
    """
    
    def __init__(self, use_deepseek: bool = True, 
                 deepseek_api_key: Optional[str] = None,
                 ollama_model: str = 'translategemma:27b',
                 stream_output: bool = True):
        """
        Инициализирует композитный процессор.
        
        Args:
            use_deepseek: Использовать ли DeepSeek API
            deepseek_api_key: API ключ DeepSeek
            ollama_model: Модель Ollama для fallback
            stream_output: Выводить текст по мере генерации
        """
        self.use_deepseek = use_deepseek
        
        if use_deepseek:
            self.deepseek_processor = DeepSeekTextProcessor(deepseek_api_key, stream_output)
        else:
            self.deepseek_processor = None
        
        self.ollama_processor = OllamaTextProcessor(ollama_model, stream_output)
        logger.debug(f"Инициализирован CompositeTextProcessor (use_deepseek={use_deepseek}, stream_output={stream_output})")
    
    def process(self, text: str, context: Optional[Dict] = None) -> str:
        """
        Обрабатывает текст с выбором процессора.
        
        Args:
            text: Исходный текст
            context: Дополнительный контекст
            
        Returns:
            Обработанный текст
        """
        if not text.strip():
            return ""
        
        if self.use_deepseek and self.deepseek_processor:
            try:
                return self.deepseek_processor.process(text, context)
            except Exception as e:
                logger.warning(f"DeepSeek недоступен, переключаюсь на Ollama: {e}")
                return self.ollama_processor.process(text, context)
        else:
            return self.ollama_processor.process(text, context)
    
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
        if self.use_deepseek and self.deepseek_processor:
            try:
                return self.deepseek_processor.process_batch(texts, context)
            except Exception as e:
                logger.warning(f"DeepSeek недоступен для batch, переключаюсь на Ollama: {e}")
        
        return self.ollama_processor.process_batch(texts, context)