"""Build research snapshots from three CVM ZIPs: registry, daily reports, CDA."""
import collections
import csv
import io
import json
import pathlib
import re
import sys
import zipfile

registry, daily, cda = map(zipfile.ZipFile, sys.argv[1:4])
out = pathlib.Path('public/cvm-funds')
out.mkdir(parents=True, exist_ok=True)

def records(archive, name):
    with archive.open(name) as file:
        yield from csv.DictReader(io.TextIOWrapper(file, encoding='latin-1'), delimiter=';')

def ident(value):
    return re.sub(r'\D', '', value or '')

def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

def group(row):
    text = row['Tipo_Classe'].upper()
    if 'FIDC' in text:
        return 'FIDC'
    if re.search(r'\bFIP\b', text):
        return 'FIP'
    if re.search(r'\bFIF\b', text):
        return {'Ações':'Equity', 'Renda Fixa':'Fixed Income', 'Multimercado':'Multi-Asset',
                'Cambial':'FX'}.get(row['Classificacao'], 'FIF – Other')

def write(name, data):
    (out / (name + '.json')).write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'), allow_nan=False)+'\n')

funds = {}
for row in records(registry, 'registro_classe.csv'):
    key = ident(row['CNPJ_Classe'])
    category = group(row)
    if len(key) == 14 and category and row['Situacao'] != 'Cancelado':
        funds[key] = [key, row['Denominacao_Social'], category, row['Situacao'],
                      number(row['Patrimonio_Liquido']), row['Data_Patrimonio_Liquido'], None]

reports = collections.defaultdict(list)
for name in daily.namelist():
    if not name.endswith('.csv'):
        continue
    for row in records(daily, name):
        key = ident(row['CNPJ_FUNDO_CLASSE'])
        if key not in funds or row['ID_SUBCLASSE']:
            continue
        reports[key].append([row['DT_COMPTC'], *[number(row[col]) for col in
            ('VL_QUOTA', 'VL_PATRIM_LIQ', 'CAPTC_DIA', 'RESG_DIA')]])

holdings = collections.defaultdict(dict)
for name in cda.namelist():
    if not name.endswith('.csv'):
        continue
    for row in records(cda, name):
        key = ident(row.get('CNPJ_FUNDO_CLASSE'))
        date = row.get('DT_COMPTC')
        if key not in funds or not date:
            continue
        amount = number(row.get('VL_MERC_POS_FINAL'))
        if amount is None:
            continue
        bucket = row.get('TP_ATIVO') or row.get('TP_APLIC') or 'Unclassified'
        period = holdings[key].setdefault(date, collections.defaultdict(float))
        period[bucket] += amount

parts = collections.defaultdict(dict)
for key, row in funds.items():
    history = sorted(reports.get(key, []), key=lambda item:item[0])
    portfolio = holdings.get(key, {})
    date = max(portfolio, default=None)
    if history:
        row[6] = history[-1]
    if history or date:
        parts[key[:2]][key] = {
            'daily': history,
            'portfolioDate': date,
            'allocation': sorted(portfolio[date].items(), key=lambda item:-item[1]) if date else [],
        }
write('catalog', sorted(funds.values(), key=lambda row:row[1]))
for key, data in parts.items():
    write(key, data)
print(collections.Counter(row[2] for row in funds.values()))
print(len(reports), 'daily series;',len(holdings),'portfolio disclosures')
