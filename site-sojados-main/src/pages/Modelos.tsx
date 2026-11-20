import { useState } from 'react';
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Trophy } from 'lucide-react';
import clsx from 'clsx';
import { MODELS, MODEL_COLORS } from '../data/mock';
import type { Commodity, ModelId } from '../data/types';
import { api } from '../services/api';
import { useAsync } from '../hooks/useAsync';
import { Container } from '../components/Layout';
import { Badge, ChartLegend, ChartTooltip, CommodityToggle, PageHeader, Skeleton } from '../components/ui';
import { brl, num, familyTone, tooltipStyle } from '../utils/format';

const modelName = (id: string) => MODELS.find((m) => m.id === id)?.short ?? id;

export default function Modelos() {
  const [commodity, setCommodity] = useState<Commodity>('soja');
  const [visible, setVisible] = useState<ModelId[]>(['ensemble', 'sarimax', 'xgboost']);
  const metrics = useAsync(() => api.metrics(commodity), [commodity]);
  const backtest = useAsync(() => api.backtest(commodity), [commodity]);

  const toggle = (id: ModelId) =>
    setVisible((v) => (v.includes(id) ? v.filter((x) => x !== id) : [...v, id]));

  const best = metrics.data?.[0];

  return (
    <Container>
      <PageHeader
        eyebrow="Comparação de modelos"
        title={<>Qual modelo <span className="text-brand-700">acerta mais?</span></>}
        description="Desempenho fora da amostra (validação walk-forward) de cada abordagem econométrica e de machine learning."
      >
        <CommodityToggle value={commodity} onChange={setCommodity} />
      </PageHeader>

      {best && (
        <div className="mb-6 flex flex-col gap-4 overflow-hidden rounded-2xl bg-brand-800 p-5 text-cream-50 shadow-lift sm:flex-row sm:items-center sm:p-6">
          <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-cream-200">
            <Trophy className="h-6 w-6 text-brand-800" />
          </span>
          <div className="flex-1">
            <p className="text-sm text-cream-200/70">Melhor desempenho para {commodity}</p>
            <p className="font-display text-xl font-semibold text-cream-50">
              {MODELS.find((m) => m.id === best.model)?.name} · MAPE de {num(best.mape, 1)}%
            </p>
          </div>
          <p className="text-sm text-cream-200/85">
            Acerta a direção do preço em <span className="font-semibold text-cream-50">{best.directional}%</span> dos meses
          </p>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-5">
        <div className="card card-pad xl:col-span-3">
          <h2 className="text-lg font-semibold text-ink">Métricas de erro</h2>
          <p className="text-sm text-ink-muted">Quanto menor o MAPE/RMSE/MAE, melhor. R² e acerto direcional: quanto maior, melhor.</p>
          <div className="mt-4 overflow-x-auto rounded-xl border border-cream-300">
            <table className="w-full min-w-[560px] text-sm">
              <thead className="bg-cream-100 text-left text-xs uppercase tracking-wider text-ink-muted">
                <tr>
                  <th className="px-4 py-3">#</th>
                  <th className="px-4 py-3">Modelo</th>
                  <th className="px-4 py-3 text-right">MAPE</th>
                  <th className="px-4 py-3 text-right">RMSE</th>
                  <th className="px-4 py-3 text-right">MAE</th>
                  <th className="px-4 py-3 text-right">R²</th>
                  <th className="px-4 py-3 text-right">Direção</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-cream-200">
                {metrics.data?.map((m, i) => {
                  const info = MODELS.find((x) => x.id === m.model)!;
                  return (
                    <tr key={m.model} className={clsx('hover:bg-cream-50', i === 0 && 'bg-brand-50')}>
                      <td className="px-4 py-3 text-ink-muted">{i + 1}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="h-2.5 w-2.5 rounded-full" style={{ background: MODEL_COLORS[m.model] }} />
                          <span className="font-medium text-ink">{info.name}</span>
                          <span className="hidden sm:inline"><Badge tone={familyTone(info.family)}>{info.family}</Badge></span>
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right font-semibold text-ink">{num(m.mape, 1)}%</td>
                      <td className="px-4 py-3 text-right text-ink-muted">{brl(m.rmse)}</td>
                      <td className="px-4 py-3 text-right text-ink-muted">{brl(m.mae)}</td>
                      <td className="px-4 py-3 text-right text-ink-muted">{num(m.r2)}</td>
                      <td className="px-4 py-3 text-right text-ink-muted">{m.directional}%</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {metrics.loading && <Skeleton className="m-4 h-40" />}
          </div>
        </div>

        <div className="card card-pad xl:col-span-2">
          <h2 className="text-lg font-semibold text-ink">MAPE por modelo</h2>
          <p className="text-sm text-ink-muted">Erro percentual absoluto médio</p>
          <div className="mt-4 h-[320px]">
            {metrics.data ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={metrics.data.map((m) => ({ ...m, name: modelName(m.model) }))} margin={{ top: 10, right: 0, left: -20, bottom: 0 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis dataKey="name" tickLine={false} axisLine={false} interval={0} angle={-30} textAnchor="end" height={50} />
                  <YAxis tickLine={false} axisLine={false} tickFormatter={(v: number) => `${v}%`} />
                  <Tooltip
                    cursor={{ fill: 'rgba(6,64,43,0.04)' }}
                    contentStyle={tooltipStyle}
                    formatter={(v: number) => [`${num(v, 1)}%`, 'MAPE']}
                  />
                  <Bar dataKey="mape" radius={[6, 6, 0, 0]}>
                    {metrics.data.map((m) => (
                      <Cell key={m.model} fill={MODEL_COLORS[m.model]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <Skeleton className="h-full" />
            )}
          </div>
        </div>
      </div>

      <div className="card card-pad mt-6">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div>
            <h2 className="text-lg font-semibold text-ink">Backtest · previsto vs. observado</h2>
            <p className="text-sm text-ink-muted">Últimos 12 meses · selecione os modelos para comparar</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {MODELS.map((m) => (
              <button key={m.id} onClick={() => toggle(m.id)} className={visible.includes(m.id) ? 'chip-on' : 'chip-off'} aria-pressed={visible.includes(m.id)}>
                <span className="h-2 w-2 rounded-full" style={{ background: MODEL_COLORS[m.id] }} />
                {m.short}
              </button>
            ))}
          </div>
        </div>
        <div className="mt-4 h-[340px]">
          {backtest.data ? (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={backtest.data} margin={{ top: 10, right: 10, left: -10, bottom: 0 }}>
                <CartesianGrid vertical={false} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={16} />
                <YAxis tickLine={false} axisLine={false} domain={['auto', 'auto']} tickFormatter={(v: number) => num(v, 0)} width={52} />
                <Tooltip content={<ChartTooltip />} />
                <Line dataKey="real" name="Observado" stroke="#06402B" strokeWidth={3} dot={false} />
                {visible.map((id) => (
                  <Line key={id} dataKey={id} name={modelName(id)} stroke={MODEL_COLORS[id]} strokeWidth={2} strokeDasharray="5 3" dot={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <Skeleton className="h-full" />
          )}
        </div>
        <ChartLegend
          items={[
            { label: 'Observado', color: '#06402B' },
            ...visible.map((id) => ({ label: modelName(id), color: MODEL_COLORS[id], dashed: true })),
          ]}
        />
      </div>

      <h2 className="section-title mt-12">Conheça os modelos</h2>
      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {MODELS.map((m) => (
          <div key={m.id} className="card-soft card-pad">
            <div className="flex items-center justify-between gap-2">
              <h3 className="font-semibold text-ink">{m.name}</h3>
              <Badge tone={familyTone(m.family)}>{m.family}</Badge>
            </div>
            <p className="mt-2 text-sm text-ink-muted">{m.description}</p>
            <ul className="mt-3 space-y-1">
              {m.strengths.map((s) => (
                <li key={s} className="text-xs text-ink-muted">· {s}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </Container>
  );
}
