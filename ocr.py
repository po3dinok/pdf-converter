#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OCR - Optical Character Recognition
Распознаёт текст из изображений через Ollama (GLM-OCR)
"""
import os
import sys
import argparse
import threading
import time
from pathlib import Path

STREAM_TIMEOUT = 60
OCR_RETRIES = 3

try:
    import ollama
except ImportError:
    print("Install: pip install ollama")
    sys.exit(1)


class OCR:
    def __init__(self, model="glm-ocr:latest"):
        self.model = model
        self.stream_timeout = STREAM_TIMEOUT
    
    def recognize(self, image_path, prompt=None, show_progress=True):
        """
        Распознаёт текст с изображения
        
        Args:
            image_path: путь к изображению
            prompt: промпт для OCR (опционально)
            show_progress: показывать прогресс
        
        Returns:
            str: распознанный текст
        """
        if not os.path.exists(image_path):
            return ""
        
        if prompt is None:
            prompt = (
                "Extract ALL text from this image in MARKDOWN format. "
                "Preserve: tables (use | and ---), formulas (use $...$ inline, $$...$$ block), "
                "line breaks within paragraphs only. "
                "Return ONLY the extracted text with NO separators, page markers, or comments."
            )
        
        for attempt in range(1, OCR_RETRIES + 1):
            try:
                result_container = [None]
                last_chunk_time = [time.time()]
                stopped = [False]
                
                def generate():
                    try:
                        full_text = ""
                        for response in ollama.generate(
                            model=self.model,
                            prompt=prompt,
                            images=[image_path],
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
                            print(f"\nStream stalled, retrying ({attempt}/{OCR_RETRIES})...")
                        stopped[0] = True
                        time.sleep(2)
                        break
                
                if stopped[0]:
                    continue
                
                full_text = result_container[0] or ""
                
                if full_text and len(full_text.strip()) > 10:
                    if show_progress:
                        print()
                    return full_text.strip()
                else:
                    if show_progress:
                        print(f"\nEmpty/low quality result, retrying ({attempt}/{OCR_RETRIES})...")
                    time.sleep(1)
                    
            except Exception as e:
                if show_progress:
                    print(f"\nOCR error: {e}, retrying ({attempt}/{OCR_RETRIES})...")
        
        return ""
    
    def recognize_page(self, page_data):
        """
        Распознаёт текст со страницы (top + bottom)
        
        Args:
            page_data: dict с 'num', 'top', 'bottom'
        
        Returns:
            str: распознанный текст
        """
        page_num = page_data.get('num', 0)
        text = ""
        
        print(f"\n>>> Page {page_num}")
        
        if 'top' in page_data:
            top_text = self.recognize(page_data['top'])
            if text and not text.endswith('\n'):
                text += '\n'
            text += top_text
        
        if 'bottom' in page_data:
            bottom_text = self.recognize(page_data['bottom'])
            if text and not text.endswith('\n'):
                text += '\n'
            text += bottom_text
        
        if 'full' in page_data:
            full_text = self.recognize(page_data['full'])
            text += full_text
        
        return text
    
    def recognize_folder(self, folder_path, output_file=None):
        """
        Распознаёт все изображения в папке
        
        Args:
            folder_path: путь к папке с изображениями
            output_file: путь для сохранения результата
        
        Returns:
            str: весь распознанный текст
        """
        folder = Path(folder_path)
        
        page_dirs = sorted(folder.glob("page_*"))
        
        if not page_dirs:
            print(f"Error: No page folders found in {folder}")
            return ""
        
        all_text = []
        
        for page_dir in page_dirs:
            page_num = int(page_dir.name.split("_")[1])
            
            top_path = page_dir / "top.png"
            bottom_path = page_dir / "bottom.png"
            full_path = page_dir / "full.png"
            
            page_data = {'num': page_num}
            
            if top_path.exists():
                page_data['top'] = str(top_path)
            if bottom_path.exists():
                page_data['bottom'] = str(bottom_path)
            if full_path.exists():
                page_data['full'] = str(full_path)
            
            if len(page_data) > 1:
                page_text = self.recognize_page(page_data)
                all_text.append(page_text)
        
        result = '\n\n'.join(all_text)
        
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"\n[Saved] {output_file}")
        
        return result


def find_images_in_folder(folder_path):
    """Находит все папки страниц в директории"""
    folder = Path(folder_path)
    page_dirs = sorted(folder.glob("page_*"))
    return page_dirs


def load_page_data(page_dir):
    """Загружает данные страницы из папки"""
    page_num = int(page_dir.name.split("_")[1])
    
    page_data = {'num': page_num}
    
    top_path = page_dir / "top.png"
    bottom_path = page_dir / "bottom.png"
    full_path = page_dir / "full.png"
    
    if top_path.exists():
        page_data['top'] = str(top_path)
    if bottom_path.exists():
        page_data['bottom'] = str(bottom_path)
    if full_path.exists():
        page_data['full'] = str(full_path)
    
    return page_data


def main():
    parser = argparse.ArgumentParser(
        description="OCR: Распознаёт текст с изображений через Ollama",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python ocr.py page_001/                    OCR одной папки
  python ocr.py images/ -o output.md         OCR папки и сохранение
  python ocr.py page_001/top.png             OCR одного изображения
  python ocr.py images/ -m llava             Другая модель
  python ocr.py images/ -t 120               Timeout 120 сек
  python ocr.py images/ -r 5                 5 попыток при ошибке
        """
    )
    parser.add_argument('input', help='Изображение, папка или папка страницы')
    parser.add_argument('-o', '--output', help='Выходной markdown файл')
    parser.add_argument('-m', '--model', default='glm-ocr:latest',
                        help='Модель Ollama (по умолчанию: glm-ocr:latest)')
    parser.add_argument('-p', '--prompt', help='Путь к файлу с промптом')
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
    
    prompt_text = None
    if args.prompt:
        prompt_path = Path(args.prompt)
        if prompt_path.exists():
            with open(prompt_path, 'r', encoding='utf-8') as f:
                prompt_text = f.read()
    
    ocr = OCR(model=args.model)
    ocr.stream_timeout = args.timeout
    global OCR_RETRIES
    OCR_RETRIES = args.retries
    
    if not args.quiet:
        print(f"Model: {args.model}")
        print(f"Timeout: {args.timeout}s")
        print(f"Retries: {args.retries}")
        print(f"Input: {input_path}")
        print("-" * 40)
    
    if input_path.is_file():
        if not args.quiet:
            print(f"\n>>> OCR: {input_path.name}")
        text = ocr.recognize(str(input_path), prompt=prompt_text, show_progress=not args.quiet)
        if args.quiet:
            print(text)
        else:
            print(f"\nResult ({len(text)} chars):")
            print(text[:500] + "..." if len(text) > 500 else text)
        
    elif input_path.is_dir():
        page_dirs = find_images_in_folder(input_path)
        
        if page_dirs:
            if not args.quiet:
                print(f"Found {len(page_dirs)} pages")
            result = ocr.recognize_folder(input_path, args.output)
            if args.quiet:
                print(result)
            else:
                print(f"\nTotal: {len(result)} characters")
        else:
            print(f"Error: No page folders (page_XXX) found")
            sys.exit(1)
    
    if args.output:
        if not args.quiet:
            print(f"\n[Saved] {args.output}")


if __name__ == "__main__":
    main()
