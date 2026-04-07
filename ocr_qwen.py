# -*- coding: utf-8 -*-
"""
OCR Script - qwen2.5vl:3b
CLI с прогресс баром
"""
import os
import sys
import argparse
import threading
import time
from pathlib import Path

STREAM_TIMEOUT = 120
OCR_RETRIES = 3

try:
    import ollama
except ImportError:
    print("Install: pip install ollama")
    sys.exit(1)


class OCR:
    def __init__(self, model="qwen2.5vl:3b"):
        self.model = model
        self.stream_timeout = STREAM_TIMEOUT
    
    def recognize(self, image_path, verbose=True):
        if not os.path.exists(image_path):
            return ""
        
        default_prompt = "Extract all text from this image:"
        
        for attempt in range(1, OCR_RETRIES + 1):
            try:
                result_container = [""]
                last_chunk_time = [time.time()]
                stopped = [False]
                
                def generate():
                    try:
                        full_text = ""
                        for response in ollama.generate(
                            model=self.model,
                            prompt=default_prompt,
                            images=[image_path],
                            stream=True
                        ):
                            if stopped[0]:
                                break
                            last_chunk_time[0] = time.time()
                            if verbose:
                                sys.stdout.write(response['response'])
                                sys.stdout.flush()
                            full_text += response['response']
                        result_container[0] = full_text
                    except Exception as e:
                        if verbose:
                            sys.stderr.write(f"Error: {e}\n")
                
                thread = threading.Thread(target=generate)
                thread.daemon = True
                thread.start()
                
                while thread.is_alive():
                    thread.join(5)
                    if time.time() - last_chunk_time[0] > self.stream_timeout:
                        if verbose:
                            print(f"\n[Timeout, retry {attempt}/{OCR_RETRIES}]...")
                        stopped[0] = True
                        time.sleep(2)
                        break
                
                if stopped[0]:
                    continue
                
                full_text = result_container[0] or ""
                
                if full_text and len(full_text.strip()) > 3:
                    if verbose:
                        print()
                    return full_text.strip()
                else:
                    if verbose:
                        print(f"\n[Empty, retry {attempt}/{OCR_RETRIES}]...")
                    time.sleep(1)
                    
            except Exception as e:
                if verbose:
                    print(f"\n[Error: {e}, retry {attempt}/{OCR_RETRIES}]...")
        
        return ""
    
    def recognize_page(self, page_data, verbose=True):
        page_num = page_data.get('num', 0)
        text = ""
        
        print(f"\n=== Page {page_num} ===")
        
        if 'top' in page_data:
            print(f"[TOP] Processing...")
            top_text = self.recognize(page_data['top'], verbose)
            print(f"[TOP] Done: {len(top_text)} chars")
            if text and not text.endswith('\n'):
                text += '\n'
            text += top_text
        
        if 'bottom' in page_data:
            print(f"[BOTTOM] Processing...")
            bottom_text = self.recognize(page_data['bottom'], verbose)
            print(f"[BOTTOM] Done: {len(bottom_text)} chars")
            if text and not text.endswith('\n'):
                text += '\n'
            text += bottom_text
        
        if 'full' in page_data:
            full_text = self.recognize(page_data['full'], verbose)
            text += full_text
        
        return text
    
    def recognize_folder(self, folder_path, output_file=None, verbose=True):
        folder = Path(folder_path)
        page_dirs = sorted(folder.glob("page_*"))
        
        if not page_dirs:
            print(f"Error: No page folders found in {folder}")
            return ""
        
        all_text = []
        total_pages = len(page_dirs)
        total_parts = 0
        
        for page_dir in page_dirs:
            parts = 0
            if (page_dir / "top.png").exists():
                parts += 1
            if (page_dir / "bottom.png").exists():
                parts += 1
            if (page_dir / "full.png").exists():
                parts += 1
            total_parts += parts
        
        start_time = time.time()
        processed_parts = 0
        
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
                page_text = self.recognize_page(page_data, verbose)
                all_text.append(f"--- Page {page_num} ---\n{page_text}")
                
                processed_parts += len(page_data) - 1
                
                elapsed = int(time.time() - start_time)
                mins = elapsed // 60
                secs = elapsed % 60
                
                pct = int(100 * processed_parts / total_parts)
                bar_len = 20
                filled = int(bar_len * processed_parts / total_parts)
                bar = '=' * filled + '-' * (bar_len - filled)
                
                if processed_parts > 0:
                    eta = int((elapsed / processed_parts) * (total_parts - processed_parts))
                    eta_mins = eta // 60
                    eta_secs = eta % 60
                else:
                    eta_mins, eta_secs = 0, 0
                
                print(f"\n=== Progress: [{bar}] {pct}% | {processed_parts}/{total_parts} | {mins:02d}:{secs:02d} | ETA: {eta_mins:02d}:{eta_secs:02d} ===")
        
        result = '\n\n'.join(all_text)
        
        total_time = int(time.time() - start_time)
        total_mins = total_time // 60
        total_secs = total_time % 60
        
        print(f"\n{'='*50}")
        print(f"DONE! Time: {total_mins:02d}:{total_secs:02d}")
        print(f"Total chars: {len(result)}")
        print(f"{'='*50}")
        
        if output_file:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(result)
            print(f"\n[Saved] {output_file}")
        
        return result


def main():
    parser = argparse.ArgumentParser(description="OCR with qwen2.5vl:3b")
    parser.add_argument('input', help='Image, folder, or page folder')
    parser.add_argument('-o', '--output', help='Output markdown file')
    parser.add_argument('-m', '--model', default='qwen2.5vl:3b', help='Model (default: qwen2.5vl:3b)')
    parser.add_argument('-t', '--timeout', type=int, default=120, help='Timeout in seconds')
    parser.add_argument('-r', '--retries', type=int, default=3, help='Number of retries')
    parser.add_argument('-q', '--quiet', action='store_true', help='Minimal output')
    
    args = parser.parse_args()
    
    input_path = Path(args.input)
    
    if not input_path.exists():
        print(f"Error: File not found: {input_path}")
        sys.exit(1)
    
    ocr = OCR(model=args.model)
    ocr.stream_timeout = args.timeout
    global OCR_RETRIES
    OCR_RETRIES = args.retries
    
    verbose = not args.quiet
    
    print(f"\n{'='*50}")
    print("OCR - Text Recognition")
    print(f"{'='*50}")
    print(f"Model:   {args.model}")
    print(f"Input:   {input_path}")
    print(f"Timeout: {args.timeout}s")
    print(f"{'='*50}\n")
    
    if input_path.is_file():
        if verbose:
            print(f">>> OCR: {input_path.name}")
        text = ocr.recognize(str(input_path), verbose)
        print(f"\nResult ({len(text)} chars):")
        print(text[:500] + "..." if len(text) > 500 else text)
        
    elif input_path.is_dir():
        page_dirs = list(input_path.glob("page_*"))
        
        if page_dirs:
            if verbose:
                print(f"Found {len(page_dirs)} pages")
            result = ocr.recognize_folder(input_path, args.output, verbose)
            if verbose:
                print(f"\nTotal: {len(result)} characters")
        else:
            print(f">>> OCR folder: {input_path.name}")
            text = ocr.recognize(str(input_path), verbose)
            if args.output:
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(text)
                print(f"\n[Saved] {args.output}")
    
    if args.output:
        print(f"\n[Output] {args.output}")


if __name__ == "__main__":
    main()
