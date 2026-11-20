# Histórico de soja

`zsf27_2026-11-19.csv` contém as sessões de 28/10 a 19/11/2026 do contrato de janeiro de 2027 na CBOT. Os preços estão em centavos de dólar por bushel e todas as linhas pertencem ao mesmo vencimento.

- As barras de 28/10 a 18/11 vieram da tabela histórica do [Yahoo Finance](https://finance.yahoo.com/quote/ZSF27.CBT/history/).
- Em 19/11 o snapshot do Yahoo ainda mostrava uma cotação intradiária. O CSV usa OHLC e ajuste da sessão publicados pela [Barchart](https://dormantradingnew.websol.barchart.com/?1_selected=futureQuote&module=futureDetail&region=&symbol=ZSF27) e ajuste confirmado pela [Successful Farming](https://www.agriculture.com/corn-wheat-livestock-higher-and-soybeans-lower-or-thursday-nov-19-2026-12265647). O ajuste de 18/11 também consta no [USDA](https://mymarketnews.ams.usda.gov/filerepo/sites/default/files/3147/2026-11-18/1366465/ams_3147_01683.pdf).

Em outro CSV, forneça `date,contract,close` e opcionalmente `open,high,low,source`. Use datas ISO de sessões completas, um vencimento por arquivo e todas as sessões do período. A coluna `close` representa o fechamento do fornecedor ou o ajuste identificado em sua fonte. Documente essa convenção se combinar fornecedores.
