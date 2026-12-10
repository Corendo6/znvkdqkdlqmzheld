import pricing
# -*- coding: utf-8 -*-
"""Shared business logic extracted from v0.5.0. No desktop UI is initialized."""
import base64
import csv
import difflib
import hashlib
import hmac
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import queue
import re
import shutil
import sqlite3
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path
import api_query
import revenue_exposure
import exposure_lookup
import inventory_core as rocket_inventory
import rocket_sales
import gross_margin
import read_models
import product_search

APP_NAME = "쿠팡 관리 프로그램"
VERSION = "0.8.2"


def resource_path(*parts):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base.joinpath(*parts)


def user_data_dir():
    if os.environ.get("COUPANG_MANAGER_PORTABLE") == "1":
        p = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent / "userdata"
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", Path.home())) / "CoupangManager"
    else:
        p = Path.home() / ".coupang_manager"
    p.mkdir(parents=True, exist_ok=True)
    return p


DATA_DIR = user_data_dir()
DB_PATH = DATA_DIR / "coupang_manager.db"
STARTER_DB = resource_path("data", "starter.db")
LOG_DIR = DATA_DIR / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / f"coupang_manager_{datetime.now():%Y-%m-%d}.log"
LOG_RETENTION_DAYS = 7
LOG_MAX_BYTES = 2_000_000
LOG_BACKUP_COUNT = 2
DEBUG_DIR = DATA_DIR / "debug"
DEBUG_DIR.mkdir(parents=True, exist_ok=True)


def cleanup_old_logs():
    """Keep useful logs without letting the log folder grow forever."""
    cutoff = datetime.now() - timedelta(days=LOG_RETENTION_DAYS)
    for path in LOG_DIR.glob("coupang_manager_*.log*"):
        try:
            if datetime.fromtimestamp(path.stat().st_mtime) < cutoff:
                path.unlink()
        except Exception:
            pass


_REDACT_SECRETS=set()
def remember_secret(value):
    if value:_REDACT_SECRETS.add(value)
    return value

class SecretFormatter(logging.Formatter):
    def format(self,record):
        text=super().format(record)
        for secret in sorted(_REDACT_SECRETS,key=len,reverse=True):text=text.replace(secret,'[숨김]')
        return text

def setup_logger():
    logger = logging.getLogger("CoupangManager")
    if logger.handlers:
        return logger
    cleanup_old_logs()
    logger.setLevel(logging.DEBUG)
    # Date-separated log, 2 MB per segment, current + two backups (about 6 MB/day max).
    handler = RotatingFileHandler(LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8")
    handler.setFormatter(SecretFormatter("%(asctime)s [%(levelname)s] %(threadName)s - %(message)s"))
    logger.addHandler(handler)
    logger.propagate = False
    return logger


LOGGER = setup_logger()


def ensure_database():
    if not DB_PATH.exists():
        if not STARTER_DB.exists():
            raise FileNotFoundError(f"초기 DB를 찾을 수 없습니다: {STARTER_DB}")
        shutil.copy2(STARTER_DB, DB_PATH)


def money(v):
    try:
        return f"{float(v):,.0f}"
    except Exception:
        return "0"


def num(v, default=0.0):
    try:
        if v in (None, ""):
            return default
        return float(str(v).replace(",", ""))
    except Exception:
        return default


def excelish_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return date.today()


def protect_secret(value):
    """Fail closed: new secrets require Windows DPAPI."""
    value = remember_secret(value or "")
    if not value:
        return ""
    if os.name != "nt":
        raise ValueError("Windows DPAPI 암호화에 실패했습니다. 키를 저장하지 않았습니다.") from None
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

        raw = value.encode("utf-8")
        raw_buf = ctypes.create_string_buffer(raw)
        in_blob = DATA_BLOB(len(raw), ctypes.cast(raw_buf, ctypes.POINTER(ctypes.c_byte)))
        out_blob = DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)
        )
        if not ok:
            raise ctypes.WinError()
        encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
    except Exception:
        raise ValueError("Windows DPAPI 암호화에 실패했습니다. 키를 저장하지 않았습니다.") from None


def unprotect_secret(value):
    value = value or ""
    if not value:
        return ""
    if value.startswith("plain64:"):
        try:
            return remember_secret(base64.b64decode(value.split(":", 1)[1]).decode("utf-8"))
        except Exception:
            return ""
    if not value.startswith("dpapi:"):
        return remember_secret(value)
    if os.name != "nt":
        return ""
    try:
        import ctypes
        from ctypes import wintypes

        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]

        encrypted = base64.b64decode(value.split(":", 1)[1])
        enc_buf = ctypes.create_string_buffer(encrypted)
        in_blob = DATA_BLOB(len(encrypted), ctypes.cast(enc_buf, ctypes.POINTER(ctypes.c_byte)))
        out_blob = DATA_BLOB()
        ok = ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)
        )
        if not ok:
            raise ctypes.WinError()
        raw = ctypes.string_at(out_blob.pbData, out_blob.cbData)
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)
        return remember_secret(raw.decode("utf-8"))
    except Exception:
        return ""


class CoupangAPIError(RuntimeError):
    def __init__(self, message, stop_sync=False):
        super().__init__(message)
        self.stop_sync = stop_sync


class CoupangAPICancelled(CoupangAPIError):
    def __init__(self):
        super().__init__('사용자가 API 작업을 취소했습니다.', stop_sync=True)


