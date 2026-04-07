#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import argparse
import subprocess
import sys
from pathlib import Path

PANDOC_PATH = Path(__file__).parent / "pandoc" / "pandoc-3.9" / "pandoc.exe"
if not PANDOC_PATH.exists():
    PANDOC_PATH = Path.home() / "Desktop" / "pandoc" / "pandoc-3.9" / "pandoc.exe"
    if not PANDOC_PATH.exists():
        PANDOC_PATH = Path("pandoc")

def convert_md_to_docx(md_path, output_path=None, preserve_formatting=True, quiet=False):
    md_file = Path(md_path)
    
    if not md_file.exists():
        print(f"Error: File not found: {md_file}")
        return False, None
    
    if not output_path:
        output_path = md_file.with_suffix('.docx')
    else:
        output_path = Path(output_path)
    
    cmd = [
        str(PANDOC_PATH),
        str(md_file),
        "-o", str(output_path),
        "--wrap=none"
    ]
    
    if preserve_formatting:
        cmd.extend(["--standalone", "-f", "markdown+raw_tex"])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode == 0 and output_path.exists():
        if not quiet:
            print(f"[OK] Created: {output_path}")
            print(f"  Size: {output_path.stat().st_size:,} bytes")
        return True, output_path
    else:
        print(f"[ERROR] {result.stderr}")
        return False, None

def main():
    parser = argparse.ArgumentParser(
        description="MD2DOCX: Конвертирует Markdown в Word через Pandoc",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  python md2docx.py file.md                   Конвертировать в file.docx
  python md2docx.py input.md -o out.docx     Свое имя вывода
  python md2docx.py *.md                     Все md файлы
  python md2docx.py *.md -o docs/            В папку docs
  python md2docx.py file.md -q               Минимальный вывод
        """
    )
    parser.add_argument('input', nargs='+', help='Входные .md файл(ы)')
    parser.add_argument('-o', '--output', help='Выходной .docx файл (или папка для нескольких)')
    parser.add_argument('--no-standalone', action='store_true', help='Без standalone режима')
    parser.add_argument('-q', '--quiet', action='store_true', help='Минимальный вывод')
    
    args = parser.parse_args()
    
    if len(args.input) > 1:
        output_dir = Path(args.output) if args.output else Path.cwd()
        output_dir.mkdir(parents=True, exist_ok=True)
        
        for md_file in args.input:
            md_path = Path(md_file)
            out_path = output_dir / f"{md_path.stem}.docx"
            if not args.quiet:
                print(f"\n[{md_path.name}]")
            convert_md_to_docx(md_path, out_path, not args.no_standalone, args.quiet)
    else:
        md_path = Path(args.input[0])
        output_path = Path(args.output) if args.output else None
        success, result = convert_md_to_docx(md_path, output_path, not args.no_standalone, args.quiet)
        if args.quiet and success:
            print(result)

if __name__ == "__main__":
    main()
