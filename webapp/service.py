"""Application services for the single local web UI. No Tk widgets or callbacks."""
import csv
import hashlib
import io
import json
import math
import queue
import re
import sqlite3
import threading
import copy
import tempfile
import urllib.parse
from contextlib import contextmanager, closing
from datetime import date, datetime, timedelta
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import business_core as core
import daily_comparison
import dashboard_read
import gross_margin
import margin_management
import inbound_core
import inventory_core as rocket_inventory
import rocket_sales

TABLES={'products','sales','inbounds','model_master','option_model_map','unmatched_options',
        'sales_pending','fulfillment_rates','margin_refs','product_events','product_exposure_history','gross_margin_profiles'}
SETTINGS={'display_multitap_only','product_hide_rocket','commission_rate','rg_lead_days','rg_target_days','rg_safety_days','api_vendor_id'}


def fingerprint(row):
    return hashlib.sha256(json.dumps(dict(row),sort_keys=True,default=str).encode()).hexdigest()


def finite(value, nullable=True, integer=False, negative=False):
    if value in ('',None) and nullable:return None
    try: n=float(str(value).replace(',',''))
    except (ValueError,TypeError):raise ValueError('숫자를 올바르게 입력하세요.')
    if not math.isfinite(n) or (not negative and n<0) or (integer and not n.is_integer()):
        raise ValueError('수량·금액의 범위를 확인하세요.')
    return int(n) if integer else n


class RequestTransaction:
    """Keep legacy helpers' commits inside the enclosing HTTP transaction."""
    def __init__(self,connection):self.raw=connection
    def __getattr__(self,name):return getattr(self.raw,name)
    def commit(self):pass
    def rollback(self):raise sqlite3.OperationalError('작업을 취소했습니다.')
    def __enter__(self):return self
    def __exit__(self,*args):return False


