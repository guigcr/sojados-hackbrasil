# Deploy do Sojados na Vercel

## Configuração do projeto

Importe o repositório `guigcr/site` e use a **raiz do repositório (`./`)** como Root Directory. O aplicativo principal é Astro; a pasta `site-sojados-main` é um protótipo auxiliar importado pelo aplicativo e não deve ser selecionada como raiz.

| Campo | Valor |
| --- | --- |
| Framework Preset | Astro |
| Node.js Version | 22.x |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Start Command | Nenhum; a Vercel executa as funções sob demanda. |

As opções de build estão registradas em `vercel.json`. A versão do Node está em `package.json` e `.nvmrc`. Em um projeto já importado, confira também os valores antigos em Settings → Build and Deployment.

Não é preciso configurar variáveis de ambiente para publicar o MVP. Não defina `STRATEGY_LAB_ENABLED=1` ou caminhos locais do seu Mac na Vercel.

## Por que só publicar dist não resolvia

O Astro gera o HTML e os ativos em `dist/`. As APIs estavam registradas em um plugin do Vite e no processo iniciado por `npm start`. Uma hospedagem estática não executa esse processo nem os middlewares do servidor de desenvolvimento.

A função nativa `api/[...path].js` entrega `/api/*` na Vercel e reutiliza os adaptadores de `server/market-api.mjs`. Ela aguarda o término real da resposta assíncrona. `vercel.json` inclui os arquivos necessários para histórico, previsões de Fiagros, renda fixa e relatório da soja.

Essa configuração preserva o build estático do Astro. Não utiliza um redirecionamento genérico de todas as páginas para `index.html`; cada página tem seu próprio HTML e as APIs retornam JSON ou SSE.

## O que funciona em cada ambiente

| Recurso | Node local | Vercel |
| --- | --- | --- |
| Páginas, gráficos, catálogos e evidências exportadas | Sim | Sim |
| Consultas de cotações, notícias e previsões de Fiagros | Sim, sujeito ao provedor | Sim, sujeito ao provedor |
| Estratégias da soja e relatório arquivado | Sim | Sim |
| Carteiras e capturas do navegador | Armazenamento local por origem | Armazenamento local por origem |
| Backtest de médias móveis incluído no laboratório | Sim | Sim |
| Upload de código Python/C++ em Docker | Opcional, apenas acesso local | Indisponível |
| Pesquisa RAG Python e banco persistente | Opcional, após preparar o serviço | Resposta 503 com explicação |
| Stream persistente Alpaca | Opcional, com credenciais | Evento informando modo de consultas periódicas |

O banco SQLite e os ambientes virtuais não são enviados junto com a função. Para disponibilizar RAG publicamente, será necessário hospedar o serviço Python com banco persistente e integrar seu acesso; essa integração não faz parte deste deploy.

## Verificação após publicar

Substitua o domínio de exemplo pelo endereço retornado pela Vercel:

```bash
curl 'https://SEU-PROJETO.vercel.app/api/health'
curl 'https://SEU-PROJETO.vercel.app/api/fiagro/predictions?symbol=KNCA11&horizon=1d'
curl 'https://SEU-PROJETO.vercel.app/api/fiagro/news?symbol=KNCA11'
```

O health deve responder HTTP 200 e identificar o serviço Sojados. Ele confirma que a função carregou, sem certificar a disponibilidade dos provedores externos. Confira `/soybeans`, `/fiagro-signals` e um download em `/research/soybeans/` no navegador.

Uma notícia indisponível ou uma cotação arquivada precisa aparecer como tal. Ausência de negociação intradiária não deve produzir previsões de minuto fictícias.

## Resolver erros comuns

| Sintoma | O que conferir |
| --- | --- |
| A Vercel detecta Vite/React ou pede outro diretório | Root Directory deve ser `./` e Framework Preset deve ser Astro. |
| `No Output Directory named ... found` | Use `dist` e `npm run build`, sem uma configuração antiga para `build` ou `out`. |
| Build falha por versão do Node | Selecione 22.x e faça novo deploy com o `package-lock.json` atualizado. |
| Página abre, mas `/api/*` retorna 404 ou HTML | Confirme que o deploy contém `api/[...path].js` e `vercel.json` da raiz, não somente a pasta `dist`. |
| `ENOENT` em um arquivo de histórico ou relatório | Confira `functions.includeFiles` em `vercel.json` e se os arquivos estão versionados no Git. |
| RAG responde 503 | Comportamento previsto: ele depende do serviço Python e banco local; o restante do MVP não depende dele. |
| Cotação/notícia responde 502, 503 ou modo archive | Consulte Runtime Logs e o estado do provedor. Esses feeds públicos podem falhar ou limitar acessos; não é automaticamente uma falha de build. |
| Upload grande pelo CLI | Execute a partir da raiz e mantenha `.vercelignore`; ambientes virtuais, datasets brutos e repositórios de estratégias não são necessários ao deploy. |
| Alterações locais não aparecem no site publicado | Envie os arquivos alterados e novos ao GitHub; depois confira o commit usado pelo deployment. |

Se o build continuar falhando, use a **primeira mensagem de erro em Build Logs**, não apenas o aviso final `Command exited with 1`. Se o build passou e só as consultas falham, use **Runtime Logs** da função.

## Referências oficiais

- [Astro na Vercel](https://vercel.com/docs/frameworks/frontend/astro)
- [Funções Node.js](https://vercel.com/docs/functions/runtimes/node-js)
- [Configuração vercel.json](https://vercel.com/docs/project-configuration/vercel-json)
- [Arquivos e dependências de funções](https://vercel.com/docs/functions/configuring-functions/advanced-configuration)
