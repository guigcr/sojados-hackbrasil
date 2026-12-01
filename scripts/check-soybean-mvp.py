"""Check built MVP navigation, download assets and independent metric sections."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
import csv
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []; self.links = []; self.headings = 0; self.daily_rows = 0; self.swing_rows = 0

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if 'id' in attributes:
            self.ids.append(attributes['id'])
        if tag == 'a' and attributes.get('href'):
            self.links.append(attributes['href'])
        if tag == 'h1':
            self.headings += 1
        self.daily_rows += 'data-lab-row' in attributes
        self.swing_rows += 'data-swing-row' in attributes


def main():
    for route in ['soybeans', 'fiagro-terminal']:
        path = ROOT / 'dist' / route / 'index.html'
        text = path.read_text()
        page = Page(); page.feed(text)
        duplicate = [key for key, value in Counter(page.ids).items() if value > 1]
        assert not duplicate, f'{route}: duplicate IDs {duplicate}'
        assert page.headings == 1, f'{route}: needs one page heading'
        assert page.daily_rows == 36 and page.swing_rows == 8
        for key in ['soybean-intelligence','soybean-strategies','soy-research-comparison',
                    'soybean-evidence','soy-methodology','market-monitor','soy-swing-research']:
            assert key in page.ids, f'{route}: missing section {key}'
        for link in page.links:
            url = urlsplit(link)
            if not url.path and url.fragment:
                assert unquote(url.fragment) in page.ids, f'{route}: broken anchor {link}'
            if url.path.startswith('/research/soybeans/'):
                assert (ROOT / 'dist' / url.path.lstrip('/')).is_file(), f'Missing download {link}'
        for label in ['66,5%', '59,6%', 'Reprovada na validação', 'Meta diária de 60% não confirmada']:
            assert label in text, f'{route}: missing evidence {label}'
        if route == 'soybeans':
            assert 'Ambiente de previsões · dados simulados' in text or 'Modelos agrícolas · provedor configurado' in text
        print(f'{route}: unique IDs, one H1, 36 daily rows, 8 swing rows, anchors and downloads verified')
    folder = ROOT / 'dist/research/soybeans'
    with (folder / 'daily-candidates.csv').open(encoding='utf-8-sig') as handle:
        assert len(list(csv.DictReader(handle))) == 108  # 105 candidates + 3 reference rules
    with (folder / 'swing-configurations.csv').open(encoding='utf-8-sig') as handle:
        assert len(list(csv.DictReader(handle))) == 8
    with (folder / 'carry-swing-trades.csv').open() as handle:
        trades = list(csv.DictReader(handle))
        assert len(trades) == 191 and sum(float(row['net_usd']) > 0 for row in trades) == 127
    with zipfile.ZipFile(folder / 'evidence-pack.zip') as bundle:
        assert bundle.testzip() is None
        assert 'research.json' in bundle.namelist()
        packaged = json.loads(bundle.read('research.json'))
        assert packaged == json.loads((folder / 'research.json').read_text())
    print('CSV counts, 127/191 profitable trades and ZIP integrity verified')


if __name__ == '__main__':
    main()
