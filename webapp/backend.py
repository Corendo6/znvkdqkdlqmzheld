"""FastAPI routes for the single local web application."""
import csv, io, json, re, secrets, sqlite3
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool
from service import Application, core, finite


def create_app(db_path, token, shutdown=None):
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    svc=Application(db_path);app.state.service=svc
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['127.0.0.1','localhost','testserver'])
    @app.middleware('http')
    async def security(request,call_next):
        if request.url.path.startswith('/api/'):
            if not secrets.compare_digest(request.headers.get('authorization',''),'Bearer '+token):
                return JSONResponse({'detail':'실행 아이콘으로 다시 열어 주세요.'},status_code=401)
            origin=request.headers.get('origin')
            if origin and origin!=str(request.base_url).rstrip('/'):
                return JSONResponse({'detail':'허용되지 않은 접근입니다.'},status_code=403)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['X-Content-Type-Options']='nosniff'
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://*.coupangcdn.com; connect-src 'self'; frame-ancestors 'none'"
        return response
    @app.exception_handler(ValueError)
    async def invalid(request,exc):return JSONResponse({'detail':str(exc)},status_code=400)
    @app.exception_handler(sqlite3.Error)
    async def db_error(request,exc):
        core.LOGGER.error('웹 DB 오류: %s',exc)
        return JSONResponse({'detail':'자료를 저장하거나 읽지 못했습니다. 새로고침 후 확인하세요.'},status_code=409)
    @app.get('/health')
    def health():return {'app':'coupang-local-web','version':core.VERSION}
    @app.get('/api/dashboard')
    def dashboard(include_ack:bool=False):return svc.dashboard(include_ack)
    @app.get('/api/operations-dashboard')
    def operations_dashboard():return svc.operations_dashboard()
    @app.get('/api/product-candidates')
    def product_candidates(option_id:str,method:str='로켓그로스'):return svc.product_candidates(option_id,method)
    @app.get('/api/rows/{table}')
    def rows(table:str,export:bool=False):return svc.rows(table,export=export)
    @app.get('/api/products/fields')
    def fields():
        with svc.connection() as (db,s):return s.product_fields()
    @app.get('/api/products/{row_id}/history')
    def history(row_id:int):return svc.history(row_id)
    @app.post('/api/products')
    def product(body:dict):return svc.save_product(body)
    @app.post('/api/delete/{table}')
    def delete(table:str,body:dict):return svc.delete(table,body.get('items',[]))
    @app.post('/api/events/acknowledge')
    def ack(body:dict):return svc.acknowledge(body.get('ids',[]))
    @app.get('/api/inventory')
    def inventory():return svc.inventory()
    @app.post('/api/inventory/pending')
    def pending(body:dict):return svc.pending(body)
    @app.post('/api/inbounds')
    def inbound(body:dict):return svc.inbound(body)
    @app.get('/api/inbound/overview')
    def inbound_overview():return svc.inbound_overview()
    @app.post('/api/inbound/shipments')
    def inbound_save(body:dict):return svc.inbound_save(body)
    @app.post('/api/inbound/shipments/delete')
    def inbound_delete(body:dict):return svc.inbound_delete(body)
    @app.post('/api/inbound/shipments/status')
    def inbound_status(body:dict):return svc.inbound_status(body)
    @app.get('/api/inbound/shipments/{shipment_id}/events')
    def inbound_events(shipment_id:int):return svc.inbound_events(shipment_id)
    @app.post('/api/inbound/rules')
    def inbound_rule(body:dict):return svc.inbound_rule(body)
    @app.get('/api/inbound/history')
    def inbound_history():return svc.inbound_history()
    @app.get('/api/inbound/options')
    def inbound_options():return svc.catalog_options()
    @app.post('/api/inbound/import/{stage}')
    async def inbound_import(stage:str,request:Request,filename:str='upload.csv',decisions:str='{}'):
        if stage not in ('preview','commit'):raise ValueError('가져오기 단계를 확인하세요.')
        content=bytearray()
        async for part in request.stream():
            content.extend(part)
            if len(content)>20*1024*1024:raise HTTPException(413,'파일은 20MB 이하입니다.')
        if stage=='preview':return await run_in_threadpool(svc.inbound_import_preview,bytes(content),filename)
        try:choices=json.loads(decisions)
        except ValueError:raise ValueError('가져오기 선택값을 확인하세요.') from None
        if not isinstance(choices,dict) or any(v not in ('create','update','skip') for v in choices.values()):raise ValueError('가져오기 선택값을 확인하세요.')
        return await run_in_threadpool(svc.inbound_import_commit,bytes(content),filename,choices)
    @app.get('/api/margin')
    def margin(method:str='로켓그로스'):return svc.margin(method)
    @app.post('/api/margin/preview')
    def margin_preview(body:dict):return svc.margin_edit(body)
    @app.post('/api/margin/save')
    def margin_save(body:dict):return svc.margin_edit(body,True)
    @app.post('/api/margin/profile')
    def profile(body:dict):return svc.profile(body)
    @app.post('/api/margin/calculate')
    def calculate(body:dict):
        sale,cost,ship,inbound,comm=[finite(body.get(k,0),False) for k in ('sale','cost','shipping','inout','commission')]
        if comm>100:raise ValueError('수수료는 0~100%입니다.')
        factor=1-comm*1.1/100;settlement=round(sale*factor)
        logistics=(inbound+ship)*1.1 if body.get('method')=='로켓그로스' else ship
        margin=settlement-cost-logistics
        return dict(settlement=settlement,logistics=logistics,margin=margin,rate=margin/sale*100 if sale else 0,factor=factor)
    @app.post('/api/mapping/{action}')
    def mapping(action:str,body:dict):
        if action not in ('auto','rebuild','assign'):raise ValueError('허용되지 않은 작업입니다.')
        return svc.mapping(action,body)
    @app.get('/api/sales/coverage')
    def coverage():return svc.coverage()
    @app.get('/api/sales/compare')
    def compare(base:str,previous:str):return svc.compare(base,previous)
    @app.post('/api/sales')
    def sale(body:dict):return svc.sale(body)
    @app.get('/api/settings')
    def settings():return svc.settings()
    @app.post('/api/settings')
    def save_settings(body:dict):return svc.save_settings(body)
    @app.get('/api/jobs')
    def job():return svc.job_status()
    @app.post('/api/jobs')
    def start(body:dict):return svc.start_sync(body)
    @app.post('/api/jobs/cancel')
    def cancel():svc.cancel_event.set();return {'cancelled':True}
    @app.post('/api/backup')
    def backup():return FileResponse(svc.backup(),filename='coupang_manager_backup.db',media_type='application/octet-stream')
    @app.post('/api/reset')
    def reset(body:dict):return svc.reset(body.get('confirmation'))
    @app.post('/api/local/{kind}')
    def open_local(kind:str):return svc.open_local(kind)
    @app.get('/api/export/{table}')
    def export(table:str):
        rows=svc.inventory() if table=='inventory' else svc.margin() if table=='margin' else svc.inbound_history() if table=='inbound-history' else svc.rows(table,export=True)
        buf=io.StringIO(newline='');writer=csv.writer(buf)
        cols=[k for k in rows[0] if not k.startswith('_') and k not in ('gross','search_product')] if rows else []
        writer.writerow(cols)
        def cell(v):return "'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v
        writer.writerows([[cell(r.get(k)) for k in cols] for r in rows])
        return Response(buf.getvalue().encode('utf-8-sig'),media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="{table}.csv"'})
    @app.post('/api/import/{kind}')
    async def import_file(kind:str,request:Request,filename:str='upload.xlsx',day:str='',year:int=2026,sheets:str='',allow_duplicates:bool=False):
        if kind not in ('daily','models','workbook','csv'):raise ValueError('가져오기 형식을 확인하세요.')
        content=bytearray()
        async for part in request.stream():
            content.extend(part)
            if len(content)>50*1024*1024:raise HTTPException(413,'파일은 50MB 이하입니다.')
        return await run_in_threadpool(svc.import_file,kind,bytes(content),filename,day,year,sheets.split('|') if sheets else None,allow_duplicates)
    @app.get('/api/logs')
    def logs():
        if not core.LOG_FILE.exists():return {'text':'로그가 없습니다.'}
        text='\n'.join(core.LOG_FILE.read_text(encoding='utf-8',errors='replace').splitlines()[-250:])
        with svc.connection() as (db,s):
            for key in ('api_access_key_enc','api_secret_key_enc'):
                secret=core.unprotect_secret(db.setting(key))
                if secret:text=text.replace(secret,'[숨김]')
        return {'text':re.sub(r'(?i)(authorization|secret[_ -]?key|access[_ -]?key)[^\n]*',r'\1: [숨김]',text)}
    @app.post('/api/shutdown')
    def stop():
        if svc.job['busy']:raise ValueError('조회 작업을 취소한 후 종료하세요.')
        if shutdown:shutdown()
        return {'stopping':bool(shutdown)}
    app.mount('/',StaticFiles(directory=Path(__file__).parent/'static',html=True),name='ui')
    return app
