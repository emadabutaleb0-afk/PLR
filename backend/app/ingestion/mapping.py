"""Smart Column Mapping & Self-Healing Ingestion Engine.

Provides:
- Comprehensive alias dictionary across ERP/POS systems (Odoo, SAP, Dynamics, Excel)
- Arabic and English column name resolution
- Levenshtein fuzzy matching
- Schema inference and table detection
- Persistent custom mappings storage
"""
from __future__ import annotations
import os
import json
import difflib
import logging
from pathlib import Path
from typing import Any
import pandas as pd
from app.core.config import get_settings
from app.ingestion.specs import FILES, FileSpec

log = logging.getLogger("merchbrain.mapping")

# Extensive canonical aliases for fashion and commercial retail tables
COLUMN_ALIASES: dict[str, list[str]] = {
    # Product & Master Data
    "SKU": [
        "sku", "item_code", "item_no", "item_id", "product_code", "barcode", "article_no",
        "part_number", "style_code", "model_code", "كود_الصنف", "الباركود", "رمز_المنتج", "كود_الموديل"
    ],
    "Product_ID": [
        "product_id", "prod_id", "item_id", "product_key", "id_product", "product_no",
        "كود_المنتج", "معرف_المنتج"
    ],
    "Product_Name": [
        "product_name", "item_name", "description", "title", "name", "product_desc",
        "item_description", "product_title", "اسم_الصنف", "اسم_المنتج", "الوصف"
    ],
    "Brand": ["brand", "brand_name", "make", "designer", "label", "الماركة", "العلامة_التجارية"],
    "Product_Family": ["product_family", "family", "category", "sub_category", "group", "item_group", "الفئة", "العائلة"],
    "Gender": ["gender", "sex", "target_gender", "النوع", "الجنس"],
    "Audience": ["audience", "target_audience", "age_group", "segment", "الجمهور"],
    "Catalog_Season": ["catalog_season", "season", "collection", "year_season", "الموسم"],
    "Sizes": ["sizes", "available_sizes", "size_range", "المقاسات"],
    "Public_Retail_Price_EGP": [
        "public_retail_price_egp", "retail_price", "rrp", "msrp", "selling_price",
        "price", "price_egp", "tag_price", "سعر_البيع", "سعر_المستهلك", "السعر"
    ],

    # Locations
    "Location_ID": [
        "location_id", "store_id", "branch_id", "warehouse_id", "pos_id", "site_id",
        "outlet_id", "كود_الفرع", "كود_المخزن", "رقم_الفرع"
    ],
    "Location_Name": ["location_name", "store_name", "branch_name", "warehouse_name", "outlet_name", "اسم_الفرع", "اسم_المخزن"],
    "Channel": ["channel", "sales_channel", "distribution_channel", "قناة_البيع"],
    "Governorate": ["governorate", "region", "province", "state", "territory", "المحافظة"],
    "City": ["city", "town", "area", "المدينة"],

    # Customers
    "Customer_ID": ["customer_id", "client_id", "cust_no", "phone", "mobile", "cust_id", "كود_العميل", "رقم_العميل", "رقم_الموبايل"],
    "Customer_Type": ["customer_type", "client_type", "type", "tier", "نوع_العميل"],
    "Join_Date": ["join_date", "registered_at", "created_date", "signup_date", "تاريخ_التسجيل", "تاريخ_الانضمام"],

    # Transactions & Sales
    "Row_ID": ["row_id", "id", "line_id", "line_no", "item_seq", "م"],
    "Invoice_ID": [
        "invoice_id", "order_id", "bill_no", "receipt_no", "trans_id", "doc_no",
        "transaction_id", "sales_order_id", "order_number", "رقم_الفاتورة", "رقم_الطلب", "رقم_الإيصال"
    ],
    "Order_Date": [
        "order_date", "date", "invoice_date", "trans_date", "doc_date", "created_at",
        "transaction_date", "sale_date", "order_time", "تاريخ_الطلب", "تاريخ_الفاتورة", "التاريخ"
    ],
    "Month_Key": ["month_key", "month", "period", "year_month", "الشهر"],
    "Size": ["size", "item_size", "variant_size", "المقاس"],
    "Quantity": ["quantity", "qty", "units", "count", "amount_sold", "sold_qty", "sales_qty", "الكمية", "عدد_القطع"],
    "List_Price_EGP": ["list_price_egp", "list_price", "unit_price", "price", "retail_price", "سعر_الوحدة", "السعر_قبل_الخصم"],
    "Discount_Pct": ["discount_pct", "discount_rate", "discount", "disc_pct", "disc_%", "نسبة_الخصم", "الخصم"],
    "Gross_Sales_EGP": ["gross_sales_egp", "gross_sales", "subtotal", "total_before_discount", "الإجمالي"],
    "Net_Sales_EGP": [
        "net_sales_egp", "net_sales", "total_price", "net_amount", "line_total",
        "total", "net_value", "total_after_discount", "الصافي", "إجمالي_البيع"
    ],
    "Estimated_COGS_EGP": ["estimated_cogs_egp", "cogs", "cost", "total_cost", "unit_cost", "التكلفة", "تكلفة_البضاعة"],
    "Gross_Profit_EGP": ["gross_profit_egp", "gross_profit", "profit", "margin_egp", "مجمل_الربح", "الربح"],
    "Gross_Margin_Pct": ["gross_margin_pct", "margin_pct", "margin_%", "نسبة_الربح"],
    "Payment_Method": ["payment_method", "payment_type", "tender_type", "طريقة_الدفع"],
    "Returned": ["returned", "is_returned", "return_flag", "مرتجع"],
    "Return_Date": ["return_date", "refund_date", "تاريخ_الارتجاع"],
    "Return_Reason": ["return_reason", "reason", "سبب_الارتجاع"],
    "Refund_Value_EGP": ["refund_value_egp", "refund_amount", "refund_value", "قيمة_المرتجع"],

    # Inventory
    "Snapshot_Month": ["snapshot_month", "month", "date", "period", "snapshot_date", "تاريخ_الرصيد", "الشهر"],
    "Opening_Stock": ["opening_stock", "beginning_stock", "initial_qty", "start_stock", "رصيد_أول_المدة"],
    "Received_Qty": ["received_qty", "inward_qty", "goods_receipt", "stock_in", "الوارد"],
    "Sold_Qty": ["sold_qty", "sales_qty", "outward_qty", "stock_out", "المنصرف", "المبيعات"],
    "Returned_Qty": ["returned_qty", "returns_in", "مرتجع_المبيعات"],
    "Damaged_Qty": ["damaged_qty", "waste_qty", "loss_qty", "الهالك", "التالف"],
    "Closing_Stock": [
        "closing_stock", "stock", "on_hand", "quantity_on_hand", "current_stock",
        "ending_stock", "inventory_level", "qty_on_hand", "الرصيد", "رصيد_آخر_المدة", "المخزون"
    ],
    "Avg_Daily_Sales_90D": ["avg_daily_sales_90d", "ads", "avg_sales", "run_rate", "معدل_البيع_اليومي"],
    "Days_of_Cover": ["days_of_cover", "doc", "cover_days", "stock_cover_days", "أيام_التغطية"],
    "Stockout_Days_In_Month": ["stockout_days_in_month", "stockout_days", "oos_days", "أيام_نفاد_المخزون"],

    # Suppliers & Materials
    "Supplier_ID": ["supplier_id", "vendor_id", "vendor_no", "supplier_code", "كود_المورد", "رقم_المورد"],
    "Supplier_Name": ["supplier_name", "vendor_name", "supplier", "vendor", "اسم_المورد"],
    "Payment_Terms_Days": ["payment_terms_days", "terms_days", "credit_days", "شروط_الدفع"],
    "Material_ID": ["material_id", "raw_material_id", "fabric_id", "كود_الخامة", "كود_المادة"],
    "Material_Name": ["material_name", "fabric_name", "raw_material", "اسم_الخامة", "اسم_المادة"],
    "Unit": ["unit", "uom", "unit_of_measure", "الوحدة"],

    # Purchase Orders
    "PO_ID": ["po_id", "purchase_order_id", "order_no", "po_number", "رقم_أمر_الشراء"],
    "Ordered_Qty": ["ordered_qty", "po_qty", "order_quantity", "الكمية_المطلوبة"],
    "Unit_Cost_EGP": ["unit_cost_egp", "cost_price", "purchase_price", "unit_cost", "سعر_الشراء", "تكلفة_الوحدة"],
    "Promised_Date": ["promised_date", "expected_delivery_date", "eta", "تاريخ_التوريد_المتوقع"],
    "Actual_Receipt_Date": ["actual_receipt_date", "grn_date", "delivered_date", "تاريخ_الاستلام_الفعلي"],
    "Accepted_Qty": ["accepted_qty", "good_qty_received", "الكمية_المقبولة"],
    "Rejected_Qty": ["rejected_qty", "returned_to_vendor_qty", "الكمية_المرفوضة"],

    # Quality & CS
    "QC_ID": ["qc_id", "inspection_id", "check_id", "رقم_فحص_الجودة"],
    "Inspection_Date": ["inspection_date", "check_date", "qc_date", "تاريخ_الفحص"],
    "Inspected_Qty": ["inspected_qty", "samples_checked", "الكمية_المفحوصة"],
    "Defect_Type": ["defect_type", "fault_reason", "نوع_العيب"],
    "Ticket_ID": ["ticket_id", "case_id", "complaint_id", "رقم_الشكوى"]
}

