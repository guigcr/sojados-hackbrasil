"""Second bounded accuracy experiment: regimes, memory and causal meta-labels."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.mixture import GaussianMixture
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from benchmark_soja import HOLDOUT, ROOT, VALIDATION, load_market
from melhorar_acuracia import (block_accuracy, class_probabilities, features,
    paired_accuracy, score, select_validation, temporal_split)

OUT=Path(__file__).resolve().parent/"saidas/acuracia_soja_v2"
BASE=["multiscale","regimes","reservoir"]
MODELS=BASE+["stacking","meta_filter","agreement"]
LABELS={"multiscale":"Boosting multijanelas","regimes":"Especialistas por regime",
        "reservoir":"Memória recorrente (reservoir)","stacking":"Stacking temporal",
        "meta_filter":"Filtro de meta-labeling","agreement":"Consenso dos especialistas"}
THRESHOLDS=[.5,.525,.55,.575,.6,.625,.65]
REGIME_COLUMNS=["vol_21","vol_ratio","trend_32","carry_90"]
CONTEXT=["vol_21","vol_ratio","trend_32","trend_64","carry_90","carry_z252","year_sin_1","year_cos_1"]
PROTOCOL={
    "phase":2,"previous_accuracy_trials":42,"current_trials":42,
    "validation":VALIDATION,"retrospective_comparison":HOLDOUT,
    "previous_final_results_seen":True,"prospective":False,
    "target":"Same one-session directional outcome: signal t, entry t+1 close, exit t+2 close; unchanged prices are misses",
    "models":MODELS,"thresholds":THRESHOLDS,
    "multiscale":"Equal mixture of HGB classifiers on 504/1260/2520 past rows, leaves7, iter80, lr.05, minleaf60, l2=20",
    "regimes":"GMM3 diagonal on volatility/trend/carry, train-only imputer/scaler, seed42; 50% global HGB plus 50% soft mixture of weighted local HGB; effective sample<200 falls back to global",
    "reservoir":"64 fixed recurrent units, 80% sparse W, spectral radius .8, leak .25, seed42; past-only rolling252 normalization; L2 logistic readout C=.02",
    "meta":"Out-of-sample base predictions from 2010 onward; no in-sample stacking. HGB leaves4/iter60/minleaf80/l2=20; disjoint tail252 for probability calibration",
    "base_training":"max2520; labels mature before first calibration source; calibration252; quarterly warm-up 2010-2015, 21-session refits from 2016",
    "meta_training":"max1260 OOF rows; labels mature before disjoint calibration252; 21-session refits",
    "agreement":"Require three base directions to agree; threshold is applied to their mean probability",
    "selection":"Validation only: max Wilson95 lower bound, n>=100, coverage>=10%; never reselect on final results",
    "target_acceptance":"Selected final point accuracy>=60%, >=100 signals, coverage>=10%, block CI lower>50%, net Sharpe>0; retrospective evidence cannot confirm live probability",
    "costs":"Same simulator: fixed USD100k capital, annual dollar risk10k, gross cap2x, 2bps/side + USD2.50/contract-side; rolls and final liquidation charged",
    "features":"Phase1 causal market/curve/cross-market/calendar plus fixed recurrent states; no revised weather data",
    "bootstrap":"circular21-session blocks, 2000 replicates, seed42",
    "cumulative_search_note":"84 model/threshold trials over phases1-2, in addition to earlier strategy benchmarks; intervals are not family-wise corrected",
}


def booster(local=False):
    return HistGradientBoostingClassifier(max_leaf_nodes=5 if local else 7,max_iter=80,
        learning_rate=.05,min_samples_leaf=60,l2_regularization=20,
        early_stopping=False,random_state=42)


class MultiWindow:
    classes_=np.arange(3)
    def fit(self,x,y):
        self.models=[]
        for window in [504,1260,2520]:
            model=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),booster())
            model.fit(x.iloc[-window:],y[-window:]);self.models.append(model)
        return self
    def predict_proba(self,x):
        return sum(class_probabilities(model,x) for model in self.models)/len(self.models)


class RegimeExperts:
    classes_=np.arange(3)
    def fit(self,x,y):
        self.regime=make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),
            GaussianMixture(n_components=3,covariance_type="diag",reg_covar=1e-3,
                            max_iter=100,n_init=1,random_state=42))
        self.regime.fit(x[REGIME_COLUMNS])
        responsibility=self.regime.predict_proba(x[REGIME_COLUMNS])
        self.preprocess=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler())
        z=self.preprocess.fit_transform(x)
        self.global_model=booster(local=True).fit(z,y)
        self.experts=[]
        for k in range(3):
            w=responsibility[:,k]
            ess=w.sum()**2/max(float((w*w).sum()),1e-12)
            if ess<200:
                self.experts.append(self.global_model)
            else:
                self.experts.append(booster(local=True).fit(z,y,sample_weight=w*len(w)/w.sum()))
        return self
    def predict_proba(self,x):
        z=self.preprocess.transform(x)
        responsibility=self.regime.predict_proba(x[REGIME_COLUMNS])
        mixture=sum(class_probabilities(model,z)*responsibility[:,[k]] for k,model in enumerate(self.experts))
        return .5*class_probabilities(self.global_model,z)+.5*mixture


def recurrent_features(x: pd.DataFrame,units=64,seed=42) -> pd.DataFrame:
    """Fixed causal recurrence; neither weights nor normalization see labels."""
    mean=x.rolling(252,min_periods=63).mean().shift(1)
    scale=x.rolling(252,min_periods=63).std().shift(1).replace(0,np.nan)
    z=((x-mean)/scale).clip(-4,4).fillna(0).to_numpy()
    rng=np.random.default_rng(seed)
    input_weight=rng.normal(size=(z.shape[1],units))/np.sqrt(z.shape[1])
    recurrent=rng.normal(size=(units,units))*(rng.random((units,units))<.2)
    radius=float(np.max(np.abs(np.linalg.eigvals(recurrent))))
    recurrent*=.8/max(radius,1e-12)
    state=np.zeros(units);states=np.zeros((len(z),units))
    for i,row in enumerate(z):
        state=.75*state+.25*np.tanh(row@input_weight+state@recurrent)
        states[i]=state
    return pd.DataFrame(states,index=x.index,columns=[f"memory_{i}" for i in range(units)])


def readout():
    return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),StandardScaler(),
                         LogisticRegression(C=.02,max_iter=400))


def logits(model,x):
    p=np.clip(class_probabilities(model,x),1e-6,1-1e-6)
    return np.log(p[:,[0,2]]/p[:,[1]])


def calibrator():
    return make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=300))


def fit_audit(index,base,cal,i,stage):
    if base[-1]+2>cal[0] or cal[-1]+2>i:raise ValueError("Label crosses its temporal boundary")
    return {"stage":stage,"fit_date":str(index[i].date()),
            "base_last_label":str(index[base[-1]+2].date()),
            "calibration_first_source":str(index[cal[0]].date()),
            "calibration_last_label":str(index[cal[-1]+2].date()),
            "base_n":len(base),"calibration_n":len(cal)}


def base_predictions(x,memory,moves):
    index=x.index;y=np.sign(moves.to_numpy())+1
    eligible=np.flatnonzero(np.isfinite(y))
    results={name:pd.DataFrame(np.nan,index=index,columns=["down","flat","up"]) for name in BASE}
    fitted_at=pd.Series(pd.NaT,index=index,dtype="datetime64[ns]")
    audit=[];i=int(index.searchsorted(pd.Timestamp("2010-01-01")))
    validation_start=int(index.searchsorted(pd.Timestamp(VALIDATION[0])))
    while i<len(x):
        step=63 if i<validation_start else 21
        end=min(i+step,validation_start if i<validation_start else len(x))
        base,cal=temporal_split(eligible,i,window=2520)
        if len(base)<750:i=end;continue
        test=np.arange(i,end)
        audit.append(fit_audit(index,base,cal,i,"base"))
        for name in BASE:
            inputs=x.join(memory) if name=="reservoir" else x
            model={"multiscale":MultiWindow,"regimes":RegimeExperts,"reservoir":readout}[name]()
            model.fit(inputs.iloc[base],y[base].astype(int))
            calibration=calibrator().fit(logits(model,inputs.iloc[cal]),y[cal].astype(int))
            results[name].iloc[test]=class_probabilities(calibration,logits(model,inputs.iloc[test]))
        fitted_at.iloc[test]=index[i]
        if len(audit)%12==0:print(f"Base fit {len(audit)} · {index[i].date()}",flush=True)
        i=end
    return results,fitted_at,audit


def directions(probability):
    known=probability.notna().all(axis=1)
    largest=probability[["down","up"]].max(axis=1)
    side=pd.Series(0.,index=probability.index)
    side[(probability.up>probability.down)&(probability.up>probability.flat)]=1
    side[(probability.down>probability.up)&(probability.down>probability.flat)]=-1
    return side.where(known),largest.where(known)


def meta_inputs(x,probabilities):
    parts=[]
    for name,probability in probabilities.items():
        parts.append(probability.add_prefix(name+"_"))
    z=pd.concat(parts+[x[CONTEXT]],axis=1)
    p=pd.concat([probabilities[name].up for name in BASE],axis=1)
    z["up_disagreement"]=p.std(axis=1)
    z["up_mean"]=p.mean(axis=1)
    return z


def meta_predictions(x,probabilities,moves,fitted_at):
    index=x.index;meta=meta_inputs(x,probabilities)
    y=np.sign(moves.to_numpy())+1
    ready=pd.concat([probability.notna().all(axis=1) for probability in probabilities.values()],axis=1).all(axis=1)
    if (fitted_at[ready]>index[ready]).any():raise ValueError("Meta-model received future-fitted base predictions")
    mean_probability=sum(probabilities.values())/len(probabilities)
    mean_side,mean_confidence=directions(mean_probability)
    base_side=pd.concat([directions(probabilities[name])[0] for name in BASE],axis=1)
    unanimous=base_side.eq(base_side.iloc[:,0],axis=0).all(axis=1)&base_side.iloc[:,0].ne(0)
    sides={name:directions(probabilities[name])[0] for name in BASE}
    confidence={name:directions(probabilities[name])[1] for name in BASE}
    sides["agreement"]=mean_side.where(unanimous,0).where(ready)
    confidence["agreement"]=mean_confidence
    sides["stacking"]=pd.Series(np.nan,index=index)
    confidence["stacking"]=pd.Series(np.nan,index=index)
    sides["meta_filter"]=pd.Series(np.nan,index=index)
    confidence["meta_filter"]=pd.Series(np.nan,index=index)
    eligible=np.flatnonzero(ready.to_numpy()&np.isfinite(y))
    filter_eligible=np.flatnonzero(ready.to_numpy()&np.isfinite(y)&mean_side.ne(0).to_numpy())
    correct=(mean_side*moves>0).astype(int).to_numpy()
    audit=[]
    start=int(index.searchsorted(pd.Timestamp(VALIDATION[0])))
    for i in range(start,len(x),21):
        test=np.arange(i,min(i+21,len(x)))
        test=test[ready.iloc[test].to_numpy()]
        for name,available,target in [("stacking",eligible,y),("meta_filter",filter_eligible,correct)]:
            base,cal=temporal_split(available,i)
            if len(base)<750 or len(test)==0 or len(np.unique(target[base]))<2 or len(np.unique(target[cal]))<2:continue
            audit.append(fit_audit(index,base,cal,i,name))
            model=make_pipeline(SimpleImputer(strategy="median",add_indicator=True),
                HistGradientBoostingClassifier(max_leaf_nodes=4,max_iter=60,min_samples_leaf=80,
                    l2_regularization=20,early_stopping=False,random_state=42))
            model.fit(meta.iloc[base],target[base].astype(int))
            if name=="stacking":
                calibration=calibrator().fit(logits(model,meta.iloc[cal]),target[cal].astype(int))
                probability=class_probabilities(calibration,logits(model,meta.iloc[test]))
                direction,certainty=directions(pd.DataFrame(probability,index=index[test],columns=["down","flat","up"]))
                sides[name].iloc[test]=direction.to_numpy();confidence[name].iloc[test]=certainty.to_numpy()
            else:
                raw=lambda values:np.log(np.clip(model.predict_proba(values)[:,1],1e-6,1-1e-6)/np.clip(model.predict_proba(values)[:,0],1e-6,1-1e-6))[:,None]
                calibration=calibrator().fit(raw(meta.iloc[cal]),target[cal].astype(int))
                p=calibration.predict_proba(raw(meta.iloc[test]))[:,1]
                sides[name].iloc[test]=mean_side.iloc[test];confidence[name].iloc[test]=p
        if (i-start)//21%12==0:print(f"Meta fit · {index[i].date()}",flush=True)
    return sides,confidence,audit


def threshold_signal(side,confidence,threshold):
    return side.where(confidence.ge(threshold),0).where(side.notna()&confidence.notna())


def final_mask(index,moves,side):
    dates=pd.Series(index,index=index).shift(-2)
    return (index>=HOLDOUT[0])&dates.le(pd.Timestamp(HOLDOUT[1]))&moves.notna()&side.notna()


def evidence(market,moves,sides,confidence,validation,baseline):
    rows=[]
    for name in MODELS:
        chosen=select_validation([r for r in validation if r["model"]==name])
        if not chosen:continue
        side=threshold_signal(sides[name],confidence[name],chosen["threshold"])
        result,_=score(market,moves,side,HOLDOUT)
        mask=final_mask(side.index,moves,side)
        rows.append({"model":name,"label":LABELS[name],"threshold":chosen["threshold"],
            "validation_accuracy":chosen["accuracy"],**result,
            "block_ci95":block_accuracy((side[mask]*moves[mask]>0).to_numpy(),side[mask].ne(0).to_numpy()),
            "paired_vs_blend":paired_accuracy(moves,side,baseline,mask)})
    return rows


def calibration_table(moves,side,confidence):
    mask=final_mask(side.index,moves,side)&side.ne(0)
    frame=pd.DataFrame({"confidence":confidence[mask],"hit":(side[mask]*moves[mask]>0).astype(int)})
    frame["bin"]=pd.cut(frame.confidence,[0,.5,.55,.6,.65,.7,.8,.9,1.00001],include_lowest=True)
    result=frame.groupby("bin",observed=True).agg(n=("hit","count"),mean_confidence=("confidence","mean"),hit_rate=("hit","mean")).reset_index()
    result["bin"]=result["bin"].astype(str)
    return result


def run(output=OUT):
    output.mkdir(parents=True,exist_ok=True)
    protocol=json.dumps(PROTOCOL,indent=2,ensure_ascii=False)+"\n"
    (output/"protocolo.json").write_text(protocol)
    market,curves,data_audit=load_market()
    x,_=features(market,curves);moves=market["unit_pnl"].SOYBEAN.shift(-2)
    memory=recurrent_features(x)
    probabilities,fitted_at,base_audit=base_predictions(x,memory,moves)
    sides,confidence,meta_audit=meta_predictions(x,probabilities,moves,fitted_at)
    (output/"auditoria_temporal.json").write_text(json.dumps(base_audit+meta_audit,indent=2)+"\n")
    fitted_at.to_csv(output/"data_ajuste_previsoes_base.csv",index_label="signal_date")
    for name in MODELS:
        pd.DataFrame({"side":sides[name],"confidence":confidence[name]}).to_csv(output/f"sinais_{name}.csv",index_label="signal_date")
    validation=[]
    for name in MODELS:
        for threshold in THRESHOLDS:
            side=threshold_signal(sides[name],confidence[name],threshold)
            result,_=score(market,moves,side,VALIDATION)
            validation.append({"period":"validation","model":name,"threshold":threshold,**result})
    selection=select_validation(validation)
    (output/"selecao_validacao.json").write_text(json.dumps(selection,indent=2,allow_nan=False)+"\n")
    final=[];daily={}
    for row in validation:
        name,threshold=row["model"],row["threshold"]
        side=threshold_signal(sides[name],confidence[name],threshold)
        result,bt=score(market,moves,side,HOLDOUT)
        final.append({"period":"final","model":name,"threshold":threshold,**result})
        daily[f"{name}_{threshold}"]=bt.net
    baseline_file=ROOT/"previsao/saidas/benchmark_soja/quantidades_trend_carry.csv"
    baseline=np.sign(pd.read_csv(baseline_file,parse_dates=["signal_date"]).set_index("signal_date").SOYBEAN).reindex(x.index)
    summaries=evidence(market,moves,sides,confidence,validation,baseline)
    selected=next((row for row in summaries if selection and row["model"]==selection["model"]),None)
    met=bool(selected and selected["accuracy"] is not None and selected["accuracy"]>=.6 and selected["n"]>=100
             and selected["coverage"]>=.1 and selected["block_ci95"][0]>.5 and selected["sharpe"]>0)
    if selected:
        name=selected["model"]
        active_side=threshold_signal(sides[name],confidence[name],selected["threshold"])
        calibration_table(moves,active_side,confidence[name]).to_csv(output/"calibracao_selecionado.csv",index=False)
    previous=ROOT/"previsao/saidas/acuracia_soja/resultado.json"
    result={"protocol":PROTOCOL,"protocol_sha256":hashlib.sha256(protocol.encode()).hexdigest(),
        "code_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),"data":data_audit,
        "v1_result_sha256":hashlib.sha256(previous.read_bytes()).hexdigest(),
        "selection":selection,"selected_final":selected,"target_60_met":met,
        "live_promoted":False,"status":"retrospective_research_only",
        "trials":len(validation),"cumulative_trials":42+len(validation),
        "validation":validation,"final_comparison":final,"model_evidence":summaries}
    (output/"resultado.json").write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
    pd.DataFrame(validation+final).to_csv(output/"comparacao.csv",index=False)
    pd.DataFrame(daily).to_csv(output/"retornos_diarios.csv",index_label="date")
    write_report(result,output);plot(result,output)
    print("SELECTED",json.dumps(selected,ensure_ascii=False),flush=True)
    print("TARGET_60_MET",met,"REPORT",output/"relatorio.md",flush=True)
    return result


def pretty(value):return f"{value:.2%}" if value is not None else "sem sinais"


def write_report(result,output):
    chosen=result["selected_final"]
    lines=["# Soja: regimes, memória e meta-labeling — rodada 2", "",
        "A meta continua sendo 60% de acerto na mesma sessão negociada, com cobertura e custos explícitos. "
        "Esta rodada acrescenta complexidade e registra 42 candidatos, somando 84 nas duas rodadas de acurácia. "
        "O período 2020–março/2024 já foi consultado antes; nenhum resultado desta rodada é uma confirmação prospectiva.", ""]
    if chosen:
        lines += [f"**Escolha pela validação 2016–2019:** {chosen['label']}, limiar {chosen['threshold']:.1%}.",
            f"**Comparação final:** {pretty(chosen['accuracy'])}, {chosen['wins']}/{chosen['n']} acertos, "
            f"cobertura {chosen['coverage']:.1%}, Sharpe líquido {chosen['sharpe']:.2f}.",
            f"IC95% em blocos: {pretty(chosen['block_ci95'][0])} a {pretty(chosen['block_ci95'][1])}.",
            f"**Critérios históricos da meta atingidos:** {'sim' if result['target_60_met'] else 'não'}. "
            "Nenhum modelo foi promovido ao sinal ao vivo.", ""]
    lines += ["## Limiar de cada modelo escolhido só na validação", "",
        "| Modelo | Limiar | Acerto validação | Acerto final | N | Cobertura | IC95% em blocos | Sharpe líquido |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in result["model_evidence"]:
        ci=r["block_ci95"]
        lines.append(f"| {r['label']} | {r['threshold']:.1%} | {pretty(r['validation_accuracy'])} | {pretty(r['accuracy'])} | "
                     f"{r['n']} | {r['coverage']:.1%} | {pretty(ci[0])}–{pretty(ci[1])} | {r['sharpe']:.2f} |")
    lines += ["", "## Ganho contra tendência + carry nos mesmos dias", "",
        "| Modelo | N comum | Diferença de acerto | IC95% da diferença |",
        "|---|---:|---:|---:|"]
    for r in result["model_evidence"]:
        p=r["paired_vs_blend"]
        if not p["n"]:continue
        lo,hi=p["difference_ci95"]
        lines.append(f"| {r['label']} | {p['n']} | {p['difference']*100:+.2f} pp | [{lo*100:+.2f}, {hi*100:+.2f}] pp |")
    lines += ["", "## O que ficou mais complexo", "",
        "1. Boosting multijanelas: mistura de 504, 1.260 e 2.520 observações para reduzir dependência de um único período de treino.",
        "2. Especialistas por regime: três componentes gaussianos de volatilidade, tendência e carry. Gate, imputação e escala são ajustados apenas no passado; a probabilidade de regime pondera os classificadores locais.",
        "3. Memória recorrente: 64 estados fixos, esparsos, com atualização causal e normalização móvel passada. Só o readout é supervisionado.",
        "4. Stacking: uma camada direcional treinada com previsões fora da amostra dos três modelos base, mais contexto conhecido da curva e do mercado.",
        "5. Meta-labeling: estima se a direção proposta pelo consenso terá acerto e pode abster-se. Não muda o alvo, não escolhe retrospectivamente apenas operações ganhadoras e não conta dias sem sinal como acertos.",
        "6. Consenso: exige que as três direções concordem; a menor frequência de sinais aparece como perda de cobertura.",
        "", "## Proteções e limites", "",
        "- As previsões-base para treinar as camadas superiores começam em 2010 e são geradas em walk-forward. Não são previsões do próprio treino.",
        "- Etiquetas do treino maturam até a primeira decisão da calibração; etiquetas da calibração maturam até a data de ajuste. Há auditoria por estágio e data de ajuste de cada previsão-base.",
        "- Meta-modelos usam 1.260 linhas anteriores mais calibração posterior de 252 linhas; modelos-base podem usar até 2.520 linhas anteriores.",
        "- Seleção apenas em 2016–2019, pelo limite inferior de Wilson, com pelo menos 100 sinais e 10% de cobertura. O teste final não escolhe novamente o modelo.",
        "- Movimento negociado t+1→t+2, preços ajustados como diferenças, alvo de risco de 10%, custos de 2bps/lado mais US$2,50 por contrato/lado, com rolagem e liquidação final.",
        "- Bootstrap circular de blocos de 21 sessões, 2.000 réplicas. Os intervalos não corrigem todas as tentativas acumuladas; consulta repetida do período final limita a força da evidência.",
        "- Uma estimativa de confiança de 60% não é a taxa observada de acerto. A tabela de calibração registra a relação entre confiança emitida e resultado realizado.",
        "- Os dados terminam em 28/03/2024. Não há prova de desempenho atual em 2026, execução intradiária, capacidade, margem ou contratos inteiros.",
        "", "## Arquivos", "",
        "comparacao.csv contém todos os 42 candidatos desta rodada; resultado.json contém a escolha congelada e hashes; "
        "sinais_*.csv contém direções e confiança; auditoria_temporal.json e data_ajuste_previsoes_base.csv registram a cronologia. "
        "calibracao_selecionado.csv confronta confiança e acerto. comparacao.png mostra acerto, intervalo e cobertura.",
        "", "## Reproduzir", "", "```bash",
        "OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLCONFIGDIR=/tmp/soy-v2-mpl python3 previsao/acuracia_soja_v2.py",
        "python3 -m unittest discover -s previsao/tests -p 'test_acuracia_soja_v2.py'", "```", ""]
    (output/"relatorio.md").write_text("\n".join(lines),encoding="utf-8")


def plot(result,output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows=[r for r in result["model_evidence"] if r["accuracy"] is not None]
    if not rows:return
    fig,(ax,cov)=plt.subplots(1,2,figsize=(13,5),sharey=True,gridspec_kw={"width_ratios":[2,1]})
    labels=[r["label"] for r in rows]
    for i,r in enumerate(rows):
        lo,hi=r["block_ci95"]
        ax.errorbar(r["accuracy"]*100,i,xerr=[[max(0,r["accuracy"]-lo)*100],[max(0,hi-r["accuracy"])*100]],fmt='o',color='#247452',capsize=4)
        cov.barh(i,r["coverage"]*100,color='#78a891')
    ax.set_yticks(range(len(rows)),labels);ax.axvline(60,color='#aa7044',ls='--',label='Meta de 60%')
    ax.axvline(50,color='#9a9a9a',ls=':');ax.set_xlabel('Acerto (%) · intervalo em blocos de 95%')
    cov.set_xlabel('Cobertura (%)');cov.set_xlim(0,100);ax.grid(axis='x',alpha=.2);cov.grid(axis='x',alpha=.2)
    ax.legend(loc='best');fig.suptitle('Soja — segunda rodada retrospectiva · 2020 a março/2024')
    fig.tight_layout();fig.savefig(output/"comparacao.png",dpi=160);plt.close(fig)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida",type=Path,default=OUT)
    run(parser.parse_args().saida)
