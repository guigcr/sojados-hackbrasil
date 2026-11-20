"""Experimento limitado para aumentar a assertividade direcional da soja.

Modelos e limiares são definidos antes da execução. A seleção usa 2016–2019;
2020–2024 é avaliado depois, sem escolher novamente o modelo pelo resultado.
Essa última janela já foi explorada no projeto e não é um teste prospectivo.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from benchmark_soja import (ASSETS, CAPITAL, DATA, HOLDOUT, MULT, ROOT, TARGET_VOL,
                           VALIDATION, daily_rows, load_market, metrics, simulate)
from modelos.mercado.quant_zs import make_features

OUT = Path(__file__).resolve().parent / "saidas/acuracia_soja"
MODEL_NAMES = ["logistic_market", "logistic_curve", "boosted_curve", "extra_trees", "q_bandit", "ensemble"]
THRESHOLDS = [.5, .525, .55, .575, .6, .625, .65]
PROTOCOL = {
    "target": "Direction of soybean futures price change from t+1 close to t+2 close; unchanged prices are misses for either trading side",
    "validation": VALIDATION, "final_comparison": HOLDOUT,
    "final_window_previously_explored": True,
    "models": MODEL_NAMES, "thresholds": THRESHOLDS,
    "min_validation_signals": 100, "min_coverage": .10,
    "selection": "highest validation Wilson 95% lower bound; tie-break accuracy then coverage; no final-window reselection",
    "base_training_window": 1260, "calibration_window": 252, "refit_sessions": 21,
    "minimum_base_rows": 750, "calibration": "multinomial logistic sigmoid on disjoint chronological tail; base labels mature by first calibration source date",
    "features": "original market features; soybean carry/curve; soybean meal/oil/corn/wheat past returns; calendar; no weather reanalysis",
    "logistic_market": "C=.1, 3-class, no calibration; market features only",
    "logistic_curve": "C=.03, full features, temporal calibration",
    "boosted_curve": "max_leaf_nodes=5, max_iter=80, min_samples_leaf=80, l2=20, learning_rate=.05, early_stopping=False",
    "extra_trees": "160 trees, max_depth=5, min_samples_leaf=50, max_features=.7, seed42, one thread",
    "q_bandit": "terminal contextual Q bandit, three actions short/flat/long, MLP(20,20,20), 120 epochs, alpha10, seed42; reward=action*direction-.02*abs(action); not a reproduction of the execution paper",
    "ensemble": "equal mean of the four temporally calibrated full-feature models",
    "costs": "same fixed-capital, fractional-contract simulator as benchmark_soja; 2bps/side plus USD2.50/contract-side, rolls and final liquidation",
    "target_acceptance": "selected final accuracy>=.60, n>=100, coverage>=.10, block-bootstrap lower bound>.50, positive net Sharpe; retrospective success never becomes a live calibration guarantee",
    "seed": 42,
}


def features(market: dict, curves: dict) -> tuple[pd.DataFrame, list[str]]:
    price, adj, dp = market["price"], market["adjusted"], market["unit_pnl"]
    index = price.index
    returns = dp.SOYBEAN / (price.SOYBEAN.shift(1)*MULT.SOYBEAN)
    base = make_features(pd.DataFrame({"ret":returns}))
    original = list(base.columns)
    for asset in ["SOYMEAL", "SOYOIL", "CORN", "WHEAT"]:
        if asset in ASSETS:
            raw, adjusted = price[asset], adj[asset]
        else:
            raw = daily_rows(DATA/"multiple_prices_csv"/f"{asset}.csv").PRICE.reindex(index)
            adjusted = daily_rows(DATA/"adjusted_prices_csv"/f"{asset}.csv").price.reindex(index)
        r = adjusted.diff()/raw.shift(1)
        sigma = r.rolling(63,min_periods=30).std().replace(0,np.nan)
        for h in [1,5,20,60]:
            base[f"{asset}_momentum_{h}"] = r.rolling(h).sum()/(sigma*np.sqrt(h))
        base[f"{asset}_relative_20"] = returns.rolling(20).sum()-r.rolling(20).sum()
    c = curves["SOYBEAN"].reindex(index)
    frac = lambda s: s//10000 + (s%10000//100)/12
    tenor = frac(c.CARRY_CONTRACT)-frac(c.PRICE_CONTRACT)
    carry = (c.PRICE-c.CARRY)/tenor.where(tenor.abs()>.01)/c.PRICE
    base["carry_raw"] = carry.clip(-2,2)
    base["carry_90"] = carry.ewm(span=90,min_periods=63).mean().clip(-2,2)
    base["carry_z252"] = (carry-carry.rolling(252,min_periods=126).mean())/carry.rolling(252,min_periods=126).std()
    base["carry_delta20"] = carry-carry.shift(20)
    unitvol=adj.SOYBEAN.diff().ewm(span=63,min_periods=126).std()
    for fast in [16,32,64]:
        base[f"trend_{fast}"]=(adj.SOYBEAN.ewm(span=fast,min_periods=fast).mean()-adj.SOYBEAN.ewm(span=4*fast,min_periods=4*fast).mean())/unitvol
    for harmonic in [1,2]:
        base[f"year_sin_{harmonic}"]=np.sin(harmonic*2*np.pi*index.day_of_year/365.25)
        base[f"year_cos_{harmonic}"]=np.cos(harmonic*2*np.pi*index.day_of_year/365.25)
    base["weekday_sin"]=np.sin(2*np.pi*index.day_of_week/5)
    base["weekday_cos"]=np.cos(2*np.pi*index.day_of_week/5)
    # Missing observations remain missing until the training-only imputer.
    return base.replace([np.inf,-np.inf],np.nan), original


class ContextualQBandit:
    """Terminal-action value approximation, with no Bellman future reward."""
    def fit(self, x, y):
        direction=np.asarray(y)-1
        actions=np.array([-1.,0.,1.])
        reward=direction[:,None]*actions[None,:]-.02*np.abs(actions[None,:])
        self.model=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),
            MLPRegressor(hidden_layer_sizes=(20,20,20),alpha=10.,max_iter=120,
                learning_rate_init=.001,batch_size=128,early_stopping=False,random_state=42))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",ConvergenceWarning)
            self.model.fit(x,reward)
        return self

    def raw_score(self,x):
        q=self.model.predict(x)
        return q[:,[0,2]]-q[:,[1]]


def model_factory(name):
    if name=="q_bandit": return ContextualQBandit()
    if name in ["logistic_market","logistic_curve"]:
        model=LogisticRegression(C=.1 if name=="logistic_market" else .03,max_iter=400)
    elif name=="boosted_curve":
        model=HistGradientBoostingClassifier(max_leaf_nodes=5,max_iter=80,min_samples_leaf=80,
            l2_regularization=20,learning_rate=.05,early_stopping=False,random_state=42)
    elif name=="extra_trees":
        model=ExtraTreesClassifier(n_estimators=160,max_depth=5,min_samples_leaf=50,
            max_features=.7,random_state=42,n_jobs=1)
    else: raise ValueError(name)
    return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),model)


def class_probabilities(model,x):
    p=model.predict_proba(x)
    out=np.zeros((len(x),3))
    for column,klass in enumerate(model.classes_): out[:,int(klass)]=p[:,column]
    return out


def raw_score(model,x):
    if isinstance(model,ContextualQBandit): return model.raw_score(x)
    p=np.clip(class_probabilities(model,x),1e-6,1-1e-6)
    return np.log(p[:,[0,2]]/p[:,[1]])


def temporal_split(eligible: np.ndarray, decision: int, horizon=2, cal_size=252, window=1260):
    known=eligible[eligible+horizon<=decision]
    calibration=known[-cal_size:]
    if len(calibration)<cal_size:return np.array([],dtype=int),calibration
    base=known[(known+horizon<=calibration[0]) & (known<calibration[0])][-window:]
    return base,calibration


def predict_walk_forward(x: pd.DataFrame, moves: pd.Series, original: list[str],
                         evaluation_start=VALIDATION[0], step=21) -> tuple[dict,list]:
    y=np.sign(moves.to_numpy())+1
    eligible=np.flatnonzero(np.isfinite(y))
    arrays={name:pd.DataFrame(np.nan,index=x.index,columns=["down","flat","up"]) for name in MODEL_NAMES if name!="ensemble"}
    audit=[]
    start=int(x.index.searchsorted(pd.Timestamp(evaluation_start)))
    for i in range(start,len(x),step):
        base,cal=temporal_split(eligible,i)
        if len(base)<750:continue
        test=np.arange(i,min(i+step,len(x)))
        assert base[-1]+2<=cal[0] and cal[-1]+2<=i
        audit.append({"fit_date":str(x.index[i].date()),"base_last_label_date":str(x.index[base[-1]+2].date()),
                      "calibration_first_source":str(x.index[cal[0]].date()),
                      "calibration_last_label_date":str(x.index[cal[-1]+2].date()),
                      "base_n":len(base),"calibration_n":len(cal)})
        for name in arrays:
            columns=original if name=="logistic_market" else list(x.columns)
            model=model_factory(name)
            if name=="logistic_market":
                train=np.concatenate([base,cal])[-1260:]
                model.fit(x.iloc[train][columns],y[train].astype(int))
                probability=class_probabilities(model,x.iloc[test][columns])
            else:
                model.fit(x.iloc[base][columns],y[base].astype(int))
                calibrator=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=300))
                calibrator.fit(raw_score(model,x.iloc[cal][columns]),y[cal].astype(int))
                probability=class_probabilities(calibrator,raw_score(model,x.iloc[test][columns]))
            arrays[name].iloc[test]=probability
        if len(audit)%12==0: print(f"Fit {len(audit)} · {x.index[i].date()}",flush=True)
    arrays["ensemble"]=sum(arrays[name] for name in ["logistic_curve","boosted_curve","extra_trees","q_bandit"])/4
    return arrays,audit


def signal(probabilities: pd.DataFrame, threshold: float) -> pd.Series:
    up,down=probabilities.up,probabilities.down
    result=pd.Series(0.,index=probabilities.index)
    result[(up>down)&up.ge(threshold)]=1
    result[(down>up)&down.ge(threshold)]=-1
    return result.where(probabilities.notna().all(axis=1))


def wilson(wins: int,n: int,z=1.959963984540054):
    if not n:return [None,None]
    p=wins/n;denom=1+z*z/n
    center=(p+z*z/(2*n))/denom
    radius=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/denom
    return [float(max(0,center-radius)),float(min(1,center+radius))]


def score(market: dict,moves: pd.Series,side: pd.Series,period: tuple[str,str]) -> tuple[dict,pd.DataFrame]:
    index=side.index
    dates=pd.Series(index,index=index).shift(-2)
    eligible=(index>=period[0])&dates.le(pd.Timestamp(period[1]))&moves.notna()&side.notna()
    active=eligible&side.ne(0)
    correct=side*moves>0
    n=int(active.sum());wins=int(correct[active].sum())
    q=pd.DataFrame(0.,index=index,columns=ASSETS)
    sigma=market["unit_pnl"].SOYBEAN.ewm(span=63,min_periods=126).std().replace(0,np.nan)
    quantity=(CAPITAL*TARGET_VOL/np.sqrt(252)/sigma).clip(upper=2*CAPITAL/(market["price"].SOYBEAN*MULT.SOYBEAN))
    q["SOYBEAN"]=side.fillna(0)*quantity.fillna(0)
    bt=simulate(market,q,*period)
    result={"n":n,"wins":wins,"accuracy":wins/n if n else None,
            "coverage":n/int(eligible.sum()) if eligible.sum() else 0.,
            "eligible_sessions":int(eligible.sum()),"wilson95":wilson(wins,n),
            "flat_price_misses":int((active&moves.eq(0)).sum()),**metrics(bt)}
    result["n"]=n
    return result,bt


def block_accuracy(correct: np.ndarray,active: np.ndarray,reps=2000,block=21):
    rng=np.random.default_rng(42);n=len(active)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/block))))
    idx=((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    denominator=active[idx].sum(axis=1)
    rates=np.divide((correct[idx]&active[idx]).sum(axis=1),denominator,
                    out=np.full(reps,np.nan),where=denominator>0)
    return np.nanquantile(rates,[.025,.975]).tolist() if np.isfinite(rates).any() else [None,None]


def select_validation(rows: list[dict]):
    valid=[row for row in rows if row["period"]=="validation" and row["n"]>=100 and row["coverage"]>=.10]
    return max(valid,key=lambda row:(row["wilson95"][0],row["accuracy"],row["coverage"])) if valid else None


def paired_accuracy(moves: pd.Series,first: pd.Series,second: pd.Series,mask: pd.Series,reps=2000):
    """Compare both directions on the same active dates, preserving blocks."""
    active=(first.ne(0)&second.ne(0)&first.notna()&second.notna())[mask].to_numpy()
    a=(first*moves>0)[mask].to_numpy()
    b=(second*moves>0)[mask].to_numpy()
    if not active.any():return {"n":0,"difference":None,"difference_ci95":[None,None]}
    n=len(active);rng=np.random.default_rng(42)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/21))))
    idx=((starts[:,:,None]+np.arange(21))%n).reshape(reps,-1)[:,:n]
    denominator=active[idx].sum(axis=1)
    differences=(a.astype(float)-b.astype(float))*active
    values=np.divide(differences[idx].sum(axis=1),denominator,
                     out=np.full(reps,np.nan),where=denominator>0)
    return {"n":int(active.sum()),"model_accuracy":float(a[active].mean()),
            "baseline_accuracy":float(b[active].mean()),"difference":float(differences.sum()/active.sum()),
            "difference_ci95":np.nanquantile(values,[.025,.975]).tolist()}


def paper_audit():
    folder=ROOT/"estratégias/reinforcement_learning_oe-master"
    files=[folder/"README.md",folder/"deep_q_learning.py",folder/"Double DQN.py",folder/"AP report - RL for Optimal Execution.pdf"]
    return {"scope":"Optimal execution of an existing stock order; two state variables time and inventory; Apple 10-minute data; no demonstrated soybean directional accuracy",
        "code_findings":[
            "The non-P&L reward contains get_price()-get_price(), so the price-difference term is identically zero.",
            "Double DQN.py's active replay uses max(target_network(next_state)); online argmax selection is commented out, so the active update is target-network DQN rather than Double DQN.",
            "Training expects legacy Keras/Gym and named pretrained weight files. Original code is not executed as a soybean predictor.",
        ],
        "adaptation":"Separate full-information terminal contextual Q-bandit comparison, three direction actions, fitted only on past soybean labels; counterfactual action rewards assume no price impact; no online exploration/replay; not a reproduction of the paper or its sequential execution environment.",
        "files":[{"path":str(p.relative_to(ROOT)),"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in files],
        "source":"https://github.com/arturbeg/reinforcement_learning_oe"}


def run(output: Path=OUT):
    output.mkdir(parents=True,exist_ok=True)
    protocol=json.dumps(PROTOCOL,indent=2,ensure_ascii=False)+"\n"
    (output/"protocolo.json").write_text(protocol)
    market,curves,data_audit=load_market()
    x,original=features(market,curves)
    moves=market["unit_pnl"].SOYBEAN.shift(-2)
    predictions,audit=predict_walk_forward(x,moves,original)
    (output/"auditoria_temporal.json").write_text(json.dumps(audit,indent=2)+"\n")
    validation=[]
    for name,probability in predictions.items():
        probability.to_csv(output/f"probabilidades_{name}.csv",index_label="signal_date")
        for threshold in THRESHOLDS:
            result,_=score(market,moves,signal(probability,threshold),VALIDATION)
            validation.append({"model":name,"threshold":threshold,"period":"validation",**result})
    selected=select_validation(validation)
    # Persist the selection before scoring or displaying the final comparison.
    (output/"selecao_validacao.json").write_text(json.dumps(selected,indent=2,allow_nan=False)+"\n")
    final=[];daily={}
    for row in validation:
        name,threshold=row["model"],row["threshold"]
        result,bt=score(market,moves,signal(predictions[name],threshold),HOLDOUT)
        final.append({"model":name,"threshold":threshold,"period":"final",**result})
        daily[f"{name}_{threshold}"]=bt.net
    key=(selected["model"],selected["threshold"]) if selected else None
    chosen=next((row for row in final if (row["model"],row["threshold"])==key),None)
    target=False;ci=[None,None]
    if chosen:
        side=signal(predictions[chosen["model"]],chosen["threshold"])
        outcome_dates=pd.Series(x.index,index=x.index).shift(-2)
        mask=(x.index>=HOLDOUT[0])&outcome_dates.le(pd.Timestamp(HOLDOUT[1]))&moves.notna()&side.notna()
        active=side[mask].ne(0).to_numpy();correct=(side[mask]*moves[mask]>0).to_numpy()
        ci=block_accuracy(correct,active)
        target=bool(chosen["accuracy"] is not None and chosen["accuracy"]>=.60 and chosen["n"]>=100
                    and chosen["coverage"]>=.10 and ci[0] is not None and ci[0]>.50 and chosen["sharpe"]>0)
    baselines=[];baseline_sides={}
    old=ROOT/"previsao/saidas/benchmark_soja"
    for name in ["trend","carry","trend_carry"]:
        q=pd.read_csv(old/f"quantidades_{name}.csv",parse_dates=["signal_date"]).set_index("signal_date")
        side=np.sign(q.SOYBEAN).reindex(x.index)
        baseline_sides[name]=side
        result,_=score(market,moves,side,HOLDOUT)
        baselines.append({"model":name,**result})
    final_dates=pd.Series(x.index,index=x.index).shift(-2)
    final_mask=(x.index>=HOLDOUT[0])&final_dates.le(pd.Timestamp(HOLDOUT[1]))&moves.notna()
    evidence=[]
    for name in MODEL_NAMES:
        candidate=select_validation([row for row in validation if row["model"]==name])
        if not candidate:continue
        side=signal(predictions[name],candidate["threshold"])
        mask=final_mask&side.notna()
        evidence.append({"model":name,"threshold":candidate["threshold"],
            "block_accuracy_ci95":block_accuracy((side[mask]*moves[mask]>0).to_numpy(),side[mask].ne(0).to_numpy()),
            "paired_vs_existing_blend":paired_accuracy(moves,side,baseline_sides["trend_carry"],mask)})
    result={"protocol":PROTOCOL,"protocol_sha256":hashlib.sha256(protocol.encode()).hexdigest(),
            "code_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"data":data_audit,
            "paper":paper_audit(),"selection":selected,"selected_final":chosen,
            "selected_block_accuracy_ci95":ci,"target_60_met":target,
            "live_promoted":False,"status":"retrospective_research_only",
            "validation":validation,"final_comparison":final,"baselines":baselines,"model_evidence":evidence,
            "trials":len(validation)}
    (output/"resultado.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    pd.DataFrame(validation+final).to_csv(output/"comparacao.csv",index=False)
    pd.DataFrame(daily).to_csv(output/"retornos_diarios.csv",index_label="date")
    write_report(result,output)
    print("SELECTED",json.dumps(chosen,ensure_ascii=False),flush=True)
    print("TARGET_60_MET",target,"REPORT",output/"relatorio.md",flush=True)
    return result


def write_report(result: dict,output: Path):
    chosen=result["selected_final"]
    lines=["# Tentativa de aumentar a assertividade da soja", "",
           "**Meta: pelo menos 60% de acerto direcional, com amostra, cobertura e custos explícitos.**", "",
           "O experimento define seis modelos/ensembles e sete limiares antes do cálculo. Seleção apenas em 2016–2019. "
           "Comparação final em 2020–28/03/2024, período já explorado no projeto: isto é pesquisa retrospectiva, não validação prospectiva.", ""]
    if chosen:
        lines += [f"**Selecionado na validação:** {chosen['model']}, limiar {chosen['threshold']:.1%}.",
            f"**Resultado final:** {chosen['wins']}/{chosen['n']} acertos ({chosen['accuracy']:.2%}), "
            f"cobertura {chosen['coverage']:.1%}, Sharpe líquido {chosen['sharpe']:.2f}.",
            f"IC95% de acurácia por bootstrap em blocos: {result['selected_block_accuracy_ci95']}.",
            f"**Critérios da meta atingidos:** {'sim' if result['target_60_met'] else 'não'}. Nenhum modelo foi promovido a sinal ao vivo.", ""]
    lines += ["## Modelos com limiar de 50%", "",
        "| Modelo | Acerto validação | Acerto final | N final | Cobertura final | Sharpe líquido final |",
        "|---|---:|---:|---:|---:|---:|"]
    for row in result["final_comparison"]:
        if row["threshold"]!=.5:continue
        v=next(v for v in result["validation"] if v["model"]==row["model"] and v["threshold"]==.5)
        lines.append(f"| {row['model']} | {v['accuracy']:.2%} | {row['accuracy']:.2%} | {row['n']} | {row['coverage']:.1%} | {row['sharpe']:.2f} |")
    lines += ["", "## Seleção e comparações seletivas", "",
        "| Modelo | Limiar escolhido só na validação | Acerto validação | Acerto final | N final | Cobertura final |",
        "|---|---:|---:|---:|---:|---:|---:|"]
    for name in MODEL_NAMES:
        selected=select_validation([r for r in result["validation"] if r["model"]==name])
        if not selected:continue
        row=next(r for r in result["final_comparison"] if r["model"]==name and r["threshold"]==selected["threshold"])
        accuracy=f"{row['accuracy']:.2%}" if row["accuracy"] is not None else "sem sinais"
        lines.append(f"| {name} | {row['threshold']:.1%} | {selected['accuracy']:.2%} | {accuracy} | {row['n']} | {row['coverage']:.1%} |")
    lines += ["", "A tabela completa com todos os 42 candidatos está em comparacao.csv. "
        "Não se escolhe o melhor resultado final depois de consultar essa tabela. A busca de limiares pode tornar a validação otimista.",
        "", "## Regras existentes na mesma definição de acerto", "",
        "| Regra | Acerto | Acertos / N | Cobertura |", "|---|---:|---:|---:|"]
    for row in result["baselines"]:
        lines.append(f"| {row['model']} | {row['accuracy']:.2%} | {row['wins']}/{row['n']} | {row['coverage']:.1%} |")
    lines += ["", "## Comparação pareada com tendência + carry", "",
        "Cada modelo usa seu limiar escolhido apenas na validação. Acerto de ambos é comparado somente nos dias em que ambos emitiram sinal. "
        "O intervalo em blocos considera a dependência temporal e inclui a seleção de dias por abstinência.", "",
        "| Modelo | N comum | Acerto modelo nos dias comuns | Acerto regra nos dias comuns | Diferença | IC95% da diferença |",
        "|---|---:|---:|---:|---:|---:|"]
    for evidence in result["model_evidence"]:
        paired=evidence["paired_vs_existing_blend"]
        if not paired["n"]:continue
        lower,upper=paired["difference_ci95"]
        lines.append(f"| {evidence['model']} | {paired['n']} | {paired['model_accuracy']:.2%} | {paired['baseline_accuracy']:.2%} | "
                     f"{paired['difference']*100:+.2f} pp | [{lower*100:+.2f}, {upper*100:+.2f}] pp |")
    lines += ["", "## O projeto de reinforcement learning adicionado", "",
        "O README dos autores descreve execução ótima de uma ordem já decidida, comparada com TWAP. "
        "Seu estado contém tempo e estoque restante, e a base incluída é Apple intradiária. Isso não demonstra previsão direcional de soja.",
        "No código revisado, a recompensa alternativa subtrai o preço dele mesmo e zera esse termo. "
        "No arquivo Double DQN.py, a seleção online do argmax está comentada; a atualização ativa usa o máximo da rede-alvo.",
        "O candidato q_bandit desta pesquisa usa aproximação de valores Q para três ações terminais sobre dados de soja, "
        "sem recompensa futura de Bellman. Não é uma reprodução do DQN/Double DQN ou do ambiente sequencial de execução do paper. "
        "Não usa exploração online, replay ou os pesos do paper: recompensas das três ações são calculadas sobre movimentos passados, assumindo ausência de impacto no preço. "
        "Os valores Q não são probabilidades: uma calibração temporal separada mapeia os escores para as três classes.",
        "", "## Regras de avaliação", "",
        "- Alvo inalterado: movimento de uma sessão, entre o fechamento de entrada t+1 e o fechamento t+2. Não se trocou o alvo por uma condição mais fácil para elevar o percentual.",
        "- Preços ajustados só entram como diferenças; preços nominais definem exposição. As features de curva e mercados relacionados só usam observações já disponíveis.",
        "- Treino base de até 1.260 linhas e calibração posterior de 252 linhas. As etiquetas do treino precisam estar realizadas antes da primeira decisão de calibração; as da calibração, antes do novo ajuste.",
        "- Escalonamento e imputação são ajustados somente no treino. Não se usa a climatologia/reanálise nem dados futuros para obter a melhora.",
        "- Limiar pode deixar o modelo sem operar. Cobertura é a fração de decisões elegíveis com sinal; acurácia só é contada sobre sinais emitidos.",
        "- Mínimo de 100 sinais e 10% de cobertura na seleção. Bootstrap circular em blocos de 21 sessões, 2.000 réplicas. Wilson é descritivo e não resolve dependência temporal ou múltiplas tentativas.",
        "- Acerto de direção ignora custos, mas o Sharpe e os retornos líquidos usam o mesmo motor de custos e atraso do benchmark original.",
        "- Os dados acabam em março de 2024. Qualquer resultado precisa de teste prospectivo antes de representar uma probabilidade atual da soja em 2026.",
        "", "## Reproduzir", "", "```bash",
        "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 previsao/melhorar_acuracia.py",
        "python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja.py'", "```", "",
        "Fonte dos autores: https://github.com/arturbeg/reinforcement_learning_oe", ""]
    (output/"relatorio.md").write_text("\n".join(lines),encoding="utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida",type=Path,default=OUT)
    run(parser.parse_args().saida)
