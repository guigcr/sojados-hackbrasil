"""Classical daily strategies and separately-labelled swing trade win rates."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from benchmark_soja import (BASE_BPS,CAPITAL,COMMISSION,HOLDOUT,MULT,ROOT,TARGET_VOL,
                           VALIDATION,carry_signal,load_market,metrics)
from melhorar_acuracia import block_accuracy,score,select_validation,wilson

OUT=Path(__file__).resolve().parent/"saidas/estrategias_alternativas_soja"
SWING=[{"id":f"{entry}_tp{take}_sl{stop}","entry":entry,"take":take,"stop":stop,"max_hold":10}
       for entry in ["carry","trend"] for take in [.5,.75] for stop in [1.5,2.5]]
PROTOCOL={
    "phase":3,"prior_accuracy_candidates":84,
    "validation":VALIDATION,"comparison":HOLDOUT,"prospective":False,
    "daily_target":"Unchanged: price move from t+1 close to t+2 close; unchanged prices are misses",
    "daily_families":"Calendar month/weekday/month-weekday posterior; Donchian20/60/120; trend pullback; carry+trend unanimity; carry strength",
    "daily_selection":"validation Wilson lower bound, >=100 signals, >=10% coverage",
    "swing_target":"Different metric: fraction of completed trades with strictly positive P&L AFTER all costs; never presented as daily directional accuracy",
    "swing_configurations":SWING,
    "swing_entry":"carry sign or EWMA32/128 sign; decision at close t, entry close t+1; EWMA63 unit-dollar-volatility frozen at decision; quantity fixed at entry subject to observed notional cap",
    "swing_exit":"thresholds observed at daily closes; timeout signalled after10 sessions, executes next close (up to11 sessions); scheduled end liquidation; no intraday highs/lows fabricated",
    "swing_selection":"validation win rate>=60%, >=50 closed trades, positive net Sharpe and profit factor>1; max Wilson lower bound; no final reselection",
    "swing_acceptance":"selected final win rate>=60%, >=100 closed trades, positive net Sharpe and profit factor>1; Wilson lower>50%; still retrospective only",
    "risk":"USD100k initial capital, USD10k annual risk budget, gross cap2x, fractional futures; no reinvestment, margin or taxes",
    "costs":"2bps of notional plus USD2.50 per contract side; entry, exit and roll charged; notional roll cost uses observed old/new reference prices",
    "seasonal":"Dirichlet(1,1,1) side frequencies updated only after source+2 outcome; minimum40 same-bucket mature labels; thresholds .55/.60/.65",
    "multiple_testing":"All candidates recorded; 2020–March2024 comparison already inspected in earlier rounds",
}


def seasonal_signal(index,moves,group,threshold):
    counts={};out=np.zeros(len(index))
    def key(date):
        return date.month if group=="month" else date.day_of_week if group=="weekday" else (date.month,date.day_of_week)
    for i,date in enumerate(index):
        if i>=2 and np.isfinite(moves.iloc[i-2]):
            bucket=counts.setdefault(key(index[i-2]),np.ones(3))
            bucket[int(np.sign(moves.iloc[i-2]))+1]+=1
        bucket=counts.get(key(date))
        if bucket is None or bucket.sum()-3<40:continue
        p=bucket/bucket.sum()
        if p[2]>p[0] and p[2]>=threshold:out[i]=1
        elif p[0]>p[2] and p[0]>=threshold:out[i]=-1
    return pd.Series(out,index=index)


def donchian(price,window):
    high=price.shift(1).rolling(window).max();low=price.shift(1).rolling(window).min()
    middle=(high+low)/2
    side=0.;out=[]
    for p,h,l,m in zip(price,high,low,middle):
        if not np.isfinite(h):side=0.
        elif p>h:side=1.
        elif p<l:side=-1.
        elif (side>0 and p<m) or (side<0 and p>m):side=0.
        out.append(side)
    return pd.Series(out,index=price.index)


def daily_candidates(market,curves):
    price=market['adjusted'].SOYBEAN;index=price.index
    moves=market['unit_pnl'].SOYBEAN.shift(-2)
    daily_std=price.diff().ewm(span=63,min_periods=126).std()
    ret_z=price.diff()/daily_std
    trend=np.sign(price.ewm(span=32,min_periods=32).mean()-price.ewm(span=128,min_periods=128).mean()).fillna(0)
    carry=carry_signal(curves['SOYBEAN'],index)
    result={}
    for group in ['month','weekday','month_weekday']:
        for threshold in [.55,.6,.65]:
            result[f'seasonal_{group}_{threshold}']=seasonal_signal(index,moves,group,threshold)
    ratio=price.diff().rolling(20).std()/price.diff().rolling(63).std()
    for window in [20,60,120]:
        base=donchian(price,window)
        result[f'breakout_{window}']=base
        result[f'breakout_{window}_lowvol']=base.where(ratio.le(1),0)
    for z in [.5,1.,1.5]:
        result[f'trend_pullback_{z}']=trend.where(trend*ret_z<=-z,0)
    result['carry_trend_agreement']=carry.where(carry==trend,0)
    for z in [.5,1.]:
        power=(price.ewm(span=32).mean()-price.ewm(span=128).mean()).abs()/daily_std
        result[f'carry_trend_power_{z}']=carry.where((carry==trend)&power.ge(z),0)
    return result,{'carry':carry,'trend':trend},moves


def side_cost(quantity,price,bps=BASE_BPS,commission=COMMISSION):
    return abs(quantity)*(price*MULT.SOYBEAN*bps/10_000+commission)


def swing_backtest(market,direction,config,period,bps=BASE_BPS,commission=COMMISSION):
    """One position, delayed fills, fixed per-trade size, full cost ledger."""
    index=market['price'].loc[period[0]:period[1]].index
    price=market['price'].SOYBEAN.reindex(index)
    adj=market['adjusted'].SOYBEAN.reindex(index)
    contract=market['contract'].SOYBEAN.reindex(index)
    sigma=market['unit_pnl'].SOYBEAN.ewm(span=63,min_periods=126).std().reindex(index)
    direction=direction.reindex(index)
    rows=[];trades=[];position=None;pending=None;exit_due=None
    last=len(index)-1
    def close_trade(i,reason):
        cost=side_cost(position['quantity'],price.iloc[i],bps,commission)
        position['cost']+=cost
        trades.append({'signal_date':position['signal_date'],'entry_date':position['entry_date'],
            'exit_date':str(index[i].date()),'side':position['side'],'quantity':position['quantity'],
            'holding_sessions':i-position['entry_i'],'gross_usd':position['gross'],
            'cost_usd':position['cost'],'net_usd':position['gross']-position['cost'],'reason':reason})
        return cost
    for i,date in enumerate(index):
        gross=cost=turnover=0.;active=position is not None
        if position is not None:
            gross=position['quantity']*(adj.iloc[i]-adj.iloc[i-1])*MULT.SOYBEAN
            position['gross']+=gross
            if contract.iloc[i]!=contract.iloc[i-1]:
                roll=side_cost(position['quantity'],price.iloc[i-1],bps,commission)+side_cost(position['quantity'],price.iloc[i],bps,commission)
                cost+=roll;position['cost']+=roll
                turnover+=abs(position['quantity'])*(price.iloc[i-1]+price.iloc[i])*MULT.SOYBEAN/CAPITAL
        if position is not None and exit_due is not None and exit_due[0]==i:
            cost+=close_trade(i,exit_due[1]);turnover+=abs(position['quantity'])*price.iloc[i]*MULT.SOYBEAN/CAPITAL
            position=None;exit_due=None
        if pending is not None and pending['due']==i:
            if i<last:
                q=min(CAPITAL*TARGET_VOL/np.sqrt(252)/pending['sigma'],2*CAPITAL/(price.iloc[i]*MULT.SOYBEAN))*pending['side']
                entry_cost=side_cost(q,price.iloc[i],bps,commission)
                position={'side':pending['side'],'quantity':q,'entry_i':i,'entry_adj':adj.iloc[i],
                    'sigma':pending['sigma'],'signal_date':pending['signal_date'],'entry_date':str(date.date()),
                    'cost':entry_cost,'gross':0.}
                cost+=entry_cost;turnover+=abs(q)*price.iloc[i]*MULT.SOYBEAN/CAPITAL
            pending=None
        if position is not None and i==last:
            cost+=close_trade(i,'scheduled_end');turnover+=abs(position['quantity'])*price.iloc[i]*MULT.SOYBEAN/CAPITAL
            position=None;exit_due=None
        elif position is not None and exit_due is None and i>position['entry_i']:
            unit_move=position['side']*(adj.iloc[i]-position['entry_adj'])*MULT.SOYBEAN
            reason='target' if unit_move>=config['take']*position['sigma'] else 'stop' if unit_move<=-config['stop']*position['sigma'] else 'timeout' if i-position['entry_i']>=config['max_hold'] else None
            if reason:exit_due=(i+1,reason)
        if position is None and pending is None and i+2<=last and direction.iloc[i]!=0 and np.isfinite(direction.iloc[i]) and sigma.iloc[i]>0:
            pending={'due':i+1,'side':float(direction.iloc[i]),'sigma':float(sigma.iloc[i]),'signal_date':str(date.date())}
        rows.append({'date':date,'gross':gross/CAPITAL,'cost':cost/CAPITAL,'net':(gross-cost)/CAPITAL,
            'active':int(active),'turnover':turnover})
    bt=pd.DataFrame(rows).set_index('date');bt['equity']=1+bt.net.cumsum()
    ledger=pd.DataFrame(trades,columns=['signal_date','entry_date','exit_date','side','quantity','holding_sessions','gross_usd','cost_usd','net_usd','reason'])
    n=len(ledger);wins=int(ledger.net_usd.gt(0).sum());positive=ledger.loc[ledger.net_usd>0,'net_usd'];negative=ledger.loc[ledger.net_usd<0,'net_usd']
    pf=float(positive.sum()/-negative.sum()) if len(negative) else None
    closed_events=pd.Series(False,index=index);winning_events=pd.Series(False,index=index)
    for trade in trades:
        closed_events.loc[pd.Timestamp(trade['exit_date'])]=True
        winning_events.loc[pd.Timestamp(trade['exit_date'])]=trade['net_usd']>0
    interval=block_accuracy(winning_events.to_numpy(),closed_events.to_numpy())
    result={'closed_trades':n,'winning_trades':wins,'round_trip_win_rate':wins/n if n else None,
        'wilson95':wilson(wins,n),'block_win_rate_ci95':interval,'profit_factor':pf,'average_win_usd':float(positive.mean()) if len(positive) else None,
        'average_loss_usd':float(negative.mean()) if len(negative) else None,
        'net_expectancy_usd':float(ledger.net_usd.mean()) if n else None,
        'mean_holding_sessions':float(ledger.holding_sessions.mean()) if n else None,**metrics(bt)}
    if n and not np.isclose(ledger.net_usd.sum(),bt.net.sum()*CAPITAL,atol=1e-6):raise ValueError('Trade ledger does not reconcile with daily P&L')
    return result,bt,ledger


def choose_swing(rows):
    eligible=[r for r in rows if r['closed_trades']>=50 and r['round_trip_win_rate']>=.6
              and r['sharpe']>0 and r['profit_factor'] is not None and r['profit_factor']>1]
    return max(eligible,key=lambda r:r['wilson95'][0]) if eligible else None


def run(output=OUT):
    output.mkdir(parents=True,exist_ok=True)
    protocol=json.dumps(PROTOCOL,indent=2,ensure_ascii=False)+'\n';(output/'protocolo.json').write_text(protocol)
    market,curves,audit=load_market();daily,entries,moves=daily_candidates(market,curves)
    daily_validation=[]
    for name,side in daily.items():
        r,_=score(market,moves,side,VALIDATION)
        daily_validation.append({'model':name,'period':'validation',**r})
    selected_daily=select_validation(daily_validation)
    swing_validation=[]
    for cfg in SWING:
        r,_,_=swing_backtest(market,entries[cfg['entry']],cfg,VALIDATION)
        swing_validation.append({'id':cfg['id'],'config':cfg,**r})
    selected_swing=choose_swing(swing_validation)
    (output/'selecao_validacao.json').write_text(json.dumps({'daily':selected_daily,'swing':selected_swing},indent=2,allow_nan=False)+'\n')
    daily_final=[]
    for name,side in daily.items():
        r,_=score(market,moves,side,HOLDOUT)
        daily_final.append({'model':name,'period':'final',**r})
    swing_final=[]
    for cfg in SWING:
        r,bt,ledger=swing_backtest(market,entries[cfg['entry']],cfg,HOLDOUT)
        ledger.to_csv(output/f"operacoes_{cfg['id']}.csv",index=False)
        bt.to_csv(output/f"diario_{cfg['id']}.csv",index_label='date')
        swing_final.append({'id':cfg['id'],'config':cfg,**r})
    daily_chosen=next((r for r in daily_final if selected_daily and r['model']==selected_daily['model']),None)
    swing_chosen=next((r for r in swing_final if selected_swing and r['id']==selected_swing['id']),None)
    swing_met=bool(swing_chosen and swing_chosen['closed_trades']>=100 and swing_chosen['round_trip_win_rate']>=.6
        and swing_chosen['sharpe']>0 and swing_chosen['profit_factor'] is not None and swing_chosen['profit_factor']>1 and swing_chosen['wilson95'][0]>.5)
    result={'protocol':PROTOCOL,'protocol_sha256':hashlib.sha256(protocol.encode()).hexdigest(),
        'code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'data':audit,
        'daily_validation':daily_validation,'daily_final':daily_final,'selected_daily':daily_chosen,
        'swing_validation':swing_validation,'swing_final':swing_final,'selected_swing':swing_chosen,
        'swing_historical_criteria_met':swing_met,'live_promoted':False,
        'daily_trials_this_round':len(daily),'swing_trials_this_round':len(SWING),'prior_accuracy_trials':84}
    (output/'resultado.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    pd.DataFrame(daily_validation+daily_final).to_csv(output/'direcao_diaria.csv',index=False)
    write_report(result,output)
    print('DAILY_SELECTED',json.dumps(daily_chosen,ensure_ascii=False));print('SWING_SELECTED',json.dumps(swing_chosen,ensure_ascii=False));print('SWING_CRITERIA',swing_met)
    return result


def percent(value):return f'{value:.2%}' if value is not None else 'sem amostra'


def write_report(r,output):
    lines=['# Estratégias alternativas de soja — métricas separadas','',
        'O teste principal mantém o acerto direcional diário t+1→t+2. Um teste paralelo mede operações swing fechadas com lucro líquido. '
        'Essas taxas não são intercambiáveis. O período final 2020–março/2024 já foi consultado antes; esta pesquisa não confirma desempenho prospectivo.','',
        f"Foram definidos {r['daily_trials_this_round']} candidatos diários e {r['swing_trials_this_round']} configurações swing antes do cálculo, além dos 84 candidatos anteriores.",'',
        '## Escolhas feitas usando apenas 2016–2019','']
    if r['selected_daily']:
        x=r['selected_daily'];lines.append(f"Direcional diário: **{x['model']}**, final {percent(x['accuracy'])}, {x['wins']}/{x['n']} acertos, cobertura {x['coverage']:.1%}.")
    if r['selected_swing']:
        x=r['selected_swing'];lines.append(f"Swing: **{x['id']}**, final {percent(x['round_trip_win_rate'])}, {x['winning_trades']}/{x['closed_trades']} operações lucrativas, PF {x['profit_factor']:.2f}, Sharpe líquido {x['sharpe']:.2f}.")
    else:lines.append('Nenhuma configuração swing cumpriu os critérios de seleção na validação: 60% de operações lucrativas, pelo menos 50 operações, PF>1 e Sharpe positivo.')
    lines+=['',f"Critérios históricos swing na amostra final: **{'atingidos' if r['swing_historical_criteria_met'] else 'não atingidos'}**. Isso não é uma confirmação de 60% de direção diária.",'',
        '## Todas as configurações swing','',
        '| Regra | Vitória validação | PF validação | Sharpe validação | Vitória final após custos | N final | PF final | Sharpe final | Expectativa por operação |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for x in r['swing_final']:
        v=next(v for v in r['swing_validation'] if v['id']==x['id'])
        pf=f"{x['profit_factor']:.2f}" if x['profit_factor'] is not None else '—'
        expectancy=f"US$ {x['net_expectancy_usd']:.2f}" if x['net_expectancy_usd'] is not None else '—'
        vpf=f"{v['profit_factor']:.2f}" if v['profit_factor'] is not None else '—'
        lines.append(f"| {x['id']} | {percent(v['round_trip_win_rate'])} | {vpf} | {v['sharpe']:.2f} | {percent(x['round_trip_win_rate'])} | {x['closed_trades']} | {pf} | {x['sharpe']:.2f} | {expectancy} |")
    lines+=['','## Estratégias diárias','',
        '| Regra | Acerto validação | Acerto final | N final | Cobertura | Sharpe líquido |','|---|---:|---:|---:|---:|---:|']
    for x in r['daily_final']:
        v=next(v for v in r['daily_validation'] if v['model']==x['model'])
        lines.append(f"| {x['model']} | {percent(v['accuracy'])} | {percent(x['accuracy'])} | {x['n']} | {x['coverage']:.1%} | {x['sharpe']:.2f} |")
    lines+=['','## Como o swing é simulado','',
        '- Uma posição por vez. A direção vem de carry ou tendência 32/128, sem escolher a direção depois de observar o resultado.',
        '- Entrada no fechamento seguinte ao sinal. Alvo de 0,5 ou 0,75 volatilidade diária; stop de 1,5 ou 2,5 volatilidades. Após dez sessões surge um sinal de saída por tempo, executado no fechamento seguinte: até onze sessões de posição.',
        '- Um alvo ou stop observado no fechamento gera saída somente no fechamento seguinte. Portanto, alvo tocado não garante que a operação termine lucrativa.',
        '- Não há máximas/mínimas intradiárias inventadas. Gaps e reversões entre gatilho e execução entram no lucro/prejuízo realizado.',
        '- A volatilidade e as distâncias são fixadas na decisão; a quantidade fica fixa na entrada, respeitando o teto nocional pelo preço observado nessa entrada. Custos de entrada, saída, rolagem e liquidação final são cobrados.',
        '- As posições são fracionárias, sobre capital inicial fixo de US$100 mil e orçamento de risco anual de US$10 mil, com teto nocional de 2x na entrada. Não se modelam margem, impostos ou remuneração do colateral.',
        '- O diário de P&L reconcilia com a soma dos resultados líquidos das operações. Operação sem lucro após custos não é uma vitória.',
        '- Alvos menores que stops podem elevar a taxa de vitória e simultaneamente piorar a expectativa. Avalie PF, perda média, ganho médio e expectativa, não só o percentual.',
        '- Wilson é uma aproximação para a proporção. O JSON também traz bootstrap em blocos de 21 sessões dos eventos de encerramento, para refletir dependência temporal; nenhum intervalo corrige todas as tentativas acumuladas.',
        '- A amostra termina em 28/03/2024. Percentuais históricos não são probabilidades calibradas para o contrato atual em 2026. Nenhum sinal ao vivo foi substituído.',
        '', '## Reproduzir','', '```bash','python3 previsao/estrategias_alternativas_soja.py',
        "python3 -m unittest discover -s previsao/tests -p 'test_estrategias_alternativas.py'",'```','',
        'Referências: https://www.cmegroup.com/education/courses/introduction-to-grains-and-oilseeds/understanding-seasonality-in-grains',
        'https://www.cmegroup.com/education/courses/building-a-trade-plan/risk-management-and-your-trade-plan','']
    (output/'relatorio.md').write_text('\n'.join(lines),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--saida',type=Path,default=OUT)
    run(parser.parse_args().saida)
