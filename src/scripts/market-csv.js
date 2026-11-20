export function serializeCsv(rows) {
 const escape = value => {
  let text = String(value ?? '');
  if (typeof value !== 'number' && /^(?:[\t\r\n]|\s*[=+@-])/.test(text)) text = "'"+text;
  return '"'+text.replaceAll('"','""')+'"';
 };
 return '\uFEFF'+rows.map(row=>row.map(escape).join(',')).join('\r\n');
}

export function downloadCsv(filename, rows) {
 const blob = new Blob([serializeCsv(rows)],{type:'text/csv;charset=utf-8'});
 const url = URL.createObjectURL(blob);
 const link=document.createElement('a');
 link.href=url;
 link.download=filename+'.csv';
 link.click();
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}

const ignored = 'button, .star, .live-print, .company-icon, .sr-only';
function cellValue(cell, header) {
 if (cell.dataset.csv !== undefined) return cell.dataset.csv;
 const copy=cell.cloneNode(true);
 copy.querySelectorAll(ignored).forEach(node=>{
  if(node.matches('button') && cell.tagName==='TH') node.replaceWith(node.textContent);
  else node.remove();
 });
 const value=copy.textContent.trim().replace(/\s+/g,' ').replace(/\s+↕$/,'');
 if (header==='Source' && copy.querySelector('a[href]')) return copy.querySelector('a[href]').href;
 if (value==='—') return '';
 // Only normalize numeric columns. Identifiers such as CNPJ stay strings.
 if (/^(open|high|low|close)$|price|rate|yield|volume|return|change|amount|net assets|allocation|market value|subscriptions|redemptions|NAV|strike|settlement|delta|gamma|vega|theta|rho|\bPU\b|open interest|trades|\bIV\b/i.test(header)) {
  const cleaned=value.replace(/^(?:R\$|BRL|US\$|USD|\$)\s*/,'').replaceAll(',','').replace(/%$/,'');
  if (/^[+-]?\d+(?:\.\d+)?$/.test(cleaned)) return Number(cleaned);
 }
 return value;
}

export function enableTableDownloads(root) {
 function scan() {
  for(const table of root.querySelectorAll('table')){
   if(!table.tHead?.rows.length || !table.tBodies[0]?.rows.length || table.dataset.csvReady) continue;
   table.dataset.csvReady='true';
   const button=document.createElement('button');
   button.type='button';
   button.className='table-csv';
   button.textContent='Download table CSV';
   button.onclick=()=>{
    const headers=[...table.tHead.rows[0].cells].map(cell=>cellValue(cell,''));
    const rows=[...table.tBodies].flatMap(body=>[...body.rows]).filter(row=>row.cells.length===headers.length);
    const columns=headers.map((header,index)=>({header,index})).filter(({header})=>header && !/^(?:save|watchlist|☆|★)$/i.test(header));
    const filename='eventline-'+location.pathname.split('/').filter(Boolean).join('-');
    downloadCsv(filename,[columns.map(column=>column.header),...rows.map(row=>columns.map(({header,index})=>cellValue(row.cells[index],header)))]);
   };
   const wrap=table.closest('.table-wrap')||table;
   wrap.before(button);
  }
 }
 const observer=new MutationObserver(scan);
 observer.observe(root,{childList:true,subtree:true});
 scan();
}
