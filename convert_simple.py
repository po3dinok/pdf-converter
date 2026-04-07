import os
import sys
import tempfile
import shutil
import base64
from pathlib import Path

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

PDF_PATH = os.getenv("PDF_PATH", "./input.pdf")
OUTPUT_DIR = Path.home() / "Desktop" / "pdf_converter_output"
OUTPUT_DIR.mkdir(exist_ok=True)

def convert_pdf_to_images(pdf_path, start_page=1, end_page=None):
    doc = fitz.open(str(pdf_path))
    if end_page is None:
        end_page = len(doc)
    
    temp_dir = tempfile.mkdtemp(prefix="pdf_ocr_")
    page_dirs = []
    
    for page_num in range(start_page, end_page + 1):
        page = doc[page_num - 1]
        pix = page.get_pixmap(dpi=300)
        
        page_dir = os.path.join(temp_dir, f"page_{page_num}")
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
    return temp_dir, page_dirs

def run_ocr(image_path, part_name):
    if not os.path.exists(image_path):
        return ""
    
    print(f"      [{part_name}] Running OCR...")
    
    with open(image_path, "rb") as f:
        img_b64 = base64.b64encode(f.read()).decode('utf-8')
    
    full_text = ""
    try:
        for response in ollama.generate(
            model='glm-ocr:latest',
            prompt='Extract ALL text from this image in MARKDOWN format. Preserve: tables (use | and --- for markdown tables - NO empty lines between header and body), formulas (use $...$ for inline, $$...$$ for block), line breaks within paragraphs only. Return ONLY the extracted text with NO separators, page markers, or comments.',
            images=[img_b64],
            stream=True
        ):
            chunk = response['response']
            print(chunk, end='', flush=True)
            full_text += chunk
    except Exception as e:
        print(f"Error: {e}")
    
    return full_text.strip()

def main():
    pdf_path = Path(PDF_PATH)
    if not pdf_path.exists():
        print(f"File not found: {pdf_path}")
        return
    
    print(f"Processing: {pdf_path}")
    print(f"Output dir: {OUTPUT_DIR}")
    print()
    
    temp_dir, images = convert_pdf_to_images(pdf_path, start_page=20, end_page=20)
    print(f"\nCreated {len(images) * 2} images")
    
    raw_text = ""
    for page_data in images:
        page_num = page_data['num']
        print(f"\n>>> Page {page_num}")
        
        top_text = run_ocr(page_data['top'], "top")
        if raw_text and not raw_text.endswith('\n'):
            raw_text += '\n'
        raw_text += top_text
        
        bottom_text = run_ocr(page_data['bottom'], "bottom")
        if raw_text and not raw_text.endswith('\n'):
            raw_text += '\n'
        raw_text += bottom_text
    
    output_md = OUTPUT_DIR / (pdf_path.stem + "_raw.md")
    with open(output_md, 'w', encoding='utf-8') as f:
        f.write(raw_text)
    
    print(f"\n\nSaved: {output_md}")
    print(f"Size: {os.path.getsize(output_md)} bytes")
    
    shutil.rmtree(temp_dir)
    print("Temp files cleaned up")

if __name__ == "__main__":
    main()