class Application:
    def __init__(self,path):
        self.path=Path(path).resolve()
        if not self.path.is_file():raise FileNotFoundError('기존 DB가 없습니다.')
        self.lock=threading.RLock()
        self.cancel_event=threading.Event()
        self.job={'busy':False,'message':'대기 중','result':{},'errors':[]}
        self.ensure_inbound_schema()

    def ensure_inbound_schema(self):
        """v0.7.0 additive tables only. Existing tables and rows are not touched."""
        with closing(sqlite3.connect(self.path,timeout=30)) as conn:
            conn.execute('PRAGMA busy_timeout=30000')
            with conn:inbound_core.ensure_schema(conn)

    @contextmanager
    def connection(self,write=False):
        # A request/worker owns its own connection. No cross-thread SQLite objects.
        with self.lock if write else _nullcontext():
            if write and self.job['busy']:raise ValueError('API 갱신 중입니다. 완료 후 수정하세요.')
            db=core.Database(self.path,ensure_schema=False)
            raw=db.conn
            try:
                if write:
                    raw.execute('BEGIN IMMEDIATE')
                    db.conn=RequestTransaction(raw)
                else:
                    raw.execute('PRAGMA query_only=ON');raw.execute('BEGIN')
                yield db,core.BusinessService(db)
                if write:raw.commit()
            except Exception:
                raw.rollback();raise
            finally:db.close()

    def backup(self):
        folder=self.path.parent/'backups';folder.mkdir(exist_ok=True)
        path=folder/('web-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.db')
        with closing(sqlite3.connect(self.path.as_uri()+'?mode=ro',uri=True)) as src:
            with closing(sqlite3.connect(path)) as dest:src.backup(dest)
        return path

    def rows(self,table,export=False):
        if table not in TABLES:raise ValueError('허용되지 않은 자료입니다.')
        with self.connection() as (db,s):
            if table=='products' and not export:
                rows=s._visible_product_rows()
                if db.setting('product_hide_rocket','1')=='1':rows=[r for r in rows if r['fulfillment_type']!='로켓그로스']
            else:rows=db.query('SELECT * FROM '+table)
            if table=='sales' and not export and s.multitap_only_enabled():
                allowed=set(s.visible_models());source=rocket_sales.SOURCE_PREFIX+db.setting('api_vendor_id').strip()
                rows=[r for r in rows if r['model'] in allowed or (not str(r['model'] or '').strip() and r['source']==source)]
            result=[dict(core.pricing.enrich(db,r) if table=='products' else r,_version=fingerprint(r)) for r in rows]
            if table in ('sales','inbounds','model_master','option_model_map','unmatched_options','sales_pending') and not export:
                self.search_metadata(db,result)
            return result

    @staticmethod
    def search_metadata(db,rows):
        """Search catalog IDs without assigning another option's IDs to a ledger row."""
        by_option={};by_model={}
        mappings=core.read_models.option_models(db.conn)
        fields=('model','product_name','display_name','option_name','option_id','registered_product_id','exposed_product_id','seller_product_item_id','external_sku_id')
        for p in db.query('SELECT * FROM products'):
            oid=str(p['option_id'] or '').strip();model=str(p['model'] or mappings.get(oid,'')).strip()
            if oid:by_option.setdefault(oid,[]).append(p)
            if model:by_model.setdefault(model,[]).append(p)
        for row in rows:
            oid=str(row.get('option_id') or '').strip()
            related=by_option.get(oid,[]) if oid else by_model.get(str(row.get('model') or '').strip(),[])
            row['_search_fields']={k:' '.join(dict.fromkeys([str(row.get(k) or ''),*[str(dict(p).get(k) or '') for p in related]])) for k in fields}
            row['_search_fields']['other']=' '.join(str(v or '') for k,v in row.items() if not k.startswith('_'))

    def dashboard(self,include_ack=False):
        with self.connection() as (db,s):
            rows=s._visible_product_rows();hist=s._exposure_history_map()
            events=s._product_event_rows(False,100000)
            count={'total':len(rows),'selling':0,'soldout':0,'stopped':0,'api_errors':0,'rocket':0,
                   'missing_exposure':0,'missing_status':0,'missing_model':0}
            for r in rows:
                for key,status in [('selling','판매중'),('soldout','품절'),('stopped','판매중지')]:count[key]+=r['sale_status']==status
                count['api_errors']+=bool(str(r['sale_status_error'] or '').strip())
                count['rocket']+=r['fulfillment_type']=='로켓그로스'
                count['missing_exposure']+=not str(r['exposed_product_id'] or '').strip()
                count['missing_status']+=(r['sale_status'] or '미확인')=='미확인'
                count['missing_model']+=not str(r['model'] or '').strip()
            count['history_changed']=sum(len(hist.get(key,[]))>1 for key in {s._exposure_option_key(r) for r in rows})
            count['exposure_alerts']=sum(e['event_type']=='exposure_id' for e in events)
            count['status_alerts']=sum(e['event_type']=='sale_status' for e in events)
            return dict(counts=count,products=[core.pricing.enrich(db,r) for r in rows],events=[dict(r) for r in s._product_event_rows(include_ack,500)],
                        multitap_only=s.multitap_only_enabled(),product_sync=db.setting('api_last_sync','없음'),
                        status_sync=db.setting('api_last_sale_status_sync','없음'),sync_errors=db.setting('api_last_sync_errors','0'))

    def inventory(self):
        with self.connection() as (db,s):
            rows=rocket_inventory.build_rows(s)
            planned=inbound_core.planned_by_option(db.conn)
            for row in rows:
                row['urgent']=rocket_inventory.urgent_stock(row)
                # Shown beside the manual 입고중 value; never added to stock, 입고중 or 권장입고.
                entry=planned.get(str(row.get('option_id') or ''))
                row['planned_inbound']=entry['quantity'] if entry else None
                row['planned_inbound_state']=('수량 미입력 포함' if not entry['complete'] else '입고 건 '+str(entry['shipments'])+'건') if entry else '등록 없음'
                row['planned_inbound_date']=entry['next_date'] if entry else None
            self.profile_versions(db,[r['gross'] for r in rows])
            return rows

    def margin(self,method='로켓그로스'):
        if method not in margin_management.METHODS:raise ValueError('판매방식을 확인하세요.')
        with self.connection() as (db,s):
            return [margin_management.snapshot(db,r,fingerprint) for r in s._visible_product_rows() if r['fulfillment_type']==method]

    def margin_edit(self,payload,save=False):
        return margin_management.edit(self,payload,fingerprint,finite,save)

    @staticmethod
    def profile_versions(db,rows):
        profiles={r['model']:fingerprint(r) for r in db.query('SELECT * FROM gross_margin_profiles')}
        for row in rows:row['_profile_version']=profiles.get(row['model'],'absent')

    def compare(self,base,previous):
        with self.connection() as (db,s):
            result=dashboard_read.compare(db,s,base,previous)
            self.search_metadata(db,result['rows'])
            return result

    def operations_dashboard(self):
        with self.connection() as (db,s):
            result=dashboard_read.build(db,s)
            self.search_metadata(db,result['comparison']['rows'])
            return result

    def product_candidates(self,option_id,method='로켓그로스'):
        with self.connection() as (db,s):
            rows=dashboard_read.candidates(db,option_id,method)
            for row in rows:
                original=db.one('SELECT * FROM products WHERE id=?',(row['id'],))
                row['_version']=fingerprint(original)
            return rows

    def coverage(self):
        last=rocket_sales.today_kst()-timedelta(days=1)
        with self.connection() as (db,s):return rocket_sales.coverage_status(db.conn,db.setting('api_vendor_id'),(last-timedelta(days=29)).isoformat(),last.isoformat())

    def history(self,row_id):
        with self.connection() as (db,s):
            row=db.one('SELECT * FROM products WHERE id=?',(row_id,))
            if not row:raise ValueError('상품이 없습니다.')
            return {'product':dict(core.pricing.enrich(db,row),_version=fingerprint(row)),
                    'exposure':[dict(r) for r in s._exposure_history_rows(row)],
                    'events':[dict(r) for r in db.query('SELECT * FROM product_events WHERE product_row_id=? ORDER BY id DESC',(row_id,))],
                    'link':s._resolved_product_link(row)}

    def save_product(self,payload):
        with self.connection(True) as (db,s):
            row=db.one('SELECT * FROM products WHERE id=?',(payload.get('id'),)) if payload.get('id') else None
            if payload.get('id') and (not row or payload.get('_version')!=fingerprint(row)):
                raise ValueError('상품이 변경됐습니다. 새로고침 후 다시 수정하세요.')
            fields=[f[0] for f in s.product_fields()]
            values={k:payload.get(k, row[k] if row else '') for k in fields}
            if not str(values['model']).strip():raise ValueError('모델명을 입력하세요.')
            if values['fulfillment_type'] not in ('판매자배송','로켓그로스') or values['sale_status'] not in ('미확인','판매중','품절','판매중지'):
                raise ValueError('배송방식·판매상태를 확인하세요.')
            for key in ('option_id','registered_product_id','exposed_product_id'):
                values[key]=str(values[key] or '').strip()
                if values[key] and (not values[key].isascii() or not values[key].isdigit()):raise ValueError('상품·옵션 ID는 숫자로 입력하세요.')
            if row and values['option_id']!=str(row['option_id'] or ''):
                raise ValueError('기존 옵션 ID는 바꿀 수 없습니다. 새 옵션으로 추가하세요.')
            for key in ('sale_price','coupon_price','map_price'):values[key]=finite(values[key])
            conflict=db.one("SELECT id FROM products WHERE option_id=? AND id<>? AND model<>? AND model<>''",(values['option_id'],row['id'] if row else -1,values['model'])) if values['option_id'] else None
            if conflict:raise ValueError('동일 옵션 ID에 다른 모델이 연결되어 있습니다. 모델 연결을 먼저 확인하세요.')
            values['link']=str(values['link'] or '').strip()
            if row and values['exposed_product_id']!=str(row['exposed_product_id'] or '') and values['link']==str(row['link'] or ''):
                old_canonical=s._coupang_product_link(row['exposed_product_id'],'',row['option_id'])
                if not values['link'] or values['link']==old_canonical:
                    values['link']=s._coupang_product_link(values['exposed_product_id'],'',values['option_id'])
                else:raise ValueError('수동 링크가 있습니다. 노출 ID와 링크를 함께 확인해 수정하세요.')
            if values['link'] and (not row or values['link']!=str(row['link'] or '')):
                match=re.fullmatch(r'https://(?:www\.)?coupang\.com/vp/products/(\d+)(?:\?[^#]*)?',values['link'])
                if not match:raise ValueError('쿠팡 상품 링크를 입력하세요.')
                query=urllib.parse.parse_qs(urllib.parse.urlsplit(values['link']).query)
                if query.get('vendorItemId')!=[values['option_id']]:raise ValueError('링크의 옵션 ID가 선택한 옵션과 다릅니다.')
                if values['exposed_product_id'] and match[1]!=values['exposed_product_id']:raise ValueError('링크와 노출상품 ID가 다릅니다.')
            values['price_diff']=core.pricing.price_diff(values['sale_price'],values['coupon_price'],values['map_price'])
            if row:
                db.conn.execute('UPDATE products SET '+','.join(k+'=?' for k in values)+',updated_at=CURRENT_TIMESTAMP WHERE id=?',[*values.values(),row['id']])
                for event,key in [('exposure_id','exposed_product_id'),('sale_status','sale_status')]:
                    s._record_product_event(db,event,row,row[key],values[key],'manual')
                row_id=row['id']
            else:
                row_id=db.conn.execute('INSERT INTO products('+','.join(values)+') VALUES ('+','.join('?' for _ in values)+')',list(values.values())).lastrowid
            if values['exposed_product_id']:
                s._record_exposure(db,values['option_id'],row['seller_product_item_id'] if row else '',values['registered_product_id'],values['exposed_product_id'],values['model'],values['option_name'],'manual',row_id)
            core.pricing.mark(db,row_id,'manual',**({'coupon_source':'manual'} if 'coupon_price' in payload and (not row or values['coupon_price']!=row['coupon_price']) else {}),**({'map_source':'manual'} if 'map_price' in payload and (not row or values['map_price']!=row['map_price']) else {}))
            if 'sale_price' in payload and (not row or values['sale_price']!=core.pricing.enrich(db,row)['sale_price']):
                core.pricing.mark(db,row_id,'manual',manual_sale_price=values['sale_price'],observed_sale_price=margin_management.metadata(db,row_id).get('observed_sale_price',row['sale_price'] if row else None),sale_source='수동',manual_price_at=datetime.now().isoformat())
            if values['option_id'] and (not row or values['model']!=row['model']):
                db.conn.execute("INSERT OR REPLACE INTO option_model_map(option_id,model,source) VALUES (?,?,'manual')",(values['option_id'],values['model']))
            return {'id':row_id}

    def delete(self,table,items):
        if table not in {'products','sales','inbounds'} or not items:raise ValueError('삭제할 항목을 선택하세요.')
        with self.connection(True) as (db,s):
            for item in items:
                row=db.one('SELECT * FROM '+table+' WHERE id=?',(item['id'],))
                if not row or fingerprint(row)!=item.get('_version'):raise ValueError('자료가 변경됐습니다. 새로고침하세요.')
            self.backup()
            db.conn.executemany('DELETE FROM '+table+' WHERE id=?',[(r['id'],) for r in items])
        return {'deleted':len(items)}

    def acknowledge(self,ids):
        with self.connection(True) as (db,s):
            db.conn.executemany('UPDATE product_events SET acknowledged_at=CURRENT_TIMESTAMP WHERE id=?',[(int(i),) for i in ids])
        return {'updated':len(ids)}

    def pending(self,payload):
        if not payload.get('option_ids'):raise ValueError('옵션을 선택하세요.')
        with self.connection(True) as (db,s):
            rocket_inventory.save_pending(db.conn,db.setting('api_vendor_id'),payload['option_ids'],payload['quantity'],payload.get('pack',1),payload.get('note',''))
        return {'saved':True}

    def inbound(self,payload):
        day=date.fromisoformat(payload['inbound_date']).isoformat()
        model=str(payload.get('model','')).strip()
        if not model:raise ValueError('모델명이 필요합니다.')
        quantity=finite(payload.get('quantity'),False,True)
        with self.connection(True) as (db,s):
            db.conn.execute('INSERT INTO inbounds(inbound_date,category,model,quantity,memo) VALUES (?,?,?,?,?)',
                (day,payload.get('category',''),model,quantity,payload.get('memo','')))
        return {'saved':True}

    # ------------------------------------------------------------ v0.7.0 inbound shipments
    def inbound_overview(self):
        with self.connection() as (db,s):
            today=inbound_core.today_kst()
            shipments=inbound_core.list_shipments(db.conn,today)
            centers=sorted({x['center'] for x in shipments if x['center']})
            return {'today':today.isoformat(),'summary':inbound_core.summary(shipments,today),'shipments':shipments,
                    'rules':inbound_core.rules(db.conn),'centers':centers,'statuses':list(inbound_core.STATUSES)}

    def inbound_save(self,payload):
        with self.connection(True) as (db,s):
            if payload.get('id'):
                return inbound_core.update(db.conn,int(payload['id']),payload,payload.get('_version'))
            return {'id':inbound_core.create(db.conn,payload,'manual')}

    def inbound_delete(self,payload):
        with self.connection(True) as (db,s):
            shipment_id=int(payload.get('id') or 0)
            if inbound_core.shipment_version(db.conn,shipment_id)!=payload.get('_version'):
                raise ValueError('입고 건이 변경됐거나 없습니다. 새로고침하세요.')
            self.backup()
            inbound_core.delete(db.conn,shipment_id,payload.get('_version'))
        return {'deleted':1}

    def inbound_status(self,payload):
        targets=payload.get('shipments')
        if not isinstance(targets,list):raise ValueError('상태를 바꿀 입고 건을 선택하세요.')
        with self.connection(True) as (db,s):
            self.backup()
            return inbound_core.set_status(db.conn,targets,payload.get('status'),payload.get('arrived_date'))

    def inbound_events(self,shipment_id):
        with self.connection() as (db,s):return inbound_core.events(db.conn,shipment_id)

    def inbound_rule(self,payload):
        with self.connection(True) as (db,s):
            if payload.get('delete'):inbound_core.delete_rule(db.conn,payload.get('model'))
            else:inbound_core.save_rule(db.conn,payload.get('model'),payload.get('units_per_box'),payload.get('memo',''))
        return {'saved':True}

    def inbound_history(self):
        with self.connection() as (db,s):
            rows=inbound_core.history(db.conn)
            versions={r['id']:fingerprint(r) for r in db.query('SELECT * FROM inbounds')}
            for row in rows:
                if 'legacy_id' in row:row['_legacy_version']=versions.get(row['legacy_id'])
            return rows

    def catalog_options(self):
        """Rocket Growth options for all inbound pickers and auto-match. Read-only."""
        with self.connection() as (db,s):
            known=inbound_core.catalog(db.conn)
            rows=db.query("SELECT option_id,product_name,option_name,model,fulfillment_type FROM products WHERE COALESCE(TRIM(option_id),'')<>'' AND TRIM(COALESCE(fulfillment_type,''))='로켓그로스' ORDER BY product_name,option_name")
            seen=set();result=[]
            for r in rows:
                oid=str(r['option_id']).strip()
                if oid in seen:continue
                seen.add(oid);entry=known.get(oid,{})
                result.append({'option_id':oid,'product_name':r['product_name'] or '','option_name':r['option_name'] or '',
                               'model':entry.get('model',''),'model_ambiguous':len(entry.get('models',()))>1,'fulfillment_type':r['fulfillment_type'] or ''})
            return result

    @staticmethod
    def table_rows(content,filename):
        if len(content)>20*1024*1024:raise ValueError('파일은 20MB 이하로 지정하세요.')
        if str(filename).lower().endswith(('.xlsx','.xlsm')):
            from openpyxl import load_workbook
            wb=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
            try:return [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
            finally:wb.close()
        try:text=content.decode('utf-8-sig')
        except UnicodeDecodeError:text=content.decode('cp949')
        return list(csv.reader(io.StringIO(text)))

    def inbound_import_preview(self,content,filename):
        rows=self.table_rows(content,filename)
        with self.connection() as (db,s):return inbound_core.preview(db.conn,rows)

    def inbound_import_commit(self,content,filename,decisions):
        rows=self.table_rows(content,filename)
        with self.connection(True) as (db,s):
            self.backup()
            return inbound_core.commit_import(db.conn,rows,decisions or {},str(filename))

    def profile(self,payload):
        model=str(payload.get('model','')).strip()
        if not model:raise ValueError('모델을 지정하세요.')
        size=gross_margin.parse_coupang_size(payload.get('copied_size','')) or gross_margin.normalize_size(payload.get('size_type'))
        if payload.get('copied_size') and not gross_margin.parse_coupang_size(payload['copied_size']):raise ValueError('극소형·소형·중형 등의 사이즈형을 포함해 붙여넣으세요.')
        cost=finite(payload.get('manual_cost'))
        if cost is not None and cost<=0:raise ValueError('원가는 0보다 커야 합니다.')
        if payload.get('size_type') and not size:raise ValueError('사이즈형을 확인하세요.')
        with self.connection(True) as (db,s):
            current=db.one('SELECT * FROM gross_margin_profiles WHERE model=?',(model,))
            if '_profile_version' in payload and payload['_profile_version']!=(fingerprint(current) if current else 'absent'):
                raise ValueError('원가·사이즈가 변경됐습니다. 창을 다시 열어 수정하세요.')
            changes={}
            if cost is not None:changes.update(manual_cost=cost,cost_source='수동 입력')
            if size:changes.update(size_type=size,source='manual')
            if changes:
                fields=['model',*changes]
                db.conn.execute('INSERT INTO gross_margin_profiles('+','.join(fields)+') VALUES ('+','.join('?' for _ in fields)+') '
                    'ON CONFLICT(model) DO UPDATE SET '+','.join(k+'=excluded.'+k for k in changes)+',updated_at=CURRENT_TIMESTAMP',
                    [model,*changes.values()])
        return {'saved':True,'size':size}

    def mapping(self,action,payload):
        with self.connection(True) as (db,s):
            if action=='auto':self.backup();return s._auto_repair_model_links(db)
            if action=='rebuild':return s._sync_option_model_map_from_products()
            model=str(payload.get('model','')).strip(); ids=payload.get('option_ids',[])
            if not model or not ids:raise ValueError('모델명과 옵션을 지정하세요.')
            for oid in ids:
                db.conn.execute("INSERT INTO option_model_map(option_id,model,source,updated_at) VALUES (?,?,'manual',CURRENT_TIMESTAMP) ON CONFLICT(option_id) DO UPDATE SET model=excluded.model,source='manual',updated_at=CURRENT_TIMESTAMP",(oid,model))
                db.conn.execute("UPDATE products SET model=?,updated_at=CURRENT_TIMESTAMP WHERE option_id=? AND COALESCE(TRIM(model),'')=''",(model,oid))
            return s._materialize_pending_sales(ids)

    def sale(self,payload):
        day=date.fromisoformat(payload['sale_date']).isoformat(); model=str(payload.get('model','')).strip()
        if not model:raise ValueError('모델명이 필요합니다.')
        method=payload.get('method','로켓그로스')
        if method not in ('로켓그로스','판매자배송'):raise ValueError('판매방식을 확인하세요.')
        values=[finite(payload.get(k),False,integer=k!='revenue',negative=True) for k in ('revenue','orders','quantity')]
        with self.connection(True) as (db,s):
            rocket_sales.prefer_external_sale(db.conn,day,model,method,payload.get('option_id',''))
            db.conn.execute('INSERT INTO sales(sale_date,model,method,revenue,orders,quantity,option_id,source) VALUES (?,?,?,?,?,?,?,?)',
                (day,model,method,*values,payload.get('option_id',''),'manual'))
        return {'saved':True}

    def settings(self):
        with self.connection() as (db,s):
            result={k:db.setting(k) for k in SETTINGS}
            result.update(access_key_saved=bool(db.setting('api_access_key_enc')),secret_key_saved=bool(db.setting('api_secret_key_enc')))
            return result

    def save_settings(self,payload):
        with self.connection(True) as (db,s):
            for key,value in payload.items():
                if key in ('access_key','secret_key'):
                    if value:db.conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)',('api_'+key+'_enc',core.protect_secret(value)))
                elif key in SETTINGS:
                    if key in ('display_multitap_only','product_hide_rocket') and str(value) not in ('0','1'):raise ValueError('표시 설정을 확인하세요.')
                    if key in ('rg_lead_days','rg_target_days','rg_safety_days'):finite(value,False,True)
                    if key=='commission_rate' and not 0<=finite(value,False)<=100:raise ValueError('수수료는 0~100%입니다.')
                    db.conn.execute('INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)',(key,str(value)))
                else:raise ValueError('허용되지 않은 설정입니다.')
        return {'saved':True}

    def import_file(self,kind,content,filename,day,year,sheets=None,allow_duplicates=False):
        if len(content)>50*1024*1024:raise ValueError('파일은 50MB 이하로 지정하세요.')
        with self.connection(True) as (db,s):
            self.backup()
            if kind=='csv':
                try:text=content.decode('utf-8-sig')
                except UnicodeDecodeError:text=content.decode('cp949')
                digest=hashlib.sha256(content).hexdigest()
                key='sales_csv_import:'+digest
                if db.setting(key):return {'inserted':0,'duplicate':True,'message':'이미 가져온 동일 CSV입니다. 기존 기록을 유지했습니다.'}
                prepared=[];errors=[]
                for line,row in enumerate(csv.DictReader(io.StringIO(text)),2):
                    try:
                        d=inbound_core.iso_date(row.get('날짜') or row.get('sale_date'))
                        model=str(row.get('모델명') or row.get('옵션명') or row.get('model') or '').strip()
                        if not d or not model:raise ValueError('날짜와 모델명이 필요합니다.')
                        method=row.get('판매방식') or row.get('method') or '로켓그로스'
                        if method not in ('로켓그로스','판매자배송'):raise ValueError('판매방식을 확인하세요.')
                        oid=str(row.get('옵션 ID') or row.get('옵션ID') or row.get('option_id') or '').strip()
                        revenue=finite(row.get('매출(원)') or row.get('매출') or row.get('revenue') or 0,False)
                        orders=finite(row.get('주문') or row.get('orders') or 0,False,True)
                        qty=finite(row.get('판매량') or row.get('quantity') or 0,False,True)
                        prepared.append((d,model,method,revenue,orders,qty,oid,row.get('쿠팡 옵션명') or row.get('option_name') or '','csv'))
                    except ValueError as exc:errors.append(f'{line}행: {exc}')
                if errors:raise ValueError('CSV 전체 저장 취소 — '+ '; '.join(errors))
                if not prepared:raise ValueError('가져올 매출 행이 없습니다.')
                for record in prepared:
                    d,model,method,_,_,_,oid,_,_=record
                    rocket_sales.prefer_external_sale(db.conn,d,model,method,oid)
                    db.conn.execute('INSERT INTO sales(sale_date,model,method,revenue,orders,quantity,option_id,option_name,source) VALUES (?,?,?,?,?,?,?,?,?)',record)
                db.conn.execute('INSERT INTO settings(key,value) VALUES (?,?)',(key,json.dumps({'filename':filename,'source':'csv','rows':len(prepared),'at':datetime.now().isoformat()})))
                return {'inserted':len(prepared),'duplicate':False,'skipped':0}
            from openpyxl import load_workbook
            wb=load_workbook(io.BytesIO(content),read_only=True,data_only=True)
            results={}
            try:
                if kind=='daily':
                    date.fromisoformat(day)
                    legacy=db.one("SELECT COUNT(*) FROM sales WHERE sale_date=? AND COALESCE(TRIM(option_id),'')=''",(day,))[0]
                    if legacy and not allow_duplicates:
                        raise ValueError(f'{day}에 옵션 ID 없는 기존 매출 {legacy}건이 있습니다. 중복 합계 가능성을 확인하고 “기존 합계 중복 가능성 확인”을 선택하세요.')
                    s._sync_option_model_map_from_products();s._auto_repair_model_links(db)
                for ws in wb.worksheets:
                    if kind=='workbook' and sheets is not None and ws.title not in sheets:continue
                    if kind=='models':r=s._import_model_master_sheet(ws,filename)
                    elif kind=='daily':r=s._import_coupang_sales_sheet(ws,day,filename)
                    elif kind=='workbook' and ws.title=='등록관리':r=s._import_excel_products(ws)
                    elif kind=='workbook' and ws.title=='그로스 입고 관리':r=s._import_excel_inbounds(ws,int(year))
                    elif kind=='workbook' and ws.title=='일일 매출':r=s._import_excel_sales(ws)
                    else:continue
                    if r is not None:results[ws.title]=r
                    if kind=='daily' and r is not None:break
                if not results:raise ValueError('지원되는 시트·열을 찾지 못했습니다.')
                if kind in ('models','workbook'):s._sync_option_model_map_from_products();s._auto_repair_model_links(db)
                if kind=='daily':db.set_setting('sales_insights_last_import',datetime.now().isoformat(timespec='seconds'))
            finally:wb.close()
            return results

    def reset(self,confirmation):
        if confirmation!='초기화':raise ValueError('초기화를 입력하세요.')
        starter=core.STARTER_DB
        if not starter.is_file():raise ValueError('원본 초기 DB가 없습니다. 기존 DB는 변경하지 않았습니다.')
        with self.lock:
            if self.job['busy']:raise ValueError('API 조회를 완료하거나 취소하세요.')
            with tempfile.TemporaryDirectory(dir=self.path.parent) as folder:
                prepared=Path(folder)/'prepared.db'
                with closing(sqlite3.connect(starter.resolve().as_uri()+'?mode=ro',uri=True)) as src:
                    with closing(sqlite3.connect(prepared)) as dest:src.backup(dest)
                db=core.Database(prepared)
                try:
                    with db.conn:inbound_core.ensure_schema(db.conn)
                    if db.one('PRAGMA integrity_check')[0]!='ok':raise ValueError('초기 DB 검증에 실패했습니다.')
                    backup=self.backup()
                    with closing(sqlite3.connect(self.path,timeout=30)) as target:db.conn.backup(target)
                finally:db.close()
        return {'reset':True,'backup':backup.name}

    def start_sync(self,payload):
        scope=payload.get('scope','all')
        if scope not in ('all','products','inventory','orders','test'):raise ValueError('조회 범위를 확인하세요.')
        last=rocket_sales.today_kst()-timedelta(days=1)
        start=payload.get('start',(last-timedelta(days=29)).isoformat());end=payload.get('end',last.isoformat())
        if scope in ('all','orders'):rocket_sales.validate_period(start,end)
        with self.lock:
            if self.job['busy']:raise ValueError('이미 조회 중입니다.')
            with self.connection() as (db,s):credentials=s._credentials_from_db()
            if not all(credentials):raise ValueError('API 설정을 먼저 저장하세요.')
            self.cancel_event.clear();self.job={'busy':True,'message':'조회 시작','result':{},'errors':[]}
        def worker():
            db=None
            try:
                db=core.Database(self.path,ensure_schema=False);service=core.BusinessService(db)
                api=core.CoupangAPI(*credentials);api.cancel_event=self.cancel_event
                def progress(message):self.job['message']=str(message)
                api.progress=progress
                service.api_queue=type('Progress',(),{'put':lambda _,msg:progress(msg[1])})()
                for part in (['inventory','orders','products'] if scope=='all' else [scope]):
                    api.check_cancelled()
                    try:
                        if part=='inventory':
                            rows=rocket_inventory.fetch_inventory(api,progress);api.check_cancelled()
                            rocket_inventory.save_snapshot(db.conn,api.vendor_id,rows);r={'options':len(rows)}
                        elif part=='orders':r=rocket_sales.collect_orders(db.conn,api,start,end,progress,force=bool(payload.get('force')))
                        elif part=='products':r=service._sync_product_data(api,db);rocket_sales.rebuild_sales(db.conn,api.vendor_id);db.conn.commit()
                        else:r=api.test_connection()
                        if part=='products':r['matching_audit']=core.pricing.audit_models(db)
                        self.job['result'][part]=r
                    except core.CoupangAPICancelled:raise
                    except rocket_sales.CollectionError as exc:
                        self.job['result'][part]=exc.result
                        if isinstance(exc.cause,core.CoupangAPICancelled):raise exc.cause
                        self.job['errors'].append(str(exc))
                    except Exception as exc:
                        self.job['errors'].append(str(exc))
                        core.LOGGER.error('웹 API 작업 실패: %s (상세 내용은 인증된 작업 상태에서 확인)',part)
                self.job['message']='일부 실패 · 완료된 자료는 저장됨' if self.job['errors'] else '조회 완료'
            except core.CoupangAPICancelled:self.job['message']='조회 취소 · 완료된 날짜는 저장됨'
            except Exception as exc:
                self.job['message']='조회 실패';self.job['errors'].append(str(exc))
                core.LOGGER.error('웹 API 작업 초기화 실패')
            finally:
                if db:db.close()
                self.job['busy']=False
        threading.Thread(target=worker,daemon=True,name='CoupangWebSync').start()
        return self.job_status()

    def job_status(self):
        result=copy.deepcopy(self.job)
        with self.connection() as (db,s):
            secrets=s._credentials_from_db()[1:]
        def clean(value):
            if isinstance(value,dict):return {k:clean(v) for k,v in value.items()}
            if isinstance(value,(list,tuple)):return [clean(v) for v in value]
            if isinstance(value,str):
                for secret in secrets:
                    if secret:value=value.replace(secret,'[숨김]')
            return value
        return clean(result)

    def open_local(self,kind):
        import os
        locations={'data':self.path.parent,'logs':core.LOG_DIR,'today':core.LOG_FILE}
        if kind not in locations:raise ValueError('허용되지 않은 위치입니다.')
        path=locations[kind]
        if not path.exists():raise ValueError('아직 생성된 파일이 없습니다.')
        os.startfile(str(path))
        return {'opened':True}


@contextmanager
def _nullcontext():yield
