import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import { ArrowRight, ChartLine, Menu, X } from 'lucide-react';
import clsx from 'clsx';
import { USING_MOCK } from '../services/api';

const LINKS = [
  { to: '/', label: 'Início' },
  { to: '/previsoes', label: 'Previsões' },
  { to: '/modelos', label: 'Modelos' },
  { to: '/regioes', label: 'Regiões' },
  { to: '/metodologia', label: 'Metodologia' },
];

export function Logo({ light = false }: { light?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5" aria-label="AgroFuturo - início">
      <span className={clsx('grid h-9 w-9 place-items-center rounded-xl', light ? 'bg-cream-200' : 'bg-brand-800')}>
        <ChartLine className={clsx('h-5 w-5', light ? 'text-brand-800' : 'text-cream-200')} />
      </span>
      <span className={clsx('font-display text-lg font-semibold tracking-tight', light ? 'text-cream-50' : 'text-ink')}>
        Agro<span className={light ? 'text-cream-300' : 'text-brand-600'}>Futuro</span>
      </span>
    </Link>
  );
}

export default function Layout() {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();

  useEffect(() => {
    setOpen(false);
    window.scrollTo({ top: 0 });
  }, [pathname]);

  return (
    <div className="flex min-h-screen flex-col">
      {USING_MOCK && (
        <div className="bg-brand-800 px-4 py-1.5 text-center text-xs text-cream-200">
          Modo demonstração · dados simulados para o protótipo do hackathon
        </div>
      )}

      <header className="sticky top-0 z-40 px-3 pt-3 sm:px-6">
        <nav className="mx-auto max-w-6xl rounded-2xl border border-cream-300/80 bg-white/85 shadow-soft backdrop-blur-xl">
          <div className="flex h-16 items-center justify-between px-4 sm:px-5">
            <Logo />
            <ul className="hidden items-center gap-1 md:flex">
              {LINKS.map((l) => (
                <li key={l.to}>
                  <NavLink
                    to={l.to}
                    end={l.to === '/'}
                    className={({ isActive }) =>
                      clsx(
                        'rounded-lg px-3.5 py-2 text-sm font-medium transition',
                        isActive ? 'text-brand-800 bg-cream-200/70' : 'text-ink/70 hover:text-brand-800',
                      )
                    }
                  >
                    {l.label}
                  </NavLink>
                </li>
              ))}
            </ul>
            <div className="hidden items-center gap-2 md:flex">
              <Link to="/metodologia" className="btn-ghost py-2">Saiba mais</Link>
              <Link to="/previsoes" className="btn-primary py-2">Gerar previsão</Link>
            </div>
            <button
              className="rounded-lg p-2 text-ink hover:bg-cream-100 md:hidden"
              onClick={() => setOpen((o) => !o)}
              aria-label={open ? 'Fechar menu' : 'Abrir menu'}
              aria-expanded={open}
            >
              {open ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
            </button>
          </div>
          {open && (
            <div className="border-t border-cream-300/70 px-3 pb-3 pt-2 md:hidden">
              <ul className="flex flex-col gap-1">
                {LINKS.map((l) => (
                  <li key={l.to}>
                    <NavLink
                      to={l.to}
                      end={l.to === '/'}
                      className={({ isActive }) =>
                        clsx('block rounded-lg px-3 py-3 text-base font-medium', isActive ? 'bg-brand-800 text-cream-50' : 'text-ink hover:bg-cream-100')
                      }
                    >
                      {l.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
              <Link to="/previsoes" className="btn-primary mt-2 w-full">Gerar previsão</Link>
            </div>
          )}
        </nav>
      </header>

      <main className="w-full flex-1">
        <Outlet />
      </main>

      <footer className="mt-20 bg-brand-800 text-cream-200">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 md:grid-cols-[1.5fr_1fr_1fr]">
          <div>
            <Logo light />
            <p className="mt-4 max-w-sm text-sm text-cream-200/75">
              Predição dos futuros de milho e soja em solo brasileiro via modelos econométricos e machine learning.
            </p>
            <Link to="/previsoes" className="btn-cream mt-6">
              Ver previsões <ArrowRight className="h-4 w-4" />
            </Link>
          </div>
          <div>
            <p className="font-display text-sm font-semibold text-cream-50">Plataforma</p>
            <ul className="mt-4 space-y-2 text-sm">
              {LINKS.map((l) => (
                <li key={l.to}><Link to={l.to} className="text-cream-200/75 hover:text-cream-50">{l.label}</Link></li>
              ))}
            </ul>
          </div>
          <div>
            <p className="font-display text-sm font-semibold text-cream-50">Fontes</p>
            <ul className="mt-4 space-y-2 text-sm text-cream-200/75">
              <li>CEPEA/ESALQ-USP</li>
              <li>B3 · CME Group</li>
              <li>CONAB · INMET</li>
              <li>Banco Central · Comex Stat</li>
            </ul>
          </div>
        </div>
        <div className="border-t border-cream-200/10">
          <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-4 py-5 text-xs text-cream-200/60 sm:flex-row sm:px-6">
            <p>© 2026 AgroFuturo · Hackathon</p>
            <p>Não constitui recomendação de investimento.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}

export function Container({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={clsx('mx-auto w-full max-w-6xl px-4 sm:px-6', className)}>{children}</div>;
}
