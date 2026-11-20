import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {
  ArrowRight, Bell, Calculator, CalendarRange, ChartColumn, ChartLine, CloudRain, Download, Gauge, LayoutDashboard,
  Layers, Map as MapIcon, Sparkles, Target, Zap,
} from 'lucide-react';
import clsx from 'clsx';
import { COMMODITIES, MODELS, getForecast, getHistory, getMetrics } from '../data/mock';
import type { Commodity } from '../data/types';
import { Container } from '../components/Layout';
import { ChartTooltip, CommodityIcon, CommodityToggle, SectionHeading, Trend } from '../components/ui';
import { brl, num } from '../utils/format';

function snapshot(c: Commodity, horizon = 6) {
  const hist = getHistory(c);
  const last = hist[hist.length - 1];
  const fc = getForecast(c, 'ensemble', horizon);
  const end = fc[fc.length - 1];
  return { hist, last, fc, end, change: ((end.mean - last.price) / last.price) * 100 };
}

function DashboardMockup() {
  const soja = snapshot('soja');
  const milho = snapshot('milho');
  const data = [...soja.hist.slice(-14).map((p) => ({ l: p.label, v: p.price })), ...soja.fc.map((p) => ({ l: p.label, f: p.mean }))];
  return (
    <div className="on-dark overflow-hidden rounded-2xl border border-brand-900 bg-brand-800 shadow-lift">
      <div className="flex">
        <aside className="hidden w-44 shrink-0 border-r border-cream-200/10 p-4 sm:block">
          <div className="flex items-center gap-2">
            <span className="grid h-7 w-7 place-items-center rounded-lg bg-cream-200 text-brand-800"><ChartLine className="h-4 w-4" /></span>
            <span className="text-xs font-semibold text-cream-50">AgroFuturo</span>
          </div>
          <p className="mt-6 text-[10px] uppercase tracking-wider text-cream-200/50">Plataforma</p>
          <ul className="mt-2 space-y-1 text-xs">
            {[
              { i: LayoutDashboard, t: 'Painel', on: true },
              { i: ChartLine, t: 'Previsões' },
              { i: ChartColumn, t: 'Modelos' },
              { i: MapIcon, t: 'Regiões' },
              { i: Bell, t: 'Alertas' },
            ].map((x) => (
              <li key={x.t} className={clsx('flex items-center gap-2 rounded-md px-2 py-1.5', x.on ? 'bg-cream-200/10 text-cream-50' : 'text-cream-200/60')}>
                <x.i className="h-3.5 w-3.5" /> {x.t}
              </li>
            ))}
          </ul>
        </aside>
        <div className="min-w-0 flex-1 p-4 sm:p-5">
          <p className="text-sm font-semibold text-cream-50">Painel de previsões</p>
          <p className="text-[11px] text-cream-200/60">Modelo Ensemble · horizonte de 6 meses</p>
          <div className="mt-4 grid grid-cols-2 gap-3">
            {[{ c: 'soja' as const, s: soja }, { c: 'milho' as const, s: milho }].map(({ c, s }) => (
              <div key={c} className="rounded-xl border border-cream-200/10 bg-brand-900/50 p-3">
                <p className="flex items-center gap-1.5 text-[11px] text-cream-200/70"><CommodityIcon c={c} className="h-3.5 w-3.5" /> {COMMODITIES[c].name}</p>
                <p className="mt-1 font-display text-lg font-semibold text-cream-50">{brl(s.last.price)}</p>
                <Trend value={s.change} onDark />
              </div>
            ))}
          </div>
          <div className="mt-3 rounded-xl border border-cream-200/10 bg-brand-900/50 p-3">
            <p className="text-[11px] text-cream-200/70">Soja · histórico e previsão</p>
            <div className="h-28">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data} margin={{ top: 8, right: 4, left: 4, bottom: 0 }}>
                  <defs>
                    <linearGradient id="mockFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#EDE8D0" stopOpacity={0.3} />
                      <stop offset="100%" stopColor="#EDE8D0" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <Area type="monotone" dataKey="v" stroke="#EDE8D0" strokeWidth={2} fill="url(#mockFill)" isAnimationActive={false} />
                  <Area type="monotone" dataKey="f" stroke="#86b294" strokeWidth={2} strokeDasharray="4 3" fill="none" isAnimationActive={false} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
          <div className="mt-3 flex flex-wrap gap-2 text-[10px]">
            <span className="rounded-md bg-emerald-300/15 px-2 py-1 text-emerald-200">MAPE 2,9%</span>
            <span className="rounded-md bg-cream-200/10 px-2 py-1 text-cream-200">IC 95%</span>
            <span className="rounded-md bg-cream-200/10 px-2 py-1 text-cream-200">7 modelos</span>
          </div>
        </div>
      </div>
    </div>
  );
}

