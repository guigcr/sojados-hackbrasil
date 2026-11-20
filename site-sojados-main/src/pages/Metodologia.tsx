import { BrainCircuit, CheckCircle2, Database, FlaskConical, ShieldCheck, Target, Wand2 } from 'lucide-react';
import { Container } from '../components/Layout';
import { PageHeader } from '../components/ui';

const STEPS = [
  { icon: Database, title: 'Coleta', text: 'Séries de preços, câmbio, cotações internacionais, clima, safra e exportações.' },
  { icon: Wand2, title: 'Tratamento', text: 'Limpeza, deflacionamento (IPCA), testes de estacionariedade (ADF/KPSS) e engenharia de features.' },
  { icon: FlaskConical, title: 'Modelagem', text: 'Estimação de ARIMA, SARIMAX e VAR; treino de Random Forest, XGBoost e LSTM.' },
  { icon: CheckCircle2, title: 'Validação', text: 'Validação walk-forward com janela expansível; métricas MAPE, RMSE, MAE e acerto direcional.' },
  { icon: BrainCircuit, title: 'Ensemble', text: 'Combinação ponderada pelos erros recentes, com intervalos de confiança via bootstrap.' },
  { icon: Target, title: 'Previsão', text: 'Projeções de 3 a 12 meses publicadas no painel e via API.' },
];

const SOURCES = [
  { name: 'CEPEA/ESALQ-USP', desc: 'Indicadores de preço de soja (Paranaguá) e milho (Campinas)' },
  { name: 'B3', desc: 'Contratos futuros de soja (SJC) e milho (CCM)' },
  { name: 'CME Group (CBOT)', desc: 'Cotações internacionais de soja e milho' },
  { name: 'CONAB', desc: 'Estimativas de safra, área plantada e estoques' },
  { name: 'Banco Central', desc: 'Câmbio USD/BRL, Selic e IPCA' },
  { name: 'INMET', desc: 'Precipitação e temperatura nas regiões produtoras' },
  { name: 'Comex Stat', desc: 'Volume e destino das exportações' },
  { name: 'USDA (WASDE)', desc: 'Oferta e demanda mundial' },
];

const STACK = ['Python', 'pandas', 'statsmodels', 'scikit-learn', 'XGBoost', 'TensorFlow / Keras', 'FastAPI', 'React', 'Recharts'];

export default function Metodologia() {
  return (
    <Container>
      <PageHeader
        eyebrow="Metodologia"
        title={<>Como as <span className="text-brand-700">previsões</span> são construídas</>}
        description="Um pipeline reprodutível que une a interpretabilidade da econometria ao poder preditivo do machine learning."
      />

      <ol className="relative grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {STEPS.map((s, i) => (
          <li key={s.title} className="card-soft card-pad">
            <div className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-800 text-cream-100">
                <s.icon className="h-5 w-5" />
              </span>
              <div>
                <p className="text-xs font-semibold text-brand-600">Etapa {i + 1}</p>
                <h3 className="font-semibold text-ink">{s.title}</h3>
              </div>
            </div>
            <p className="mt-3 text-sm text-ink-muted">{s.text}</p>
          </li>
        ))}
      </ol>

      <div className="mt-10 grid gap-6 lg:grid-cols-2">
        <div className="card card-pad">
          <h2 className="text-lg font-semibold text-ink">Fontes de dados</h2>
          <ul className="mt-4 divide-y divide-cream-200">
            {SOURCES.map((s) => (
              <li key={s.name} className="flex flex-col py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-4">
                <span className="font-medium text-ink">{s.name}</span>
                <span className="text-sm text-ink-muted sm:text-right">{s.desc}</span>
              </li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col gap-6">
          <div className="card card-pad">
            <h2 className="text-lg font-semibold text-ink">Tecnologias</h2>
            <div className="mt-4 flex flex-wrap gap-2">
              {STACK.map((t) => (
                <span key={t} className="rounded-lg border border-cream-300 bg-cream-50 px-3 py-1.5 text-sm text-ink">{t}</span>
              ))}
            </div>
          </div>
          <div className="card card-pad">
            <h2 className="text-lg font-semibold text-ink">Métricas de avaliação</h2>
            <dl className="mt-4 space-y-3 text-sm">
              <div><dt className="font-semibold text-brand-700">MAPE</dt><dd className="text-ink-muted">Erro percentual absoluto médio — fácil de comparar entre commodities.</dd></div>
              <div><dt className="font-semibold text-brand-700">RMSE / MAE</dt><dd className="text-ink-muted">Erro em R$/saca; o RMSE penaliza mais os erros grandes.</dd></div>
              <div><dt className="font-semibold text-brand-700">Acerto direcional</dt><dd className="text-ink-muted">% de meses em que o modelo acertou se o preço subiria ou cairia.</dd></div>
            </dl>
          </div>
          <div className="flex gap-3 rounded-2xl border border-cream-400 bg-cream-200 p-4 text-sm text-ink">
            <ShieldCheck className="h-5 w-5 shrink-0 text-brand-700" />
            Projeto acadêmico desenvolvido para hackathon. As previsões são estimativas estatísticas e não constituem recomendação de compra ou venda.
          </div>
        </div>
      </div>
    </Container>
  );
}