# Invert alias map for rapid O(1) lookup: lowercase_alias -> list of canonical names
_CANONICAL_LOOKUP: dict[str, list[str]] = {}
for _canon, _aliases in COLUMN_ALIASES.items():
    for _al in _aliases:
        _clean = _al.lower().strip().replace("-", "_").replace(" ", "_")
        _CANONICAL_LOOKUP.setdefault(_clean, []).append(_canon)


def _get_mappings_path() -> Path:
    cfg = get_settings()
    d = Path(cfg.data_dir)
    return d / "column_mappings.json"


def load_saved_mappings() -> dict[str, dict[str, str]]:
    """Load user-saved column mappings from data directory."""
    path = _get_mappings_path()
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            log.warning(f"Failed to read column mappings from {path}: {e}")
    return {}


def save_mappings(mappings: dict[str, dict[str, str]]) -> bool:
    """Save or merge column mappings into data directory."""
    path = _get_mappings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        current = load_saved_mappings()
        current.update(mappings)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        log.error(f"Failed to write column mappings to {path}: {e}")
        return False


def _normalize_name(name: str) -> str:
    return name.lower().strip().lstrip("\ufeff").replace("-", "_").replace(" ", "_")


def score_column_match(csv_col: str, target_col: str) -> tuple[float, str]:
    """Return (confidence 0..1, match_method)."""
    clean_csv = _normalize_name(csv_col)
    clean_target = _normalize_name(target_col)

    # 1. Exact match
    if clean_csv == clean_target:
        return 1.0, "exact"

    # 2. Known alias dictionary lookup
    aliases = COLUMN_ALIASES.get(target_col, [])
    clean_aliases = [_normalize_name(a) for a in aliases]
    if clean_csv in clean_aliases:
        return 0.95, "alias"

    # Check substring in aliases (e.g., 'item_code_id' containing 'item_code')
    for al in clean_aliases:
        if al in clean_csv or clean_csv in al:
            return 0.85, "alias_sub"

    # 3. Fuzzy ratio match
    ratio = difflib.SequenceMatcher(None, clean_csv, clean_target).ratio()
    if ratio >= 0.75:
        return round(ratio, 2), "fuzzy"

    return 0.0, "none"