const FEATURES = [
  { icon: ChartLine, title: 'Previsão multi-horizonte', text: 'Projeções de 3, 6 e 12 meses para soja e milho, atualizadas a cada novo dado.', to: '/previsoes' },
  { icon: CalendarRange, title: 'Intervalos de confiança', text: 'Cada previsão vem com faixa de 95% para você entender o risco, não só o valor.', to: '/previsoes' },
  { icon: ChartColumn, title: 'Comparação de modelos', text: 'ARIMA, SARIMAX, VAR, Random Forest, XGBoost e LSTM lado a lado.', to: '/modelos' },
  { icon: Sparkles, title: 'Fatores explicáveis', text: 'Veja o peso do câmbio, de Chicago, do clima e das exportações via SHAP.', to: '/previsoes' },
  { icon: MapIcon, title: 'Visão regional', text: 'Produção, preço local e tendência por estado, do Mato Grosso ao Rio Grande do Sul.', to: '/regioes' },
  { icon: Download, title: 'Exportação e API', text: 'Baixe as previsões em CSV ou conecte o painel diretamente à API dos modelos.', to: '/metodologia' },
];

const SOURCES = ['CEPEA', 'B3', 'CBOT', 'CONAB', 'INMET', 'BACEN', 'USDA'];

function LivePreview() {
  const [c, setC] = useState<Commodity>('soja');
  const s = snapshot(c, 12);
  const data = [
    ...s.hist.slice(-24).map((p, i, a) => ({ label: p.label, real: p.price, ...(i === a.length - 1 ? { previsao: p.price } : {}) })),
    ...s.fc.map((f) => ({ label: f.label, previsao: f.mean, banda: [f.lower, f.upper] })),
  ];
  return (
    <div className="on-dark relative overflow-hidden rounded-[2rem] bg-brand-800 p-5 sm:p-8">
      <div className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-brand-500/30 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-cream-200/10 blur-3xl" />
      <div className="relative flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="font-display text-xl font-semibold text-cream-50 sm:text-2xl">{COMMODITIES[c].name} · próximos 12 meses</p>
          <p className="text-sm text-cream-200/70">Ensemble híbrido · {COMMODITIES[c].unit}</p>
        </div>
        <div className="rounded-xl bg-cream-50 p-0.5"><CommodityToggle value={c} onChange={setC} /></div>
      </div>
      <div className="relative mt-6 h-[280px] sm:h-[360px]">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 10, right: 8, left: -12, bottom: 0 }}>
            <CartesianGrid vertical={false} />
            <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={24} />
            <YAxis tickLine={false} axisLine={false} domain={['auto', 'auto']} tickFormatter={(v: number) => num(v, 0)} width={48} />
            <Tooltip content={<ChartTooltip />} />
            <Area dataKey="banda" name="Intervalo 95%" stroke="none" fill="#86b294" fillOpacity={0.25} isAnimationActive={false} />
            <Line dataKey="real" name="Observado" stroke="#EDE8D0" strokeWidth={2.5} dot={false} />
            <Line dataKey="previsao" name="Previsão" stroke="#86b294" strokeWidth={2.5} strokeDasharray="6 4" dot={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <div className="relative mt-4 grid grid-cols-3 gap-3 border-t border-cream-200/10 pt-4 text-center">
        <div><p className="text-xs text-cream-200/60">Hoje</p><p className="font-display font-semibold text-cream-50">{brl(s.last.price)}</p></div>
        <div><p className="text-xs text-cream-200/60">Em 12 meses</p><p className="font-display font-semibold text-cream-50">{brl(s.end.mean)}</p></div>
        <div><p className="text-xs text-cream-200/60">Variação</p><Trend value={s.change} onDark /></div>
      </div>
    </div>
  );
}

