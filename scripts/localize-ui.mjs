// One-time, idempotent source migration. Only UI text and literal display strings
// are translated; routes, selectors, object keys and saved-account IDs stay stable.
import { readFile, writeFile, readdir } from 'node:fs/promises';
import { parse } from '@astrojs/compiler';
import ts from 'typescript';
import { fileURLToPath } from 'node:url';

const root=fileURLToPath(new URL('../',import.meta.url));
const lines=(await readFile(root+'src/i18n/pt-BR.tsv','utf8')).split('\n');
const dictionary=new Map();
for(const line of lines){const i=line.indexOf('|||');if(i<0)continue;const a=line.slice(0,i),b=line.slice(i+3);dictionary.set(a,b);dictionary.set(a.replaceAll('&amp;','&').replaceAll('&gt;','>').replaceAll('&lt;','<'),b);}
const phraseEntries=[...dictionary].filter(([a])=>a.length>2).sort((a,b)=>b[0].length-a[0].length);
const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const pattern=new RegExp('(?<![A-Za-z0-9_])(?:'+phraseEntries.map(([a])=>escape(a)).join('|')+')(?![A-Za-z0-9_])','g');
function text(value){
 const normalized=value.trim().replace(/\s+/g,' '),exact=dictionary.get(normalized);
 if(exact!==undefined)return value.replace(value.trim(),exact);
 return value.replace(pattern,match=>dictionary.get(match)).replace(/\bEventline\b/g,'Sojados').replace(/\bEVENTLINE\b/g,'SOJADOS');
}
function markup(value){
 if(!/[<>]/.test(value))return text(value);
 return value.split(/(<[^>]*>)/).map(part=>part.startsWith('<')?part.replace(/((?:aria-label|title|placeholder)=["'])([^"']+)(["'])/g,(_,a,b,c)=>a+text(b)+c):text(part)).join('');
}
const apply=(source,edits)=>{for(const {start,end,value} of edits.sort((a,b)=>b.start-a.start))source=source.slice(0,start)+value+source.slice(end);return source;};
function javascript(source,path){
 const ast=ts.createSourceFile(path,source,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX),edits=[];
 function walk(n){
  if(ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n)||ts.isTemplateHead(n)||ts.isTemplateMiddle(n)||ts.isTemplateTail(n)){
   const parent=n.parent;
   if((ts.isPropertyAssignment(parent)&&parent.name===n)||ts.isImportDeclaration(parent)||/^\.?\.?\//.test(n.text)||/^eventline[-:]/.test(n.text))return;
   const next=markup(n.text);
   if(next!==n.text){
    const start=n.getStart(ast),end=n.end;
    if(ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n))edits.push({start,end,value:JSON.stringify(next)});
    else {const escaped=next.replaceAll('\\','\\\\').replaceAll('`','\\`').replaceAll('${','\\${');edits.push({start,end,value:(ts.isTemplateHead(n)?'`':'}')+escaped+(ts.isTemplateTail(n)?'`':'${')});}
   }
  }
  ts.forEachChild(n,walk);
 }
 walk(ast);return apply(source,edits);
}
async function astro(source,path){
 const {ast}=await parse(source,{position:true}),edits=[];
 // Astro positions are UTF-8 byte offsets; string operations use UTF-16 indices.
 const bytes=Buffer.from(source),at=offset=>bytes.subarray(0,offset).toString('utf8').length;
 function walk(n,kind){
  if(n.type==='frontmatter'){
   const start=source.indexOf(n.value,at(n.position.start.offset)),next=javascript(n.value,path+'.ts');if(next!==n.value)edits.push({start,end:start+n.value.length,value:next});return;
  }
  if(n.type==='text'){
   if(['style','pre','code'].includes(kind))return;
   const next=kind==='script'||kind==='expression'?javascript(n.value,path+'.tsx'):text(n.value);
   const start=at(n.position.start.offset);
   if(source.slice(start,start+n.value.length)!==n.value)throw new Error('Unexpected Astro text range in '+path);
   if(next!==n.value)edits.push({start,end:start+n.value.length,value:next});return;
  }
  for(const a of n.attributes||[]){
   const display=['placeholder','title','aria-label','content','alt','description'];
   if(a.kind==='quoted'&&display.includes(a.name)){
    const next=text(a.value);if(next!==a.value){const start=source.indexOf(a.raw,at(a.position.start.offset));edits.push({start,end:start+a.raw.length,value:'"'+next.replaceAll('"','&quot;')+'"'});}
   }else if(a.kind==='expression'){
    const next=javascript(a.value,path+'.tsx');if(next!==a.value){const start=source.indexOf(a.value,at(a.position.start.offset));edits.push({start,end:start+a.value.length,value:next});}
   }
  }
  for(const child of n.children||[])walk(child,n.type==='expression'?'expression':n.name||kind);
 }
 walk(ast);return apply(source,edits).replaceAll('lang="en"','lang="pt-BR"');
}
async function files(folder){let result=[];for(const entry of await readdir(folder,{withFileTypes:true})){const path=folder+'/'+entry.name;if(entry.isDirectory())result.push(...await files(path));else if(/\.(astro|js)$/.test(path))result.push(path);}return result;}
let changed=0;
for(const folder of ['src/pages','src/components','src/layouts','src/scripts'])for(const path of await files(root+folder)){
 const original=await readFile(path,'utf8'),next=path.endsWith('.astro')?await astro(original,path):javascript(original,path);
 if(next!==original){await writeFile(path,next);changed++;}
}
await writeFile(root+'src/i18n/pt-BR.js',`// Portuguese display messages; API identifiers and saved account keys are stable.\nconst messages = ${JSON.stringify(Object.fromEntries(dictionary),null,2)};\nexport function pt(value) {\n const text=String(value ?? '');\n return messages[text] ?? text.replace(/\\bEventline\\b/g,'Sojados').replace(/\\bEVENTLINE\\b/g,'SOJADOS');\n}\n`);
console.log('Translated UI source files:',changed);
