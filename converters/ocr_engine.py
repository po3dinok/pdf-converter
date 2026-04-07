# -*- coding: utf-8 -*-
"""OCR движок на основе Ollama."""
import os
import sys
import time
import threading
import tempfile
from pathlib import Path
from typing import List, Optional, Dict, Any

import ollama
from PIL import Image

from ..interfaces.base import IOCREngine
from ..exceptions import OCRError, GGMLAssertError
from ..utils.logging import logger, LogContext
from ..config import OCR_RETRIES, STREAM_TIMEOUT


class OllamaOCREngine(IOCREngine):
    """OCR движок на основе Ollama."""
    
    def __init__(self, model: str = 'glm-ocr:latest', prompt: Optional[str] = None,
                 formula_mode: bool = False, stream_output: bool = True,
                 reset_interval: int = 20, cooldown_seconds: int = 15):
        """
        Инициализирует OCR движок.
        
        Args:
            model: Модель Ollama для OCR
            prompt: Кастомный промпт (если None, используется дефолтный)
            formula_mode: Режим для формул
            stream_output: Выводить текст по мере генерации
            reset_interval: Через сколько изображений сбрасывать память модели (0 = никогда)
            cooldown_seconds: Пауза в секундах при сбросе памяти
        """
        self.model = model
        self.formula_mode = formula_mode
        self.stream_output = stream_output
        self.prompt = prompt or self._get_default_prompt()
        self.reset_interval = reset_interval
        self.cooldown_seconds = cooldown_seconds
        self._processed_count = 0
        logger.debug(f"Инициализирован OCR движок: модель={model}, formula_mode={formula_mode}, stream_output={stream_output}, reset_interval={reset_interval}, cooldown_seconds={cooldown_seconds}")
    
    def _get_default_prompt(self) -> str:
        """Возвращает дефолтный промпт в зависимости от режима."""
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
    

    
    def _reset_model_memory(self, force: bool = False):
        """Сбрасывает память модели для предотвращения утечек.
        
        Args:
            force: Принудительный сброс, даже если reset_interval <= 0
        """
        if not force and self.reset_interval <= 0:
            return
        
        reason = "принудительный сброс" if force else f"после {self._processed_count} изображений"
        logger.info(f"Сброс памяти модели ({reason}) (пауза {self.cooldown_seconds} сек)...")
        
        # Пауза для освобождения ресурсов
        time.sleep(self.cooldown_seconds)
        
        # Пытаемся очистить контекст модели коротким запросом
        try:
            # Отправляем короткий запрос для сброса состояния
            ollama.generate(
                model=self.model,
                prompt=".",
                stream=False
            )
            logger.debug("Контекст модели сброшен")
        except Exception as e:
            logger.debug(f"Не удалось сбросить контекст модели: {e}")
            # Игнорируем ошибку - главное пауза
    
    def extract_text(self, image_path: Path) -> str:
        """
        Извлекает текст из изображения.
        
        Args:
            image_path: Путь к изображению
            
        Returns:
            Распознанный текст
            
        Raises:
            OCRError: Если не удалось выполнить OCR
        """
        with LogContext(logger, "ocr_extract_text", image_path=str(image_path)):
            
            if not image_path.exists():
                raise OCRError(f"Изображение не найдено: {image_path}")
            
            # Увеличиваем счетчик обработанных изображений
            self._processed_count += 1
            
            # Сбрасываем память модели через заданный интервал
            if self.reset_interval > 0 and self._processed_count % self.reset_interval == 0:
                self._reset_model_memory(force=False)
            
            for attempt in range(1, OCR_RETRIES + 1):
                try:
                    text = self._extract_with_retry(image_path, attempt)
                    
                    # Если получен непустой текст, возвращаем его сразу
                    if text and text.strip():
                        logger.debug(f"Распознан текст ({len(text)} символов)")
                        return text.strip()
                    
                    # Если текст пустой и это не последняя попытка, пробуем сбросить память и повторить
                    if attempt < OCR_RETRIES:
                        logger.warning(f"Пустой текст, пробуем принудительный сброс памяти и повтор (попытка {attempt}/{OCR_RETRIES})")
                        self._reset_model_memory(force=True)
                        # Небольшая пауза перед повторной попыткой
                        time.sleep(1)
                        
                except GGMLAssertError as e:
                    # GGML_ASSERT ошибка - пробрасываем дальше для адаптивной обработки
                    logger.warning(f"GGML_ASSERT ошибка (попытка {attempt}/{OCR_RETRIES}), пропускаем повторные попытки")
                    raise
                except Exception as e:
                    # Другие ошибки - логируем и пробуем повторить
                    logger.warning(f"Ошибка OCR (попытка {attempt}/{OCR_RETRIES}): {e}")
                    if attempt < OCR_RETRIES:
                        self._reset_model_memory(force=True)
                        time.sleep(1)
            
            # После всех попыток текст все еще пустой
            logger.warning(f"Не удалось распознать текст после {OCR_RETRIES} попыток, пропускаем страницу")
            return ""
    
    def _extract_with_retry(self, image_path: Path, attempt: int) -> str:
        """Пытается извлечь текст с обработкой таймаутов."""
        result_container: List[Any] = [""]  # Всегда содержит текст (пустую строку по умолчанию)
        partial_text = [""]  # Сохраняем частичный текст по мере генерации
        last_chunk_time = [time.time()]
        stopped = [False]
        
        def generate():
            """Генерирует текст через Ollama."""
            try:
                full_text = ""
                MAX_TEXT_LENGTH = 100000
                
                # Ограничиваем максимальное количество токенов для предотвращения зацикливания
                # 4000 токенов ~= 16000 символов, достаточно для любой страницы
                generation_options = {'num_predict': 4000}
                
                for response in ollama.generate(
                    model=self.model,
                    prompt=self.prompt,
                    images=[str(image_path)],
                    stream=True,
                    options=generation_options
                ):
                    if stopped[0]:
                        break
                    last_chunk_time[0] = time.time()
                    chunk = response['response']
                    # Логируем прогресс (можно убрать в production)
                    logger.debug(f"Получен чанк: {len(chunk)} символов")
                    if self.stream_output:
                        sys.stdout.write(chunk)
                        sys.stdout.flush()
                    full_text += chunk
                    partial_text[0] = full_text  # Сохраняем текущий текст
                    
                    # Проверка максимальной длины
                    if len(full_text) > MAX_TEXT_LENGTH:
                        logger.warning(f"Превышена максимальная длина текста ({MAX_TEXT_LENGTH}), останавливаем генерацию")
                        stopped[0] = True
                        break
                
                result_container[0] = full_text
            except Exception as e:
                logger.error(f"Ошибка в потоке генерации: {e}")
                error_msg = str(e)
                
                # Если это GGML_ASSERT ошибка - сохраняем исключение для деления страницы
                if "GGML_ASSERT" in error_msg or "an error was encountered while running the model" in error_msg:
                    result_container[0] = GGMLAssertError(message=error_msg[:200])
                else:
                    # Другие ошибки сохраняем в контейнер
                    result_container[0] = e
        
        # Запускаем в отдельном потоке
        thread = threading.Thread(target=generate)
        thread.daemon = True
        thread.start()
        
        # Мониторим прогресс
        while thread.is_alive():
            thread.join(5)
            if time.time() - last_chunk_time[0] > STREAM_TIMEOUT:
                logger.warning(f"Таймаут потока, повтор (попытка {attempt}/{OCR_RETRIES})")
                stopped[0] = True
                time.sleep(2)
                break
        
        if stopped[0]:
            # Если остановили по таймауту, ждем завершения потока
            thread.join(10)
        
        # Проверяем результат
        result = result_container[0]
        
        # Если это исключение, пробрасываем его
        if isinstance(result, Exception):
            raise result
        
        # Возвращаем текст (может быть пустой строкой)
        return result or ""
    
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """
        Извлекает текст из нескольких изображений.
        
        Args:
            image_paths: Список путей к изображениям
            
        Returns:
            Список распознанных текстов
        """
        results = []
        total = len(image_paths)
        
        with LogContext(logger, "ocr_extract_batch", total_images=total):
            for idx, image_path in enumerate(image_paths, 1):
                try:
                    logger.info(f"Обработка изображения {idx}/{total}: {image_path.name}")
                    text = self.extract_text(image_path)
                    results.append(text)
                except OCRError as e:
                    logger.error(f"Ошибка OCR для {image_path}: {e}")
                    results.append("")  # Пустая строка при ошибке
        
        return results
    
    def supports_batch(self) -> bool:
        """Ollama не поддерживает настоящую пакетную обработку."""
        return False
    
    def set_prompt(self, prompt: str):
        """Устанавливает кастомный промпт."""
        self.prompt = prompt
        logger.debug(f"Установлен кастомный промпт: {prompt[:100]}...")