def infer_table_for_columns(csv_cols: list[str], filename: str = "") -> tuple[str, float]:
    """Infers the most likely target table among the 20 registered FileSpecs."""
    best_table = ""
    best_score = -1.0

    clean_filename = _normalize_name(Path(filename).stem) if filename else ""
    filename_words = set(clean_filename.split("_")) if clean_filename else set()

    for table_file, spec in FILES.items():
        score = 0.0
        clean_tbl = _normalize_name(Path(table_file).stem)
        tbl_words = set(clean_tbl.split("_"))

        # File name similarity bonus (up to 40 points)
        if clean_filename:
            if clean_filename == clean_tbl:
                score += 40.0
            elif clean_tbl in clean_filename or clean_filename in clean_tbl:
                score += 30.0
            elif tbl_words & filename_words:
                score += 20.0

        # How many of the CSV columns match this table (precision, up to 35 points)
        matched_csv_cols = 0
        for c in csv_cols:
            for col in spec.cols:
                conf, _ = score_column_match(c, col)
                if conf >= 0.80:
                    matched_csv_cols += 1
                    break
        csv_match_ratio = (matched_csv_cols / len(csv_cols)) if csv_cols else 0
        score += csv_match_ratio * 35.0

        # Required columns coverage (up to 25 points)
        req_matched = 0
        for req in spec.required:
            for c in csv_cols:
                conf, _ = score_column_match(c, req)
                if conf >= 0.80:
                    req_matched += 1
                    break
        req_ratio = (req_matched / len(spec.required)) if spec.required else 0
        score += req_ratio * 25.0

        if score > best_score:
            best_score = score
            best_table = table_file

    norm_confidence = min(round(best_score / 100.0, 2), 1.0)
    return best_table, norm_confidence


