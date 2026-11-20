import { useMemo, useState } from 'react';
import { MapPin } from 'lucide-react';
import clsx from 'clsx';
import { COMMODITIES, TILE_POSITIONS } from '../data/mock';
import type { Commodity, StateData } from '../data/types';
import { api } from '../services/api';
import { useAsync } from '../hooks/useAsync';
import { Container } from '../components/Layout';
import { CommodityToggle, PageHeader, Skeleton, Trend } from '../components/ui';
import { brl, num } from '../utils/format';

function tileColor(value: number, max: number) {
  if (value <= 0) return '#F6F3E6';
  const t = Math.sqrt(value / max);
  const from = [226, 219, 186];
  const to = [6, 64, 43];
  const c = from.map((f, i) => Math.round(f + (to[i] - f) * t));
  return `rgb(${c[0]}, ${c[1]}, ${c[2]})`;
}

export default function Regioes() {
  const [commodity, setCommodity] = useState<Commodity>('soja');
  const [selected, setSelected] = useState('MT');
  const states = useAsync(() => api.states(), []);

  const ranking = useMemo(
    () => (states.data ?? []).filter((s) => s.production[commodity] > 0.1).sort((a, b) => b.production[commodity] - a.production[commodity]),
    [states.data, commodity],
  );
  const total = useMemo(() => (states.data ?? []).reduce((acc, s) => acc + s.production[commodity], 0), [states.data, commodity]);
  const max = ranking[0]?.production[commodity] ?? 1;
  const current: StateData | undefined = states.data?.find((s) => s.uf === selected);

  return (
    <Container>
      <PageHeader
        eyebrow="Visão regional"
        title={<>Onde se produz <span className="text-brand-700">{COMMODITIES[commodity].name.toLowerCase()}</span></>}
        description="Produção estimada por estado (milhões de toneladas), preço local e variação esperada para os próximos 6 meses. Clique em um estado."
      >
        <CommodityToggle value={commodity} onChange={setCommodity} />
      </PageHeader>

      <div className="grid gap-6 lg:grid-cols-[1.2fr_1fr]">
        <div className="card card-pad">
          {states.loading ? (
            <Skeleton className="aspect-square" />
          ) : (
            <>
              <div className="mx-auto grid max-w-md grid-cols-6 gap-1.5 sm:gap-2" role="list" aria-label="Mapa de estados">
                {states.data?.map((s) => {
                  const pos = TILE_POSITIONS[s.uf];
                  const value = s.production[commodity];
                  return (
                    <button
                      key={s.uf}
                      role="listitem"
                      onClick={() => setSelected(s.uf)}
                      title={`${s.name}: ${num(value, 1)} mi t`}
                      style={{ gridColumnStart: pos[0] + 1, gridRowStart: pos[1] + 1, background: tileColor(value, max) }}
                      className={clsx(
                        'aspect-square rounded-lg border text-xs font-bold transition hover:scale-105 sm:text-sm',
                        Math.sqrt(value / max) > 0.45 ? 'text-cream-50' : 'text-ink/70',
                        selected === s.uf ? 'border-ink ring-2 ring-brand-400 ring-offset-2 ring-offset-white' : 'border-cream-300/80',
                      )}
                    >
                      {s.uf}
                    </button>
                  );
                })}
              </div>
              <div className="mx-auto mt-6 flex max-w-md items-center gap-3 text-xs text-ink-muted">
                <span>Menor</span>
                <div className="h-2 flex-1 rounded-full bg-gradient-to-r from-cream-300 to-brand-800" />
                <span>Maior produção</span>
              </div>
            </>
          )}
        </div>

        <div className="flex flex-col gap-6">
          {current && (
            <div className="card-pad relative overflow-hidden rounded-2xl bg-brand-800 text-cream-50 shadow-lift">
              <div className="pointer-events-none absolute -right-10 -top-10 h-40 w-40 rounded-full bg-brand-500/40 blur-3xl" />
              <p className="label flex items-center gap-1.5 text-cream-200/70"><MapPin className="h-3.5 w-3.5" /> {current.region}</p>
              <h2 className="mt-1 text-2xl font-semibold text-cream-50">{current.name} <span className="text-cream-200/60">({current.uf})</span></h2>
              <p className="text-sm text-cream-200/70">Praça de referência: {current.hub}</p>
              {current.production[commodity] > 0.1 ? (
                <dl className="mt-5 grid grid-cols-2 gap-3">
                  <div className="rounded-xl border border-cream-200/10 bg-brand-900/50 p-3">
                    <dt className="label text-cream-200/70">Produção</dt>
                    <dd className="mt-1 text-lg font-semibold text-cream-50">{num(current.production[commodity], 1)} mi t</dd>
                    <dd className="text-xs text-cream-200/60">{num((current.production[commodity] / total) * 100, 1)}% do Brasil</dd>
                  </div>
                  <div className="rounded-xl border border-cream-200/10 bg-brand-900/50 p-3">
                    <dt className="label text-cream-200/70">Preço local</dt>
                    <dd className="mt-1 text-lg font-semibold text-cream-50">{brl(current.localPrice[commodity])}</dd>
                    <dd className="text-xs text-cream-200/60">por saca 60 kg</dd>
                  </div>
                  <div className="col-span-2 flex items-center justify-between rounded-xl border border-cream-200/10 bg-brand-900/50 p-3">
                    <dt className="label text-cream-200/70">Previsão 6 meses</dt>
                    <dd><Trend value={current.expectedChange[commodity]} onDark /></dd>
                  </div>
                </dl>
              ) : (
                <p className="mt-5 rounded-xl bg-cream-200/10 p-4 text-sm text-cream-200/80">
                  Produção pouco relevante de {commodity} neste estado.
                </p>
              )}
            </div>
          )}

          <div className="card card-pad">
            <h2 className="text-lg font-semibold text-ink">Ranking de produção</h2>
            <ol className="mt-4 space-y-3">
              {ranking.slice(0, 8).map((s, i) => (
                <li key={s.uf}>
                  <button onClick={() => setSelected(s.uf)} className="w-full text-left">
                    <div className="mb-1 flex items-center justify-between text-sm">
                      <span className={clsx('font-medium', selected === s.uf ? 'text-brand-600' : 'text-ink')}>
                        {i + 1}. {s.name}
                      </span>
                      <span className="text-ink-muted">{num(s.production[commodity], 1)} mi t</span>
                    </div>
                    <div className="h-2 rounded-full bg-cream-200">
                      <div className="h-2 rounded-full bg-brand-800" style={{ width: `${(s.production[commodity] / max) * 100}%` }} />
                    </div>
                  </button>
                </li>
              ))}
            </ol>
          </div>
        </div>
      </div>
    </Container>
  );
}