class CachedOCREngine(IOCREngine):
    """
    OCR движок с кэшированием результатов.
    Полезен для отладки и ускорения повторной обработки.
    """
    
    def __init__(self, engine: IOCREngine, cache_dir: Optional[Path] = None):
        """
        Инициализирует кэшированный движок.
        
        Args:
            engine: Базовый OCR движок
            cache_dir: Директория кэша (если None, используется .ocr_cache)
        """
        self.engine = engine
        self.cache_dir = cache_dir or Path(".ocr_cache")
        self.cache_dir.mkdir(exist_ok=True)
        logger.info(f"Инициализирован кэшированный OCR движок: {self.cache_dir}")
    
    def _get_cache_key(self, image_path: Path) -> str:
        """Генерирует ключ кэша на основе содержимого файла."""
        import hashlib
        
        # Читаем первые 1MB файла для хэширования (достаточно для уникальности)
        with open(image_path, 'rb') as f:
            content = f.read(1024 * 1024)
        
        # Добавляем метаданные: тип движка и промпт (если доступны)
        engine_info = str(type(self.engine))
        
        # Пробуем получить модель и промпт, если они есть
        try:
            model = getattr(self.engine, 'model', 'unknown')
            prompt = getattr(self.engine, 'prompt', '')
            engine_info = f"{engine_info}_{model}_{prompt}"
        except:
            pass
        
        key_data = content + engine_info.encode()
        
        return hashlib.md5(key_data).hexdigest()
    
    def extract_text(self, image_path: Path) -> str:
        """Извлекает текст с кэшированием."""
        cache_key = self._get_cache_key(image_path)
        cache_file = self.cache_dir / f"{cache_key}.txt"
        
        # Пробуем загрузить из кэша
        if cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    cached_text = f.read()
                logger.debug(f"Загружено из кэша: {image_path.name}")
                return cached_text
            except Exception as e:
                logger.warning(f"Ошибка загрузки кэша: {e}")
        
        # Извлекаем через базовый движок
        text = self.engine.extract_text(image_path)
        
        # Сохраняем в кэш
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                f.write(text)
            logger.debug(f"Сохранено в кэш: {image_path.name}")
        except Exception as e:
            logger.warning(f"Не удалось сохранить в кэш: {e}")
        
        return text
    
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """Извлекает текст из нескольких изображений с кэшированием."""
        results = []
        
        for image_path in image_paths:
            try:
                text = self.extract_text(image_path)
                results.append(text)
            except Exception as e:
                logger.error(f"Ошибка для {image_path}: {e}")
                results.append("")
        
        return results
    
    def supports_batch(self) -> bool:
        """Наследует поддержку пакетной обработки от базового движка."""
        return self.engine.supports_batch()
    
    def clear_cache(self):
        """Очищает кэш."""
        try:
            for cache_file in self.cache_dir.glob("*.txt"):
                cache_file.unlink()
            logger.info(f"Кэш очищен: {self.cache_dir}")
        except Exception as e:
            logger.error(f"Ошибка очистки кэша: {e}")


