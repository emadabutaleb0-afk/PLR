import pandas as pd
from app.ingestion.mapping import (
    score_column_match,
    infer_table_for_columns,
    inspect_csv_mapping,
    apply_self_healing_mappings,
    save_mappings,
    load_saved_mappings,
)
from app.ingestion.specs import FILES
from app.validation.validator import robust_parse_numeric, robust_parse_date, validate_frame


def test_score_column_match():
    # Exact
    conf, method = score_column_match("SKU", "SKU")
    assert conf == 1.0 and method == "exact"

    # Alias
    conf, method = score_column_match("item_code", "SKU")
    assert conf >= 0.90 and "alias" in method

    conf, method = score_column_match("barcode", "SKU")
    assert conf >= 0.90 and "alias" in method

    conf, method = score_column_match("كود_الصنف", "SKU")
    assert conf >= 0.90 and "alias" in method

    # Date aliases
    conf, method = score_column_match("doc_date", "Order_Date")
    assert conf >= 0.85

    # Case & formatting tolerance
    conf, _ = score_column_match("net-sales-egp", "Net_Sales_EGP")
    assert conf == 1.0


def test_infer_table_for_columns():
    sales_cols = ["invoice_id", "order_date", "item_code", "qty", "unit_price", "net_amount"]
    tbl, conf = infer_table_for_columns(sales_cols, "my_daily_sales.csv")
    assert tbl == "Sales_Transactions.csv"
    assert conf > 0.60


def test_robust_parse_numeric():
    s = pd.Series(["1,500.50", "250 EGP", "LE 40.00", "$99.99", "١٥٠٠", "15%"])
    parsed = robust_parse_numeric(s)
    assert parsed.iloc[0] == 1500.50
    assert parsed.iloc[1] == 250.0
    assert parsed.iloc[2] == 40.0
    assert parsed.iloc[3] == 99.99
    assert parsed.iloc[4] == 1500.0
    assert parsed.iloc[5] == 15.0


def test_robust_parse_date():
    s = pd.Series(["2026-10-15", "15/10/2026", "2026-10-15 14:30:00", "invalid"])
    parsed = robust_parse_date(s)
    assert parsed.iloc[0] == pd.Timestamp("2026-10-15")
    assert parsed.iloc[1] == pd.Timestamp("2026-10-15")
    assert parsed.iloc[2].date() == pd.Timestamp("2026-10-15").date()
    assert pd.isna(parsed.iloc[3])


def test_self_healing_validation():
    # DataFrame with non-standard column names that should be healed
    spec = FILES["Product_Master.csv"]
    raw = pd.DataFrame({
        "item_id": ["P100", "P101"],
        "barcode": ["SKU-100", "SKU-101"],
        "item_name": ["Classic Oxford Shirt", "Denim Jacket"],
        "retail_price": ["1,250 EGP", "2,400.00 LE"]
    })
    res = validate_frame(spec, raw, ref_keys={})
    assert res.fatal is None, f"Fatal error: {res.fatal}"
    assert res.rows_clean == 2
    assert "SKU" in res.clean.columns
    assert "Product_ID" in res.clean.columns
    assert "Public_Retail_Price_EGP" in res.clean.columns
    assert res.clean["Public_Retail_Price_EGP"].iloc[0] == 1250.0
