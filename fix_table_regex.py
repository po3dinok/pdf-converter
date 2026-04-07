# -*- coding: utf-8 -*-
import re

md_file = "./input.md"

with open(md_file, 'r', encoding='utf-8') as f:
    content = f.read()

broken_table = r'Таблица 11\s*\n\s*Районы СССР по интенсивности ветра \| I \| II \| III \| IV \| V \| VI \| VII --- \| --- \| --- \| --- \| --- \| --- \| ---\s*\$\?\\?q_\d\?, Па \| 270 \| 350 \| 450 \| 550 \| 700 \| 850 \| 1000 \$v\$, м/с \| 21 \| 24 \| 27 \| 30 \| 34 \| 37 \| 40 \$u\$, км/ч \| 75 \| 85 \| 97 \| 107 \| 121 \| 133 \| 144'

correct_table = """Таблица 11

Районы СССР по интенсивности ветра | I | II | III | IV | V | VI | VII
--- | --- | --- | --- | --- | --- | --- |
$q_0$, Па | 270 | 350 | 450 | 550 | 700 | 850 | 1000
$v$, м/с | 21 | 24 | 27 | 30 | 34 | 37 | 40
$u$, км/ч | 75 | 85 | 97 | 107 | 121 | 133 | 144"""

pattern = r'Таблица 11\s*\n\s*Районы СССР по интенсивности ветра \| I \| II \| III \| IV \| V \| VII ---\| ---\| ---\| ---\| ---\| ---\| ---\s*\$\w+\$, \w+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \$\w+\$, \w+/с \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \$\w+\$, \w+/ч \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+ \| \d+'

new_content = re.sub(pattern, correct_table, content)

if new_content != content:
    output_file = md_file.replace('.md', '_fixed2.md')
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print(f"Saved to: {output_file}")
else:
    print("Pattern not found, trying simpler approach")
    print(content[5500:6000])
