# -*- coding: utf-8 -*-
import ollama
import sys

with open('C:/Users/Student/Desktop/pdf_converter_output/test_table_raw.md', 'r', encoding='utf-8') as f:
    chunk_text = f.read()

with open('C:/Users/Student/Desktop/pdf_converter_output/test_prompt.txt', 'r', encoding='utf-8') as f:
    prompt_template = f.read()

chunk_prompt = prompt_template + "\n\nТекст:\n" + chunk_text + "\n\nИсправленный текст:"

print("=== INPUT TEXT ===")
print(chunk_text)
print("\n=== OUTPUT ===")

full_text = ""
for response in ollama.generate(model='translategemma:27b', prompt=chunk_prompt, stream=True):
    print(response['response'], end='', flush=True)
    full_text += response['response']

with open('C:/Users/Student/Desktop/pdf_converter_output/test_result.md', 'w', encoding='utf-8') as f:
    f.write(full_text)
