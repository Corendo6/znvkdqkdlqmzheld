CREATE TABLE fulfillment_rates (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 tier_label TEXT NOT NULL, min_price REAL, max_price REAL,
 size_type TEXT NOT NULL,
 shipping_regular REAL, shipping_current REAL,
 inout_regular REAL, inout_current REAL
);
CREATE TABLE gross_margin_profiles(
            model TEXT PRIMARY KEY,
            size_type TEXT,
            source TEXT DEFAULT 'margin-ref',
            manual_cost REAL,
            cost_source TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
CREATE TABLE inbounds (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 inbound_date TEXT NOT NULL, category TEXT, model TEXT NOT NULL,
 quantity REAL NOT NULL, memo TEXT,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE margin_refs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 method TEXT NOT NULL, category TEXT, model TEXT NOT NULL,
 size_desc TEXT, three_sum REAL, weight REAL, size_type TEXT,
 commission REAL, commission_vat REAL, cost REAL, sale_price REAL,
 inout_fee REAL, shipping_fee REAL, total_fee REAL,
 settlement REAL, margin REAL, link TEXT
);
CREATE TABLE model_master(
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
        );
CREATE TABLE option_model_map(
            option_id TEXT PRIMARY KEY,
            model TEXT NOT NULL,
            source TEXT DEFAULT 'products',
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
CREATE TABLE product_events(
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
        );
CREATE TABLE product_exposure_history(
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
        );
CREATE TABLE products (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 category TEXT, status TEXT, model TEXT NOT NULL,
 product_name TEXT, display_name TEXT,
 registered_product_id TEXT, exposed_product_id TEXT,
 option_name TEXT, option_id TEXT, gift TEXT,
 sale_price REAL, coupon_price REAL, map_price REAL, price_diff REAL,
 link TEXT, note TEXT,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP
, seller_product_item_id TEXT, item_id TEXT, item_winner TEXT DEFAULT '미확인', fulfillment_type TEXT DEFAULT '판매자배송', sale_status TEXT DEFAULT '미확인', api_stock_quantity INTEGER, sale_status_checked_at TEXT, sale_status_error TEXT, sale_status_error_at TEXT, image_url TEXT);
CREATE TABLE rg_inventory_snapshots(
        vendor_id TEXT NOT NULL, option_id TEXT NOT NULL, external_sku_id TEXT,
        orderable_quantity INTEGER, sales_30 INTEGER, fetched_at TEXT NOT NULL,
        in_latest_response INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY(vendor_id,option_id));
CREATE TABLE rg_order_items(
        vendor_id TEXT NOT NULL, order_id TEXT NOT NULL, option_id TEXT NOT NULL,
        paid_date TEXT NOT NULL, product_name TEXT NOT NULL DEFAULT '',
        quantity INTEGER NOT NULL, revenue TEXT NOT NULL, fetched_at TEXT NOT NULL,
        PRIMARY KEY(vendor_id,order_id,option_id));
CREATE TABLE rg_replenishment(
        vendor_id TEXT NOT NULL, option_id TEXT NOT NULL,
        pending_quantity INTEGER CHECK(pending_quantity >= 0),
        pack_quantity INTEGER NOT NULL DEFAULT 1 CHECK(pack_quantity >= 1),
        note TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
        PRIMARY KEY(vendor_id,option_id));
CREATE TABLE rg_sales_coverage(
        vendor_id TEXT NOT NULL, sale_date TEXT NOT NULL, fetched_at TEXT NOT NULL,
        PRIMARY KEY(vendor_id,sale_date));
CREATE TABLE rg_sales_legacy_coverage(
        vendor_id TEXT NOT NULL, sale_date TEXT NOT NULL, fetched_at TEXT NOT NULL,
        PRIMARY KEY(vendor_id,sale_date));
CREATE TABLE sales (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 sale_date TEXT NOT NULL, model TEXT NOT NULL, method TEXT,
 revenue REAL DEFAULT 0, orders REAL DEFAULT 0, quantity REAL DEFAULT 0,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
, option_id TEXT, option_name TEXT, product_name TEXT, registered_product_id TEXT, source TEXT);
CREATE TABLE sales_pending(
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
        );
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE unmatched_options(
            option_id TEXT PRIMARY KEY,
            option_name TEXT,
            product_name TEXT,
            registered_product_id TEXT,
            method TEXT,
            first_seen TEXT DEFAULT CURRENT_TIMESTAMP,
            last_seen TEXT DEFAULT CURRENT_TIMESTAMP
        );
CREATE INDEX idx_exposure_history_key ON product_exposure_history(option_key);
CREATE INDEX idx_exposure_history_pid ON product_exposure_history(exposed_product_id);
CREATE INDEX idx_inbounds_date ON inbounds(inbound_date);
CREATE INDEX idx_inbounds_model ON inbounds(model);
CREATE INDEX idx_margin_refs_model ON margin_refs(model);
CREATE INDEX idx_model_master_category ON model_master(category);
CREATE INDEX idx_option_model_map_model ON option_model_map(model);
CREATE INDEX idx_product_events_option_key ON product_events(option_key);
CREATE INDEX idx_product_events_type_ack ON product_events(event_type,acknowledged_at);
CREATE INDEX idx_products_exposed_id ON products(exposed_product_id);
CREATE INDEX idx_products_fulfillment ON products(fulfillment_type);
CREATE INDEX idx_products_item_id ON products(item_id);
CREATE INDEX idx_products_model ON products(model);
CREATE INDEX idx_products_option_id ON products(option_id);
CREATE INDEX idx_products_registered_id ON products(registered_product_id);
CREATE INDEX idx_products_seller_item_id ON products(seller_product_item_id);
CREATE INDEX idx_products_status ON products(status);
CREATE INDEX idx_rg_orders_date ON rg_order_items(vendor_id,paid_date,option_id);
CREATE INDEX idx_sales_date ON sales(sale_date);
CREATE INDEX idx_sales_model ON sales(model);
CREATE INDEX idx_sales_option_date ON sales(option_id,sale_date);
CREATE INDEX idx_sales_pending_option_id ON sales_pending(option_id);