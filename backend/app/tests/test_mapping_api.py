import io


def test_inspect_csv_api(client, ceo):
    csv_content = b"item_code,order_date,qty,price,total_net\nTSH-BLK-M,15/10/2026,2,500.00,1000.00\n"
    files = {"file": ("my_sales.csv", io.BytesIO(csv_content), "text/csv")}
    r = client.post("/api/v1/data/inspect", headers=ceo, files=files)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["detected_table"] == "Sales_Transactions.csv"
    assert data["total_columns"] == 5

    # Check mappings inside inspection
    target_fields = {m["target_field"]: m for m in data["mappings"]}
    assert "SKU" in target_fields
    assert target_fields["SKU"]["matched_file_column"] == "item_code"
    assert target_fields["SKU"]["confidence"] >= 0.90


def test_custom_mapping_api(client, ceo):
    # Save a custom mapping
    payload = {
        "table": "Product_Master.csv",
        "mappings": {
            "SKU": "custom_barcode_field"
        }
    }
    r = client.post("/api/v1/data/mapping", headers=ceo, json=payload)
    assert r.status_code == 200, r.text
    saved = r.json()["saved"]
    assert "Product_Master.csv" in saved

    # Get active mappings
    r = client.get("/api/v1/data/mapping", headers=ceo)
    assert r.status_code == 200
    all_maps = r.json()
    assert all_maps.get("Product_Master.csv", {}).get("SKU") == "custom_barcode_field"
