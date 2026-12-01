const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),ts=require('typescript');
for(const ext of ['.ts','.tsx'])require.extensions[ext]=(m,file)=>{m._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022,jsx:ts.JsxEmit.React,esModuleInterop:true}}).outputText,file)};
global.location={hash:'',pathname:'/'};global.localStorage={getItem:()=>null};
const React=require('react'),{renderToStaticMarkup:render}=require('react-dom/server');
const {Sidebar}=require('../src/components/Sidebar.tsx'),{SalesKpis,SalesTrend,SalesRankings,OptionActions}=require('../src/components/SalesSummary.tsx');
const ui={navigate(){},openOption(){}};let count=0;
function test(name,f){f();count++;console.log('PASS '+name)}
const day={date:'2026-11-30',complete:true,revenue:0,quantity:0};
const report={base:day,previous:{...day,date:'2026-11-29'},revenue_delta:0,quantity_delta:0,revenue_percent:0,quantity_percent:0,comparable:true,trend:[day],increases:[],decreases:[]};
const html=(component,props)=>render(React.createElement(component,{ui,...props}));
test('all existing workflows reachable in hierarchy',()=>{const s=html(Sidebar,{page:'sales.compare',onNavigate(){}});for(const t of ['대시보드','상품 현황','모델 마스터','입고','일일 매출','매출 비교','그로스 마진','데이터 · 설정'])assert(s.includes(t));assert(s.includes('aria-current="page"'))});
test('completed zero remains a real numeric KPI',()=>{const s=html(SalesKpis,{data:report});assert(s.includes('>0<'));assert(!s.includes('미수집'))});
test('missing days suppress deltas and rankings',()=>{const data={...report,base:{...day,complete:false,revenue:null,quantity:null},comparable:false,revenue_delta:null,quantity_delta:null,revenue_percent:null,quantity_percent:null};assert(html(SalesKpis,{data}).includes('미수집'));assert(html(SalesRankings,{data}).includes('두 날짜의 수집이 완료되면'))});
test('trend exposes verification state and quantity',()=>{const data={...report,trend:[day,{...day,date:'2026-11-29',complete:false,state:'unverified',quantity:null,revenue:null}]};const s=html(SalesTrend,{data});assert(s.includes('검증 필요'));assert(s.includes('판매량 0개'))});
test('exact verified link opens separately',()=>{const s=html(OptionActions,{row:{option_id:'123',verified_link:'https://www.coupang.com/vp/products/456?vendorItemId=123'}});assert(s.includes('target="_blank"'));assert(s.includes('vendorItemId=123'));assert(s.includes('옵션 123 복사'))});
test('ambiguous option never exposes an arbitrary link',()=>{const s=html(OptionActions,{row:{option_id:'123',verified_link:'',candidate_count:2}});assert(s.includes('상품 선택 필요'));assert(!s.includes('href='))});
test('rankings display option identities and both quantities',()=>{const data={...report,increases:[{option_id:'111',product_name:'같은 이름',option_name:'3m',quantity:5,previous_quantity:2,quantity_delta:3}]};const s=html(SalesRankings,{data});assert(s.includes('옵션 111'));assert(s.includes('비교일 2 → 기준일 5'))});
console.log(count+' React render contracts passed');
