// Execute the same pure table helpers shipped to the browser.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const ts=require('typescript');
const source=fs.readFileSync(path.join(__dirname,'../src/tableLogic.ts'),'utf8');
const box={exports:{}};vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,box);
const {compareValues:c,empty,matches,filterProduct:f,initialFilters,groupedProducts:g,rowKey,delimited,exportKeys}=box.exports;
let count=0;function test(name,fn){fn();count++;console.log('PASS '+name);}
test('numeric formatted amounts',()=>assert(c('13,100','9,900','sale_price')>0));
test('zero differs from missing',()=>{assert(!empty(0));assert(empty(null));assert(c(null,0,'stock')>0);assert(c(0,3,'stock')<0);});
test('actual dates with time zones',()=>assert(c('2026-01-01T09:00:00+09:00','2026-01-01T01:00:00Z','checked_at')<0));
test('identifiers retain precision and leading zeros',()=>{assert(c('90071992547409930','90071992547409931','option_id')<0);assert(c('01','1','option_id')<0);});
const rows=[{id:1,registered_product_id:'100',option_id:'11',model:'A',product_name:'멀티탭',sale_status:'판매중',fulfillment_type:'로켓그로스',price_diff:-1},{id:2,registered_product_id:'100',option_id:'12',model:'B',product_name:'멀티탭'},{id:3,registered_product_id:'200',option_id:'21',model:'A',product_name:'멀티탭'},{id:4,product_name:'동일'},{id:5,product_name:'동일'}];
test('search exact option without unrelated product',()=>{const groups=g(rows,'11','option_id');assert.equal(groups.length,1);assert.equal(groups[0][1].length,2);assert.equal(groups[0][1][0].id,1);assert(!matches(rows[1],'11','option_id'));});
test('unregistered rows never merged by name',()=>assert.equal(g(rows).length,4));
test('compound filters require all conditions',()=>{const filter={...initialFilters,method:'로켓그로스',status:'판매중',price:'미달'};assert(f(rows[0],filter));assert(!f({...rows[0],price_diff:null},filter));assert(!f({...rows[0],sale_status_error:'API 오류'},filter));});
test('zero guide difference is not below guide',()=>assert(!f({...rows[0],price_diff:0},{...initialFilters,price:'미달'})));
test('stable selection keys after reorder',()=>assert.equal(rowKey(rows[0]),rowKey({...rows[0],product_name:'변경'})));
test('vendor option ID and option names searchable',()=>{assert(matches({seller_product_item_id:'abc123'},'abc123','seller_product_item_id'));assert(matches({option_name:'화이트 5m'},'5m','option_name'));});
test('TSV zero, missing and clipboard separators',()=>assert.equal(delimited([{a:0,b:null,c:'두\t줄\n값'}],['a','b','c'],{}),'a\tb\tc\r\n0\t\t두 줄 값'));
test('CSV quotes and formula protection',()=>{assert.equal(delimited([{a:'=1+1',b:'한글,"값"',c:-3}],['a','b','c'],{},','),'"a","b","c"\r\n"\'=1+1","한글,""값""","-3"');});
test('hidden IDs retained in exports',()=>{const keys=exportKeys([{product_name:'P',option_id:'001',_version:'secret'}],['product_name']);assert(keys.includes('option_id'));assert(!keys.includes('_version'));});
test('sorting helpers do not mutate records',()=>{const before=JSON.stringify(rows);[...rows].sort((a,b)=>c(a.model,b.model,'model'));g(rows);assert.equal(JSON.stringify(rows),before);});
console.log(`${count} table contracts passed`);
