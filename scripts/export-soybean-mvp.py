"""Bundle measured soybean research for the MVP without inventing live data."""
from pathlib import Path
import csv
import hashlib
import io
import json
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'public/research/soybeans'
FOLDERS = ['benchmark_soja', 'acuracia_soja', 'acuracia_soja_v2', 'estrategias_alternativas_soja']
LABELS = {
    'logistic_market': 'Market logistic', 'logistic_curve': 'Curve + cross-market logistic',
    'boosted_curve': 'Boosted classifier', 'extra_trees': 'Extra Trees',
    'q_bandit': 'Contextual Q-bandit', 'ensemble': 'Model ensemble',
    'multiscale': 'Multi-window boosting', 'regimes': 'Regime experts',
    'reservoir': 'Recurrent memory', 'stacking': 'Temporal stacking',
    'meta_filter': 'Meta-label filter', 'agreement': 'Expert agreement',
    'trend': 'Trend following', 'carry': 'Futures carry', 'trend_carry': 'Trend + carry',
}


def label(name):
    if name in LABELS:
        return LABELS[name]
    for prefix, text in [('seasonal_month_weekday_', 'Month + weekday'),
                         ('seasonal_weekday_', 'Weekday'), ('seasonal_month_', 'Month'),
                         ('trend_pullback_', 'Trend pullback'),
                         ('carry_trend_power_', 'Carry + trend strength')]:
        if name.startswith(prefix):
            return f'{text} · {name[len(prefix):]}'
    if name == 'carry_trend_agreement':
        return 'Carry + trend agreement'
    if name.startswith('breakout_'):
        parts = name.split('_')
        return f'{parts[1]}-session breakout' + (' · low volatility' if len(parts) > 2 else '')
    return name.replace('_', ' ').capitalize()


def summary(row):
    return {'rate': row.get('accuracy'), 'wins': row['wins'], 'n': row['n'],
            'coverage': row['coverage'], 'netSharpe': row['sharpe'],
            'annualReturn': row['annual_return'], 'maxDrawdown': row['max_drawdown'],
            'wilson95': row['wilson95']}


def trial_row(final, validation, family, selected):
    threshold = final.get('threshold')
    return {'id': f"{family}:{final['model']}:{threshold}", 'model': final['model'],
            'label': label(final['model']), 'family': family, 'threshold': threshold,
            'selection': 'round_selection' if selected and final['model'] == selected['model']
                          and threshold == selected.get('threshold') else 'exploratory',
            'validation': summary(validation), 'comparison': summary(final)}


