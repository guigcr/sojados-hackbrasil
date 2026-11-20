"""Generate the Brazil catalog from an official B3 COTAHIST ZIP."""
import datetime
import json
import pathlib
import re
import sys
import zipfile

latest = {}
previous = {}
history = {}
with zipfile.ZipFile(sys.argv[1]) as archive:
    with archive.open(next(n for n in archive.namelist() if n.lower().endswith('.txt'))) as records:
        for record in records:
            if record[:2] != b'01' or record[24:27] != b'010':
                continue
            symbol = record[12:24].decode('latin1').strip()
            kind = record[39:49].decode('latin1').split()[0:1]
            name = record[27:39].decode('latin1').strip()
            fund_type = None
            if kind == ['CI']:
                if name.startswith('FII '):
                    fund_type = 'FII'
                elif name.startswith('FIAGRO '):
                    fund_type = 'Fiagro'
                elif 'INFRA' in name and not name.startswith(('FIP ', 'ETF ')) and symbol not in {'OBRA11'}:
                    fund_type = 'FI-Infra'
                elif re.search(r'ETF', name) or symbol in {
                    'BOVA11', 'IVVB11', 'SMAL11', 'DIVO11', 'FIND11',
                    'PIBB11', 'BOVV11', 'HASH11', 'BITH11', 'ETHA11',
                    'GOLD11', 'IMAB11', 'B5P211', 'LFTS11', 'OBRA11',
                }:
                    fund_type = 'ETF'
            if not fund_type and (not kind or not re.fullmatch(r'ON|PN[A-E]?|UNT', kind[0])):
                continue
            if not re.fullmatch(r'[A-Z0-9]{4}[0-9]{1,2}', symbol):
                continue
            date = record[2:10].decode()
            row = dict(symbol=symbol+'.SA', ticker=symbol,
                       name='Maxi Renda' if symbol == 'MXRF11' else name,
                       sector=fund_type or kind[0], industry={'FII':'Real Estate Fund · B3','FI-Infra':'Infrastructure Fund · B3','Fiagro':'Agribusiness Fund · B3','ETF':'Exchange-Traded Fund · B3'}.get(fund_type, 'Brazil · B3'),
                       date=date, price=int(record[108:121])/100,
                       volume=int(record[152:170]), isin=record[230:242].decode().strip())
            history.setdefault(symbol, {})[date] = [
                date, *[int(record[start:start+13])/100 for start in (56,69,82,108)],
                row['volume'],
            ]
            old = latest.get(symbol)
            if not old or date > old['date']:
                if old:
                    previous[symbol] = old
                latest[symbol] = row

as_of = max(row['date'] for row in latest.values())
cutoff = (datetime.datetime.strptime(as_of, '%Y%m%d') - datetime.timedelta(days=90)).strftime('%Y%m%d')
rows = sorted((row for row in latest.values() if row['date'] >= cutoff), key=lambda row: row['ticker'])
for row in rows:
    prior = previous.get(row['ticker'], {}).get('price')
    row['change'] = round((row['price']/prior-1)*100,2) if prior else None
target = pathlib.Path(__file__).resolve().parents[1] / 'src/data/brazil-stocks.json'
groups = {'funds': 'FII', 'infrastructure': 'FI-Infra', 'agribusiness': 'Fiagro', 'etfs': 'ETF'}
catalog = {key: [row for row in rows if row['sector'] == kind] for key, kind in groups.items()}
catalog['stocks'] = [row for row in rows if row['sector'] not in groups.values()]
catalog['asOf'] = as_of
target.write_text(json.dumps(catalog, ensure_ascii=False, separators=(',', ':'))+'\n')
history_dir = target.parents[2] / 'public/b3-history'
history_dir.mkdir(exist_ok=True)
for row in rows:
    ticker = row['ticker']
    series = history[ticker]
    (history_dir / (ticker + '.json')).write_text(
        json.dumps([series[date] for date in sorted(series)], separators=(',', ':'))+'\n'
    )
print(as_of, len(rows))