class AdaptiveOCREngine(IOCREngine):
    """Адаптивный OCR движок, который делит изображение при ошибках GGML_ASSERT."""
    
    def __init__(self, engine: IOCREngine):
        """
        Инициализирует адаптивный движок.
        
        Args:
            engine: Базовый OCR движок
        """
        self.engine = engine
        logger.debug(f"Инициализирован адаптивный OCR движок")
    
    def extract_text(self, image_path: Path) -> str:
        """
        Извлекает текст из изображения, при ошибке GGML_ASSERT делит изображение на части.
        
        Args:
            image_path: Путь к изображению
            
        Returns:
            Распознанный текст
        """
        with LogContext(logger, "adaptive_ocr_extract_text", image_path=str(image_path)):
            
            if not image_path.exists():
                raise OCRError(f"Изображение не найдено: {image_path}")
            
            # Пытаемся обработать полное изображение
            try:
                text = self.engine.extract_text(image_path)
                # Если текст не пустой, возвращаем его
                if text and text.strip():
                    logger.debug(f"Успешно обработано полное изображение ({len(text)} символов)")
                    return text
            except GGMLAssertError as e:
                # GGML_ASSERT ошибка - игнорируем частичный текст, делим страницу на 2 части
                logger.warning(f"GGML_ASSERT ошибка при обработке полного изображения, делим страницу на 2 части")
                return self._process_split_image(image_path)
            except Exception as e:
                error_msg = str(e)
                # Проверяем, является ли ошибка GGML_ASSERT (для обратной совместимости)
                if "GGML_ASSERT" in error_msg or "an error was encountered while running the model" in error_msg:
                    logger.warning(f"GGML_ASSERT ошибка при обработке полного изображения, делим страницу на 2 части")
                    # Делим изображение на 2 части по горизонтали
                    return self._process_split_image(image_path)
                else:
                    # Другие ошибки прокидываем дальше
                    raise
            
            # Если текст пустой или произошла другая ситуация, возвращаем пустую строку
            return ""
    
    def _process_split_image(self, image_path: Path) -> str:
        """Делит изображение на 2 части по горизонтали и обрабатывает каждую."""
        try:
            # Открываем изображение
            with Image.open(image_path) as img:
                width, height = img.size
                
                # Делим на 2 равные части по горизонтали
                half_height = height // 2
                top_img = img.crop((0, 0, width, half_height))
                bottom_img = img.crop((0, half_height, width, height))
                
                # Сохраняем части во временную директорию
                temp_dir = Path(tempfile.mkdtemp(prefix="split_ocr_"))
                top_path = temp_dir / "top.png"
                bottom_path = temp_dir / "bottom.png"
                top_img.save(top_path, "PNG")
                bottom_img.save(bottom_path, "PNG")
                
                logger.info(f"Изображение разделено на 2 части: {height}px -> {half_height}px + {height - half_height}px")
                
                try:
                    # Обрабатываем верхнюю часть
                    logger.debug(f"Обработка верхней части: {top_path}")
                    top_text = self.engine.extract_text(top_path)
                    
                    # Обрабатываем нижнюю часть
                    logger.debug(f"Обработка нижней части: {bottom_path}")
                    bottom_text = self.engine.extract_text(bottom_path)
                    
                    # Объединяем результаты с разделителем (пустая строка между частями)
                    combined_text = ""
                    if top_text and top_text.strip():
                        combined_text += top_text.strip()
                    if bottom_text and bottom_text.strip():
                        if combined_text:
                            combined_text += "\n\n"
                        combined_text += bottom_text.strip()
                    
                    logger.info(f"Объединенный текст из 2 частей: {len(combined_text)} символов")
                    return combined_text
                    
                finally:
                    # Очищаем временные файлы
                    try:
                        import shutil
                        shutil.rmtree(temp_dir)
                        logger.debug(f"Очищена временная директория: {temp_dir}")
                    except Exception as e:
                        logger.warning(f"Не удалось очистить временную директорию: {e}")
                        
        except Exception as e:
            logger.error(f"Ошибка при обработке разделенного изображения: {e}")
            raise OCRError(f"Не удалось обработать разделенное изображение: {str(e)}")
    
    def extract_batch(self, image_paths: List[Path]) -> List[str]:
        """Извлекает текст из нескольких изображений с адаптивной логикой."""
        results = []
        
        for image_path in image_paths:
            try:
                text = self.extract_text(image_path)
                results.append(text)
            except Exception as e:
                logger.error(f"Ошибка для {image_path}: {e}")
                results.append("")
        
        return results
    
    def supports_batch(self) -> bool:
        """Наследует поддержку пакетной обработки от базового движка."""
        return self.engine.supports_batch()