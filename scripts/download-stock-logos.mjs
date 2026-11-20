import {readFile,writeFile,mkdir} from 'node:fs/promises';
const stocks=JSON.parse(await readFile(new URL('../src/data/stocks.json',import.meta.url)));
const dir=new URL('../public/stock-logos/',import.meta.url);await mkdir(dir,{recursive:true});
const queue=[...stocks],report={source:'https://financialmodelingprep.com/image-stock/{symbol}.png',downloadedAt:new Date().toISOString(),downloaded:[],missing:[]};
await Promise.all(Array.from({length:12},async()=>{while(queue.length){const {symbol}=queue.shift();try{const response=await fetch(`https://financialmodelingprep.com/image-stock/${encodeURIComponent(symbol)}.png`,{signal:AbortSignal.timeout(12000)});const bytes=Buffer.from(await response.arrayBuffer());if(!response.ok||bytes.length<100||bytes.subarray(0,8).toString('hex')!=='89504e470d0a1a0a')throw Error('Missing PNG');await writeFile(new URL(`${symbol}.png`,dir),bytes);report.downloaded.push(symbol);}catch{report.missing.push(symbol);}}}));
report.downloaded.sort();report.missing.sort();await writeFile(new URL('manifest.json',dir),JSON.stringify(report,null,2));console.log(JSON.stringify({downloaded:report.downloaded.length,missing:report.missing}));
