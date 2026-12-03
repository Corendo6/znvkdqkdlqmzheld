global.location={hash:'',pathname:'/'};global.sessionStorage={getItem:()=>null,setItem(){}};global.history={replaceState(){}};
const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript');
for(const ext of ['.ts','.tsx'])require.extensions[ext]=(m,file)=>m._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.React,esModuleInterop:true}}).outputText,file);
const store=new Map();global.localStorage={getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v)};
const {datePreference}=require('../src/preferences.ts');const {dayAgo}=require('../src/pageSupport.tsx');
let clock=Date.now;try {
 Date.now=()=>Date.parse('2026-12-02T15:00:00Z');assert.equal(dayAgo(1),'2026-12-02');assert.equal(datePreference('sales:base',dayAgo(1)),'2026-12-02');
 store.set('cm:v062:sales:base',JSON.stringify('2026-11-01'));
 Date.now=()=>Date.parse('2026-12-03T15:00:00Z');assert.equal(datePreference('sales:base',dayAgo(1)),'2026-12-03');
 store.set('cm:v062:date:v071:sales:base',JSON.stringify({manual:true,value:'2026-11-20'}));assert.equal(datePreference('sales:base',dayAgo(1)),'2026-11-20');
 console.log('PASS KST midnight, legacy auto default, explicit date persistence (3)');
}finally{Date.now=clock}