const HORIZON_PLANS = [
  { h: 3, title: 'Curto prazo', text: 'Para decisões de venda imediata e travas de preço na B3.' },
  { h: 6, title: 'Safra', text: 'Planejamento da comercialização da safra atual. Melhor equilíbrio entre precisão e alcance.', highlight: true },
  { h: 12, title: 'Longo prazo', text: 'Planejamento de plantio, crédito rural e estratégia anual.' },
];

export default function Home() {
  const best = getMetrics('soja')[0];
  const ranking = getMetrics('soja').slice(0, 4);

  return (
    <div>
      <div className="px-3 pt-4 sm:px-6">
        <section className="relative mx-auto max-w-[1400px] overflow-hidden rounded-[2rem] bg-gradient-to-br from-cream-200 via-cream-100 to-brand-100">
          <div className="pointer-events-none absolute -left-32 top-0 h-96 w-96 rounded-full bg-cream-300/60 blur-3xl" />
          <Container className="relative grid items-center gap-12 py-14 sm:py-20 lg:grid-cols-[1fr_1.1fr] lg:py-24">
            <div>
              <span className="pill bg-white/70"><Sparkles className="h-3.5 w-3.5" /> Econometria + Machine Learning</span>
              <h1 className="mt-5 font-display text-4xl font-semibold leading-[1.1] tracking-tight text-ink sm:text-5xl lg:text-6xl">
                Antecipe o mercado.<br />
                <span className="text-brand-800">Preveja milho e soja.</span>
              </h1>
              <p className="mt-6 max-w-lg text-lg text-ink-muted">
                Uma única plataforma para prever os preços futuros das principais commodities agrícolas brasileiras, com
                intervalos de confiança, comparação de modelos e visão por estado.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link to="/previsoes" className="btn-primary px-6 py-3 text-base">Começar agora <ArrowRight className="h-5 w-5" /></Link>
                <Link to="/metodologia" className="btn-ghost px-6 py-3 text-base">Saiba mais</Link>
              </div>
            </div>
            <div className="lg:-mr-24 xl:-mr-40">
              <DashboardMockup />
            </div>
          </Container>
        </section>
      </div>

      <Container className="py-10">
        <p className="text-center text-xs font-medium uppercase tracking-widest text-ink-muted">Construído com dados de</p>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-x-10 gap-y-4">
          {SOURCES.map((s) => (
            <span key={s} className="font-display text-xl font-semibold tracking-tight text-ink/30 sm:text-2xl">{s}</span>
          ))}
        </div>
      </Container>

      <Container className="py-16 sm:py-20">
        <SectionHeading
          eyebrow="Recursos"
          title="Previsão agrícola simplificada"
          description="Tudo o que você precisa para entender para onde vão os preços: previsões, risco, modelos e regiões em um só lugar."
        />
        <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <Link key={f.title} to={f.to} className="card-soft group p-7 text-center transition hover:-translate-y-0.5 hover:bg-cream-200/60">
              <span className="mx-auto grid h-11 w-11 place-items-center rounded-xl border border-cream-300 bg-white text-brand-800 shadow-soft">
                <f.icon className="h-5 w-5" />
              </span>
              <h3 className="mt-5 font-display text-base font-semibold text-ink">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">{f.text}</p>
            </Link>
          ))}
        </div>
      </Container>

      <Container className="py-16 sm:py-20">
        <SectionHeading eyebrow="Visão geral" title={<>Veja as previsões <br className="hidden sm:block" />em ação</>} description="Experimente: troque a commodity e veja a projeção do modelo ensemble." />
        <div className="mt-10"><LivePreview /></div>
        <div className="mt-8 grid gap-8 md:grid-cols-2">
          <div>
            <h3 className="font-display text-lg font-semibold text-ink">Do dado bruto à decisão</h3>
            <p className="mt-2 text-ink-muted">Coletamos preços, câmbio, clima e exportações, tratamos as séries e treinamos modelos que são reavaliados continuamente.</p>
          </div>
          <div>
            <h3 className="font-display text-lg font-semibold text-ink">Risco sem achismo</h3>
            <p className="mt-2 text-ink-muted">Intervalos de confiança e acerto direcional mostram o quanto confiar em cada previsão antes de travar preço ou vender a safra.</p>
          </div>
        </div>
      </Container>

      <Container className="py-16 sm:py-20">
        <div className="grid items-center gap-12 lg:grid-cols-2">
          <div>
            <span className="pill">Modelos</span>
            <h2 className="section-title mt-4">Econometria e machine learning trabalhando juntos</h2>
            <p className="mt-4 text-lg text-ink-muted">
              Cada modelo enxerga o mercado de um jeito. O ensemble combina o melhor de cada um e reduz o erro da previsão.
            </p>
            <div className="mt-8 grid gap-6 border-t border-cream-300 pt-8 sm:grid-cols-2">
              {[
                { icon: Calculator, t: 'Econométricos', d: 'ARIMA, SARIMAX e VAR: tendência, sazonalidade e relações com câmbio.' },
                { icon: Zap, t: 'Machine Learning', d: 'Random Forest, XGBoost e LSTM: padrões não-lineares.' },
                { icon: Layers, t: 'Ensemble híbrido', d: 'Combinação ponderada pelos erros recentes de cada modelo.' },
                { icon: Gauge, t: 'Validação rigorosa', d: 'Walk-forward com MAPE, RMSE e acerto direcional.' },
              ].map((x) => (
                <div key={x.t}>
                  <p className="flex items-center gap-2 font-display font-semibold text-ink"><x.icon className="h-4 w-4 text-brand-600" /> {x.t}</p>
                  <p className="mt-1 text-sm text-ink-muted">{x.d}</p>
                </div>
              ))}
            </div>
          </div>
          <div className="relative rounded-[2rem] bg-gradient-to-br from-cream-200 to-brand-100 p-6 sm:p-10">
            <div className="card p-5">
              <div className="flex items-center justify-between">
                <p className="font-display font-semibold text-ink">Ranking · Soja</p>
                <span className="pill">MAPE</span>
              </div>
              <ul className="mt-4 space-y-3">
                {ranking.map((m, i) => (
                  <li key={m.model}>
                    <div className="mb-1 flex justify-between text-sm">
                      <span className="font-medium text-ink">{i + 1}. {MODELS.find((x) => x.id === m.model)?.name}</span>
                      <span className="text-ink-muted">{num(m.mape, 1)}%</span>
                    </div>
                    <div className="h-2 rounded-full bg-cream-200">
                      <div className="h-2 rounded-full bg-brand-800" style={{ width: `${(best.mape / m.mape) * 100}%` }} />
                    </div>
                  </li>
                ))}
              </ul>
              <Link to="/modelos" className="btn-primary mt-5 w-full">Comparar todos os modelos</Link>
            </div>
            <div className="absolute -bottom-5 -left-3 hidden rounded-2xl border border-cream-300 bg-white px-4 py-3 shadow-lift sm:block">
              <p className="text-xs text-ink-muted">Acerto direcional</p>
              <p className="font-display text-xl font-semibold text-brand-800">{best.directional}%</p>
            </div>
          </div>
        </div>
      </Container>

      <Container className="py-16 sm:py-20">
        <SectionHeading eyebrow="Horizontes" title="Escolha até onde quer enxergar" description="Previsões do modelo ensemble para cada horizonte de planejamento." />
        <div className="mt-12 grid gap-5 lg:grid-cols-3">
          {HORIZON_PLANS.map((p) => {
            const soja = snapshot('soja', p.h);
            const milho = snapshot('milho', p.h);
            return (
              <div
                key={p.h}
                className={clsx(
                  'relative flex flex-col rounded-2xl border p-7 text-center',
                  p.highlight ? 'border-brand-800 bg-brand-800 text-cream-50 shadow-lift lg:-my-3' : 'border-cream-300 bg-white shadow-soft',
                )}
              >
                {p.highlight && <Zap className="absolute right-5 top-5 h-6 w-6 fill-cream-300 text-cream-300" />}
                <p className={clsx('font-display font-medium', p.highlight ? 'text-cream-200' : 'text-ink')}>{p.title}</p>
                <p className={clsx('mt-3 font-display text-5xl font-semibold', p.highlight ? 'text-cream-50' : 'text-ink')}>{p.h}</p>
                <p className={clsx('text-sm', p.highlight ? 'text-cream-200/70' : 'text-ink-muted')}>meses à frente</p>
                <p className={clsx('mt-5 text-sm', p.highlight ? 'text-cream-200/85' : 'text-ink-muted')}>{p.text}</p>
                <dl className={clsx('mt-6 space-y-2 border-t pt-5 text-sm', p.highlight ? 'border-cream-200/15' : 'border-cream-300')}>
                  {[{ c: 'soja' as const, s: soja }, { c: 'milho' as const, s: milho }].map(({ c, s }) => (
                    <div key={c} className="flex items-center justify-between gap-2">
                      <dt className="flex items-center gap-1.5"><CommodityIcon c={c} className="h-4 w-4" /> {COMMODITIES[c].name}</dt>
                      <dd className="flex items-center gap-2 font-semibold">{brl(s.end.mean)} <Trend value={s.change} onDark={p.highlight} /></dd>
                    </div>
                  ))}
                </dl>
                <Link to={`/previsoes?h=${p.h}`} className={clsx('mt-7', p.highlight ? 'btn-cream' : 'btn-primary')}>
                  Ver previsão de {p.h} meses
                </Link>
              </div>
            );
          })}
        </div>
      </Container>

      <Container className="py-16">
        <div className="relative overflow-hidden rounded-[2rem] bg-gradient-to-br from-cream-200 to-cream-100 p-8 text-center sm:p-14">
          <div className="pointer-events-none absolute -right-20 -top-20 h-64 w-64 rounded-full bg-brand-200/60 blur-3xl" />
          <h2 className="section-title relative">Pronto para antecipar o mercado?</h2>
          <p className="relative mx-auto mt-4 max-w-xl text-ink-muted">Explore as previsões de soja e milho e descubra o que move os preços no Brasil.</p>
          <div className="relative mt-8 flex flex-wrap justify-center gap-3">
            <Link to="/previsoes" className="btn-primary px-6 py-3 text-base">Explorar previsões <ArrowRight className="h-5 w-5" /></Link>
            <Link to="/regioes" className="btn-ghost px-6 py-3 text-base"><Target className="h-4 w-4" /> Ver por estado</Link>
          </div>
          <p className="relative mt-6 flex items-center justify-center gap-1.5 text-xs text-ink-muted"><CloudRain className="h-3.5 w-3.5" /> Dados de clima, câmbio e mercado internacional</p>
        </div>
      </Container>
    </div>
  );
}
