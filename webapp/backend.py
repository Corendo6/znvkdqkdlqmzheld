"""Read-only first migration stage. Never initialize/migrate the production DB."""
import ast
import os
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import secrets

ROOT = Path(__file__).resolve().parent.parent


def legacy_dashboard():
    # Explicit compatibility boundary: reuse these read-only legacy methods,
    # without importing the Tk module (which creates directories and logging).
    names = {'multitap_only_enabled', '_multitap_text_clause', '_multitap_product_clause',
             '_visible_product_rows', '_product_event_rows', '_exposure_option_key',
             '_exposure_history_map', '_refresh_product_dashboard_cards'}
    parsed = ast.parse((ROOT/'coupang_manager.pyw').read_text(encoding='utf-8-sig'))
    cls = next(n for n in parsed.body if isinstance(n, ast.ClassDef) and n.name == 'CoupangManager')
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in methods} != names:
        raise RuntimeError('기존 상품 현황 코드와 웹 버전의 호환성을 확인하세요.')
    module = ast.Module(body=[ast.ClassDef(name='Dashboard', bases=[], keywords=[], body=methods, decorator_list=[])], type_ignores=[])
    namespace = {}
    exec(compile(ast.fix_missing_locations(module), '<legacy-dashboard>', 'exec'), namespace)
    return namespace['Dashboard']


class ReadDB:
    def __init__(self, conn): self.conn = conn
    def query(self, sql, params=()): return self.conn.execute(sql, params).fetchall()
    def setting(self, key, default=''):
        row = self.conn.execute('SELECT value FROM settings WHERE key=?', (key,)).fetchone()
        return row[0] if row else default


def snapshot(db_path, include_ack=False):
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri()+'?mode=ro', uri=True, timeout=3)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        view = legacy_dashboard()()
        view.db = ReadDB(conn)
        counts = {}
        keys = ['total','selling','soldout','stopped','api_errors','rocket','missing_exposure',
                'missing_status','missing_model','history_changed','exposure_alerts','status_alerts']
        view.product_dashboard_card_vars = {key: SimpleNamespace(set=lambda value,k=key: counts.update({k:int(value)})) for key in keys}
        view._refresh_product_dashboard_cards()
        fields = ['id','product_name','option_name','option_id','model','registered_product_id',
                  'exposed_product_id','fulfillment_type','sale_status']
        products = [{key:r[key] for key in fields} for r in view._visible_product_rows()]
        events = [dict(r) for r in view._product_event_rows(include_ack=include_ack, limit=500)]
        # Explicit whitelist: never serialize settings, API responses or credentials.
        event_fields = ['id','event_type','option_id','option_name','model','old_value','new_value','created_at','acknowledged_at']
        return {'counts':counts,'products':products,'events':[{k:r.get(k) for k in event_fields} for r in events],
                'multitap_only':view.multitap_only_enabled(),
                'product_sync':view.db.setting('api_last_sync','없음'),
                'status_sync':view.db.setting('api_last_sale_status_sync','없음'),
                'sync_errors':view.db.setting('api_last_sync_errors','0')}


def create_app(db_path, token, shutdown=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1','localhost','testserver'])

    @app.middleware('http')
    async def security(request: Request, call_next):
        if request.url.path.startswith('/api/'):
            if not secrets.compare_digest(request.headers.get('authorization',''), 'Bearer '+token):
                return JSONResponse({'detail':'실행 아이콘으로 다시 열어 주세요.'}, status_code=401)
            origin = request.headers.get('origin')
            if origin and origin != str(request.base_url).rstrip('/'):
                return JSONResponse({'detail':'허용되지 않은 접근입니다.'}, status_code=403)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
        return response

    @app.get('/health')
    def health(): return {'app':'coupang-local-web','version':'0.6.0-preview'}

    @app.get('/api/dashboard')
    def dashboard(include_ack: bool=False):
        try: return snapshot(db_path, include_ack)
        except (sqlite3.Error, OSError, RuntimeError):
            return JSONResponse({'detail':'저장 자료를 읽을 수 없습니다. 기존 앱의 DB 경로와 버전을 확인하세요.'}, status_code=503)

    @app.post('/api/shutdown')
    def stop():
        if shutdown is None:
            return JSONResponse({'detail':'이 실행 모드에서는 종료할 수 없습니다.'},status_code=409)
        shutdown()
        return {'stopping':True}

    app.mount('/', StaticFiles(directory=Path(__file__).parent/'static', html=True), name='ui')
    return app