def csv_text(rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream)
    writer.writerows(rows)
    return '\ufeff' + stream.getvalue()


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = {}
    sources = []
    for folder in FOLDERS:
        path = ROOT / 'previsao/saidas' / folder / 'resultado.json'
        results[folder] = json.loads(path.read_text())
        sources.append({'study': folder, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
    baseline = json.loads((ROOT / 'public/soybean-strategy-benchmark.json').read_text())
    alternatives = json.loads((ROOT / 'public/soybean-alternatives-research.json').read_text())
    source_hashes = {item['study']: item['sha256'] for item in sources}
    if baseline['benchmarkSha256'] != source_hashes['benchmark_soja'] or alternatives['sourceSha256'] != source_hashes['estrategias_alternativas_soja']:
        raise ValueError('Research exports are stale. Run npm run export:soybean-research to refresh all sources.')
    daily = []
    representatives = []
    for folder, family in [('acuracia_soja', 'learning'), ('acuracia_soja_v2', 'advanced')]:
        result = results[folder]
        validations = {(row['model'], row['threshold']): row for row in result['validation']}
        selected = result['selected_final']
        evidence = {row['model']: row['threshold'] for row in result['model_evidence']}
        for row in result['final_comparison']:
            item = trial_row(row, validations[(row['model'], row['threshold'])], family, selected)
            daily.append(item)
            threshold = .5 if family == 'learning' else evidence[row['model']]
            if row['threshold'] == threshold:
                representatives.append(item)
    result = results['estrategias_alternativas_soja']
    validations = {row['model']: row for row in result['daily_validation']}
    for row in result['daily_final']:
        item = trial_row(row, validations[row['model']], 'classical', result['selected_daily'])
        daily.append(item)
        representatives.append(item)
    references = []
    for row in baseline['strategies']:
        n = len(row['records']); wins = sum(record['correct'] for record in row['records'])
        references.append({'id': 'baseline:' + row['id'], 'model': row['id'], 'label': label(row['id']),
            'family': 'baseline', 'threshold': None, 'selection': 'reference', 'validation': None,
            'comparison': {'rate': wins/n, 'wins': wins, 'n': n, 'coverage': n/1052,
                           'netSharpe': row['metrics']['sharpe'], 'annualReturn': row['metrics']['annual_return'],
                           'maxDrawdown': row['metrics']['max_drawdown'], 'wilson95': None}})
    payload = {'version': 1, 'validationPeriod': ['2016-01-01', '2019-12-31'],
               'comparisonPeriod': [baseline['start'], baseline['end']],
               'dailyTrials': len(daily), 'swingTrials': len(alternatives['models']),
               'referenceCount': len(references), 'dailyTargetConfirmed': False,
               'livePromoted': False, 'prospectiveConfirmed': False,
               'representatives': references + representatives, 'dailyCandidates': daily,
               'swingModels': alternatives['models'], 'sources': sources}
    with (ROOT / 'previsao/saidas/benchmark_soja/retornos_diarios.csv').open() as handle:
        returns = list(csv.DictReader(handle))
    curves = []
    for model in ['carry', 'trend', 'trend_carry']:
        running = 0.; points = []
        for i, row in enumerate(returns):
            running += float(row[model])
            if i % 5 == 0 or i == len(returns) - 1:
                points.append({'date': row['date'], 'pnl': running})
        curves.append({'id': model, 'label': label(model), 'points': points})
    payload['curves'] = curves
    assert len(daily) == 105 and len(representatives) == 33 and len(references) == 3
    assert all(not results[f].get('live_promoted', False) for f in FOLDERS)
    (OUTPUT / 'research.json').write_text(json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    rows = [['family', 'model', 'threshold', 'selection', 'validation_hit_rate', 'validation_n',
             'comparison_hit_rate', 'comparison_wins', 'comparison_n', 'comparison_coverage',
             'net_sharpe', 'annual_pnl_on_initial_capital', 'max_drawdown', 'comparison_start', 'comparison_end']]
    for row in references + daily:
        v = row['validation'] or {}; c = row['comparison']
        rows.append([row['family'], row['model'], row['threshold'], row['selection'], v.get('rate'), v.get('n'),
                     c['rate'], c['wins'], c['n'], c['coverage'], c['netSharpe'], c['annualReturn'], c['maxDrawdown'],
                     *payload['comparisonPeriod']])
    (OUTPUT / 'daily-candidates.csv').write_text(csv_text(rows), encoding='utf-8')
    rows = [['strategy', 'target_daily_vol', 'stop_daily_vol', 'validation_win_rate', 'validation_n',
             'validation_profit_factor', 'validation_net_sharpe', 'comparison_win_rate', 'comparison_wins',
             'comparison_n', 'comparison_profit_factor', 'comparison_net_sharpe', 'net_expectancy_usd',
             'average_win_usd', 'average_loss_usd', 'validation_passed']]
    for row in alternatives['models']:
        v = row['validation']; c = row['comparison']; cfg = c['config']
        passed = v['trades'] >= 50 and v['roundTripWinRate'] >= .6 and v['netSharpe'] > 0 and (v['profitFactor'] or 0) > 1
        rows.append([c['id'], cfg['take'], cfg['stop'], v['roundTripWinRate'], v['trades'], v['profitFactor'], v['netSharpe'],
                     c['roundTripWinRate'], c['wins'], c['trades'], c['profitFactor'], c['netSharpe'],
                     c['netExpectancyUsd'], c['averageWinUsd'], c['averageLossUsd'], passed])
    (OUTPUT / 'swing-configurations.csv').write_text(csv_text(rows), encoding='utf-8')
    trade_source = ROOT / 'previsao/saidas/estrategias_alternativas_soja/operacoes_carry_tp0.5_sl2.5.csv'
    (OUTPUT / 'carry-swing-trades.csv').write_bytes(trade_source.read_bytes())
    (OUTPUT / 'benchmark-daily-returns.csv').write_bytes((ROOT / 'previsao/saidas/benchmark_soja/retornos_diarios.csv').read_bytes())
    for folder in FOLDERS:
        source = ROOT / 'previsao/saidas' / folder / 'relatorio.md'
        (OUTPUT / f'{folder}.md').write_bytes(source.read_bytes())
    with zipfile.ZipFile(OUTPUT / 'evidence-pack.zip', 'w', zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(OUTPUT.iterdir()):
            if path.suffix in {'.json', '.csv', '.md'}:
                bundle.write(path, path.name)
        for folder in FOLDERS:
            for name in ['protocolo.json', 'resultado.json']:
                bundle.write(ROOT / 'previsao/saidas' / folder / name, f'{folder}/{name}')
    print(f'Exported {len(daily)} daily candidates, {len(references)} references and {len(alternatives["models"])} swing configurations.')


if __name__ == '__main__':
    main()
