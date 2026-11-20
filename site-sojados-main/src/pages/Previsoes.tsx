import { useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, CalendarRange, Download, Gauge, Info, Target } from 'lucide-react';
import clsx from 'clsx';
import { COMMODITIES, MODELS } from '../data/mock';
import type { Commodity, ModelId } from '../data/types';
import { api } from '../services/api';
import { useAsync } from '../hooks/useAsync';
import { Container } from '../components/Layout';
import { Badge, ChartLegend, ChartTooltip, CommodityToggle, PageHeader, Segmented, Skeleton, StatCard, Trend } from '../components/ui';
import { brl, downloadCsv, num, familyTone, tooltipStyle } from '../utils/format';

const HORIZONS = [3, 6, 12] as const;

export default function Previsoes() {
  const [params, setParams] = useSearchParams();
  const commodity = (params.get('c') === 'milho' ? 'milho' : 'soja') as Commodity;
  const setCommodity = (c: Commodity) => setParams((p) => { p.set('c', c); return p; }, { replace: true });

  const [model, setModel] = useState<ModelId>('ensemble');
  const [horizon, setHorizon] = useState<number>(() => {
    const h = Number(params.get('h'));
    return (HORIZONS as readonly number[]).includes(h) ? h : 6;
  });
  const [showBand, setShowBand] = useState(true);

  const history = useAsync(() => api.history(commodity), [commodity]);
  const forecast = useAsync(() => api.forecast(commodity, model, horizon), [commodity, model, horizon]);
  const features = useAsync(() => api.features(commodity), [commodity]);
  const metrics = useAsync(() => api.metrics(commodity), [commodity]);

  const info = COMMODITIES[commodity];
  const modelInfo = MODELS.find((m) => m.id === model)!;
  const modelMetrics = metrics.data?.find((m) => m.model === model);

  const chartData = useMemo(() => {
    if (!history.data || !forecast.data) return [];
    const hist = history.data.slice(-24);
    return [
      ...hist.map((p, i) => ({
        label: p.label,
        real: p.price,
        ...(i === hist.length - 1 ? { previsao: p.price, banda: [p.price, p.price] } : {}),
      })),
      ...forecast.data.map((f) => ({ label: f.label, previsao: f.mean, banda: [f.lower, f.upper] })),
    ] as { label: string; real?: number; previsao?: number; banda?: number[] }[];
  }, [history.data, forecast.data]);

  const last = history.data?.[history.data.length - 1];
  const end = forecast.data?.[forecast.data.length - 1];
  const change = last && end ? ((end.mean - last.price) / last.price) * 100 : 0;
  const signal = change > 1.5 ? 'Alta' : change < -1.5 ? 'Baixa' : 'Estável';
  const loading = history.loading || forecast.loading;

  const exportCsv = () => {
    if (!forecast.data) return;
    downloadCsv(
      `previsao_${commodity}_${model}_${horizon}m.csv`,
      forecast.data.map((f) => ({
        mes: f.label,
        previsao: num(f.mean),
        limite_inferior_95: num(f.lower),
        limite_superior_95: num(f.upper),
      })),
    );
  };

  return (
    <Container>
      <PageHeader
        eyebrow="Painel de previsões"
        title={<>Previsão de preços · <span className="text-brand-700">{info.name}</span></>}
        description={`${info.market} · contrato de referência ${info.contract} · ${info.unit}`}
      >
        <CommodityToggle value={commodity} onChange={setCommodity} />
      </PageHeader>

      <div className="card card-pad mb-6 grid gap-5 lg:grid-cols-[1fr_auto]">
        <div>
          <p className="label mb-2">Modelo</p>
          <div className="flex flex-wrap gap-2">
            {MODELS.map((m) => (
              <button key={m.id} onClick={() => setModel(m.id)} className={model === m.id ? 'chip-on' : 'chip-off'} aria-pressed={model === m.id}>
                {m.short}
                {m.id === 'ensemble' && <span className={clsx('rounded px-1 text-[10px]', model === m.id ? 'bg-cream-200/20' : 'bg-brand-100 text-brand-700')}>recomendado</span>}
              </button>
            ))}
          </div>
        </div>
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <p className="label mb-2">Horizonte</p>
            <Segmented ariaLabel="Horizonte" value={horizon} onChange={setHorizon} options={HORIZONS.map((h) => ({ value: h, label: `${h} meses` }))} />
          </div>
          <label className="flex cursor-pointer items-center gap-2 pb-2 text-sm text-ink-muted">
            <input type="checkbox" checked={showBand} onChange={(e) => setShowBand(e.target.checked)} className="h-4 w-4 accent-[#06402B]" />
            Intervalo 95%
          </label>
        </div>
      </div>

      <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {loading || !last || !end ? (
          Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-32" />)
        ) : (
          <>
            <StatCard label="Preço atual" value={brl(last.price)} hint={`Último fechamento · ${last.label}`} icon={<Activity className="h-4 w-4" />} />
            <StatCard label={`Previsão · ${end.label}`} value={brl(end.mean)} hint={<Trend value={change} />} icon={<Target className="h-4 w-4" />} dark />
            <StatCard label="Intervalo de confiança 95%" value={<span className="text-xl">{brl(end.lower)} – {brl(end.upper)}</span>} hint={`Amplitude de ${brl(end.upper - end.lower)}`} icon={<CalendarRange className="h-4 w-4" />} />
            <StatCard
              label="Sinal de tendência"
              value={<span className={clsx(signal === 'Alta' ? 'text-emerald-700' : signal === 'Baixa' ? 'text-rose-700' : 'text-ink')}>{signal}</span>}
              hint={modelMetrics ? `Acerto direcional: ${modelMetrics.directional}%` : undefined}
              icon={<Gauge className="h-4 w-4" />}
            />
          </>
        )}
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="card card-pad xl:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-ink">Histórico e previsão</h2>
              <p className="text-sm text-ink-muted">Últimos 24 meses + {horizon} meses à frente · {modelInfo.name}</p>
            </div>
            <button onClick={exportCsv} className="btn-ghost py-2" disabled={!forecast.data}>
              <Download className="h-4 w-4" /> Exportar CSV
            </button>
          </div>
          <div className="h-[320px] sm:h-[400px]">
            {loading ? (
              <Skeleton className="h-full" />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                  <defs>
                    <linearGradient id="bandFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#56906b" stopOpacity={0.35} />
                      <stop offset="100%" stopColor="#86b294" stopOpacity={0.12} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="label" tickLine={false} axisLine={false} interval="preserveStartEnd" minTickGap={24} />
                  <YAxis tickLine={false} axisLine={false} domain={['auto', 'auto']} tickFormatter={(v: number) => num(v, 0)} width={52} />
                  <Tooltip content={<ChartTooltip />} />
                  {last && <ReferenceLine x={last.label} stroke="#BFB37E" strokeDasharray="4 4" label={{ value: 'hoje', fill: '#56655c', fontSize: 11, position: 'insideTopRight' }} />}
                  {showBand && <Area dataKey="banda" name="Intervalo 95%" stroke="none" fill="url(#bandFill)" isAnimationActive={false} />}
                  <Line dataKey="real" name="Preço observado" stroke="#06402B" strokeWidth={2.5} dot={false} />
                  <Line dataKey="previsao" name="Previsão" stroke="#1f8a5b" strokeWidth={2.5} strokeDasharray="6 4" dot={{ r: 3, fill: '#1f8a5b' }} />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </div>
          <ChartLegend
            items={[
              { label: 'Preço observado', color: '#06402B' },
              { label: 'Previsão', color: '#1f8a5b', dashed: true },
              ...(showBand ? [{ label: 'Intervalo 95%', color: 'rgba(86,144,107,0.35)', area: true }] : []),
            ]}
          />
        </div>

        <div className="card card-pad">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-ink">{modelInfo.name}</h2>
            <Badge tone={familyTone(modelInfo.family)}>{modelInfo.family}</Badge>
          </div>
          <p className="mt-2 text-sm text-ink-muted">{modelInfo.description}</p>
          {modelMetrics && (
            <dl className="mt-5 grid grid-cols-2 gap-3">
              {[
                { k: 'MAPE', v: `${num(modelMetrics.mape, 1)}%` },
                { k: 'RMSE', v: brl(modelMetrics.rmse) },
                { k: 'MAE', v: brl(modelMetrics.mae) },
                { k: 'R²', v: num(modelMetrics.r2) },
              ].map((m) => (
                <div key={m.k} className="tile">
                  <dt className="label">{m.k}</dt>
                  <dd className="mt-1 text-lg font-semibold text-ink">{m.v}</dd>
                </div>
              ))}
            </dl>
          )}
          <ul className="mt-5 space-y-2">
            {modelInfo.strengths.map((s) => (
              <li key={s} className="flex items-center gap-2 text-sm text-ink-muted">
                <span className="h-1.5 w-1.5 rounded-full bg-brand-600" /> {s}
              </li>
            ))}
          </ul>
          <p className="mt-5 flex gap-2 rounded-xl bg-cream-100 p-3 text-xs text-ink-muted">
            <Info className="h-4 w-4 shrink-0" /> Métricas calculadas em validação walk-forward nos últimos 24 meses.
          </p>
        </div>
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <div className="card card-pad">
          <h2 className="text-lg font-semibold text-ink">Fatores que mais influenciam</h2>
          <p className="text-sm text-ink-muted">Importância relativa das variáveis (SHAP) para {info.name.toLowerCase()}</p>
          <div className="mt-4 h-[300px]">
            {features.data ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={features.data} layout="vertical" margin={{ top: 0, right: 16, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="barGrad" x1="0" y1="0" x2="1" y2="0">
                      <stop offset="0%" stopColor="#06402B" />
                      <stop offset="100%" stopColor="#56906b" />
                    </linearGradient>
                  </defs>
                  <CartesianGrid horizontal={false} />
                  <XAxis type="number" tickFormatter={(v: number) => `${Math.round(v * 100)}%`} tickLine={false} axisLine={false} />
                  <YAxis type="category" dataKey="feature" width={150} tickLine={false} axisLine={false} />
                  <Tooltip
                    cursor={{ fill: 'rgba(6,64,43,0.04)' }}
                    contentStyle={tooltipStyle}
                    formatter={(v: number) => [`${Math.round(v * 100)}%`, 'Importância']}
                  />
                  <Bar dataKey="importance" fill="url(#barGrad)" radius={[0, 6, 6, 0]} barSize={18} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Skeleton className="h-full" />
            )}
          </div>
        </div>

        <div className="card card-pad">
          <h2 className="text-lg font-semibold text-ink">Tabela de previsões</h2>
          <p className="text-sm text-ink-muted">{info.unit}</p>
          <div className="mt-4 max-h-[300px] overflow-auto rounded-xl border border-cream-300">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-cream-100 text-left text-xs uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-4 py-3">Mês</th>
                  <th className="px-4 py-3 text-right">Previsão</th>
                  <th className="hidden px-4 py-3 text-right sm:table-cell">Mín. 95%</th>
                  <th className="hidden px-4 py-3 text-right sm:table-cell">Máx. 95%</th>
                  <th className="px-4 py-3 text-right">Var.</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-cream-200">
                {forecast.data?.map((f) => (
                  <tr key={f.date} className="hover:bg-cream-50">
                    <td className="px-4 py-2.5 font-medium text-ink">{f.label}</td>
                    <td className="px-4 py-2.5 text-right text-brand-700">{brl(f.mean)}</td>
                    <td className="hidden px-4 py-2.5 text-right text-ink-muted sm:table-cell">{brl(f.lower)}</td>
                    <td className="hidden px-4 py-2.5 text-right text-ink-muted sm:table-cell">{brl(f.upper)}</td>
                    <td className="px-4 py-2.5 text-right">{last && <Trend value={((f.mean - last.price) / last.price) * 100} />}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </Container>
  );
}
