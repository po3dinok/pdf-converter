#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
PDF to Images Converter
Конвертирует PDF страницы в изображения (300 DPI), разделяя каждую страницу на верхнюю/нижнюю части
"""
import os
import sys
import argparse
import tempfile
from pathlib import Path

try:
    import fitz
    from PIL import Image
except ImportError:
    print("Install: pip install pymupdf pillow")
    sys.exit(1)


def pdf_to_images(pdf_path, output_dir=None, start_page=1, end_page=None, dpi=300, split_half=True):
    """
    Конвертирует PDF в изображения
    
    Args:
        pdf_path: путь к PDF файлу
        output_dir: папка для сохранения изображений
        start_page: начальная страница (1-based)
        end_page: конечная страница (None = все)
        dpi: разрешение
        split_half: разделять страницу на верх/низ
    
    Returns:
        list: список dict с данными страниц {'num', 'top', 'bottom', 'full'}
    """
    pdf_path = Path(pdf_path)
    
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")
    
    if output_dir is None:
        output_dir = pdf_path.stem + "_images"
    
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    
    doc = fitz.open(str(pdf_path))
    total_pages = len(doc)
    
    end_page = end_page or total_pages
    start_page = max(1, start_page)
    end_page = min(total_pages, end_page)
    
    pages_info = []
    
    for page_num in range(start_page, end_page + 1):
        page = doc[page_num - 1]
        pix = page.get_pixmap(dpi=dpi)
        
        page_dir = output_dir / f"page_{page_num:03d}"
        page_dir.mkdir(exist_ok=True)
        
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        
        page_info = {
            'num': page_num,
            'dir': str(page_dir),
        }
        
        if split_half:
            width, height = img.size
            half_height = height // 2
            
            top_img = img.crop((0, 0, width, half_height))
            bottom_img = img.crop((0, half_height, width, height))
            
            top_path = page_dir / "top.png"
            bottom_path = page_dir / "bottom.png"
            
            top_img.save(top_path, "PNG")
            bottom_img.save(bottom_path, "PNG")
            
            page_info['top'] = str(top_path)
            page_info['bottom'] = str(bottom_path)
        else:
            full_path = page_dir / "full.png"
            img.save(full_path, "PNG")
            page_info['full'] = str(full_path)
        
        pages_info.append(page_info)
        print(f"  Page {page_num}/{end_page} -> {page_dir.name}")
        
        pix = None
    
    doc.close()
    
    return pages_info, output_dir


def main():
    parser = argparse.ArgumentParser(
        description="PDF → Images: Конвертирует PDF страницы в изображения",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python pdf_to_images.py doc.pdf                     Все страницы
  python pdf_to_images.py doc.pdf -o images/           В папку images
  python pdf_to_images.py doc.pdf -p 1-10             Страницы 1-10
  python pdf_to_images.py doc.pdf -p 5                 Только страница 5
  python pdf_to_images.py doc.pdf --no-split          Без раз split
  python pdf_to_images.py doc.pdf --dpi 150           DPI 150 (быстрее)
        """
    )
    parser.add_argument('pdf', help='Входной PDF файл')
    parser.add_argument('-o', '--output', help='Папка для изображений')
    parser.add_argument('-p', '--pages', type=str, default='1-end',
                        help='Диапазон страниц: 1-10 или 5 или all (по умолчанию: all)')
    parser.add_argument('--no-split', action='store_true',
                        help='Не разделять страницу пополам')
    parser.add_argument('--dpi', type=int, default=300,
                        help='Разрешение DPI (по умолчанию: 300)')
    parser.add_argument('-q', '--quiet', action='store_true',
                        help='Минимальный вывод')
    
    args = parser.parse_args()
    
    pdf_path = Path(args.pdf)
    if not pdf_path.exists():
        print(f"Error: File not found: {pdf_path}")
        sys.exit(1)
    
    pages_arg = args.pages.lower()
    if pages_arg == 'all' or pages_arg == '1-end':
        start_page, end_page = 1, None
    elif '-' in pages_arg:
        parts = pages_arg.split('-')
        start_page = int(parts[0])
        end_page = int(parts[1]) if parts[1] else None
    else:
        start_page = end_page = int(pages_arg)
    
    if not args.quiet:
        print(f"\nConverting: {pdf_path.name}")
        print(f"Pages: {start_page}-{end_page or 'all'}")
        print(f"DPI: {args.dpi}")
        print(f"Split: {not args.no_split}")
        print("-" * 40)
    
    pages_info, output_dir = pdf_to_images(
        pdf_path,
        output_dir=args.output,
        start_page=start_page,
        end_page=end_page,
        dpi=args.dpi,
        split_half=not args.no_split
    )
    
    if not args.quiet:
        print(f"\n[OK] Created {len(pages_info)} pages in: {output_dir}")
    else:
        print(output_dir)


if __name__ == "__main__":
    main()