def inspect_csv_mapping(
    csv_cols: list[str],
    sample_df: pd.DataFrame,
    table_name: str | None = None,
    filename: str = ""
) -> dict[str, Any]:
    """Inspects CSV columns against target spec and returns full mapping state."""
    # 1. Determine target table
    detected_table, table_conf = infer_table_for_columns(csv_cols, filename)
    target_table = table_name if (table_name and table_name in FILES) else detected_table

    if not target_table or target_table not in FILES:
        target_table = list(FILES.keys())[0]
        table_conf = 0.0

    spec = FILES[target_table]
    saved_all = load_saved_mappings()
    saved_for_table = saved_all.get(target_table, {})

    # Sample values dict for preview
    samples_per_col: dict[str, list[str]] = {}
    for c in csv_cols:
        non_nulls = sample_df[c].dropna().astype(str).str.strip()
        samples_per_col[c] = non_nulls.loc[non_nulls != ""].head(3).tolist()

    used_csv_cols = set()
    mappings = []

    # First pass: map saved or exact/alias matches
    for target_field, ftype in spec.cols.items():
        is_req = target_field in spec.required
        matched_col = None
        conf = 0.0
        status = "unmapped"

        # Check user-saved custom mapping first
        if target_field in saved_for_table:
            candidate = saved_for_table[target_field]
            if candidate in csv_cols:
                matched_col = candidate
                conf = 1.0
                status = "custom"

        # Auto-match if not mapped
        if not matched_col:
            best_c = None
            best_c_conf = 0.0
            best_c_status = "unmapped"

            for c in csv_cols:
                if c in used_csv_cols:
                    continue
                score, method = score_column_match(c, target_field)
                if score > best_c_conf:
                    best_c_conf = score
                    best_c = c
                    best_c_status = "auto_matched" if score >= 0.90 else "suggested"

            if best_c_conf >= 0.70:
                matched_col = best_c
                conf = best_c_conf
                status = best_c_status

        if matched_col:
            used_csv_cols.add(matched_col)

        mappings.append({
            "target_field": target_field,
            "target_type": ftype,
            "required": is_req,
            "matched_file_column": matched_col,
            "confidence": conf,
            "status": status,
            "samples": samples_per_col.get(matched_col, []) if matched_col else []
        })

    unmapped_csv_cols = [c for c in csv_cols if c not in used_csv_cols]

    return {
        "file_name": filename,
        "target_table": target_table,
        "detected_table": detected_table,
        "table_confidence": table_conf,
        "total_columns": len(csv_cols),
        "available_tables": list(FILES.keys()),
        "csv_columns": csv_cols,
        "unmapped_csv_columns": unmapped_csv_cols,
        "mappings": mappings,
        "samples_per_col": samples_per_col,
    }


def apply_self_healing_mappings(df: pd.DataFrame, spec: FileSpec) -> pd.DataFrame:
    """Applies saved mappings, column aliases, and whitespace trimming to match target spec."""
    df = df.copy()
    current_cols = list(df.columns)
    saved = load_saved_mappings().get(spec.file, {})

    rename_map = {}
    already_assigned = set()

    # 1. Custom saved mappings
    for target_col, csv_col in saved.items():
        if csv_col in current_cols and csv_col not in already_assigned:
            rename_map[csv_col] = target_col
            already_assigned.add(csv_col)

    # 2. Heuristic alias matching for still unmapped required or optional fields
    for target_field in spec.cols:
        if target_field in rename_map.values() or target_field in df.columns:
            continue
        for c in current_cols:
            if c in already_assigned:
                continue
            conf, _ = score_column_match(c, target_field)
            if conf >= 0.85:
                rename_map[c] = target_field
                already_assigned.add(c)
                break

    if rename_map:
        log.info(f"Self-healing column mapping applied for {spec.file}: {rename_map}")
        df = df.rename(columns=rename_map)

    return df
