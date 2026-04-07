# -*- coding: utf-8 -*-
import os
import sys
import subprocess
import tempfile
import shutil
from pathlib import Path
import time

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


class PDFConverterCLI:
    def __init__(self):
        self.pdf_path = None
        self.images = []
        self.temp_dir = None
        self.raw_text = ""
        self.processed_text = ""
        self.output_md = None
        self.output_docx = None
        self.total_pages = 0
    
    def clear_screen(self):
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def print_header(self):
        self.clear_screen()
        print("=" * 60)
        print("   PDF SCAN TO WORD CONVERTER")
        print("   (OCR + Post-processing)")
        print("=" * 60)
        print()
    
    def print_menu(self):
        print("\n--- MAIN MENU ---")
        print("1. Select PDF file")
        print("2. Convert PDF to images (page selection)")
        print("3. OCR - top part (glm-ocr)")
        print("4. OCR - bottom part (glm-ocr)")
        print("5. Post-process text (translategemma)")
        print("6. Save to MD")
        print("7. Convert to Word (pandoc)")
        print("8. Run full cycle")
        print("9. Show status")
        print("0. Exit")
        print()
    
    def wait_enter(self):
        input("\nPress Enter to continue...")
    
    def select_pdf(self):
        self.print_header()
        print("\n--- SELECT PDF ---\n")
        
        default_path = Path.home() / "Desktop" / "Савицкий скан.pdf"
        if default_path.exists():
            print(f"Default file: {default_path}")
            choice = input("Use it? (y/n): ").strip().lower()
            if choice == 'y':
                self.pdf_path = default_path
                print(f"\nSelected: {self.pdf_path}")
                print("\nGo to conversion...")
                input("\nPress Enter or Ctrl+C...")
                self.convert_pdf_to_images()
                return
        
        print("\nEnter full path to PDF:")
        path = input("> ").strip().strip('"')
        
        if os.path.exists(path):
            self.pdf_path = Path(path)
            print(f"\nSelected: {self.pdf_path}")
            print("\nGo to conversion...")
            input("\nPress Enter or Ctrl+C...")
            self.convert_pdf_to_images()
        else:
            print(f"\nError: file not found: {path}")
            self.wait_enter()
    
    def convert_pdf_to_images(self, start_page=None, end_page=None):
        if not self.pdf_path:
            print("\nError: select PDF first!")
            self.wait_enter()
            return
        
        self.print_header()
        print("\n--- CONVERT PDF TO IMAGES ---\n")
        print(f"Source: {self.pdf_path}")
        
        try:
            doc = fitz.open(str(self.pdf_path))
            total_pages = len(doc)
            print(f"Total pages in PDF: {total_pages}")
        except Exception as e:
            print(f"Error reading PDF: {e}")
            self.wait_enter()
            return
        
        print("\n--- PAGE SELECTION ---")
        print("Examples:")
        print("  1     - only page 1")
        print("  1 5   - pages 1 to 5")
        print("  all   - all pages")
        print()
        
        if start_page is None:
            selection = input(f"Enter pages (1-{total_pages} or 'all'): ").strip().lower()
            
            if selection == 'all':
                start_page = 1
                end_page = total_pages
            else:
                parts = selection.split()
                try:
                    if len(parts) == 1:
                        start_page = end_page = int(parts[0])
                    else:
                        start_page = int(parts[0])
                        end_page = int(parts[1])
                except ValueError:
                    print("Invalid input!")
                    self.wait_enter()
                    return
                
                if start_page < 1 or end_page > total_pages or start_page > end_page:
                    print(f"Invalid range! Use 1-{total_pages}")
                    self.wait_enter()
                    return
        else:
            if end_page is None:
                end_page = start_page
        
        print(f"\nWill process: pages {start_page}-{end_page}")
        
        if self.temp_dir and os.path.exists(self.temp_dir):
            print("Removing old temp files...")
            shutil.rmtree(self.temp_dir)
        
        self.temp_dir = tempfile.mkdtemp(prefix="pdf_ocr_")
        print(f"\nTemp dir: {self.temp_dir}")
        
        print("\nConverting PDF to images (pages will be split in 2)...")
        
        try:
            page_dirs = []
            for page_num in range(start_page, end_page + 1):
                page = doc[page_num - 1]
                pix = page.get_pixmap(dpi=300)
                
                page_dir = os.path.join(self.temp_dir, f"page_{page_num}")
                os.makedirs(page_dir, exist_ok=True)
                
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                width, height = img.size
                half_height = height // 2
                
                top_img = img.crop((0, 0, width, half_height))
                bottom_img = img.crop((0, half_height, width, height))
                
                top_path = os.path.join(page_dir, "top.png")
                bottom_path = os.path.join(page_dir, "bottom.png")
                
                top_img.save(top_path, "PNG")
                bottom_img.save(bottom_path, "PNG")
                
                page_dirs.append({
                    'num': page_num,
                    'dir': page_dir,
                    'top': top_path,
                    'bottom': bottom_path
                })
                
                print(f"Page {page_num}/{end_page - start_page + 1} - saved")
                pix = None
            
            doc.close()
            self.images = page_dirs
            self.total_pages = len(page_dirs)
            print(f"\nDone! {self.total_pages} pages, {self.total_pages * 2} images created")
            
        except Exception as e:
            print(f"\nError: {e}")
        
        self.wait_enter()
    
    def run_ocr_streaming(self, image_path, part_name):
        if not os.path.exists(image_path):
            return ""
        
        print(f"\n      [{part_name}] Running OCR...")
        
        try:
            full_text = ""
            for response in ollama.generate(
                model='glm-ocr:latest',
                prompt='Extract ALL text from this image in MARKDOWN format. Preserve: tables (use | and --- for markdown tables - NO empty lines between header and body), formulas (use $...$ for inline, $$...$$ for block), line breaks within paragraphs only. Return ONLY the extracted text with NO separators, page markers, or comments.',
                images=[image_path],
                stream=True
            ):
                chunk = response['response']
                print(chunk, end='', flush=True)
                full_text += chunk
            
            return full_text.strip()
            
        except Exception as e:
            print(f"Error: {e}")
            return ""
    
    def process_ocr_sequential(self, part="both"):
        if not self.images:
            print("\nError: convert PDF to images first!")
            self.wait_enter()
            return
        
        self.print_header()
        
        if part == "top":
            print("\n--- OCR (TOP PARTS ONLY) ---")
        elif part == "bottom":
            print("\n--- OCR (BOTTOM PARTS ONLY) ---")
        else:
            print("\n--- OCR (ALL PARTS) ---")
        
        print(f"\nTotal pages: {self.total_pages}")
        print("Model: glm-ocr:latest")
        print("\nStarting OCR with streaming...\n")
        print("=" * 60)
        
        self.raw_text = ""
        
        for page_data in self.images:
            page_num = page_data['num']
            print(f"\n>>> Page {page_num}/{self.total_pages}")
            print("-" * 40)
            
            if part in ["top", "both"]:
                top_text = self.run_ocr_streaming(page_data['top'], "top")
                if self.raw_text and not self.raw_text.endswith('\n'):
                    self.raw_text += '\n'
                self.raw_text += top_text
            
            if part in ["bottom", "both"]:
                bottom_text = self.run_ocr_streaming(page_data['bottom'], "bottom")
                if self.raw_text and not self.raw_text.endswith('\n'):
                    self.raw_text += '\n'
                self.raw_text += bottom_text
        
        print("\n" + "=" * 60)
        print("OCR done!")
        print(f"Total chars: {len(self.raw_text)}")
        
        self.wait_enter()
    
    def postprocess_text(self):
        if not self.raw_text:
            print("\nError: run OCR first!")
            self.wait_enter()
            return
        
        self.print_header()
        print("\n--- POST-PROCESS ---\n")
        print("Model: translategemma:latest")
        print("Tasks:")
        print("  - Remove unnecessary line breaks")
        print("  - Add punctuation")
        print("  - Fix tables")
        print("  - Handle formulas")
        print("\nStarting with streaming...\n")
        print("=" * 60)
        
        prompt = f"""You are an OCR text editor. Fix errors in the scanned text while preserving ALL content.

Your tasks:
1. Fix obvious OCR typos in text (азродинамич → аэродинамических, скан → станций, etc.)
2. Add missing punctuation where clearly needed (end of sentences, commas)
3. Fix errors in tables if obvious (wrong characters, missing separators)
4. Fix errors in formulas if obvious (wrong symbols)
5. PRESERVE all original content - never remove or truncate text
6. Keep table structure and all formula syntax ($...$, $$...$$)

Original OCR text:
{self.raw_text}

Edited text:"""

        try:
            full_text = ""
            for response in ollama.generate(
                model='translategemma:latest',
                prompt=prompt,
                stream=True
            ):
                chunk = response['response']
                print(chunk, end='', flush=True)
                full_text += chunk
            
            self.processed_text = full_text.strip()
            self.processed_text = self._cleanup_tables(self.processed_text)
            print("\n" + "=" * 60)
            print("Post-process done!")
            print(f"Chars: {len(self.processed_text)}")
            
        except Exception as e:
            print(f"Error: {e}")
            self.processed_text = self.raw_text
        
        self.wait_enter()
    
    def _cleanup_tables(self, text):
        import re
        text = re.sub(r'(\|[-]+\|)\n+(\|[^|])', r'\1\n\2', text)
        return text
    
    def save_to_md(self):
        if not self.processed_text and not self.raw_text:
            print("\nError: nothing to save!")
            self.wait_enter()
            return
        
        self.print_header()
        print("\n--- SAVE TO MD ---\n")
        
        if self.processed_text:
            text_to_save = self.processed_text
            default_name = self.pdf_path.stem + "_processed.md" if self.pdf_path else "output_processed.md"
        else:
            text_to_save = self.raw_text
            default_name = self.pdf_path.stem + "_raw.md" if self.pdf_path else "output_raw.md"
        
        print(f"Default name: {default_name}")
        
        filename = input("Enter filename (or Enter): ").strip()
        
        if not filename:
            filename = default_name
        
        if not filename.endswith('.md'):
            filename += '.md'
        
        self.output_md = OUTPUT_DIR / filename
        
        text_to_save = self._cleanup_tables(text_to_save)
        
        try:
            with open(self.output_md, 'w', encoding='utf-8') as f:
                f.write(text_to_save)
            
            print(f"\nSaved: {self.output_md}")
            print(f"Size: {os.path.getsize(self.output_md)} bytes")
            
        except Exception as e:
            print(f"\nError: {e}")
        
        self.wait_enter()
    
    def convert_to_word(self):
        if not self.output_md or not os.path.exists(self.output_md):
            print("\nError: save MD first!")
            self.wait_enter()
            return
        
        self.print_header()
        print("\n--- CONVERT TO WORD ---\n")
        print(f"Source MD: {self.output_md}")
        
        default_name = self.output_md.stem + ".docx"
        self.output_docx = OUTPUT_DIR / default_name
        
        print(f"Output DOCX: {self.output_docx}")
        
        try:
            cmd = [PANDOC_PATH, str(self.output_md), "-o", str(self.output_docx), "--wrap=none"]
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode == 0 and os.path.exists(self.output_docx):
                print(f"\nSuccess! Word file: {self.output_docx}")
                print(f"Size: {os.path.getsize(self.output_docx)} bytes")
                self.open_file(self.output_docx)
            else:
                print(f"\nError: {result.stderr}")
                
        except Exception as e:
            print(f"\nError: {e}")
        
        self.wait_enter()
    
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
            print(f"\nFile opened: {filepath}")
        except Exception as e:
            print(f"\nCould not open file: {e}")
    
    def full_cycle(self):
        self.select_pdf()
        self.process_ocr_sequential("both")
        self.postprocess_text()
        self.save_to_md()
        self.convert_to_word()
        
        self.print_header()
        print("\n=== FULL CYCLE DONE ===\n")
        if self.output_docx:
            print(f"Result: {self.output_docx}")
        self.wait_enter()
    
    def show_status(self):
        self.print_header()
        print("\n--- STATUS ---\n")
        
        print(f"PDF: {self.pdf_path if self.pdf_path else 'not selected'}")
        print(f"Temp dir: {self.temp_dir if self.temp_dir else 'not created'}")
        print(f"Pages: {self.total_pages}")
        print(f"Images: {len(self.images) * 2}")
        print(f"OCR text (chars): {len(self.raw_text)}")
        print(f"Processed text (chars): {len(self.processed_text)}")
        print(f"MD file: {self.output_md if self.output_md else 'not saved'}")
        print(f"Word file: {self.output_docx if self.output_docx else 'not created'}")
        
        print(f"\nOutput dir: {OUTPUT_DIR}")
        
        self.wait_enter()
    
    def run(self):
        while True:
            self.print_header()
            self.print_menu()
            
            choice = input("Select: ").strip()
            
            if choice == '1':
                self.select_pdf()
            elif choice == '2':
                self.convert_pdf_to_images()
            elif choice == '3':
                self.process_ocr_sequential("top")
            elif choice == '4':
                self.process_ocr_sequential("bottom")
            elif choice == '5':
                self.postprocess_text()
            elif choice == '6':
                self.save_to_md()
            elif choice == '7':
                self.convert_to_word()
            elif choice == '8':
                self.full_cycle()
            elif choice == '9':
                self.show_status()
            elif choice == '0':
                print("\nBye!")
                break
            else:
                print("\nInvalid choice!")
                self.wait_enter()


if __name__ == "__main__":
    cli = PDFConverterCLI()
    cli.run()
