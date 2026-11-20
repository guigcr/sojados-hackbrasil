"""Import the DFP, ITR, FRE and IPE annual ZIPs, in that order."""
import csv
import io
import json
import pathlib
import re
import sys
import unicodedata
import zipfile
from collections import defaultdict
from urllib.parse import urlsplit

out = pathlib.Path('public/cvm-companies')
out.mkdir(parents=True, exist_ok=True)
companies = {}
statements = defaultdict(list)
events = defaultdict(list)
coverage = {}

def records(z, path):
    with z.open(path) as stream:
        yield from csv.DictReader(io.TextIOWrapper(stream, encoding='latin1'), delimiter=';')

def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFD', value.lower()) if not unicodedata.combining(c))

def official_link(value):
    if urlsplit(value).hostname in {'www.rad.cvm.gov.br', 'rad.cvm.gov.br'}:
        return re.sub(r'^http:', 'https:', value)
    return ''

for kind, filename in zip(('DFP','ITR','FRE','IPE'), sys.argv[1:]):
    with zipfile.ZipFile(filename) as z:
        main = next(name for name in z.namelist() if re.fullmatch(kind.lower()+r'_cia_aberta_\d{4}\.csv', name))
        coverage[kind] = main[-8:-4]
        if kind == 'IPE':
            for r in records(z, main):
                code = r['Codigo_CVM'].lstrip('0')
                topic = normalized(r['Categoria']+' '+r['Assunto'])
                tags = [label for pattern,label in [
                    (r'dividendo','Dividends'),(r'juros sobre (?:o )?capital|\bjcp\b','JCP'),
                    (r'desdobramento','Split'),(r'(?<!a)grupamento','Reverse split')
                ] if re.search(pattern,topic)]
                if code.isdecimal() and tags:
                    companies.setdefault(code,[r['Nome_Companhia'],r['CNPJ_Companhia']])
                    events[code].append([r['Data_Entrega'],r['Data_Referencia'],tags,r['Categoria'],r['Tipo'],r['Especie'],r['Assunto'],official_link(r['Link_Download'])])
            continue
        filings = {}
        for r in records(z, main):
            code = r['CD_CVM'].lstrip('0')
            if not code.isdecimal():
                continue
            companies.setdefault(code,[r['DENOM_CIA'],r['CNPJ_CIA']])
            key = (code,r['DT_REFER'])
            version = int(r['VERSAO'])
            if key not in filings or version > filings[key]['version']:
                filings[key] = dict(kind=kind,date=r['DT_REFER'],version=version,received=r['DT_RECEB'],url=official_link(r['LINK_DOC']),sections={})
        if kind != 'FRE':
            for name in z.namelist():
                match = re.fullmatch(kind.lower()+r'_cia_aberta_(BPA|BPP|DRE|DFC_MD|DFC_MI)_(con|ind)_\d{4}\.csv',name)
                if not match:
                    continue
                section, scope = match.groups()
                for r in records(z,name):
                    entry=filings.get((r['CD_CVM'].lstrip('0'),r['DT_REFER']))
                    if not entry or int(r['VERSAO'])!=entry['version'] or r['ORDEM_EXERC']!='ÚLTIMO':
                        continue
                    # Retain the statement's leading account levels, including major totals.
                    if r['CD_CONTA'].count('.')>1:
                        continue
                    entry['sections'].setdefault(section+'_'+scope,[]).append([
                        r['CD_CONTA'],r['DS_CONTA'],r['VL_CONTA'],r['MOEDA'],r['ESCALA_MOEDA'],r.get('DT_INI_EXERC',''),r['DT_FIM_EXERC']
                    ])
        for (code,_),entry in filings.items():
            statements[code].append(entry)

def write(path,data):
    (out/path).write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8')

write('catalog.json',dict(coverage=coverage,companies=[[code,*values] for code,values in sorted(companies.items(),key=lambda item:item[1][0])]))
for code in companies:
    write(code+'.json',dict(filings=sorted(statements[code],key=lambda x:(x['date'],x['received']),reverse=True),
                            events=sorted(events[code],key=lambda x:x[0],reverse=True)))
print(len(companies),sum(map(len,statements.values())),sum(map(len,events.values())))
