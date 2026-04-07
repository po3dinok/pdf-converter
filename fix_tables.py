# -*- coding: utf-8 -*-
import sys
import os
import re

if sys.platform == 'win32':
    import codecs
    sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
    sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    os.system('chcp 65001 >nul')

try:
    import ollama
except ImportError:
    print("pip install ollama")
    sys.exit(1)

md_file = "./input.md"

with open(md_file, 'r', encoding='utf-8') as f:
    content = f.read()

table_pattern = r'(\|.*?\|[\s\n]*?---[\s\n]*?\|.*?\|[\s\n]*?)(.*?)(?=\n\n[A-ZА-Я]|$)'

def fix_table(table_text):
    prompt = f"""Output ONLY the fixed markdown table, nothing else. Each data row on separate line.

Broken table:
{table_text}

Fixed table:"""

    full_text = ""
    for response in ollama.generate(model='mistral-small3.1:24b', prompt=prompt, stream=True):
        chunk = response['response']
        print(chunk, end='', flush=True)
        full_text += chunk
    
    full_text = full_text.strip()
    full_text = full_text.strip('```').strip()
    
    return full_text

tables_found = []
for match in re.finditer(table_pattern, content, re.DOTALL):
    table_start = match.start()
    table_end = match.end()
    table_text = match.group(0)
    if '|' in table_text and ('---' in table_text or '|' in table_text.split('---')[0]):
        print(f"\n\nFound table at position {table_start}-{table_end}")
        print(f"Table preview: {table_text[:200]}...")
        tables_found.append((table_start, table_end, table_text))

if tables_found:
    print(f"\n\nProcessing {len(tables_found)} table(s)...")
    
    new_content = content
    offset = 0
    
    for i, (start, end, table_text) in enumerate(tables_found):
        print(f"\n=== Fixing table {i+1} ===")
        fixed_table = fix_table(table_text)
        
        new_content = new_content[:start+offset] + fixed_table + new_content[end+offset:]
        offset += len(fixed_table) - len(table_text)
    
    output_file = md_file.replace('.md', '_fixed.md')
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(new_content)
    
    print(f"\n\nSaved to: {output_file}")
else:
    print("No tables found!")