class CoupangAPI:
    HOST = "https://api-gateway.coupang.com"
    PRODUCT_LIST_PATH = "/v2/providers/seller_api/apis/api/v1/marketplace/seller-products"
    REVENUE_PATH = "/v2/providers/openapi/apis/api/v1/revenue-history"
    ITEM_INVENTORY_PATH = "/v2/providers/seller_api/apis/api/v1/marketplace/vendor-items/{vendorItemId}/inventories"
    _rg_rate_lock = threading.Lock()
    _rg_next_at = 0.0

    def __init__(self, vendor_id, access_key, secret_key):
        self.vendor_id = (vendor_id or "").strip()
        self.access_key = (access_key or "").strip()
        self.secret_key = (secret_key or "").strip()
        self.cancel_event = None
        self.progress = None
        self.phase = ''
        self._query_cache = api_query.QueryCache()
        if not self.vendor_id or not self.access_key or not self.secret_key:
            raise CoupangAPIError("Vendor ID, Access Key, Secret Key를 모두 입력하세요.")

    def _authorization(self, method, path, query):
        signed_date = datetime.utcnow().strftime("%y%m%dT%H%M%SZ")
        message = signed_date + method.upper() + path + query
        signature = hmac.new(
            self.secret_key.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        return (
            "CEA algorithm=HmacSHA256, access-key=" + self.access_key
            + ", signed-date=" + signed_date + ", signature=" + signature
        )

    def check_cancelled(self):
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise CoupangAPICancelled()

    def wait(self, seconds):
        if self.cancel_event is None:
            time.sleep(seconds)
        elif self.cancel_event.wait(seconds):
            raise CoupangAPICancelled()
        self.check_cancelled()

    def _request(self, method, path, params=None, timeout=15):
        return api_query.request_json(self, method, path, params, timeout=timeout)

    def _request_once(self, method, path, params=None, timeout=15, attempt=1, max_attempts=1):
        """One signed wire attempt; api_query owns the whole retry budget."""
        timeout = min(timeout, 15)
        pairs = list(params.items()) if isinstance(params, dict) else (params or [])
        query = urllib.parse.urlencode(pairs, doseq=True)
        url = self.HOST + path + (("?" + query) if query else "")
        LOGGER.debug("API request %s %s%s", method.upper(), path, (("?" + query) if query else ""))
        self.check_cancelled()
        if api_query.is_rocket_growth(path):
            # Pacing applies to every physical attempt, including retries.
            with CoupangAPI._rg_rate_lock:
                self.wait(max(0, CoupangAPI._rg_next_at - time.monotonic()))
                CoupangAPI._rg_next_at = time.monotonic() + 1.3
        auth = self._authorization(method, path, query)
        req = urllib.request.Request(url, method=method.upper())
        req.add_header("Content-Type", "application/json;charset=UTF-8")
        req.add_header("Authorization", auth)
        if self.progress:
            self.progress(f'{self.phase} · 응답 대기 {attempt}/{max_attempts} (네트워크 대기 제한 {timeout}초)')
        self.check_cancelled()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
                self.check_cancelled()
                return json.loads(body) if body else {}
        except CoupangAPICancelled:
            raise
        except urllib.error.HTTPError as e:
            with e:
                body = e.read().decode("utf-8", errors="replace")
            self.check_cancelled()
            hint = {401:'API 키와 PC 시간을 확인하세요.', 403:'API 권한과 WING의 허용 IP를 확인하세요.',
                    429:'호출 제한에 걸렸습니다. 잠시 후 다시 실행하세요.'}.get(e.code, '')
            error = CoupangAPIError(f"HTTP {e.code}: {hint} {body or e.reason}",
                                    stop_sync=e.code in (401,403,429,500,502,503,504))
            LOGGER.error("API HTTP error %s %s: %s", method.upper(), path, error)
            # Only the observed generic DEFAULT 400 is transient, never a
            # malformed-parameter 400. A fresh signature is made on each try.
            transient_400 = (e.code == 400
                and '"code":"DEFAULT"' in body.replace(' ', '')
                and '자세한 사항은 로그를 확인해주세요' in body)
            raise api_query.TransportFailure(error,
                retryable=str(e.code) in api_query.TRANSIENT_CODES or transient_400) from None
        except (urllib.error.URLError, TimeoutError) as e:
            self.check_cancelled()
            reason = getattr(e, 'reason', e)
            error = CoupangAPIError(f"네트워크 응답 지연 또는 연결 오류 ({timeout}초 제한): {reason}", stop_sync=True)
            LOGGER.error("API network error %s %s: %s", method.upper(), path, error)
            raise api_query.TransportFailure(error, retryable=True, network=True) from None
        except Exception as e:
            LOGGER.exception("API unexpected error %s %s", method.upper(), path)
            raise CoupangAPIError(str(e)) from e

    def test_connection(self):
        return self._request("GET", self.PRODUCT_LIST_PATH, [
            ("vendorId", self.vendor_id), ("nextToken", 1), ("maxPerPage", 1)
        ])

    def get_all_products(self, progress=None, business_types=None, label="상품"):
        all_rows = []
        next_token = 1
        seen = set()
        page = 0
        while True:
            if next_token in seen:
                raise CoupangAPIError(f"{label} 목록 페이지가 반복되었습니다.")
            seen.add(next_token)
            params = [("vendorId", self.vendor_id), ("nextToken", next_token), ("maxPerPage", 100)]
            if business_types:
                for bt in business_types:
                    params.append(("businessTypes", bt))
            result = self._request("GET", self.PRODUCT_LIST_PATH, params)
            if str(result.get("code", "")).upper() not in ("SUCCESS", "200", ""):
                raise CoupangAPIError(result.get("message") or f"{label} 목록 조회 실패")
            rows = result.get("data")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise CoupangAPIError("상품 목록 응답 형식이 올바르지 않습니다.")
            all_rows.extend(rows)
            page += 1
            if progress:
                progress(f"{label} 목록 {page}페이지 / {len(all_rows)}건 확인")
            token = result.get("nextToken")
            if token in (None, "", 0, "0"):
                break
            try:
                next_token = int(token)
            except Exception:
                next_token = token
        LOGGER.info("%s 목록 조회 완료: %s건", label, len(all_rows))
        return all_rows

    def get_product(self, seller_product_id):
        result = self._request(
            "GET", self.PRODUCT_LIST_PATH + "/" + str(seller_product_id)
        )
        if str(result.get("code", "")).upper() not in ("SUCCESS", "200", ""):
            raise CoupangAPIError(result.get("message") or f"상품 {seller_product_id} 상세조회 실패")
        return result.get("data") or {}

    def get_item_inventory(self, vendor_item_id):
        """Return the option-level quantity/price/sales-status payload."""
        vid = str(vendor_item_id or '').strip()
        if not vid:
            raise CoupangAPIError('옵션 ID(vendorItemId)가 없습니다.')
        path = self.ITEM_INVENTORY_PATH.format(vendorItemId=urllib.parse.quote(vid, safe=''))
        result = self._request('GET', path)
        if str(result.get('code', '')).upper() not in ('SUCCESS', '200', ''):
            raise CoupangAPIError(result.get('message') or f'옵션 {vid} 판매상태 조회 실패')
        data = result.get('data') or {}
        if not isinstance(data, dict):
            raise CoupangAPIError(f'옵션 {vid} 판매상태 응답 형식이 올바르지 않습니다.')
        return data

    def get_revenue_exposure_map(self, vendor_item_ids, lookback_days=365, progress=None):
        try:
            return revenue_exposure.fetch(self, vendor_item_ids, lookback_days, progress)
        except ValueError as exc:
            raise CoupangAPIError(str(exc)) from exc

    def _debug_find_list_page(self, seller_product_id, business_types=None):
        """Find only the list page containing one sellerProductId and preserve the API response."""
        target = str(seller_product_id).strip()
        next_token = 1
        seen = set()
        page = 0
        last_result = {}
        while True:
            if next_token in seen:
                break
            seen.add(next_token)
            params = [("vendorId", self.vendor_id), ("nextToken", next_token), ("maxPerPage", 100)]
            if business_types:
                for bt in business_types:
                    params.append(("businessTypes", bt))
            result = self._request("GET", self.PRODUCT_LIST_PATH, params)
            last_result = result
            page += 1
            rows = result.get("data") or []
            matches = [r for r in rows if str(r.get("sellerProductId") or "") == target]
            if matches:
                return {
                    "found": True,
                    "pagesScanned": page,
                    "nextTokenUsed": next_token,
                    "matchedData": matches,
                    "rawResponse": result,
                }
            token = result.get("nextToken")
            if token in (None, "", 0, "0"):
                break
            try:
                next_token = int(token)
            except Exception:
                next_token = token
        return {
            "found": False,
            "pagesScanned": page,
            "nextTokenUsed": next_token,
            "matchedData": [],
            "rawResponse": last_result,
        }

    def debug_product_responses(self, seller_product_id):
        """Read-only diagnostic. Never writes to the local DB."""
        target = str(seller_product_id).strip()
        result = {
            "sellerProductId": target,
            "capturedAt": datetime.now().isoformat(timespec="seconds"),
        }
        for key, business_types in (("marketplaceList", None), ("rocketGrowthList", ["rocketGrowth"])):
            try:
                result[key] = self._debug_find_list_page(target, business_types)
            except Exception as e:
                LOGGER.exception("단건 디버그 목록 조회 실패 sellerProductId=%s type=%s", target, key)
                result[key] = {"found": False, "error": str(e), "matchedData": [], "rawResponse": {}}
        try:
            result["detailRawResponse"] = self._request(
                "GET", self.PRODUCT_LIST_PATH + "/" + target
            )
        except Exception as e:
            LOGGER.exception("단건 디버그 상세 조회 실패 sellerProductId=%s", target)
            result["detailRawResponse"] = {"_debugError": str(e)}

        # Also resolve the same options through settlement revenue history. This
        # is read-only and shows the actual option-level productId/vendorItemId
        # pairs that the product APIs cannot represent for split hybrid products.
        try:
            detail_raw=result.get('detailRawResponse') or {}
            detail=detail_raw.get('data') if isinstance(detail_raw,dict) and isinstance(detail_raw.get('data'),dict) else {}
            vids=set()
            for item in detail.get('items') or []:
                if not isinstance(item,dict):
                    continue
                for src in (item, item.get('marketPlaceItemData'), item.get('marketplaceItemData'), item.get('rocketGrowthItemData')):
                    if isinstance(src,dict) and src.get('vendorItemId'):
                        vids.add(str(src.get('vendorItemId')))
            if vids:
                result['revenueExposureMap']=self.get_revenue_exposure_map(vids, lookback_days=186)
            else:
                result['revenueExposureMap']={'latest':{},'history':{},'unresolved':[]}
        except Exception as e:
            LOGGER.exception('단건 디버그 매출 노출ID 조회 실패 sellerProductId=%s', target)
            result['revenueExposureMap']={'_debugError':str(e),'latest':{},'history':{}}
        return result


class Database:
    def __init__(self, path, ensure_schema=True):
        self.path = path
        # Multiple API jobs use their own SQLite connection.  Wait for a writer
        # instead of failing immediately with "database is locked".
        self.conn = sqlite3.connect(path, timeout=30.0)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA busy_timeout=30000")
        self.conn.execute("PRAGMA foreign_keys=ON")
        # WAL lets the UI keep reading while an API worker is writing.  Changing
        # journal mode can itself require a short exclusive lock, so only the
        # primary connection attempts it and a failure is non-fatal.
        if ensure_schema:
            try:
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA synchronous=NORMAL")
            except sqlite3.OperationalError as e:
                LOGGER.warning("SQLite WAL 설정 보류: %s", e)
            self._ensure_schema()

    def _ensure_schema(self):
        """Add columns/tables introduced by newer app versions without resetting user data."""
        rocket_inventory.ensure_schema(self.conn)
        rocket_sales.ensure_schema(self.conn)
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(products)").fetchall()}
        if "seller_product_item_id" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN seller_product_item_id TEXT")
        if "item_id" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN item_id TEXT")
        if "fulfillment_type" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN fulfillment_type TEXT DEFAULT '판매자배송'")
            # v0.3.1 and earlier used status='로켓그로스' to identify the fulfillment channel.
            # Preserve that legacy management status and derive a separate fulfillment field.
            self.conn.execute("UPDATE products SET fulfillment_type='로켓그로스' WHERE status='로켓그로스'")
            self.conn.execute("UPDATE products SET fulfillment_type='판매자배송' WHERE COALESCE(fulfillment_type,'')='' ")
        if "sale_status" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN sale_status TEXT DEFAULT '미확인'")
            self.conn.execute("UPDATE products SET sale_status='미확인' WHERE COALESCE(sale_status,'')=''")
        if "api_stock_quantity" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN api_stock_quantity INTEGER")
        if "sale_status_checked_at" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN sale_status_checked_at TEXT")
        if "sale_status_error" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN sale_status_error TEXT")
        if "sale_status_error_at" not in cols:
            self.conn.execute("ALTER TABLE products ADD COLUMN sale_status_error_at TEXT")
        # v0.3.3~0.3.7 incorrectly promoted a transient inventory API 400
        # ("유효한 옵션이 없습니다") into a persistent sale status.  It is an
        # API-query failure, not a sale status.  Recover those rows to 미확인 and
        # keep an error flag until the next successful inventory lookup.
        self.conn.execute("""UPDATE products
                           SET sale_status='미확인',
                               sale_status_error=CASE WHEN COALESCE(sale_status_error,'')=''
                                                     THEN '이전 버전의 유효하지않음 판정 - 재조회 필요'
                                                     ELSE sale_status_error END,
                               sale_status_error_at=COALESCE(sale_status_error_at,CURRENT_TIMESTAMP)
                           WHERE sale_status='유효하지않음'""")
        # 묶음/묶임은 아이템위너 추정용으로 쓰던 과거 관리값이다.
        self.conn.execute("UPDATE products SET status='' WHERE status IN ('묶음','묶임')")
        # Canonical product link: exposed product ID + vendorItemId only.
        # Rebuild legacy links that contained itemId or other query parameters.
        self.conn.execute("""UPDATE products
                           SET link='https://www.coupang.com/vp/products/' || TRIM(exposed_product_id)
                                    || '?vendorItemId=' || TRIM(option_id)
                           WHERE COALESCE(TRIM(exposed_product_id),'')<>''
                             AND COALESCE(TRIM(option_id),'')<>''
                             AND COALESCE(TRIM(link),'')=''""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_option_id ON products(option_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_fulfillment ON products(fulfillment_type)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_item_id ON products(item_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_seller_item_id ON products(seller_product_item_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_registered_id ON products(registered_product_id)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_products_exposed_id ON products(exposed_product_id)")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS product_exposure_history(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            option_key TEXT NOT NULL,
            option_id TEXT,
            seller_product_item_id TEXT,
            registered_product_id TEXT,
            exposed_product_id TEXT NOT NULL,
            model TEXT,
            option_name TEXT,
            first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
            last_seen TEXT DEFAULT CURRENT_TIMESTAMP,
            source TEXT DEFAULT 'existing',
            UNIQUE(option_key, exposed_product_id)
        )""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_exposure_history_key ON product_exposure_history(option_key)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_exposure_history_pid ON product_exposure_history(exposed_product_id)")
        # Lightweight change log for dashboard notifications. Rows are created only
        # when a currently stored value actually changes, not on every sync.
        self.conn.execute("""CREATE TABLE IF NOT EXISTS product_events(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            product_row_id INTEGER,
            option_key TEXT,
            option_id TEXT,
            registered_product_id TEXT,
            model TEXT,
            option_name TEXT,
            old_value TEXT,
            new_value TEXT,
            source TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            acknowledged_at TEXT
        )""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_product_events_type_ack ON product_events(event_type,acknowledged_at)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_product_events_option_key ON product_events(option_key)")

        # v0.3.5 model master / option-to-model mapping. The supplier price list
        # is the master source; Coupang vendorItemId mappings are kept separately.
        self.conn.execute("""CREATE TABLE IF NOT EXISTS model_master(
            model TEXT PRIMARY KEY,
            source_sheet TEXT,
            status_note TEXT,
            category TEXT,
            product_name TEXT,
            color TEXT,
            package_type TEXT,
            pack_qty REAL,
            supply_price REAL,
            coupang_price REAL,
            coupon_price REAL,
            size_mm TEXT,
            kc TEXT,
            source_file TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_model_master_category ON model_master(category)")
        # v0.4.2: model-level Rocket Growth fulfillment profile.
        # 원가는 공급가에서 자동 계산하지 않고 사용자가 직접 관리한다.
        self.conn.execute("""CREATE TABLE IF NOT EXISTS gross_margin_profiles(
            model TEXT PRIMARY KEY,
            size_type TEXT,
            source TEXT DEFAULT 'margin-ref',
            manual_cost REAL,
            cost_source TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        profile_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(gross_margin_profiles)").fetchall()}
        if 'manual_cost' not in profile_cols:
            self.conn.execute("ALTER TABLE gross_margin_profiles ADD COLUMN manual_cost REAL")
        if 'cost_source' not in profile_cols:
            self.conn.execute("ALTER TABLE gross_margin_profiles ADD COLUMN cost_source TEXT")
        # 기존 그로스 마진 계산표에 사용자가 입력해 둔 원가는 최초 1회 수동원가로 보존한다.
        try:
            self.conn.execute("""UPDATE gross_margin_profiles
                               SET manual_cost=(SELECT mr.cost FROM margin_refs mr
                                                WHERE mr.method='로켓그로스'
                                                  AND mr.model=gross_margin_profiles.model
                                                  AND mr.cost IS NOT NULL AND mr.cost>0
                                                ORDER BY mr.id LIMIT 1),
                                   cost_source=COALESCE(cost_source,'기존 마진표')
                               WHERE manual_cost IS NULL
                                 AND EXISTS (SELECT 1 FROM margin_refs mr
                                             WHERE mr.method='로켓그로스'
                                               AND mr.model=gross_margin_profiles.model
                                               AND mr.cost IS NOT NULL AND mr.cost>0)""")
            self.conn.execute("""INSERT INTO gross_margin_profiles(model,manual_cost,cost_source,updated_at)
                               SELECT mr.model,mr.cost,'기존 마진표',CURRENT_TIMESTAMP
                               FROM margin_refs mr
                               WHERE mr.method='로켓그로스' AND mr.cost IS NOT NULL AND mr.cost>0
                                 AND COALESCE(TRIM(mr.model),'')<>''
                               GROUP BY mr.model
                               ON CONFLICT(model) DO NOTHING""")
        except sqlite3.OperationalError:
            pass
        # Seed only reliable size types from the original gross-margin reference.
        try:
            self.conn.execute("""INSERT OR IGNORE INTO gross_margin_profiles(model,size_type,source,updated_at)
                               SELECT model,
                                      CASE REPLACE(TRIM(size_type),' ','')
                                        WHEN '극소형' THEN '극소형'
                                        WHEN '소형' THEN '소형'
                                        WHEN '중형' THEN '중형'
                                        WHEN '대형1' THEN '대형 1'
                                        WHEN '대형2' THEN '대형 2'
                                        WHEN '특대형' THEN '특대형'
                                      END,
                                      'margin-ref',CURRENT_TIMESTAMP
                               FROM margin_refs
                               WHERE method='로켓그로스'
                                 AND REPLACE(TRIM(COALESCE(size_type,'')),' ','')
                                     IN ('극소형','소형','중형','대형1','대형2','특대형')""")
        except sqlite3.OperationalError:
            pass
        self.conn.execute("""CREATE TABLE IF NOT EXISTS option_model_map(
            option_id TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            source TEXT DEFAULT 'products',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_option_model_map_model ON option_model_map(model)")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS unmatched_options(
            option_id TEXT PRIMARY KEY,
            option_name TEXT,
            product_name TEXT,
            registered_product_id TEXT,
            method TEXT,
            first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
            last_seen TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS sales_pending(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_date TEXT NOT NULL,
            option_id TEXT NOT NULL,
            option_name TEXT,
            product_name TEXT,
            registered_product_id TEXT,
            method TEXT,
            revenue REAL DEFAULT 0,
            orders REAL DEFAULT 0,
            quantity REAL DEFAULT 0,
            source_file TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(sale_date, option_id, method)
        )""")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_pending_option_id ON sales_pending(option_id)")

        sales_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(sales)").fetchall()}
        if "option_id" not in sales_cols:
            self.conn.execute("ALTER TABLE sales ADD COLUMN option_id TEXT")
        if "option_name" not in sales_cols:
            self.conn.execute("ALTER TABLE sales ADD COLUMN option_name TEXT")
        if "product_name" not in sales_cols:
            self.conn.execute("ALTER TABLE sales ADD COLUMN product_name TEXT")
        if "registered_product_id" not in sales_cols:
            self.conn.execute("ALTER TABLE sales ADD COLUMN registered_product_id TEXT")
        if "source" not in sales_cols:
            self.conn.execute("ALTER TABLE sales ADD COLUMN source TEXT")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_sales_option_date ON sales(option_id,sale_date)")

        # Bundle the current Hyundai price-list model master so an existing user DB
        # gets the model dictionary immediately on first v0.3.5 launch. Future
        # supplier files imported by the user remain authoritative because the
        # bundled seed is applied only when model_master is empty.
        if self.conn.execute("SELECT COUNT(*) FROM model_master").fetchone()[0] == 0:
            seed_path = resource_path("data", "model_master_seed.json")
            if seed_path.exists():
                try:
                    with open(seed_path, "r", encoding="utf-8") as f:
                        payload = json.load(f)
                    models = payload.get("models") or []
                    self.conn.executemany("""INSERT OR REPLACE INTO model_master(
                        model,source_sheet,status_note,category,product_name,color,package_type,pack_qty,
                        supply_price,coupang_price,coupon_price,size_mm,kc,source_file,updated_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""", [
                        (str(x.get('model') or '').strip(),x.get('source_sheet') or '',x.get('status_note') or '',
                         x.get('category') or '',x.get('product_name') or '',x.get('color') or '',x.get('package_type') or '',
                         x.get('pack_qty'),x.get('supply_price'),x.get('coupang_price'),x.get('coupon_price'),
                         x.get('size_mm') or '',x.get('kc') or '',x.get('source_file') or payload.get('source') or '')
                        for x in models if str(x.get('model') or '').strip()
                    ])
                except Exception:
                    LOGGER.exception("모델 마스터 기본 데이터 로드 실패")

        # Build the stable vendorItemId -> model mapping from the user's existing
        # product table. Manual mappings are never overwritten by this migration.
        map_rows = self.conn.execute("""SELECT TRIM(option_id) AS option_id,MIN(TRIM(model)) AS model FROM products
            WHERE COALESCE(TRIM(option_id),'')<>'' AND COALESCE(TRIM(model),'')<>''
            GROUP BY TRIM(option_id) HAVING COUNT(DISTINCT TRIM(model))=1""").fetchall()
        for mr in map_rows:
            self.conn.execute("INSERT OR IGNORE INTO option_model_map(option_id,model,source,updated_at) VALUES (?,?,'products',CURRENT_TIMESTAMP)",(mr['option_id'],mr['model']))
        rows = self.conn.execute("""SELECT id,option_id,seller_product_item_id,registered_product_id,
                                           exposed_product_id,model,option_name,note
                                    FROM products WHERE COALESCE(exposed_product_id,'')<>''""").fetchall()
        for r in rows:
            oid = str(r['option_id'] or '').strip()
            sid = str(r['seller_product_item_id'] or '').strip()
            key = ('v:' + oid) if oid else (('s:' + sid) if sid else ('r:' + str(r['id'])))
            # Rows created automatically by older API versions may contain a
            # seller-product-level productId. Do not promote those to a trusted
            # manual/existing mapping during migration.
            source = 'api-list' if str(r['note'] or '').startswith('쿠팡 API') else 'existing'
            self.conn.execute("""INSERT OR IGNORE INTO product_exposure_history(
                option_key,option_id,seller_product_item_id,registered_product_id,exposed_product_id,model,option_name,source
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (key,oid,sid,str(r['registered_product_id'] or ''),str(r['exposed_product_id'] or ''),str(r['model'] or ''),str(r['option_name'] or ''),source))
        # v0.2.9 could blank exposed_product_id when Coupang detail API returned productId="".
        # Recover the latest value already recorded in history, without overwriting non-empty IDs.
        blank_rows = self.conn.execute("""SELECT id,option_id,seller_product_item_id FROM products
                                         WHERE COALESCE(exposed_product_id,'')=''""").fetchall()
        for r in blank_rows:
            oid = str(r['option_id'] or '').strip()
            sid = str(r['seller_product_item_id'] or '').strip()
            key = ('v:' + oid) if oid else (('s:' + sid) if sid else ('r:' + str(r['id'])))
            h = self.conn.execute("""SELECT exposed_product_id FROM product_exposure_history
                                     WHERE option_key=? AND COALESCE(exposed_product_id,'')<>''
                                       AND source NOT IN ('api-list','sibling','api-single')
                                     ORDER BY CASE
                                         WHEN source='manual' THEN 0
                                         WHEN source LIKE 'revenue%' THEN 1
                                         WHEN source IN ('existing','sibling','excel-import','api-item','api-single') THEN 2
                                         WHEN source='api-list' THEN 9 ELSE 5 END,
                                         last_seen DESC, id DESC LIMIT 1""", (key,)).fetchone()
            if h and h['exposed_product_id']:
                self.conn.execute("UPDATE products SET exposed_product_id=? WHERE id=? AND COALESCE(exposed_product_id,'')=''",
                                  (str(h['exposed_product_id']), r['id']))

        # Keep non-empty saved IDs and links; API enrichment fills verified gaps only.
        self.conn.commit()

    def close(self):
        read_models.clear(self.conn)
        self.conn.close()

    def backup_to(self, target):
        """Create a consistent SQLite backup (safe even when WAL mode is enabled)."""
        self.conn.commit()
        dest = sqlite3.connect(str(target), timeout=30.0)
        try:
            self.conn.backup(dest)
            dest.commit()
        finally:
            dest.close()

    def execute(self, sql, params=()):
        # sqlite busy_timeout handles normal contention.  The small retry here
        # also covers the narrow race where Windows/antivirus delays releasing
        # the DB file after another connection commits.
        last = None
        for attempt in range(4):
            try:
                cur = self.conn.execute(sql, params)
                self.conn.commit()
                return cur
            except sqlite3.OperationalError as e:
                last = e
                if "locked" not in str(e).lower() and "busy" not in str(e).lower():
                    raise
                try:
                    self.conn.rollback()
                except Exception:
                    pass
                time.sleep(0.15 * (attempt + 1))
        raise last

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def one(self, sql, params=()):
        return self.conn.execute(sql, params).fetchone()

    def setting(self, key, default=""):
        r = self.one("SELECT value FROM settings WHERE key=?", (key,))
        return r[0] if r else default

    def set_setting(self, key, value):
        self.execute("INSERT OR REPLACE INTO settings(key,value) VALUES (?,?)", (key, str(value)))

    def distinct_models(self):
        rows = self.query("""
            SELECT model FROM products
            UNION SELECT model FROM sales
            UNION SELECT model FROM inbounds
            UNION SELECT model FROM model_master
            ORDER BY model COLLATE NOCASE
        """)
        return [r[0] for r in rows if r[0]]




class BusinessService:
    def __init__(self, db):
        self.db = db
        self.api_queue = queue.Queue()

    def multitap_only_enabled(self):
        return self.db.setting("display_multitap_only", "1") == "1"


    @staticmethod
    def _multitap_text_clause(alias="p"):
        a = (alias + ".") if alias else ""
        return (
            f"(COALESCE({a}category,'') LIKE '%멀티탭%' "
            f"OR COALESCE({a}product_name,'') LIKE '%멀티탭%' "
            f"OR COALESCE({a}display_name,'') LIKE '%멀티탭%' "
            f"OR COALESCE({a}option_name,'') LIKE '%멀티탭%')"
        )


    def _multitap_product_clause(self, alias="p"):
        a = (alias + ".") if alias else ""
        raw = self._multitap_text_clause("")
        direct = self._multitap_text_clause(alias)
        return (
            f"({direct} "
            f"OR (COALESCE({a}model,'')<>'' AND {a}model IN "
            f"(SELECT model FROM products WHERE COALESCE(model,'')<>'' AND {raw})) "
            f"OR (COALESCE({a}registered_product_id,'')<>'' AND {a}registered_product_id IN "
            f"(SELECT registered_product_id FROM products WHERE COALESCE(registered_product_id,'')<>'' AND {raw})))"
        )


    def visible_models(self):
        if not self.multitap_only_enabled():
            return self.db.distinct_models()
        clause = self._multitap_product_clause('p')
        rows = self.db.query(f"SELECT DISTINCT p.model FROM products p WHERE COALESCE(p.model,'')<>'' AND {clause} ORDER BY p.model COLLATE NOCASE")
        return [r[0] for r in rows if r[0]]


    def _visible_product_rows(self):
        sql = "SELECT p.* FROM products p"
        if self.multitap_only_enabled():
            sql += " WHERE " + self._multitap_product_clause('p')
        sql += " ORDER BY p.id"
        return self.db.query(sql)


    def _product_event_rows(self, include_ack=False, limit=120):
        sql = "SELECT e.* FROM product_events e"
        params = []
        where = []
        if self.multitap_only_enabled():
            sql += " LEFT JOIN products p ON p.id=e.product_row_id"
            where.append("p.id IS NOT NULL AND " + self._multitap_product_clause('p'))
        if not include_ack:
            where.append("e.acknowledged_at IS NULL")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY e.created_at DESC,e.id DESC LIMIT ?"
        params.append(int(limit))
        return self.db.query(sql, params)


    @staticmethod
    def _product_event_type_label(event_type):
        return {
            'exposure_id':'노출ID 변경',
            'sale_status':'판매상태 변경',
        }.get(str(event_type or ''), str(event_type or '변경'))


    @staticmethod
    def _product_event_source_label(source):
        src=str(source or '')
        if src.startswith('revenue:'):
            return '매출내역 ' + src.split(':',1)[1]
        return {
            'api-item':'상품 API', 'api-single':'상품 API 단일옵션', 'sibling':'동일옵션 채널',
            'manual':'수동', 'excel-import':'Excel', 'inventory-api':'옵션 상태 API',
        }.get(src, src or '-')


    @staticmethod
    def _exposure_option_key(row):
        oid = str(row['option_id'] or '').strip()
        sid = str(row['seller_product_item_id'] or '').strip()
        if oid:
            return 'v:' + oid
        if sid:
            return 's:' + sid
        return 'r:' + str(row['id'])


    def _exposure_history_map(self):
        out = {}
        # api-list is only a seller-product-level guess and must not be shown
        # as a real option-level exposure history/change.
        rows = self.db.query("""SELECT option_key,exposed_product_id,first_seen,last_seen
                              FROM product_exposure_history
                              WHERE source<>'api-list' ORDER BY id""")
        for r in rows:
            key = str(r['option_key'] or '')
            pid = str(r['exposed_product_id'] or '').strip()
            if not key or not pid:
                continue
            bucket = out.setdefault(key, [])
            if pid not in bucket:
                bucket.append(pid)
        return out


    def _exposure_history_count_map(self):
        rows=self.db.query("""SELECT option_key,COUNT(*) AS cnt
                             FROM product_exposure_history
                             WHERE COALESCE(exposed_product_id,'')<>''
                             GROUP BY option_key""")
        return {str(r['option_key'] or ''): int(r['cnt'] or 0) for r in rows if str(r['option_key'] or '')}


    @staticmethod
    def _product_group_key(row):
        reg = str(row['registered_product_id'] or '').strip()
        pid = str(row['exposed_product_id'] or '').strip()
        model = str(row['model'] or '').strip()
        if reg:
            return 'reg:' + reg
        if pid:
            return 'pid:' + pid
        if model:
            return 'model:' + model
        return 'row:' + str(row['id'])


    def _exposure_history_rows(self, row, include_untrusted=True):
        if not row:
            return []
        key=self._exposure_option_key(row)
        sql=("SELECT id,option_key,option_id,seller_product_item_id,registered_product_id,"
             "exposed_product_id,model,option_name,first_seen,last_seen,source "
             "FROM product_exposure_history WHERE option_key=?")
        params=[key]
        if not include_untrusted:
            sql += " AND source NOT IN ('api-list','sibling','api-single')"
        sql += " ORDER BY COALESCE(last_seen,'') DESC,id DESC"
        return self.db.query(sql,params)


    def _resolved_product_link(self, row):
        if not row:
            return ''
        # Current rule: always prefer a canonical URL generated from
        # exposed product ID + vendorItemId. Stored legacy links are only a fallback.
        if str(row['link'] or '').strip():
            return str(row['link']).strip()
        canonical=self._coupang_product_link(row['exposed_product_id'], '', row['option_id'])
        if canonical:
            return canonical
        return str(row['link'] or '').strip()


    def product_fields(self):
        return [('fulfillment_type','배송방식','combo',['판매자배송','로켓그로스']),('sale_status','판매상태','combo',['미확인','판매중','품절','판매중지']),('category','분류'),('model','모델명'),('product_name','상품명'),('display_name','노출명'),('registered_product_id','등록상품 ID'),('exposed_product_id','노출상품 ID'),('option_name','옵션명'),('option_id','옵션 ID'),('gift','사은품'),('sale_price','판매가'),('coupon_price','쿠폰적용가'),('map_price','지도가'),('link','링크'),('note','비고')]


    @staticmethod
    def _norm_excel_header(value):
        return ''.join(str(value or '').replace('\n',' ').replace('\r',' ').split()).lower()


    @staticmethod
    def _split_color_model(value):
        text=' '.join(str(value or '').replace('\n',' ').replace('\r',' ').split()).strip()
        if not text:
            return '', ''
        if '/' in text:
            left,right=text.rsplit('/',1)
            model=right.strip(); color=left.strip()
            if model:
                return color,model
        return '',text


    def _sync_option_model_map_from_products(self):
        rows=self.db.query("""SELECT option_id,model FROM products
                              WHERE COALESCE(TRIM(option_id),'')<>''
                                AND COALESCE(TRIM(model),'')<>''
                              ORDER BY id""")
        inserted=updated=skipped=0
        seen=set()
        conflicts={r['option_id'] for r in self.db.query("SELECT option_id FROM products WHERE model<>'' GROUP BY option_id HAVING COUNT(DISTINCT model)>1")}
        for r in rows:
            oid=str(r['option_id'] or '').strip(); model=str(r['model'] or '').strip()
            if not oid or not model or oid in seen or oid in conflicts:
                continue
            seen.add(oid)
            cur=self.db.one('SELECT model,source FROM option_model_map WHERE option_id=?',(oid,))
            if not cur:
                self.db.conn.execute("INSERT INTO option_model_map(option_id,model,source,updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP)",(oid,model,'products')); inserted+=1
            elif str(cur['source'] or '')=='manual':
                skipped+=1
            elif str(cur['model'] or '').strip()!=model:
                self.db.conn.execute("UPDATE option_model_map SET model=?,source='products',updated_at=CURRENT_TIMESTAMP WHERE option_id=?",(model,oid)); updated+=1
            else:
                skipped+=1
        self.db.conn.commit()
        return {'inserted':inserted,'updated':updated,'skipped':skipped}


    def _resolve_model_for_option(self, option_id, db=None):
        db = db or self.db
        oid=str(option_id or '').strip()
        if not oid:
            return ''
        r=db.one('SELECT model FROM option_model_map WHERE option_id=?',(oid,))
        if r and str(r['model'] or '').strip():
            return str(r['model']).strip()
        r=db.one("SELECT MIN(model) AS model FROM products WHERE option_id=? AND COALESCE(TRIM(model),'')<>'' HAVING COUNT(DISTINCT model)=1",(oid,))
        if r and str(r['model'] or '').strip():
            model=str(r['model']).strip()
            db.conn.execute("INSERT OR REPLACE INTO option_model_map(option_id,model,source,updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP)",(oid,model,'products'))
            db.conn.commit()
            return model
        return ''


    @staticmethod
    def _model_match_norm(text):
        s=str(text or '').lower()
        generic=(
            '현대일렉트릭','현대','국산','멀티탭','멀티','콘센트','씨드잇','벨크로타이','밸크로 타이',
            '벨크로','밸크로','가정용','사무용','안전한','전선형','2800w','3500w','16a','10a','20a',
            '1개','1세트','세트','안전커버','포트','스위치','전기'
        )
        for token in generic:
            s=s.replace(token,' ')
        s=re.sub(r'[^0-9a-z가-힣.]+',' ',s)
        return ' '.join(s.split())


    @staticmethod
    def _model_match_spec(text):
        t=str(text or '').lower()
        meters=re.findall(r'(?<![\d.])(0\.5|1\.5|2\.5|10|15|20|30|50|[123578])\s*m\b',t)
        length=float(meters[-1]) if meters else None
        outlets=re.findall(r'(\d+)\s*구',t)
        outlet=int(outlets[-1]) if outlets else None
        amps=re.findall(r'(10|16|20)\s*a\b',t)
        amp=int(amps[-1]) if amps else None
        feature_names=('누전','배선','과부하','개별','usb','고용량','연장','방수','방진','서버','오브제','절전','하이탭','접지','일반')
        features={x for x in feature_names if x in t}
        color=None
        for c in ('리얼리티 레드','다크그레이','스카이블루','화이트','네이비','베이지','블랙','퍼플','옐로우','실버','그레이','골드','핑크','카키','민트','블루','레드'):
            if c.lower() in t:
                color=c
                break
        return (length,outlet,amp,features,color)


    @staticmethod
    def _model_match_compatible(target_spec, candidate_spec):
        l1,o1,a1,f1,c1=target_spec
        l2,o2,a2,f2,c2=candidate_spec
        if l1 is not None and (l2 is None or abs(l1-l2)>0.01):
            return False
        if o1 is not None and (o2 is None or o1!=o2):
            return False
        if a1 is not None and a2 is not None and a1!=a2:
            return False
        if c1 and c2 and c1!=c2:
            return False
        for feat in ('누전','배선','과부하','개별','usb','고용량','방수','방진','서버','오브제','하이탭','접지'):
            if feat in f1 and feat not in f2:
                return False
        if '누전' in f1 and '배선' in f2:
            return False
        if '배선' in f1 and '누전' in f2:
            return False
        if '절전' in f1 and '과부하' not in f1 and '과부하' in f2:
            return False
        return True


    def _build_model_match_examples(self, db=None):
        db=db or self.db
        examples=[]
        for r in db.query("""SELECT model,product_name,option_name,display_name
                             FROM products WHERE COALESCE(TRIM(model),'')<>''"""):
            raw=' '.join(str(r[k] or '') for k in ('product_name','option_name','display_name'))
            examples.append({'model':str(r['model']).strip(),'norm':self._model_match_norm(raw),
                             'spec':self._model_match_spec(raw),'source':'product'})
        for r in db.query("SELECT model,product_name,color,category,source_sheet FROM model_master"):
            compare=' '.join(str(r[k] or '') for k in ('product_name','color','category','source_sheet'))
            spec_text=' '.join(str(r[k] or '') for k in ('product_name','color'))
            examples.append({'model':str(r['model'] or '').strip(),'norm':self._model_match_norm(compare),
                             'spec':self._model_match_spec(spec_text),'source':'master'})
        return [x for x in examples if x['model'] and x['norm']]


    def _infer_model_from_text(self, option_name='', product_name='', display_name='', db=None, examples=None):
        """Only an unambiguous full model token in the master may auto-link."""
        db=db or self.db
        text=' '.join(str(x or '') for x in (option_name,product_name,display_name))
        candidates=[]
        for r in db.query('SELECT model FROM model_master'):
            model=str(r['model'] or '')
            token=r'\s*'.join(re.escape(c) for c in pricing.normalized_model(model))
            if token and re.search(r'(?<![A-Za-z0-9-])'+token+r'(?![A-Za-z0-9-])',text):candidates.append(model)
        return (candidates[0],1.0,0.0) if len(candidates)==1 else ('',1.0 if candidates else 0.0,1.0 if candidates else 0.0)


    def _store_auto_model_mapping(self, db, option_id, model, source='auto-master'):
        oid=str(option_id or '').strip(); model=str(model or '').strip()
        if not oid or not model:
            return False
        cur=db.one('SELECT model,source FROM option_model_map WHERE option_id=?',(oid,))
        if cur and str(cur['source'] or '')=='manual':
            return str(cur['model'] or '').strip()==model
        db.conn.execute("""INSERT INTO option_model_map(option_id,model,source,updated_at)
                           VALUES (?,?,?,CURRENT_TIMESTAMP)
                           ON CONFLICT(option_id) DO UPDATE SET model=excluded.model,source=excluded.source,updated_at=CURRENT_TIMESTAMP""",
                        (oid,model,source))
        db.conn.execute("UPDATE products SET model=?,updated_at=CURRENT_TIMESTAMP WHERE option_id=? AND COALESCE(TRIM(model),'')=''",(model,oid))
        return True


    def _auto_link_missing_models(self, db=None, examples=None, *, infer_missing=True):
        db=db or self.db
        if infer_missing and examples is None:
            examples=self._build_model_match_examples(db)
        rows=db.query("""SELECT id,option_id,option_name,product_name,display_name
                         FROM products WHERE COALESCE(TRIM(model),'')=''
                           AND COALESCE(TRIM(option_id),'')<>'' ORDER BY id""")
        linked=ambiguous=0
        for r in rows:
            oid=str(r['option_id'] or '').strip()
            existing=self._resolve_model_for_option(oid,db)
            if existing:
                db.conn.execute("UPDATE products SET model=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND COALESCE(TRIM(model),'')=''",(existing,r['id']))
                linked+=1
                continue
            if not infer_missing:
                continue
            model,best,second=self._infer_model_from_text(r['option_name'],r['product_name'],r['display_name'],db,examples)
            if model:
                self._store_auto_model_mapping(db,oid,model,'auto-master')
                linked+=1
                LOGGER.info('모델 자동연결 optionId=%s model=%s score=%.3f runner=%.3f',oid,model,best,second)
            elif best:
                ambiguous+=1
        db.conn.commit()
        return {'linked':linked,'ambiguous':ambiguous,'total':len(rows)}


    def _auto_link_pending_models(self, db=None, examples=None):
        db=db or self.db
        examples=examples or self._build_model_match_examples(db)
        rows=db.query("""SELECT option_id,MAX(option_name) option_name,MAX(product_name) product_name
                         FROM sales_pending GROUP BY option_id ORDER BY option_id""")
        linked=0
        for r in rows:
            oid=str(r['option_id'] or '').strip()
            if self._resolve_model_for_option(oid,db):
                continue
            model,best,second=self._infer_model_from_text(r['option_name'],r['product_name'],'',db,examples)
            if model:
                self._store_auto_model_mapping(db,oid,model,'auto-master')
                linked+=1
                LOGGER.info('대기매출 모델 자동연결 optionId=%s model=%s score=%.3f runner=%.3f',oid,model,best,second)
        db.conn.commit()
        return linked


    def _auto_repair_model_links(self, db=None, *, infer_missing=True):
        db=db or self.db
        examples=self._build_model_match_examples(db) if infer_missing else None
        products=self._auto_link_missing_models(db,examples,infer_missing=infer_missing)
        pending_linked=self._auto_link_pending_models(db,examples) if infer_missing else 0
        moved=0
        if db is self.db:
            m=self._materialize_pending_sales()
            moved=int(m.get('inserted',0))+int(m.get('updated',0))
        return {'linked':products.get('linked',0),'ambiguous':products.get('ambiguous',0),
                'pendingLinked':pending_linked,'salesMoved':moved}


    def _model_master_header(self, ws):
        for row_no,row in enumerate(ws.iter_rows(min_row=1,max_row=12,values_only=True),start=1):
            headers=[self._excel_text(v) for v in row]
            norm=[self._norm_excel_header(v) for v in headers]
            if any('색상/모델명' in h for h in norm) and any(h=='품명' or '품명' in h for h in norm):
                return row_no,headers
        return None,None


    def _import_model_master_sheet(self, ws, source_file):
        header_row,headers=self._model_master_header(ws)
        if not header_row:
            return {'inserted':0,'updated':0,'skipped':0,'rows':0}
        norm=[self._norm_excel_header(h) for h in headers]
        def find_col(*needles):
            for i,h in enumerate(norm):
                if all(n in h for n in needles):
                    return i
            return None
        ci={
            'status':find_col('상태구분'), 'category':find_col('분류'), 'product':find_col('품명'),
            'color_model':find_col('색상/모델명'), 'package':find_col('포장타입'), 'pack_qty':find_col('입수량'),
            'supply':find_col('공급가'), 'size':find_col('사이즈'), 'kc':find_col('전기안전인증'),
        }
        price_cols=[i for i,h in enumerate(norm) if i!=(ci['supply'] if ci['supply'] is not None else -1) and ('등록가' in h or '쿠폰미적용' in h or '쿠폰적용제외' in h or '쿠폰적용' in h)]
        ci['coupang_price']=next((i for i,h in enumerate(norm) if '등록가' in h and ('쿠폰적용제외' in h or '쿠폰미적용' in h)),None)
        ci['coupon_price']=next((i for i,h in enumerate(norm) if '쿠폰적용' in h and '제외' not in h),None)
        if ci['coupang_price'] is None:raise ValueError('쿠폰 적용 제외 등록가 열을 확인할 수 없습니다. 단가표 헤더를 확인하세요.')
        carry={k:'' for k in ('status','category','product','package','pack_qty','supply','coupang_price','coupon_price','size','kc')}
        inserted=updated=skipped=seen_rows=0
        for row in ws.iter_rows(min_row=header_row+1,values_only=True):
            def raw(key):
                i=ci.get(key); return row[i] if i is not None and i<len(row) else None
            raw_cm=raw('color_model')
            color,model=self._split_color_model(raw_cm)
            if not model:
                continue
            if model.lower() in ('색상 / 모델명','색상/모델명','모델명'):
                continue
            seen_rows+=1
            for key in carry:
                val=raw(key)
                if val not in (None,''):
                    carry[key]=val
            status=self._excel_text(carry['status']); category=self._excel_text(carry['category']); product=self._excel_text(carry['product'])
            package=self._excel_text(carry['package']); size_mm=self._excel_text(carry['size']); kc=self._excel_text(carry['kc'])
            pack_qty=self._excel_number(carry['pack_qty'],None); supply=self._excel_number(carry['supply'],None)
            coupang_price=self._excel_number(carry['coupang_price'],None); coupon_price=self._excel_number(carry['coupon_price'],None)
            current=self.db.one('SELECT * FROM model_master WHERE model=?',(model,))
            values=(ws.title,status,category,product,color,package,pack_qty,supply,coupang_price,coupon_price,size_mm,kc,source_file,model)
            if current:
                changed=(str(current['source_sheet'] or '')!=str(ws.title) or str(current['status_note'] or '')!=status or
                         str(current['category'] or '')!=category or str(current['product_name'] or '')!=product or
                         str(current['color'] or '')!=color or str(current['package_type'] or '')!=package or
                         str(current['pack_qty'] if current['pack_qty'] is not None else '')!=str(pack_qty if pack_qty is not None else '') or
                         str(current['supply_price'] if current['supply_price'] is not None else '')!=str(supply if supply is not None else '') or
                         str(current['coupang_price'] if current['coupang_price'] is not None else '')!=str(coupang_price if coupang_price is not None else '') or
                         str(current['coupon_price'] if current['coupon_price'] is not None else '')!=str(coupon_price if coupon_price is not None else '') or
                         str(current['size_mm'] or '')!=size_mm or str(current['kc'] or '')!=kc or str(current['source_file'] or '')!=source_file)
                if changed:
                    self.db.conn.execute("""UPDATE model_master SET source_sheet=?,status_note=?,category=?,product_name=?,color=?,package_type=?,pack_qty=?,supply_price=?,coupang_price=?,coupon_price=?,size_mm=?,kc=?,source_file=?,updated_at=CURRENT_TIMESTAMP WHERE model=?""",values); updated+=1
                else:
                    skipped+=1
            else:
                self.db.conn.execute("""INSERT INTO model_master(source_sheet,status_note,category,product_name,color,package_type,pack_qty,supply_price,coupang_price,coupon_price,size_mm,kc,source_file,model,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""",values); inserted+=1
        return {'inserted':inserted,'updated':updated,'skipped':skipped,'rows':seen_rows}


    def _upsert_sale_from_mapping(self, sale_date, model, method, revenue, orders, qty, option_id='', option_name='', product_name='', registered_product_id='', source=''):
        oid=str(option_id or '').strip(); method=str(method or '로켓그로스').strip() or '로켓그로스'
        if not str(source).startswith(rocket_sales.SOURCE_PREFIX):
            rocket_sales.prefer_external_sale(self.db.conn, sale_date, model, method, oid)
        existing=None
        if oid:
            existing=self.db.one("SELECT * FROM sales WHERE sale_date=? AND option_id=? AND COALESCE(method,'')=? ORDER BY id LIMIT 1",(sale_date,oid,method))
        if existing:
            changed=(str(existing['model'] or '')!=str(model or '') or float(existing['revenue'] or 0)!=float(revenue or 0) or float(existing['orders'] or 0)!=float(orders or 0) or float(existing['quantity'] or 0)!=float(qty or 0) or str(existing['option_name'] or '')!=str(option_name or '') or str(existing['product_name'] or '')!=str(product_name or '') or str(existing['registered_product_id'] or '')!=str(registered_product_id or ''))
            if changed:
                self.db.conn.execute("""UPDATE sales SET model=?,method=?,revenue=?,orders=?,quantity=?,option_id=?,option_name=?,product_name=?,registered_product_id=?,source=? WHERE id=?""",(model,method,revenue,orders,qty,oid,option_name,product_name,registered_product_id,source,existing['id']))
                return 'updated'
            return 'skipped'
        self.db.conn.execute("""INSERT INTO sales(sale_date,model,method,revenue,orders,quantity,option_id,option_name,product_name,registered_product_id,source) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",(sale_date,model,method,revenue,orders,qty,oid,option_name,product_name,registered_product_id,source))
        return 'inserted'


    def _materialize_pending_sales(self, option_ids=None):
        params=[]; where=''
        if option_ids:
            ids=[str(x).strip() for x in option_ids if str(x).strip()]
            if not ids: return {'inserted':0,'updated':0,'skipped':0,'remaining':0}
            where=' WHERE option_id IN ('+','.join('?' for _ in ids)+')'; params=ids
        rows=self.db.query('SELECT * FROM sales_pending'+where+' ORDER BY sale_date,id',params)
        counts={'inserted':0,'updated':0,'skipped':0}
        done=[]
        for r in rows:
            model=self._resolve_model_for_option(r['option_id'])
            if not model: continue
            state=self._upsert_sale_from_mapping(r['sale_date'],model,r['method'],r['revenue'],r['orders'],r['quantity'],r['option_id'],r['option_name'],r['product_name'],r['registered_product_id'],'coupang-insights')
            counts[state]+=1; done.append(r['id'])
            self.db.conn.execute('DELETE FROM unmatched_options WHERE option_id=?',(r['option_id'],))
        if done:
            self.db.conn.executemany('DELETE FROM sales_pending WHERE id=?',[(i,) for i in done])
        api_linked = rocket_sales.rebuild_sales(self.db.conn, self.db.setting('api_vendor_id','').strip(), option_ids=option_ids)
        counts['api_updated'] = api_linked['updated']
        self.db.conn.commit()
        counts['remaining']=self.db.one('SELECT COUNT(*) n FROM sales_pending')['n']
        return counts


    def _import_coupang_sales_sheet(self, ws, sale_date, source_file):
        rows=ws.iter_rows(values_only=True)
        try: header=[self._excel_text(v) for v in next(rows)]
        except StopIteration: return None
        norm=[self._norm_excel_header(h) for h in header]
        def find(*names):
            for name in names:
                n=self._norm_excel_header(name)
                for i,h in enumerate(norm):
                    if h==n or h.startswith(n): return i
            return None
        ci_oid=find('옵션 ID','옵션ID'); ci_option=find('옵션명'); ci_product=find('상품명'); ci_reg=find('등록상품ID','등록상품 ID'); ci_method=find('판매방식'); ci_rev=find('매출(원)','매출'); ci_orders=find('주문'); ci_qty=find('판매량')
        if None in (ci_oid,ci_option,ci_method,ci_rev,ci_orders,ci_qty):
            return None
        counts={'inserted':0,'updated':0,'skipped':0,'unmatched':0,'autoMatched':0,'zero':0}
        unmatched_ids=set()
        for row in rows:
            def value(i): return row[i] if i is not None and i<len(row) else None
            oid=self._excel_text(value(ci_oid)); option_name=self._excel_text(value(ci_option)); product_name=self._excel_text(value(ci_product)); regid=self._excel_text(value(ci_reg)); method=self._excel_text(value(ci_method)) or '판매자배송'
            revenue=self._excel_number(value(ci_rev),0) or 0; orders=self._excel_number(value(ci_orders),0) or 0; qty=self._excel_number(value(ci_qty),0) or 0
            if not oid: continue
            existing_api = self.db.one("SELECT 1 FROM sales WHERE sale_date=? AND option_id=? AND method=? AND source LIKE ? LIMIT 1", (sale_date,oid,method,rocket_sales.SOURCE_PREFIX+'%'))
            if abs(float(revenue))+abs(float(orders))+abs(float(qty))==0 and not existing_api:
                counts['zero']+=1; continue
            rocket_sales.prefer_external_sale(self.db.conn,sale_date,'',method,oid)
            model=self._resolve_model_for_option(oid)
            if not model:
                model,best,second=self._infer_model_from_text(option_name,product_name,'',self.db)
                if model:
                    self._store_auto_model_mapping(self.db,oid,model,'auto-master')
                    counts['autoMatched']+=1
                    LOGGER.info('매출파일 모델 자동연결 optionId=%s model=%s score=%.3f runner=%.3f',oid,model,best,second)
            if model:
                state=self._upsert_sale_from_mapping(sale_date,model,method,revenue,orders,qty,oid,option_name,product_name,regid,'coupang-insights')
                counts[state]+=1
                self.db.conn.execute('DELETE FROM unmatched_options WHERE option_id=?',(oid,))
                self.db.conn.execute('DELETE FROM sales_pending WHERE sale_date=? AND option_id=? AND COALESCE(method,\'\')=?',(sale_date,oid,method))
            else:
                unmatched_ids.add(oid)
                self.db.conn.execute("""INSERT INTO unmatched_options(option_id,option_name,product_name,registered_product_id,method,first_seen,last_seen) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)
                                      ON CONFLICT(option_id) DO UPDATE SET option_name=excluded.option_name,product_name=excluded.product_name,registered_product_id=excluded.registered_product_id,method=excluded.method,last_seen=CURRENT_TIMESTAMP""",(oid,option_name,product_name,regid,method))
                self.db.conn.execute("""INSERT INTO sales_pending(sale_date,option_id,option_name,product_name,registered_product_id,method,revenue,orders,quantity,source_file) VALUES (?,?,?,?,?,?,?,?,?,?)
                                      ON CONFLICT(sale_date,option_id,method) DO UPDATE SET option_name=excluded.option_name,product_name=excluded.product_name,registered_product_id=excluded.registered_product_id,revenue=excluded.revenue,orders=excluded.orders,quantity=excluded.quantity,source_file=excluded.source_file""",(sale_date,oid,option_name,product_name,regid,method,revenue,orders,qty,source_file))
        counts['unmatched']=len(unmatched_ids)
        return counts


    @staticmethod
    def _normalize_gross_size(value):
        return gross_margin.normalize_size(value)


    def _gross_rate_for(self, size_type, sale_price):
        size=self._normalize_gross_size(size_type)
        sale=num(sale_price,0)
        if not size or sale<=0:
            return None
        return self.db.one('''SELECT * FROM fulfillment_rates
                              WHERE size_type=? AND min_price<=?
                                AND (max_price IS NULL OR ?<max_price)
                              ORDER BY min_price DESC LIMIT 1''',(size,sale,sale))


    def _infer_gross_size_from_legacy_ref(self, ref):
        """Recover a size only when the old fee pair maps to exactly one size."""
        if not ref:
            return ''
        direct=self._normalize_gross_size(ref['size_type'])
        if direct:
            return direct
        sale=num(ref['sale_price'],0); old_in=num(ref['inout_fee'],None); old_ship=num(ref['shipping_fee'],None)
        if sale<=0 or old_in is None or old_ship is None:
            return ''
        candidates=[]
        rows=self.db.query('''SELECT * FROM fulfillment_rates
                              WHERE min_price<=? AND (max_price IS NULL OR ?<max_price)
                              ORDER BY id''',(sale,sale))
        for r in rows:
            inbound=[x for x in (r['inout_current'],r['inout_regular']) if x is not None]
            shipping=[x for x in (r['shipping_current'],r['shipping_regular']) if x is not None]
            if any(abs(old_in-float(x))<0.01 for x in inbound) and any(abs(old_ship-float(x))<0.01 for x in shipping):
                candidates.append(self._normalize_gross_size(r['size_type']))
        candidates=[x for x in dict.fromkeys(candidates) if x]
        if len(candidates)==1:
            size=candidates[0]
            try:
                self.db.conn.execute("INSERT OR IGNORE INTO gross_margin_profiles(model,size_type,source,updated_at) VALUES (?,?,?,CURRENT_TIMESTAMP)",
                                     (str(ref['model'] or '').strip(),size,'legacy-fee-infer'))
                self.db.conn.commit()
            except Exception:
                LOGGER.exception('그로스 사이즈형 자동복구 저장 실패 model=%s',ref['model'])
            return size
        return ''


    def _gross_margin_data(self):
        sql="SELECT p.* FROM products p WHERE COALESCE(NULLIF(p.fulfillment_type,''),'판매자배송')='로켓그로스'"
        if self.multitap_only_enabled():
            sql+=" AND "+self._multitap_product_clause('p')
        sql+=" ORDER BY COALESCE(NULLIF(p.model,''),'~'),p.registered_product_id,p.option_name,p.id"
        products=self.db.query(sql)
        context=gross_margin.load_context(self.db)
        out=[]
        for product in products:
            row=gross_margin.evaluate(product,context)
            row['link']=self._resolved_product_link(product)
            row['search_product']=dict(product, model=row['model'])
            out.append(row)
        return out


    @staticmethod
    def _excel_text(value):
        if value is None:
            return ''
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value).strip()


    @staticmethod
    def _excel_number(value, default=None):
        if value in (None, ''):
            return default
        try:
            if isinstance(value, (int, float)):
                return float(value)
            return float(str(value).replace(',', '').strip())
        except Exception:
            return default


    @staticmethod
    def _excel_date(value, default_year):
        if value is None or value == '':
            return None
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text=str(value).strip()
        for fmt in ('%Y-%m-%d','%Y.%m.%d','%Y/%m/%d'):
            try:
                return datetime.strptime(text,fmt).date().isoformat()
            except Exception:
                pass
        try:
            if '월' in text and '일' in text:
                month=int(text.split('월',1)[0].strip())
                day=int(text.split('월',1)[1].split('일',1)[0].strip())
                return date(int(default_year),month,day).isoformat()
        except Exception:
            pass
        return None


    def _infer_excel_year(self, wb):
        if '일일 매출' in wb.sheetnames:
            ws=wb['일일 매출']
            years=[]
            for row in ws.iter_rows(min_row=2,max_col=1,values_only=True):
                v=row[0]
                if isinstance(v, datetime): years.append(v.year)
                elif isinstance(v, date): years.append(v.year)
                elif v:
                    try: years.append(datetime.strptime(str(v).strip()[:10],'%Y-%m-%d').year)
                    except Exception: pass
            if years:
                return max(years)
        return date.today().year


    def _import_excel_products(self, ws):
        rows=ws.iter_rows(values_only=True); headers=[self._excel_text(v) for v in next(rows)]; idx={self._norm_excel_header(h):i for i,h in enumerate(headers) if h}
        def val(row,name):
            i=idx.get(self._norm_excel_header(name)); return row[i] if i is not None and i<len(row) else None
        valid_management={'판매중','로켓그로스','품절','판매중지'}; valid_sale={'미확인','판매중','품절','판매중지'}
        category=''; carry={'product_name':'','display_name':'','registered_product_id':'','link':''}; inserted=updated=skipped=0
        has_ft='배송방식' in idx or '배송' in idx; has_mgmt='관리상태' in idx; has_sale='판매상태' in idx
        for row in rows:
            legacy_status=self._excel_text(val(row,'상태')); model=self._excel_text(val(row,'모델명'))
            if not model:
                if legacy_status and legacy_status not in valid_management:
                    category=legacy_status; carry={'product_name':'','display_name':'','registered_product_id':'','link':''}
                continue
            management=self._excel_text(val(row,'관리상태')) if has_mgmt else legacy_status
            if management in ('묶음','묶임'): management=''
            elif management not in valid_management: management='판매중'
            explicit_ft=(self._excel_text(val(row,'배송방식')) or self._excel_text(val(row,'배송'))) if has_ft else ''
            if explicit_ft not in ('판매자배송','로켓그로스'): explicit_ft=''
            fulfillment=explicit_ft or ('로켓그로스' if management=='로켓그로스' else '판매자배송')
            explicit_sale=self._excel_text(val(row,'판매상태')) if has_sale else ''
            if explicit_sale not in valid_sale: explicit_sale=''
            mapping={'product_name':self._excel_text(val(row,'상품명')),'display_name':self._excel_text(val(row,'노출명')),'registered_product_id':self._excel_text(val(row,'등록상품 ID')),'link':self._excel_text(val(row,'링크'))}
            for k,v in mapping.items():
                if v: carry[k]=v
            product_name=mapping['product_name'] or carry['product_name']; display_name=mapping['display_name'] or carry['display_name']; regid=mapping['registered_product_id'] or carry['registered_product_id']
            option_name=self._excel_text(val(row,'옵션명')); option_id=self._excel_text(val(row,'옵션 ID')); exposed_id=self._excel_text(val(row,'노출상품 ID')); gift=self._excel_text(val(row,'사은품'))
            sale=self._excel_number(val(row,'판매가'),None); coupon=self._excel_number(val(row,'쿠폰적용가'),None); map_price=self._excel_number(val(row,'지도가'),None); diff=self._excel_number(val(row,'지도가대비판매가'),None)
            diff=pricing.price_diff(sale,coupon,map_price)
            note=self._excel_text(val(row,'비고')); link=mapping['link'] or carry['link']
            if exposed_id and option_id:
                link=self._coupang_product_link(exposed_id,'',option_id)
            elif not link:
                link=''
            existing=None
            if option_id: existing=self.db.conn.execute('SELECT * FROM products WHERE option_id=? ORDER BY id LIMIT 1',(option_id,)).fetchone()
            if existing is None and not option_id and regid and option_name:
                existing=self.db.conn.execute("""SELECT * FROM products WHERE registered_product_id=? AND model=? AND option_name=? AND COALESCE(NULLIF(fulfillment_type,''),'판매자배송')=? ORDER BY id LIMIT 1""",(regid,model,option_name,fulfillment)).fetchone()
            if existing:
                old=dict(existing); sale_status=explicit_sale or old.get('sale_status') or '미확인'
                confirmed=self.db.one("SELECT model FROM option_model_map WHERE option_id=? AND source='manual'",(old.get('option_id'),))
                if confirmed:model=confirmed['model']
                exposed_id=old.get('exposed_product_id') or exposed_id
                link=old.get('link') or link
                values={'category':category or old.get('category') or '','fulfillment_type':fulfillment or old.get('fulfillment_type') or '판매자배송','status':management or old.get('status') or '판매중','sale_status':sale_status,'model':model or old.get('model') or '','product_name':product_name or old.get('product_name') or '','display_name':display_name or old.get('display_name') or '','registered_product_id':regid or old.get('registered_product_id') or '','exposed_product_id':exposed_id or old.get('exposed_product_id') or '','option_name':option_name or old.get('option_name') or '','option_id':option_id or old.get('option_id') or '','gift':gift if gift!='' else (old.get('gift') or ''),'sale_price':sale if sale is not None else old.get('sale_price'),'coupon_price':coupon if coupon is not None else old.get('coupon_price'),'map_price':map_price if map_price is not None else old.get('map_price'),'price_diff':diff,'link':link or old.get('link') or '','note':note or old.get('note') or ''}
                values['price_diff']=pricing.price_diff(values['sale_price'],values['coupon_price'],values['map_price'])
                changed=any(str(values[k] if values[k] is not None else '')!=str(old.get(k) if old.get(k) is not None else '') for k in values)
                if changed:
                    self.db.conn.execute('''UPDATE products SET category=?,fulfillment_type=?,status=?,sale_status=?,model=?,product_name=?,display_name=?,registered_product_id=?,exposed_product_id=?,option_name=?,option_id=?,gift=?,sale_price=?,coupon_price=?,map_price=?,price_diff=?,link=?,note=?,updated_at=CURRENT_TIMESTAMP WHERE id=?''',(values['category'],values['fulfillment_type'],values['status'],values['sale_status'],values['model'],values['product_name'],values['display_name'],values['registered_product_id'],values['exposed_product_id'],values['option_name'],values['option_id'],values['gift'],values['sale_price'],values['coupon_price'],values['map_price'],values['price_diff'],values['link'],values['note'],existing['id'])); updated+=1
                else: skipped+=1
                pricing.mark(self.db,existing['id'],'excel',**({'sale_source':'기존 Excel','sale_checked_at':datetime.now().isoformat(),'observed_sale_price':sale} if sale is not None else {}),**({'coupon_source':'excel'} if coupon is not None else {}),**({'map_source':'excel'} if map_price is not None else {}))
                if exposed_id and exposed_id!=old.get('exposed_product_id'):
                    self._record_exposure(self.db,values['option_id'],old.get('seller_product_item_id',''),values['registered_product_id'],exposed_id,values['model'],values['option_name'],'excel-import',existing['id'])
                    if str(old.get('exposed_product_id') or '').strip() and str(old.get('exposed_product_id') or '').strip()!=str(exposed_id).strip():
                        self._record_product_event(self.db,'exposure_id',existing,old.get('exposed_product_id'),exposed_id,'excel-import')
            else:
                cur=self.db.conn.execute('''INSERT INTO products(category,fulfillment_type,status,sale_status,model,product_name,display_name,registered_product_id,exposed_product_id,option_name,option_id,gift,sale_price,coupon_price,map_price,price_diff,link,note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(category,fulfillment,management,explicit_sale or '미확인',model,product_name,display_name,regid,exposed_id,option_name,option_id,gift,sale,coupon,map_price,diff,link,note)); inserted+=1
                pricing.mark(self.db,cur.lastrowid,'excel',sale_source='기존 Excel',sale_checked_at=datetime.now().isoformat(),observed_sale_price=sale,coupon_source='excel' if coupon is not None else '미수집',map_source='excel' if map_price is not None else '확인 필요')
                if exposed_id: self._record_exposure(self.db,option_id,'',regid,exposed_id,model,option_name,'excel-import',cur.lastrowid)
        return {'inserted':inserted,'updated':updated,'skipped':skipped}


    def _import_excel_inbounds(self, ws, year):
        rows=list(ws.iter_rows(values_only=True))
        if not rows:
            return {'inserted':0,'updated':0,'skipped':0,'conflicts':0}
        header=rows[0]
        dates=[]
        for c in range(2,len(header)):
            dates.append((c,self._excel_date(header[c],year)))
        category=''; inserted=updated=skipped=conflicts=0
        for row in rows[1:]:
            cat=self._excel_text(row[0] if len(row)>0 else None)
            model=self._excel_text(row[1] if len(row)>1 else None)
            if cat: category=cat
            if not model: continue
            for c,d in dates:
                if not d or c>=len(row): continue
                qty=self._excel_number(row[c],None)
                if qty in (None,0): continue
                existing=self.db.conn.execute('SELECT * FROM inbounds WHERE inbound_date=? AND model=? ORDER BY id',(d,model)).fetchall()
                total=sum(float(x['quantity'] or 0) for x in existing)
                if abs(total-float(qty))<1e-9:
                    skipped+=1; continue
                if len(existing)==1 and not str(existing[0]['memo'] or '').strip():
                    self.db.conn.execute('UPDATE inbounds SET category=?,quantity=? WHERE id=?',(category,qty,existing[0]['id']))
                    updated+=1
                elif not existing:
                    self.db.conn.execute('INSERT INTO inbounds(inbound_date,category,model,quantity,memo) VALUES (?,?,?,?,?)',(d,category,model,qty,'Excel 가져오기'))
                    inserted+=1
                else:
                    conflicts+=1
                    LOGGER.warning('Excel 입고 충돌 date=%s model=%s excel=%s db_total=%s rows=%s',d,model,qty,total,len(existing))
        return {'inserted':inserted,'updated':updated,'skipped':skipped,'conflicts':conflicts}


    def _import_excel_sales(self, ws):
        rows=ws.iter_rows(values_only=True)
        try: headers=[self._excel_text(v) for v in next(rows)]
        except StopIteration: return {'inserted':0,'skipped':0}
        def col(names):
            for i,h in enumerate(headers):
                hs=h.replace(' ','')
                for n in names:
                    if hs.startswith(n.replace(' ','')):
                        return i
            return None
        ci_date=col(['날짜']); ci_model=col(['옵션명','모델명']); ci_method=col(['판매방식']); ci_rev=col(['매출']); ci_orders=col(['주문']); ci_qty=col(['판매량'])
        inserted=skipped=0
        for row in rows:
            if ci_date is None or ci_model is None: break
            d=self._excel_date(row[ci_date] if ci_date<len(row) else None,date.today().year)
            model=self._excel_text(row[ci_model] if ci_model<len(row) else None)
            if not d or not model: continue
            method=self._excel_text(row[ci_method] if ci_method is not None and ci_method<len(row) else None) or '로켓그로스'
            revenue=self._excel_number(row[ci_rev] if ci_rev is not None and ci_rev<len(row) else None,0) or 0
            orders=self._excel_number(row[ci_orders] if ci_orders is not None and ci_orders<len(row) else None,0) or 0
            qty=self._excel_number(row[ci_qty] if ci_qty is not None and ci_qty<len(row) else None,0) or 0
            rocket_sales.prefer_external_sale(self.db.conn,d,model,method)
            exists=self.db.conn.execute('''SELECT 1 FROM sales WHERE sale_date=? AND model=? AND COALESCE(method,'')=? AND revenue=? AND orders=? AND quantity=? LIMIT 1''',(d,model,method,revenue,orders,qty)).fetchone()
            if exists:
                skipped+=1; continue
            self.db.conn.execute('INSERT INTO sales(sale_date,model,method,revenue,orders,quantity) VALUES (?,?,?,?,?,?)',(d,model,method,revenue,orders,qty))
            inserted+=1
        return {'inserted':inserted,'skipped':skipped}


    def _credentials_from_db(self):
        return (
            self.db.setting('api_vendor_id','').strip(),
            unprotect_secret(self.db.setting('api_access_key_enc','')),
            unprotect_secret(self.db.setting('api_secret_key_enc','')),
        )


    @staticmethod
    def _usable_internal_category(value):
        """Return an internal category label, rejecting raw Coupang numeric category codes."""
        v = str(value or '').strip()
        if not v or v.isdigit():
            return ''
        return v


    def _sibling_business_row(self, db, seller_id, option_name, fulfillment_type):
        """Find the counterpart fulfillment-channel row for the same purchase option."""
        if not seller_id or not option_name:
            return None
        if fulfillment_type == '로켓그로스':
            return db.one("""SELECT * FROM products
                           WHERE registered_product_id=? AND option_name=?
                             AND COALESCE(NULLIF(fulfillment_type,''),'판매자배송')='판매자배송'
                           ORDER BY CASE WHEN COALESCE(note,'') LIKE '쿠팡 API%' THEN 1 ELSE 0 END, id
                           LIMIT 1""", (seller_id, option_name))
        return db.one("""SELECT * FROM products
                       WHERE registered_product_id=? AND option_name=?
                         AND COALESCE(fulfillment_type,'')='로켓그로스'
                       ORDER BY CASE WHEN COALESCE(note,'') LIKE '쿠팡 API%' THEN 1 ELSE 0 END, id
                       LIMIT 1""", (seller_id, option_name))


    @staticmethod
    def _make_exposure_key(option_id='', seller_item_id='', row_id=None):
        oid=str(option_id or '').strip()
        sid=str(seller_item_id or '').strip()
        if oid:
            return 'v:' + oid
        if sid:
            return 's:' + sid
        return ('r:' + str(row_id)) if row_id is not None else ''


    def _record_product_event(self, db, event_type, row, old_value, new_value, source=''):
        old=str(old_value or '').strip(); new=str(new_value or '').strip()
        if not old or not new or old==new:
            return False
        # Initial population from '미확인' is not a state-change alert; otherwise a
        # first full sync would create thousands of noisy notifications.
        if event_type=='sale_status' and old in ('미확인',''):
            return False
        try:
            row_id=row['id']
        except Exception:
            row_id=None
        def rv(name, default=''):
            try: return row[name]
            except Exception: return default
        option_id=str(rv('option_id') or '').strip()
        seller_item_id=str(rv('seller_product_item_id') or '').strip()
        key=self._make_exposure_key(option_id,seller_item_id,row_id)
        # The current row value actually changed, so one event row is enough. A
        # repeated sync with the same current value never reaches this insert.
        db.conn.execute("""INSERT INTO product_events(
            event_type,product_row_id,option_key,option_id,registered_product_id,
            model,option_name,old_value,new_value,source
        ) VALUES (?,?,?,?,?,?,?,?,?,?)""",(
            str(event_type or ''),row_id,key,option_id,str(rv('registered_product_id') or ''),
            str(rv('model') or ''),str(rv('option_name') or ''),old,new,str(source or '')))
        LOGGER.warning('상품 변경 이벤트 type=%s option=%s old=%s new=%s source=%s',event_type,option_id,old,new,source)
        return True


    def _record_exposure(self, db, option_id, seller_item_id, registered_id, exposed_id,
                         model='', option_name='', source='api', row_id=None):
        pid=str(exposed_id or '').strip()
        if not pid:
            return False
        key=self._make_exposure_key(option_id, seller_item_id, row_id)
        if not key:
            return False
        existing=db.query("SELECT exposed_product_id FROM product_exposure_history WHERE option_key=? AND source NOT IN ('api-list','sibling','api-single') ORDER BY id", (key,))
        before={str(x['exposed_product_id'] or '') for x in existing if x['exposed_product_id']}
        db.conn.execute("""INSERT INTO product_exposure_history(
            option_key,option_id,seller_product_item_id,registered_product_id,exposed_product_id,model,option_name,source
        ) VALUES (?,?,?,?,?,?,?,?)
        ON CONFLICT(option_key,exposed_product_id) DO UPDATE SET
            last_seen=CURRENT_TIMESTAMP,
            option_id=excluded.option_id,
            seller_product_item_id=excluded.seller_product_item_id,
            registered_product_id=excluded.registered_product_id,
            model=CASE WHEN excluded.model<>'' THEN excluded.model ELSE product_exposure_history.model END,
            option_name=CASE WHEN excluded.option_name<>'' THEN excluded.option_name ELSE product_exposure_history.option_name END,
            source=CASE
                WHEN product_exposure_history.source='manual' THEN product_exposure_history.source
                WHEN excluded.source='manual' THEN excluded.source
                WHEN product_exposure_history.source LIKE 'revenue%' THEN product_exposure_history.source
                WHEN excluded.source LIKE 'revenue%' THEN excluded.source
                WHEN product_exposure_history.source IN ('existing','sibling','excel-import','api-item','api-single')
                     AND excluded.source='api-list' THEN product_exposure_history.source
                ELSE excluded.source END""",
        (key,str(option_id or ''),str(seller_item_id or ''),str(registered_id or ''),pid,str(model or ''),str(option_name or ''),source))
        changed=bool(before and pid not in before)
        if changed:
            LOGGER.warning('노출상품 ID 변경 감지 option=%s sellerItem=%s old=%s new=%s', option_id, seller_item_id, ','.join(sorted(before)), pid)
        return changed


    def _best_trusted_exposure(self, db, option_id='', seller_item_id='', row_id=None):
        """Return the best known per-option productId, excluding list-level guesses."""
        key=self._make_exposure_key(option_id, seller_item_id, row_id)
        if not key:
            return '', ''
        row=db.one("""SELECT exposed_product_id,source,last_seen FROM product_exposure_history
                      WHERE option_key=? AND COALESCE(exposed_product_id,'')<>'' AND source NOT IN ('api-list','sibling','api-single')
                      ORDER BY CASE
                          WHEN source='manual' THEN 0
                          WHEN source LIKE 'revenue%' THEN 1
                          WHEN source IN ('existing','sibling','excel-import','api-item','api-single') THEN 2
                          ELSE 5 END,
                          last_seen DESC,id DESC LIMIT 1""", (key,))
        if not row:
            return '', ''
        return str(row['exposed_product_id'] or '').strip(), str(row['source'] or '')


    @staticmethod
    def _coupang_product_link(product_id, item_id='', vendor_item_id=''):
        """Build the canonical Coupang product URL from exposed product ID + vendorItemId only."""
        pid=str(product_id or '').strip()
        vid=str(vendor_item_id or '').strip()
        if not pid:
            return ''
        link=f'https://www.coupang.com/vp/products/{pid}'
        if vid:
            link += '?' + urllib.parse.urlencode({'vendorItemId':vid})
        return link


    def _merge_api_products(self, db, details):
        inserted = updated = 0
        fallback_option_ids=set()
        all_evidence=[]
        for detail in details:
            all_evidence.extend([detail]+detail.get('_exposureListRows', []))
        conflicts=set(exposure_lookup.extract(all_evidence, db.setting('api_vendor_id','').strip(),
            rocket_only=False)['conflicts']) if all_evidence else set()

        def clean_existing_model(existing, product_name, display_name, general_name):
            """Keep real/manual models, but clear the old API bug that copied product names into model."""
            if not existing:
                return ""
            current = str(existing['model'] or '').strip()
            if not current:
                return ""
            note = str(existing['note'] or '')
            # Only auto-created API rows are eligible for automatic cleanup.
            if not note.startswith('쿠팡 API'):
                return current
            names = {
                str(product_name or '').strip(),
                str(display_name or '').strip(),
                str(general_name or '').strip(),
                str(existing['product_name'] or '').strip(),
                str(existing['display_name'] or '').strip(),
            }
            names.discard('')
            if current in names:
                return ""
            return current

        def channels_from_item(item):
            # Rocket Growth 신규 응답 스키마에서는 한 구매옵션(item) 안에
            # marketplaceItemData와 rocketGrowthItemData가 각각 존재할 수 있다.
            channels = []
            # Coupang has used both spellings in responses/docs. The current
            # hybrid list response uses `marketPlaceItemData` (capital P).
            mp = item.get("marketPlaceItemData") or item.get("marketplaceItemData")
            rg = item.get("rocketGrowthItemData")
            if isinstance(mp, dict) and mp:
                channels.append(("판매자배송", mp, "marketplace"))
            if isinstance(rg, dict) and rg:
                channels.append(("로켓그로스", rg, "rocketGrowth"))
            if not channels:
                # 기존 마켓플레이스 응답 스키마 호환
                channels.append((None, item, "legacy"))
            return channels

        def merged_product_items(detail):
            """Merge detail items with the hybrid list's channel identifiers.

            The seller-product detail endpoint is the primary source. For hybrid
            products its response may contain only rocketGrowthItemData, while the
            Rocket Growth list response contains both marketPlaceItemData and
            rocketGrowthItemData. We borrow only those channel/item identifiers
            from the list response; list-level productId is never promoted to an
            option-level exposed product ID.
            """
            detail_items=[x for x in (detail.get("items") or []) if isinstance(x,dict)]
            list_items=[x for x in (detail.get("_listItems") or []) if isinstance(x,dict)]
            if not list_items:
                return detail_items or [None]
            def identities(item):
                sources=[item]+[item.get(k) or {} for k in ('marketPlaceItemData','marketplaceItemData','rocketGrowthItemData')]
                return {str(x['vendorItemId']) for x in sources if isinstance(x,dict) and x.get('vendorItemId')}
            merged=[]; used=set()
            for li in list_items:
                matches=[d for d in detail_items if identities(li) & identities(d)]
                # Never join two options merely because they share a display name.
                di=matches[0] if len(matches)==1 else None
                row=dict(li)
                if di is not None:
                    used.add(id(di))
                    for k,v in di.items():
                        if v not in (None,"",[],{}): row[k]=v
                merged.append(row)
            merged.extend(d for d in detail_items if id(d) not in used)
            return merged or [None]

        for detail in details:
            seller_id = str(detail.get("sellerProductId") or "")
            list_product_id = str(detail.get("_listProductId") or "")
            product_name = detail.get("sellerProductName") or ""
            display_name = detail.get("displayProductName") or ""
            category = str(detail.get("productGroup") or "").strip()
            api_status = detail.get("status") or detail.get("statusName") or ""
            observed=[detail]+detail.get('_exposureListRows', [])
            # Keep the unmerged channel rows so detail/list field precedence cannot hide IDs.
            if detail.get('_listItems'):
                observed.append(dict(sellerProductId=seller_id, vendorId=detail.get('vendorId'), items=detail['_listItems']))
            verified=exposure_lookup.extract(observed, db.setting('api_vendor_id','').strip(),
                seller_product_id=seller_id, rocket_only=False)
            items = merged_product_items(detail)

            for item in items:
                item = item or {}
                option_name = item.get("itemName") or ""
                for forced_fulfillment, source, channel in channels_from_item(item):
                    vendor_item = source.get("vendorItemId") or item.get("vendorItemId")
                    seller_item = source.get("sellerProductItemId") or item.get("sellerProductItemId")
                    option_id = str(vendor_item or seller_item or "")
                    model = (source.get("modelNo") or source.get("externalVendorSku") or item.get("modelNo") or item.get("externalVendorSku") or "").strip()
                    price_data = source.get("priceData") if isinstance(source.get("priceData"), dict) else {}
                    sale_price = num(price_data.get("salePrice", source.get("salePrice", item.get("salePrice"))), None)
                    # A hybrid list item may omit itemId in marketPlaceItemData while
                    # the same purchase option's rocketGrowthItemData carries it. The
                    # item object represents one purchase option, so share that itemId
                    # across its two fulfillment channels when necessary.
                    mp_data = item.get("marketPlaceItemData") or item.get("marketplaceItemData") or {}
                    rg_data = item.get("rocketGrowthItemData") or {}
                    shared_item_id = item.get("itemId") or mp_data.get("itemId") or rg_data.get("itemId")
                    item_id = source.get("itemId") or shared_item_id
                    # Only item/channel-level productId is unambiguous for an option.
                    # A seller-product/list-level productId cannot represent split/merged
                    # multi-option products, so only single-item products may use it.
                    product_id = str(verified['latest'].get(str(vendor_item or ''), {}).get('productId') or '')
                    if str(vendor_item or '') in conflicts or str(vendor_item or '') in detail.get('_exposureConflicts', ()):
                        product_id = ''
                    if not product_id and vendor_item:
                        fallback_option_ids.add(str(vendor_item))
                    fulfillment_type = forced_fulfillment or "판매자배송"
                    existing = None

                    if vendor_item or seller_item:
                        existing = db.one(
                            """SELECT * FROM products WHERE
                               COALESCE(NULLIF(fulfillment_type,''),'판매자배송')=? AND (
                               (?<>'' AND option_id=?) OR
                               (?='' AND COALESCE(option_id,'')='' AND COALESCE(seller_product_item_id,'')=?))
                               ORDER BY id LIMIT 1""",
                            (fulfillment_type, str(vendor_item or ''), str(vendor_item or ''), str(vendor_item or ''), str(seller_item or ''))
                        )
                    link = self._coupang_product_link(product_id, item_id, vendor_item)

                    sibling = self._sibling_business_row(db, seller_id, option_name, fulfillment_type)
                    sibling_model = str(sibling['model'] or '').strip() if sibling else ''
                    sibling_category = self._usable_internal_category(sibling['category']) if sibling else ''
                    sibling_gift = sibling['gift'] if sibling else None
                    sibling_coupon = sibling['coupon_price'] if sibling else None
                    sibling_map = sibling['map_price'] if sibling else None
                    if existing:
                        # Model column must contain a real model number / vendor SKU only.
                        # Never fall back to sellerProductName/generalProductName.
                        preserved_model = str(existing['model'] or '').strip()
                        final_model = self._resolve_model_for_option(str(vendor_item or ''),db) or preserved_model or pricing.exact_model(db,model)
                        final_category = (self._usable_internal_category(existing['category'])
                                          or sibling_category or self._usable_internal_category(category))
                        existing_pid = str(existing['exposed_product_id'] or '').strip()
                        trusted_pid, trusted_source = self._best_trusted_exposure(
                            db, existing['option_id'], existing['seller_product_item_id'], existing['id'])
                        # Existing values win; only explicit same-option evidence fills gaps.
                        final_product_id = existing_pid or trusted_pid or product_id
                        exposure_source = (trusted_source if trusted_pid else 'api-item') if final_product_id and not existing_pid else ''
                        link = self._coupang_product_link(final_product_id, item_id, vendor_item)
                        final_link = str(existing['link'] or '').strip() or link
                        final_gift = existing['gift'] if existing['gift'] not in (None, '') else sibling_gift
                        final_coupon = existing['coupon_price']
                        final_map = existing['map_price']
                        effective_sale = sale_price if sale_price is not None else existing['sale_price']
                        final_diff = pricing.price_diff(effective_sale, final_coupon, final_map)
                        final_status = str(existing['status'] or ('로켓그로스' if fulfillment_type=='로켓그로스' else '판매중'))
                        db.conn.execute('''UPDATE products SET category=?,fulfillment_type=?,status=?,model=?,product_name=?,display_name=?,registered_product_id=?,exposed_product_id=?,option_name=?,option_id=?,seller_product_item_id=?,item_id=?,gift=?,sale_price=COALESCE(?,sale_price),coupon_price=?,map_price=?,price_diff=?,link=?,updated_at=CURRENT_TIMESTAMP WHERE id=?''',
                                        (final_category, fulfillment_type, final_status, final_model, product_name, display_name, seller_id, final_product_id, option_name, str(vendor_item or option_id or ''), str(seller_item or ''), str(item_id or ''), final_gift, sale_price, final_coupon, final_map, final_diff, final_link, existing['id']))
                        if sale_price is not None:
                            pricing.mark(db,existing['id'],'api',sale_source='API',sale_checked_at=datetime.now().isoformat(),observed_sale_price=sale_price)
                        if final_product_id and exposure_source:
                            self._record_exposure(db, str(vendor_item or option_id or ''), str(seller_item or ''),
                                                  seller_id, final_product_id, final_model, option_name, exposure_source, existing['id'])
                            if existing_pid and existing_pid != final_product_id and exposure_source in ('api-item','api-single'):
                                self._record_product_event(db,'exposure_id',existing,existing_pid,final_product_id,exposure_source)
                        updated += 1
                        LOGGER.debug("상품 업데이트 channel=%s sellerProductId=%s option=%s vendorItemId=%s sellerProductItemId=%s productId=%s listProductId=%s finalProductId=%s row=%s", channel, seller_id, option_name, vendor_item, seller_item, product_id, list_product_id, final_product_id, existing['id'])
                    else:
                        # A Rocket Growth row is another fulfillment channel for the same option.
                        # Inherit our internal management fields from the marketplace/manual sibling.
                        final_model = self._resolve_model_for_option(str(vendor_item or ''),db) or pricing.exact_model(db,model)
                        final_category = sibling_category or self._usable_internal_category(category)
                        final_product_id = product_id
                        exposure_source = 'api-item' if product_id else ''
                        link = self._coupang_product_link(final_product_id, item_id, vendor_item)
                        final_gift = sibling_gift
                        final_coupon = None
                        delivery = source.get('deliveryChargeType') or (detail.get('deliveryChargeType') if fulfillment_type=='판매자배송' else None)
                        base_map,final_map,map_source = pricing.new_guide(db,final_model,delivery)
                        final_diff = pricing.price_diff(sale_price,final_coupon,final_map)
                        note = '지도가: '+map_source+' / 기본='+str(base_map)+' / 배송='+str(delivery)+' / 쿠팡 API 자동등록' + (' (로켓그로스)' if fulfillment_type == '로켓그로스' else '')
                        if not final_model:
                            note += ' / 모델번호·판매자상품코드 미등록'
                        cur = db.conn.execute('''INSERT INTO products(category,fulfillment_type,status,model,product_name,display_name,registered_product_id,exposed_product_id,option_name,option_id,seller_product_item_id,item_id,gift,sale_price,coupon_price,map_price,price_diff,link,note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                                        (final_category, fulfillment_type, ('로켓그로스' if fulfillment_type=='로켓그로스' else '판매중'), final_model, product_name, display_name, seller_id, final_product_id, option_name, str(vendor_item or option_id or ''), str(seller_item or ''), str(item_id or ''), final_gift, sale_price, final_coupon, final_map, final_diff, link, note))
                        if final_product_id and exposure_source:
                            self._record_exposure(db, str(vendor_item or option_id or ''), str(seller_item or ''),
                                                  seller_id, final_product_id, final_model, option_name, exposure_source, cur.lastrowid)
                        inserted += 1
                        LOGGER.info("상품 신규 channel=%s sellerProductId=%s option=%s vendorItemId=%s sellerProductItemId=%s productId=%s listProductId=%s finalProductId=%s", channel, seller_id, option_name, vendor_item, seller_item, product_id, list_product_id, final_product_id)
                    if not existing:
                        pricing.mark(db,cur.lastrowid,'api',sale_source='API',sale_checked_at=datetime.now().isoformat(),observed_sale_price=sale_price,map_source=map_source,base_map=base_map,delivery_type=delivery,coupon_source='미수집')
                    image_url = rocket_inventory.product_image_url(item)
                    if image_url:
                        db.conn.execute('UPDATE products SET image_url=? WHERE id=?',
                                        (image_url, existing['id'] if existing else cur.lastrowid))
        for row in db.query("SELECT * FROM products WHERE COALESCE(model,'')='' AND COALESCE(option_id,'')<>''"):
            db.conn.execute("INSERT OR IGNORE INTO unmatched_options(option_id,option_name,product_name,registered_product_id) VALUES (?,?,?,?)",(row['option_id'],row['option_name'],row['product_name'],row['registered_product_id']))
        db.conn.commit()
        # Do not delete another option merely because its seller-item ID/name matches.
        return inserted, updated, sorted(fallback_option_ids)


    def _apply_revenue_exposure_map(self, db, exposure_result, source_prefix="revenue"):
        """Apply option-level productIds learned from revenue history.

        Fill only blank IDs from unambiguous evidence; preserve stored IDs and links.
        """
        latest=(exposure_result or {}).get('latest') or {}
        history=(exposure_result or {}).get('history') or {}
        changed=0; touched=0
        for vid, by_pid in history.items():
            current=(latest.get(str(vid)) or {})
            new_pid=str(current.get('productId') or '').strip()
            if (str(vid) in exposure_result.get('ambiguous', []) or not new_pid
                    or new_pid not in by_pid):
                continue
            rows=db.query('SELECT * FROM products WHERE option_id=? ORDER BY id', (str(vid),))
            if current.get('sellerProductId'):
                rows=[row for row in rows if str(row['registered_product_id'])==str(current['sellerProductId'])]
            if not rows:
                continue
            for pid, seen_date in (by_pid or {}).items():
                if not pid or str(pid)=='0':
                    continue
                for row in rows:
                    self._record_exposure(
                        db, row['option_id'], row['seller_product_item_id'],
                        row['registered_product_id'], str(pid), row['model'], row['option_name'],
                        source_prefix + ':' + str(seen_date or ''), row['id'])
            current=(latest.get(str(vid)) or {})
            new_pid=str(current.get('productId') or '').strip()
            seen_date=str(current.get('seenDate') or '')
            if not new_pid or new_pid not in by_pid:
                continue
            for row in rows:
                old_pid=str(row['exposed_product_id'] or '').strip()
                old_link=str(row['link'] or '').strip()
                if old_pid:
                    continue
                new_link=self._coupang_product_link(new_pid, '', row['option_id'])
                final_link=old_link or new_link
                db.conn.execute('UPDATE products SET exposed_product_id=?,link=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',
                                (new_pid, final_link, row['id']))
                touched += 1
                if old_pid != new_pid:
                    changed += 1
                    if old_pid:
                        self._record_product_event(db,'exposure_id',row,old_pid,new_pid,'revenue:' + seen_date)
                    LOGGER.info('매출내역 노출ID 보정 option=%s old=%s new=%s seen=%s row=%s',
                                vid, old_pid, new_pid, seen_date, row['id'])
        db.conn.commit()
        return touched, changed


    def _merge_failed_list_products(self, db, failed_products):
        """Preserve list-level product info when seller-product detail temporarily fails."""
        inserted = updated = 0
        for entry in failed_products:
            p = entry.get('product') or {}
            sid = str(p.get('sellerProductId') or '')
            if not sid: continue
            name = p.get('sellerProductName') or p.get('displayProductName') or ''
            category = ''
            api_status = p.get('statusName') or p.get('status') or ''  # 등록/승인상태일 뿐 판매상태가 아님
            source_list=list(p.get('_sources') or []); sources=','.join(source_list)
            rows = db.query('SELECT * FROM products WHERE registered_product_id=? ORDER BY id', (sid,))
            if rows:
                for row in rows:
                    current_model = str(row['model'] or '').strip(); row_note = str(row['note'] or '')
                    db.conn.execute(
                        """UPDATE products SET
                           model=?,
                           product_name=CASE WHEN ?<>'' THEN ? ELSE product_name END,
                           category=CASE WHEN COALESCE(category,'')='' AND ?<>'' THEN ? ELSE category END,
                           updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                        (current_model, name, name, category, category, row['id'])
                    )
                    updated += 1
                LOGGER.warning('상세조회 실패 상품 기존행 보존 sellerProductId=%s name=%s registrationStatus=%s sources=%s rows=%s error=%s',sid, name, api_status, sources, len(rows), entry.get('error',''))
            else:
                fulfillment = '로켓그로스' if source_list == ['rocketGrowth'] else '판매자배송'
                model = ''; note = '쿠팡 API 상세조회 실패 - 목록정보 임시등록 / 모델명 미확인'
                if sources: note += f' ({sources})'
                db.conn.execute(
                    """INSERT INTO products(
                       category,fulfillment_type,status,model,product_name,display_name,registered_product_id,
                       exposed_product_id,option_name,option_id,link,note
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (category, fulfillment, ('로켓그로스' if fulfillment=='로켓그로스' else '판매중'), model, name, '', sid, '', '[상세조회 실패]', '', '', note)
                )
                inserted += 1
                LOGGER.warning('상세조회 실패 상품 placeholder 생성 sellerProductId=%s name=%s registrationStatus=%s sources=%s error=%s',sid, name, api_status, sources, entry.get('error',''))
        db.conn.commit()
        return inserted, updated


    @staticmethod
    def _sales_status_from_inventory(fulfillment_type, data):
        """Translate the option inventory/status response into the app's sale status."""
        if not isinstance(data, dict) or 'onSale' not in data:
            return '미확인'
        raw_on_sale=data.get('onSale')
        if isinstance(raw_on_sale,str):
            t=raw_on_sale.strip().lower()
            if t in ('true','1','y','yes'): on_sale=True
            elif t in ('false','0','n','no'): on_sale=False
            else: return '미확인'
        elif isinstance(raw_on_sale,(bool,int)):
            on_sale=bool(raw_on_sale)
        else:
            return '미확인'
        if not on_sale:
            return '판매중지'
        # Marketplace options with an explicitly reported zero sellable inventory are
        # sold out. Rocket Growth warehouse stock is tracked by the separate RG inventory
        # API, so do not infer RG 품절 from this generic field alone.
        if str(fulfillment_type or '판매자배송') == '판매자배송' and data.get('amountInStock') is not None:
            try:
                if int(data.get('amountInStock')) <= 0:
                    return '품절'
            except Exception:
                pass
        return '판매중'


    def _refresh_sale_status_from_api(self, api, db, option_ids=None, progress=None):
        """Query vendorItem sale status and persist successful results immediately.

        Inventory API errors are *not* sale statuses.  In particular, Coupang can
        intermittently return "유효한 옵션이 없습니다" for a vendorItemId that is
        still present in product data.  Keep the last known sale_status and record
        the query error separately instead of converting the row to a fake state.
        """
        if option_ids is None:
            rows=db.query("""SELECT DISTINCT option_id FROM products
                             WHERE COALESCE(option_id,'')<>''
                             ORDER BY option_id""")
            option_ids=[str(r['option_id']) for r in rows]
        option_ids=list(dict.fromkeys(str(x or '').strip() for x in option_ids if str(x or '').strip()))
        checked=changed=errors=0
        stamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        total=len(option_ids)
        for idx,vid in enumerate(option_ids,1):
            api.check_cancelled()
            api.phase=f'판매상태 {idx}/{total}'
            try:
                data=api.get_item_inventory(vid)
                target_rows=db.query("SELECT * FROM products WHERE option_id=?",(vid,))
                for row in target_rows:
                    fulfillment=str(row['fulfillment_type'] or '판매자배송')
                    new_status=self._sales_status_from_inventory(fulfillment,data)
                    old_status=str(row['sale_status'] or '')
                    qty=data.get('amountInStock')
                    try: qty=int(qty) if qty is not None else None
                    except Exception: qty=None
                    db.conn.execute("""UPDATE products
                                       SET sale_status=?,api_stock_quantity=?,sale_status_checked_at=?,
                                           sale_status_error=NULL,sale_status_error_at=NULL,updated_at=CURRENT_TIMESTAMP
                                       WHERE id=?""",
                                    (new_status,qty,stamp,row['id']))
                    if old_status != new_status:
                        changed += 1
                        self._record_product_event(db,'sale_status',row,old_status,new_status,'inventory-api')
                        LOGGER.info('판매상태 변경 option=%s fulfillment=%s old=%s new=%s stock=%s',vid,fulfillment,old_status,new_status,qty)
                checked += 1
                db.conn.commit()
            except Exception as e:
                if getattr(e, 'stop_sync', False):
                    raise
                errors += 1
                message=str(e)[:500]
                target_rows=db.query("SELECT id FROM products WHERE option_id=?",(vid,))
                for row in target_rows:
                    db.conn.execute("""UPDATE products
                                       SET sale_status_error=?,sale_status_error_at=?,updated_at=CURRENT_TIMESTAMP
                                       WHERE id=?""",(message,stamp,row['id']))
                db.conn.commit()
                LOGGER.warning('옵션 판매상태 조회 실패 - 기존 상태 유지 vendorItemId=%s error=%s',vid,e)
            if progress and (idx==1 or idx==total or idx%10==0):
                progress(f'판매상태 확인 {idx}/{total} · 변경 {changed} · 조회오류 {errors}')
            api.wait(0.04)
        db.conn.commit()
        return {'checked':checked,'changed':changed,'errors':errors,'total':total,'checkedAt':stamp}


    def _sync_product_data(self, api, db2):
        LOGGER.info("상품 동기화 시작 vendor=%s", api.vendor_id)
        marketplace=api.get_all_products(lambda msg:self.api_queue.put(('status',msg)), label="판매자배송/하이브리드")
        rocket=api.get_all_products(lambda msg:self.api_queue.put(('status',msg)), business_types=["rocketGrowth"], label="로켓그로스/하이브리드")
        by_id={}
        for source_name, rows in (("marketplace", marketplace), ("rocketGrowth", rocket)):
            for p in rows:
                sid=str(p.get('sellerProductId') or '')
                if not sid:
                    continue
                if sid not in by_id:
                    by_id[sid]=dict(p)
                    by_id[sid]['_sources']=[source_name]
                    by_id[sid]['_exposureListRows']=[dict(p)]
                    first_pid=str(p.get('productId') or '').strip()
                    by_id[sid]['_listProductIds']=[first_pid] if first_pid else []
                else:
                    cur=by_id[sid]
                    cur['_exposureListRows'].append(dict(p))
                    srcs=cur.setdefault('_sources',[])
                    pid=str(p.get('productId') or '').strip()
                    pids=cur.setdefault('_listProductIds',[])
                    if pid and pid not in pids:
                        pids.append(pid)
                    if source_name not in srcs:
                        srcs.append(source_name)
                    for k,v in p.items():
                        if v not in (None,'',[],{}) and cur.get(k) in (None,'',[],{}):
                            cur[k]=v
        products=list(by_id.values())
        LOGGER.info("목록 합산 marketplace=%s rocketGrowth=%s unique=%s", len(marketplace), len(rocket), len(products))
        details=[]; errors=[]; failed_products=[]
        total=len(products)
        for i,p in enumerate(products,1):
            api.check_cancelled()
            api.phase=f'상품 상세 {i}/{total}'
            sid=p.get('sellerProductId')
            if not sid: continue
            try:
                detail=api.get_product(sid)
                list_pids=[str(x) for x in (p.get('_listProductIds') or []) if str(x).strip()]
                if len(list_pids)>1:
                    LOGGER.warning("목록 API 노출상품 ID 복수 sellerProductId=%s ids=%s", sid, ','.join(list_pids))
                detail['_listProductId'] = list_pids[0] if list_pids else str(p.get('productId') or '')
                detail['_listProductIds'] = list_pids
                detail['_listItems'] = p.get('items') or []
                detail['_exposureListRows'] = p.get('_exposureListRows') or []
                details.append(detail)
            except Exception as e:
                if getattr(e, 'stop_sync', False):
                    raise
                sources=','.join(p.get('_sources') or [])
                name=p.get('sellerProductName') or ''
                status=p.get('statusName') or p.get('status') or ''
                err=f'{sid}: {e} / name={name} / status={status} / sources={sources}'
                errors.append(err)
                failed_products.append({'product': p, 'error': str(e)})
                LOGGER.exception(
                    "상품 상세조회 실패 sellerProductId=%s name=%s status=%s sources=%s",
                    sid, name, status, sources
                )
            if i==1 or i==total or i%10==0:
                self.api_queue.put(('status',f'상품 상세 {i}/{total} 조회 중...'))
            # 상세조회 burst를 조금 완화해 쿠팡 게이트웨이의 간헐적 DEFAULT 400을 줄인다.
            api.wait(0.08)

        # Retry limits and backoff live in the common request layer. A failed
        # detail keeps the existing product through the list fallback below.
        api.check_cancelled()
        list_result=exposure_lookup.extract(marketplace+rocket+details, api.vendor_id, rocket_only=False)
        for detail in details:
            detail['_exposureConflicts']=set(list_result['conflicts'])
        ins,upd,fallback_option_ids=self._merge_api_products(db2,details)
        fb_ins,fb_upd=self._merge_failed_list_products(db2,failed_products)
        ins += fb_ins
        upd += fb_upd
        try:
            model_repair=self._auto_repair_model_links(db2)
            LOGGER.info('상품 동기화 후 모델 자동연결 linked=%s pending=%s',model_repair.get('linked',0),model_repair.get('pendingLinked',0))
        except Exception:
            LOGGER.exception('상품 동기화 후 모델 자동연결 실패')

        # Only unresolved blank IDs need revenue enrichment; saved IDs remain authoritative.
        exposure_touched=0; exposure_changed=0; warnings=[]
        if list_result['latest']:
            list_result['history']={vid:{v['productId']:datetime.now().strftime('%Y-%m-%d')}
                                    for vid,v in list_result['latest'].items()}
            exposure_touched,exposure_changed=self._apply_revenue_exposure_map(db2,list_result,source_prefix='rg-list')
        try:
            fallback_ids=[str(x) for x in fallback_option_ids if str(x).strip() and str(x) not in list_result['conflicts']]
            if fallback_ids:
                missing={str(r['option_id']) for r in db2.query(
                    "SELECT option_id FROM products WHERE COALESCE(TRIM(exposed_product_id),'')='' AND COALESCE(option_id,'')<>''")}
                fallback_ids=[oid for oid in fallback_ids if oid in missing]
            if db2.setting('display_multitap_only','1') == '1' and fallback_ids:
                clause=self._multitap_product_clause('p')
                allowed={str(r['option_id']) for r in db2.query(
                    f"SELECT DISTINCT p.option_id FROM products p WHERE COALESCE(p.option_id,'')<>'' AND {clause}")
                    if str(r['option_id'] or '').strip()}
                fallback_ids=[x for x in fallback_ids if x in allowed]
            if fallback_ids:
                self.api_queue.put(('status',f'상품조회 완료 / 옵션별 productId 미제공 {len(fallback_ids)}개만 fallback 검증 중...'))
                recent=api.get_revenue_exposure_map(
                    fallback_ids, lookback_days=31,
                    progress=lambda msg:self.api_queue.put(('status','fallback · '+msg)))
                t,c=self._apply_revenue_exposure_map(db2,recent)
                exposure_touched += t; exposure_changed += c

                # 최근 매출에도 없고 현재 노출ID까지 비어 있는 옵션만 최초 1회
                # 186일까지 확장한다. 기존 값이 있는 옵션 때문에 긴 과거 조회를
                # 매번 돌지는 않는다.
                if db2.setting('exposure_fallback_bootstrap_v0426_done','0') != '1':
                    unresolved_recent={str(x) for x in (recent.get('unresolved') or []) if str(x).strip()}
                    remaining=[]
                    for oid in fallback_ids:
                        if oid not in unresolved_recent:
                            continue
                        row=db2.one("SELECT exposed_product_id FROM products WHERE option_id=? ORDER BY id LIMIT 1", (oid,))
                        if not row or not str(row['exposed_product_id'] or '').strip():
                            remaining.append(oid)
                    if remaining:
                        self.api_queue.put(('status',f'미확인 노출ID 초기 보완: {len(remaining)}개 과거 내역 확인 중...'))
                        historic=api.get_revenue_exposure_map(
                            remaining, lookback_days=186,
                            progress=lambda msg:self.api_queue.put(('status','fallback · '+msg)))
                        t,c=self._apply_revenue_exposure_map(db2,historic)
                        exposure_touched += t; exposure_changed += c
                    db2.set_setting('exposure_fallback_bootstrap_v0426_done','1')
                    db2.set_setting('exposure_fallback_bootstrap_v0426_at',datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
                LOGGER.info('상품조회 미제공 옵션 fallback 완료 candidates=%s touched=%s changed=%s', len(fallback_ids), exposure_touched, exposure_changed)
            else:
                LOGGER.info('상품조회 API가 옵션별 노출상품 ID를 직접 제공했거나 fallback 대상 없음')
        except Exception as e:
            if getattr(e, 'stop_sync', False):
                raise
            # Fallback failure must never invalidate the product-detail sync.
            LOGGER.exception('옵션별 노출ID fallback 실패: %s', e)
            warnings.append('노출 ID 보완 실패')
            self.api_queue.put(('status','상품조회 동기화 완료 / 옵션별 노출ID fallback만 실패하여 기존 값 유지'))

        sale_status_result={'checked':0,'changed':0,'errors':0,'total':0,'checkedAt':''}
        try:
            self.api_queue.put(('status','상품정보 반영 완료 / 옵션별 판매상태 확인 중...'))
            sale_status_result=self._refresh_sale_status_from_api(
                api,db2,progress=lambda msg:self.api_queue.put(('status','판매상태 · '+msg)))
            db2.set_setting('api_last_sale_status_sync',sale_status_result.get('checkedAt',''))
        except Exception as e:
            if getattr(e, 'stop_sync', False):
                raise
            LOGGER.exception('상품 동기화 후 판매상태 확인 실패: %s',e)
            warnings.append('판매상태 확인 실패')
            self.api_queue.put(('status','상품정보 동기화 완료 / 판매상태 확인만 실패하여 기존 상태 유지'))

        stamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        db2.set_setting('api_last_sync',stamp)
        db2.set_setting('api_last_sync_total',len(details))
        db2.set_setting('api_last_sync_errors',len(errors))
        db2.set_setting('api_last_exposure_changed',exposure_changed)
        if errors:
            LOGGER.error("동기화 상세조회 오류 %s건:\n%s", len(errors), "\n".join(errors))
        LOGGER.info(
            "상품 동기화 완료 신규=%s 업데이트=%s 상세=%s 오류=%s fallback신규=%s fallback보존=%s",
            ins, upd, len(details), len(errors), fb_ins, fb_upd
        )
        return {'ok':not errors and not sale_status_result.get('errors',0) and not warnings,
                'text':f'상품 {len(details)}개 · 상세 오류 {len(errors)}개 · 판매상태 오류 {sale_status_result.get("errors",0)}개' + (' · '+', '.join(warnings) if warnings else '')}


def migrate_legacy_secrets(path):
    """Caller creates SQLite backup first. No partial key replacement."""
    conn=sqlite3.connect(path)
    try:
        with conn:
            for key,value in conn.execute("SELECT key,value FROM settings WHERE key IN ('api_access_key_enc','api_secret_key_enc')").fetchall():
                if not value or value.startswith('dpapi:'):continue
                plain=unprotect_secret(value)
                if not plain:raise ValueError('기존 키를 해독하지 못했습니다. 저장된 키는 유지됩니다.')
                encrypted=protect_secret(plain)
                if unprotect_secret(encrypted)!=plain:raise ValueError('API 키 암호화 검증에 실패했습니다. 기존 키는 유지됩니다.')
                conn.execute('UPDATE settings SET value=? WHERE key=?',(encrypted,key))
    finally:conn.close()
