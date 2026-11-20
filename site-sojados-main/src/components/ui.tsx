import type { ReactNode } from 'react';
import clsx from 'clsx';
import { Bean, Minus, TrendingDown, TrendingUp, Wheat } from 'lucide-react';
import type { Commodity } from '../data/types';
import { num, pct } from '../utils/format';

export function PageHeader({ eyebrow, title, description, children }: {
  eyebrow?: string;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-col gap-5 pt-10 sm:pt-14 lg:flex-row lg:items-end lg:justify-between">
      <div className="max-w-2xl">
        {eyebrow && <span className="pill mb-4">{eyebrow}</span>}
        <h1 className="font-display text-3xl font-semibold tracking-tight text-ink sm:text-5xl">{title}</h1>
        {description && <p className="mt-4 text-base text-ink-muted sm:text-lg">{description}</p>}
      </div>
      {children && <div className="flex flex-wrap items-center gap-3">{children}</div>}
    </div>
  );
}

export function SectionHeading({ eyebrow, title, description, center = true }: {
  eyebrow: string;
  title: ReactNode;
  description?: ReactNode;
  center?: boolean;
}) {
  return (
    <div className={clsx('max-w-2xl', center && 'mx-auto text-center')}>
      <span className="pill">{eyebrow}</span>
      <h2 className="section-title mt-4">{title}</h2>
      {description && <p className="mt-4 text-base text-ink-muted sm:text-lg">{description}</p>}
    </div>
  );
}

export function Segmented<T extends string | number>({ options, value, onChange, ariaLabel }: {
  options: { value: T; label: ReactNode }[];
  value: T;
  onChange: (v: T) => void;
  ariaLabel: string;
}) {
  return (
    <div role="radiogroup" aria-label={ariaLabel} className="inline-flex rounded-xl border border-cream-300 bg-cream-100 p-1">
      {options.map((o) => (
        <button
          key={String(o.value)}
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={clsx(
            'flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition sm:px-4',
            value === o.value ? 'bg-white text-brand-800 shadow-soft' : 'text-ink-muted hover:text-brand-800',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function CommodityIcon({ c, className }: { c: Commodity; className?: string }) {
  const Icon = c === 'soja' ? Bean : Wheat;
  return <Icon className={className} aria-hidden />;
}

export function CommodityToggle({ value, onChange }: { value: Commodity; onChange: (c: Commodity) => void }) {
  return (
    <Segmented
      ariaLabel="Commodity"
      value={value}
      onChange={onChange}
      options={[
        { value: 'soja', label: <><CommodityIcon c="soja" className="h-4 w-4" /> Soja</> },
        { value: 'milho', label: <><CommodityIcon c="milho" className="h-4 w-4" /> Milho</> },
      ]}
    />
  );
}

export function Trend({ value, className, onDark = false }: { value: number; className?: string; onDark?: boolean }) {
  const Icon = value > 0.3 ? TrendingUp : value < -0.3 ? TrendingDown : Minus;
  const color = onDark
    ? value > 0.3 ? 'text-emerald-200 bg-emerald-300/15' : value < -0.3 ? 'text-rose-200 bg-rose-300/15' : 'text-cream-200 bg-cream-200/10'
    : value > 0.3 ? 'text-emerald-700 bg-emerald-100' : value < -0.3 ? 'text-rose-700 bg-rose-100' : 'text-ink-muted bg-cream-200';
  return (
    <span className={clsx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold', color, className)}>
      <Icon className="h-3.5 w-3.5" />
      {pct(value)}
    </span>
  );
}

export function StatCard({ label, value, hint, icon, dark = false }: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  dark?: boolean;
}) {
  return (
    <div className={clsx('card-pad rounded-2xl border', dark ? 'border-brand-800 bg-brand-800 text-cream-50 shadow-lift' : 'card')}>
      <div className="flex items-start justify-between gap-3">
        <p className={clsx('label', dark && 'text-cream-200/70')}>{label}</p>
        {icon && (
          <span className={clsx('rounded-lg border p-2', dark ? 'border-cream-200/15 bg-cream-200/10 text-cream-200' : 'border-cream-300 bg-cream-50 text-brand-700')}>
            {icon}
          </span>
        )}
      </div>
      <div className={clsx('mt-3 font-display text-2xl font-semibold sm:text-[1.7rem]', dark ? 'text-cream-50' : 'text-ink')}>{value}</div>
      {hint && <div className={clsx('mt-2 text-sm', dark ? 'text-cream-200/75' : 'text-ink-muted')}>{hint}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx('animate-pulse rounded-xl bg-cream-200/70', className)} />;
}

export function ChartTooltip({ active, payload, label, unit = 'R$' }: {
  active?: boolean;
  payload?: { name?: string; value?: number | number[]; color?: string; dataKey?: string }[];
  label?: string;
  unit?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-xl border border-cream-300 bg-white px-3 py-2 text-xs shadow-soft">
      <p className="mb-1 font-semibold text-ink">{label}</p>
      {payload
        .filter((p) => p.value !== undefined && p.value !== null)
        .map((p) => (
          <p key={String(p.dataKey)} className="flex items-center gap-2 text-ink-muted">
            <span className="h-2 w-2 rounded-full" style={{ background: p.color }} />
            <span>{p.name}:</span>
            <span className="font-semibold text-ink">
              {Array.isArray(p.value) ? `${unit} ${num(p.value[0])} – ${num(p.value[1])}` : `${unit} ${num(p.value as number)}`}
            </span>
          </p>
        ))}
    </div>
  );
}

export function Badge({ children, tone = 'green' }: { children: ReactNode; tone?: 'green' | 'olive' | 'dark' }) {
  const t = {
    green: 'border-brand-200 bg-brand-50 text-brand-700',
    olive: 'border-cream-400 bg-cream-100 text-[#6b5f2e]',
    dark: 'border-brand-800 bg-brand-800 text-cream-100',
  }[tone];
  return <span className={clsx('inline-flex items-center whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium', t)}>{children}</span>;
}

export function ChartLegend({ items }: { items: { label: string; color: string; dashed?: boolean; area?: boolean }[] }) {
  return (
    <div className="mt-3 flex flex-wrap items-center justify-center gap-x-4 gap-y-1.5 text-xs text-ink-muted">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          {i.area ? (
            <span className="h-2.5 w-4 rounded-sm" style={{ background: i.color }} />
          ) : (
            <span className="w-4 border-t-2" style={{ borderColor: i.color, borderStyle: i.dashed ? 'dashed' : 'solid' }} />
          )}
          {i.label}
        </span>
      ))}
    </div>
  );
}
