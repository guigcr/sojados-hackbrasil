"""Normalize the official SND tab-separated public debenture export."""
import csv
import json
import pathlib
import re
import sys

with open(sys.argv[1], encoding='latin-1') as file:
    for line in file:
        if 'Gerado em' in line:
            match = re.search(r'(\d{2}/\d{2}/\d{4})', line)
            if match:
                date = '-'.join(reversed(match[1].split('/')))
        if line.startswith('Codigo do Ativo\t'):
            header = [part.strip() for part in line.rstrip('\r\n').split('\t')]
            break
    reader = csv.DictReader(file, fieldnames=header, delimiter='\t', quoting=csv.QUOTE_NONE)
    rows = []
    for row in reader:
        code = (row.get('Codigo do Ativo') or '').strip()
        if not re.fullmatch(r'[A-Z0-9]{6}', code):
            continue
        values = [(row.get(key) or '').strip() for key in
                  ('Empresa', 'ISIN', 'Data de Vencimento', 'indice', 'Situacao', 'Deb. Incent. (Lei 12.431)')]
        rows.append([code, *values])
pathlib.Path('public/credit/snd.json').write_text(json.dumps({'date':date,'rows':rows},ensure_ascii=False,separators=(',', ':'))+'\n')
print(len(rows), date)
