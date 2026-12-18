const fs=require('node:fs'),assert=require('node:assert/strict'),ts=require('typescript');
require.extensions['.ts']=(m,file)=>m._compile(ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}}).outputText,file);
const {inventoryDisplayRows:display,inventoryPrimary:primary,inventorySecondary:secondary}=require('../src/inventoryLayout.ts');
const {rowKey,matches,delimited,exportKeys}=require('../src/tableLogic.ts');
let count=0;function test(name,fn){fn();count++;console.log('PASS '+name)}
const source=Object.freeze({option_id:'90071992547409931',product_name:'현대 멀티탭',option_name:'화이트 5m',model:'HMP35L',stock:0,last7:null,recommended:null,urgent:true});
test('display projection preserves source values, identifiers and row identity',()=>{const row=display([source])[0];assert.notEqual(row,source);assert.equal(row.product_identity,'현대 멀티탭\n화이트 5m');for(const key of Object.keys(source))assert.equal(row[key],source[key]);assert.equal(rowKey(row),rowKey(source));assert.equal(source.product_identity,undefined)});
test('zero remains distinct from missing in every projected row',()=>{const [a,b]=display([source,{...source,last7:0,recommended:0}]);assert.equal(a.last7,null);assert.equal(a.recommended,null);assert.equal(b.last7,0);assert.equal(b.recommended,0)});
test('hidden option identifiers and models remain searchable',()=>{const row=display([source])[0];assert(matches(row,source.option_id,'option_id'));assert(matches(row,'HMP35L','model'));assert(!matches(row,'90071992547409932','option_id'))});
test('CSV includes hidden identity fields and TSV keeps product-option in one cell',()=>{const rows=display([source]);const keys=exportKeys(rows,primary);assert(keys.includes('option_id'));assert(keys.includes('model'));const csv=delimited(rows,keys,{},',');assert(csv.includes(source.option_id));const tsv=delimited(rows,primary,{});assert.equal(tsv.split('\r\n').length,2);assert.equal(tsv.split('\r\n')[1].split('\t')[0],'현대 멀티탭 화이트 5m')});
test('secondary fields remain available without duplicate default columns',()=>{assert.equal(new Set([...primary,...secondary]).size,primary.length+secondary.length);for(const key of ['gap7','yesterday','sales_30','model','option_id']){assert(secondary.includes(key));assert(!primary.includes(key))}});
console.log(count+' inventory layout contracts passed');
