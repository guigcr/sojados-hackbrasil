"""Extract the last trading session's option trades from an existing COTAHIST ZIP."""
import json
import pathlib
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as archive:
    filename = next(name for name in archive.namelist() if name.lower().endswith('.txt'))
    with archive.open(filename) as records:
        date = max(row[2:10] for row in records if row[:2] == b'01')
    spot, options = {}, []
    with archive.open(filename) as records:
        for row in records:
            if not row.startswith(b'01' + date):
                continue
            symbol = row[12:24].decode().strip()
            market = row[24:27]
            isin = row[230:242].decode().strip()
            price = int(row[108:121])/100
            if market == b'010':
                spot[isin] = [symbol, price]
            if market in (b'070', b'080'):
                expiry = row[202:210].decode()
                strike = int(row[188:201])/100
                if expiry >= date.decode() and strike > 0:
                    options.append([symbol, 'Call' if market == b'070' else 'Put', expiry,
                                    strike, price, int(row[147:152]), isin,
                                    row[52:56].decode().strip()])
for row in options:
    row[6] = spot.get(row[6])
root = pathlib.Path(__file__).resolve().parents[1]
(root/'public/derivatives/options.json').write_text(
    json.dumps({'date':date.decode(),'rows':options},separators=(',',':'))+'\n')
print(date.decode(), len(options), sum(bool(row[6]) for row in options))
