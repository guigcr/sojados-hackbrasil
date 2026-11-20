import { downloadCsv } from './market-csv.js';

const root=document.getElementById('soybean-intelligence');
if(root) {
 const el=id=>root.querySelector('#rag-'+id);
 const stamp=value=>value?new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'UTC'}).format(new Date(value))+' UTC':'Not verified';
 const sourceNames={wasde:'USDA · WASDE',cftc_soybeans:'CFTC · COT',cftc_smoke:'CFTC · COT',farmdoc_daily:'Farmdoc Daily',farmdoc:'Farmdoc Daily',gdelt_gkg_smoke:'GDELT · News'};
 const element=(tag,text,className)=>{const node=document.createElement(tag);if(text!==undefined)node.textContent=text;if(className)node.className=className;return node;};
 const sourceLink=(url,label)=>{
  try {const parsed=new URL(url);if(!['https:','http:'].includes(parsed.protocol))throw new Error();const a=element('a',label);a.href=parsed.href;a.target='_blank';a.rel='noopener noreferrer';return a;}
  catch{return element('span',label);}
 };
 let data, timer, active, generation=0, busy=false, followingReplay=false, replayDate;
 function state(text,kind){el('state').textContent=text;el('state').dataset.state=kind;}
 function showSignal(signal,hasEvidence){
  el('signal').replaceChildren();el('direction').removeAttribute('data-direction');
  if(!hasEvidence && ['unconfigured','not_generated','query_only'].includes(signal.state)){
   el('direction').textContent='No eligible evidence';el('signal').append(element('p','No matching evidence is available at this cutoff. A directional interpretation cannot be generated from these results.'));return;
  }
  const messages={
   unconfigured:['Evidence ready','AI interpretation is not enabled. Review the retrieved sources for the selected topic.'],
   not_generated:['No interpretation yet','No generated interpretation is stored for this topic and cutoff. The evidence remains available below.'],
   query_only:['Custom evidence search','These results answer your search with source excerpts. A custom AI interpretation has not been generated.'],
   expired:['Interpretation expired','The last stored interpretation is more than five days old at this cutoff. It is excluded from the current view.'],
   unverified:['Evidence check failed','The stored interpretation could not be verified against eligible source documents. It is excluded from this view.'],
   insufficient_evidence:['Insufficient evidence','The model abstained because it did not have enough eligible evidence. No directional interpretation is displayed.'],
  };
  if(signal.state!=='available'){
   const [title,message]=messages[signal.state]||['No interpretation','No eligible generated interpretation is available.'];
   el('direction').textContent=title;el('signal').append(element('p',message));return;
  }
  el('direction').textContent={up:'Upward interpretation',down:'Downward interpretation',neutral:'Neutral interpretation'}[signal.direction]||'Interpretation';
  el('direction').dataset.direction=signal.direction;
  el('signal').append(element('p',signal.summary));
  el('signal').append(element('p','Model-declared confidence '+(signal.confidence*100).toFixed(0)+'% · Uncalibrated judgment','rag-model-meta'));
  el('signal').append(element('p',signal.model+' · '+stamp(signal.asOf)+(signal.anonymous?' · Anonymized evidence':''),'rag-model-meta'));
  for(const evidence of signal.evidence){
   const block=element('blockquote',evidence.quote);block.append(sourceLink(evidence.url,'Source · '+evidence.source));el('signal').append(block);
  }
 }
 function render(result){
  data=result;
  el('total').textContent=result.corpus.documents.toLocaleString('en-US');
  el('sources').textContent=result.corpus.sources.toLocaleString('en-US');
  el('eligible').textContent=result.eligibleDocuments.toLocaleString('en-US');
  el('observed').textContent=stamp(result.corpus.latestObservationAt);
  el('count').textContent=String(result.items.length);
  el('results').replaceChildren();
  for(const item of result.items){
   const card=element('article',undefined,'rag-document');
   const top=element('div',undefined,'rag-document-top');top.append(element('span',sourceNames[item.source]||item.source.replaceAll('_',' '),'rag-source'),element('span',item.language.toUpperCase(),'rag-tag'));
   if(item.publishedAt && Date.parse(result.asOf)-Date.parse(item.publishedAt)>30*86400000)top.append(element('span','Historical publication','rag-tag'));
   top.append(element('span',item.publishedAt?new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeZone:'UTC'}).format(new Date(item.publishedAt)):'Publication unverified','rag-publication'));
   const title=element('h4');title.append(sourceLink(item.url,item.title));
   const text=item.excerpt.split('\n').slice(1).join('\n')||item.excerpt;
   const excerpt=element('p',text.length>720?text.slice(0,720)+'…':text,'rag-excerpt');
   excerpt.id='rag-excerpt-'+item.docId;
   const timing=element('details',undefined,'rag-document-dates');
   timing.append(element('summary','Publication & availability'));
   const dates=element('dl');
   const pairs=[['Published',stamp(item.publishedAt)],['First captured',stamp(item.firstSeenAt)],['Eligible from',stamp(item.availableAt)]];
   if(item.referencePeriod)pairs.push(['Reference period',item.referencePeriod]);
   for(const [label,value] of pairs)dates.append(element('dt',label),element('dd',value));
   timing.append(dates);card.append(top,title,excerpt);
   if(text.length>280){
    const more=element('button','Read more','rag-read-more');more.type='button';more.setAttribute('aria-expanded','false');more.setAttribute('aria-controls',excerpt.id);
    more.onclick=()=>{const expanded=card.dataset.expanded!=='true';card.dataset.expanded=String(expanded);more.setAttribute('aria-expanded',String(expanded));more.textContent=expanded?'Show less':'Read more';};
    card.append(more);
   }
   card.append(timing);el('results').append(card);
  }
  if(!result.items.length)el('results').append(element('p',result.mode==='historical'
   ? 'No indexed evidence matches this query at the selected cutoff. Documents first collected later are excluded, even when their publication dates are older.'
   : 'No eligible evidence matches this query. Try another topic or search phrase.','rag-empty'));
  showSignal(result.signal,result.items.length>0);
  const old=result.corpus.latestObservationAt && Date.now()-Date.parse(result.corpus.latestObservationAt)>86400000;
  state(result.mode==='historical'?'Historical cutoff':old?'Archive needs updating':'Research connected',old?'quiet':'ready');
  el('status').textContent=(result.mode==='historical'?'Historical research':'Latest available research')+' · '+stamp(result.asOf)+' · '+(result.backend==='lexical'?'Text relevance':'Hybrid relevance')+(followingReplay?' · Following replay day start':'');
  el('check').textContent='Last research query '+stamp(result.generatedAt)+' · Archive checked every 30 seconds · '+(old?'Collection is more than 24 hours old.':'Source dates are shown on each document.');
  el('csv').disabled=result.items.length===0;
 }
 async function refresh(manual=false){
  if(document.hidden || (busy&&!manual))return;
  const request=++generation;active?.abort();active=new AbortController();const controller=active;
  busy=true;root.setAttribute('aria-busy','true');el('refresh').disabled=true;el('csv').disabled=true;
  el('asof').max=new Date().toISOString().slice(0,19);
  const params=new URLSearchParams({theme:el('theme').value,q:el('query').value.trim()});
  if(el('asof').value)params.set('as_of',el('asof').value+'Z');
  state('Retrieving evidence','loading');
  const timeout=setTimeout(()=>controller.abort(),25000);
  try{
   const response=await fetch('/api/agro/research?'+params,{signal:controller.signal,cache:'no-store'});
   if(!(response.headers.get('content-type')||'').includes('application/json'))throw new Error('The research API is not available on this server.');
   const result=await response.json();
   if(!response.ok)throw new Error(result.error||'Research could not be retrieved.');
   if(request!==generation)return;
   render(result);
  }catch(error){
   if(request!==generation)return;
   state('Research unavailable','error');
   el('status').textContent=error.name==='AbortError'?'Research took too long. Retry shortly.':error.message;
   if(data)el('check').textContent='Previous results retained · Query cutoff '+stamp(data.asOf)+' · Refresh failed';
   else {el('results').replaceChildren(element('p','The research archive could not be opened. No generated evidence or forecasts have been substituted.','rag-empty'));el('direction').textContent='Unavailable';el('signal').replaceChildren(element('p','Source retrieval must be available before an interpretation can be displayed.'));}
  }finally{
   clearTimeout(timeout);
   if(request===generation){busy=false;root.removeAttribute('aria-busy');el('refresh').disabled=false;}
  }
 }
 function useReplay(){
  replayDate=document.getElementById('ft-date')?.dataset.date||replayDate;
  if(!replayDate)return;
  followingReplay=true;el('asof').value=replayDate+'T00:00:00';el('replay')?.setAttribute('aria-pressed','true');void refresh(true);
 }
 el('search').addEventListener('submit',event=>{event.preventDefault();void refresh(true);});
 el('theme').addEventListener('change',()=>{el('query').value='';void refresh(true);});
 el('refresh').onclick=()=>void refresh(true);
 el('latest').onclick=()=>{followingReplay=false;el('replay')?.setAttribute('aria-pressed','false');el('asof').value='';void refresh(true);};
 el('asof').addEventListener('change',()=>{followingReplay=false;el('replay')?.setAttribute('aria-pressed','false');if(el('search').reportValidity())void refresh(true);});
 if(el('replay')){
  el('replay').onclick=useReplay;
  document.addEventListener('eventline:fiagro-date',event=>{
   const previous=replayDate;replayDate=event.detail.date;el('replay').disabled=false;
   if(followingReplay && previous!==replayDate)useReplay();
  });
  el('replay').disabled=!document.getElementById('ft-date')?.dataset.date;
 }
 el('csv').onclick=()=>{
  if(!data?.items.length)return;
  downloadCsv('eventline-soybean-research',[
   ['query_as_of_utc','theme','query','doc_id','title','source','published_at_utc','first_seen_at_utc','available_at_utc','reference_period','language','retrieval_score','excerpt','source_url'],
   ...data.items.map(item=>[data.asOf,data.theme,data.query,item.docId,item.title,item.source,item.publishedAt,item.firstSeenAt,item.availableAt,item.referencePeriod,item.language,item.score,item.excerpt,item.url]),
  ]);
 };
 function schedule(){clearInterval(timer);if(!document.hidden){void refresh();timer=setInterval(()=>void refresh(),30000);}}
 document.addEventListener('visibilitychange',()=>{if(document.hidden){clearInterval(timer);}else schedule();});
 window.addEventListener('pagehide',()=>{clearInterval(timer);active?.abort();});window.addEventListener('pageshow',schedule);
 schedule();
}
