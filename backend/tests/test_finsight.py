import io
from pathlib import Path
import sys
import tempfile

import openpyxl
from PIL import Image, ImageDraw
import pytest
from docx import Document as DocxDoc
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Table

# Ensure backend root is importable
BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, engine  # noqa: E402
from app.financial.normalizer import normalize_value, parse_financial_number  # noqa: E402
from app.financial.ratios import MetricValueRef, compute_ratios_for_period  # noqa: E402
from app.anomaly_detection.detector import PeriodSnapshot, detect_financial_anomalies  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _register_and_auth(client: TestClient, email: str, password: str = "StrongPass123!", full_name: str = "Test Analyst"):
    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": full_name, "role": "analyst"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], data["refresh_token"], data["user"]


def test_unit_normalization_and_missing_values():
    # Missing values NEVER become zero
    val, scale = parse_financial_number("N/A", "millions")
    assert val is None
    val2, _ = parse_financial_number("-", "crores")
    assert val2 is None

    # Negative parentheses parsing
    neg_val, sc = parse_financial_number("(1,250.50)", "millions")
    assert neg_val == -1250.50
    assert sc == "millions"

    # Scale conversions
    base_cr, mil_cr = normalize_value(100.0, "crores")
    assert base_cr == 1_000_000_000.0
    assert mil_cr == 1000.0  # 100 Crores = 1,000 Million

    base_lk, mil_lk = normalize_value(50.0, "lakhs")
    assert base_lk == 5_000_000.0
    assert mil_lk == 5.0

    base_bn, mil_bn = normalize_value(2.5, "billions")
    assert base_bn == 2_500_000_000.0
    assert mil_bn == 2500.0

    # Null normalization remains None
    n1, n2 = normalize_value(None, "millions")
    assert n1 is None and n2 is None


def test_financial_ratio_math_and_missing_inputs():
    prev_m = {
        "total_assets": MetricValueRef("total_assets", 900.0, "USD", "FY2024"),
        "shareholders_equity": MetricValueRef("shareholders_equity", 450.0, "USD", "FY2024"),
        "inventory": MetricValueRef("inventory", 80.0, "USD", "FY2024"),
        "accounts_receivable": MetricValueRef("accounts_receivable", 100.0, "USD", "FY2024"),
    }
    curr_m = {
        "revenue": MetricValueRef("revenue", 1000.0, "USD", "FY2025", source_page=2),
        "cogs": MetricValueRef("cogs", 600.0, "USD", "FY2025", source_page=2),
        "operating_income": MetricValueRef("operating_income", 200.0, "USD", "FY2025", source_page=2),
        "interest_expense": MetricValueRef("interest_expense", 25.0, "USD", "FY2025", source_page=2),
        "net_profit": MetricValueRef("net_profit", 150.0, "USD", "FY2025", source_page=2),
        "eps": MetricValueRef("eps", 3.0, "USD", "FY2025", source_page=2),
        "total_assets": MetricValueRef("total_assets", 1100.0, "USD", "FY2025", source_page=3),
        "current_assets": MetricValueRef("current_assets", 500.0, "USD", "FY2025", source_page=3),
        "inventory": MetricValueRef("inventory", 120.0, "USD", "FY2025", source_page=3),
        "accounts_receivable": MetricValueRef("accounts_receivable", 140.0, "USD", "FY2025", source_page=3),
        "cash_and_equivalents": MetricValueRef("cash_and_equivalents", 150.0, "USD", "FY2025", source_page=3),
        "current_liabilities": MetricValueRef("current_liabilities", 250.0, "USD", "FY2025", source_page=3),
        "total_liabilities": MetricValueRef("total_liabilities", 550.0, "USD", "FY2025", source_page=3),
        "shareholders_equity": MetricValueRef("shareholders_equity", 550.0, "USD", "FY2025", source_page=3),
        "total_debt": MetricValueRef("total_debt", 330.0, "USD", "FY2025", source_page=3),
    }

    # Without market price, P/E must be unavailable
    ratios = {r.ratio_key: r for r in compute_ratios_for_period(curr_m, prev_m)}
    assert ratios["gross_profit_margin"].value == 40.0  # (1000-600)/1000 * 100
    assert ratios["operating_profit_margin"].value == 20.0
    assert ratios["net_profit_margin"].value == 15.0
    # Average assets = (900+1100)/2 = 1000 -> ROA = 150/1000*100 = 15.0%
    assert ratios["return_on_assets"].value == 15.0
    # Average equity = (450+550)/2 = 500 -> ROE = 150/500*100 = 30.0%
    assert ratios["return_on_equity"].value == 30.0
    assert ratios["current_ratio"].value == 2.0  # 500 / 250
    assert ratios["quick_ratio"].value == 1.52  # (500 - 120) / 250
    assert ratios["cash_ratio"].value == 0.6  # 150 / 250
    assert ratios["debt_to_equity"].value == 0.6  # 330 / 550
    assert ratios["interest_coverage"].value == 8.0  # 200 / 25
    assert ratios["price_to_earnings"].status == "unavailable"
    assert "market_price" in ratios["price_to_earnings"].missing_inputs

    # With verified market price = 45.0 -> P/E = 45 / 3 = 15.0x
    ratios_with_px = {r.ratio_key: r for r in compute_ratios_for_period(curr_m, prev_m, market_price=45.0, market_price_source="NASDAQ")}
    assert ratios_with_px["price_to_earnings"].value == 15.0
    assert ratios_with_px["price_to_earnings"].status == "calculated"


def test_anomaly_detection_signals():
    snaps = [
        PeriodSnapshot("FY2022", {"revenue": 1000, "net_profit": 120, "total_debt": 200, "operating_cash_flow": 140}),
        PeriodSnapshot("FY2023", {"revenue": 1100, "net_profit": 135, "total_debt": 210, "operating_cash_flow": 150}),
        PeriodSnapshot("FY2024", {"revenue": 1200, "net_profit": 150, "total_debt": 220, "operating_cash_flow": 160}),
        # Sudden debt surge + profit growth with OCF collapse + negative FCF
        PeriodSnapshot("FY2025", {
            "revenue": 1250, "net_profit": 190, "total_debt": 520,
            "operating_cash_flow": 60, "free_cash_flow": -35,
        }),
    ]
    anomalies = detect_financial_anomalies(snaps)
    titles = [a.title for a in anomalies]
    assert any("Debt" in t for t in titles)
    assert any("Divergence" in t for t in titles)
    assert any("Negative Free Cash Flow" in t for t in titles)


def test_auth_session_lifecycle_and_password_reset(client: TestClient):
    token, refresh, user = _register_and_auth(client, "alice@example.com")
    assert user["email"] == "alice@example.com"

    # Profile read & update
    prof = client.get("/api/users/profile", headers={"Authorization": f"Bearer {token}"})
    assert prof.status_code == 200
    assert prof.json()["preferred_currency"] == "USD"

    upd = client.put(
        "/api/users/profile",
        headers={"Authorization": f"Bearer {token}"},
        json={"explanation_mode": "simple", "preferred_currency": "INR"},
    )
    assert upd.status_code == 200
    assert upd.json()["explanation_mode"] == "simple"
    assert upd.json()["preferred_currency"] == "INR"

    # Refresh token
    ref_res = client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert ref_res.status_code == 200
    new_access = ref_res.json()["access_token"]

    # Logout revokes session
    out = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {new_access}"})
    assert out.status_code == 200
    revoked_check = client.get("/api/users/profile", headers={"Authorization": f"Bearer {new_access}"})
    assert revoked_check.status_code == 401

    # Forgot + Reset password
    fp = client.post("/api/auth/forgot-password", json={"email": "alice@example.com"})
    assert fp.status_code == 200
    reset_tok = fp.json().get("dev_reset_token")
    assert reset_tok
    rp = client.post("/api/auth/reset-password", json={"token": reset_tok, "new_password": "NewStrongPassword99!"})
    assert rp.status_code == 200

    # Login with new password
    lg = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "NewStrongPassword99!"})
    assert lg.status_code == 200


def _build_sample_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter)
    data = [
        ["NovaGrid Energy Corp. - Consolidated Statement (USD in millions)", "FY2024", "FY2025"],
        ["Revenue", "1,200.00", "1,500.00"],
        ["Cost of Goods Sold", "720.00", "850.00"],
        ["Gross Profit", "480.00", "650.00"],
        ["Operating Income", "210.00", "300.00"],
        ["Net Profit", "140.00", "210.00"],
        ["Total Assets", "2,000.00", "2,400.00"],
        ["Current Assets", "700.00", "860.00"],
        ["Current Liabilities", "350.00", "400.00"],
        ["Shareholders' Equity", "1,000.00", "1,200.00"],
        ["Total Debt", "500.00", "600.00"],
        ["Operating Cash Flow", "195.00", "275.00"],
        ["Free Cash Flow", "110.00", "165.00"],
    ]
    tbl = Table(data)
    doc.build([tbl])
    return buf.getvalue()


def test_pdf_upload_extraction_rag_reports_and_user_isolation(client: TestClient):
    token_a, _, _ = _register_and_auth(client, "user_a@example.com")
    token_b, _, _ = _register_and_auth(client, "user_b@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    pdf_bytes = _build_sample_pdf_bytes()
    up = client.post(
        "/api/documents/upload",
        headers=headers_a,
        files={"files": ("NovaGrid_Annual_Report_FY2025.pdf", pdf_bytes, "application/pdf")},
        data={"document_category": "annual_report", "company_name": "NovaGrid Energy Corp.", "currency": "USD"},
    )
    assert up.status_code == 201, up.text
    doc_info = up.json()["documents"][0]
    doc_id = doc_info["id"]
    comp_id = doc_info["company_id"]
    assert doc_info["status"] in {"completed", "partial"}
    assert doc_info["tables_detected_count"] >= 1

    # Verify extracted metrics & normalization
    m_res = client.get(f"/api/financial/metrics?company_id={comp_id}", headers=headers_a)
    assert m_res.status_code == 200
    metrics = m_res.json()["items"]
    assert len(metrics) >= 10
    rev_2025 = [m for m in metrics if m["metric_key"] == "revenue" and m["period_label"] == "FY2025"]
    assert rev_2025 and rev_2025[0]["normalized_millions"] == 1500.0

    # Verify User B isolation: User B cannot view User A's document or metrics
    iso_doc = client.get(f"/api/documents/{doc_id}", headers=headers_b)
    assert iso_doc.status_code == 404
    iso_metrics = client.get("/api/financial/metrics", headers=headers_b)
    assert iso_metrics.status_code == 200
    assert len(iso_metrics.json()["items"]) == 0

    # RAG AI Copilot query with citation validation
    chat_res = client.post(
        "/api/ai/chat",
        headers=headers_a,
        json={"message": "What was NovaGrid Energy Corp.'s revenue in FY2025?", "company_id": comp_id},
    )
    assert chat_res.status_code == 200, chat_res.text
    structured = chat_res.json()["response"]
    assert "1,500" in structured["direct_answer"] or "1500" in structured["direct_answer"]
    assert len(structured["source_citations"]) >= 1
    assert "NovaGrid_Annual_Report_FY2025.pdf" in structured["source_citations"][0]["formatted"]

    # Query with unavailable evidence must respond cleanly without hallucinating
    unavail_res = client.post(
        "/api/ai/chat",
        headers=headers_a,
        json={"message": "What was the CEO's helicopter maintenance expenditure in Antarctica?", "company_id": comp_id},
    )
    assert unavail_res.status_code == 200
    assert "could not find sufficient supporting evidence" in unavail_res.json()["response"]["direct_answer"].lower()

    # Risk & Report generation (PDF + Excel download)
    risk_res = client.get(f"/api/risk/{comp_id}", headers=headers_a)
    assert risk_res.status_code == 200
    assert len(risk_res.json()["assessments"]) == 6

    rep_res = client.post(
        "/api/reports/generate",
        headers=headers_a,
        json={"company_id": comp_id, "title": "NovaGrid FY2025 Research Brief"},
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["id"]
    pdf_dl = client.get(f"/api/reports/{rep_id}/download?format=pdf", headers=headers_a)
    assert pdf_dl.status_code == 200 and pdf_dl.headers["content-type"] == "application/pdf"
    xlsx_dl = client.get(f"/api/reports/{rep_id}/download?format=excel", headers=headers_a)
    assert xlsx_dl.status_code == 200

    # Simulate Vercel serverless cold-start missing /tmp files -> must regenerate from DB
    settings_obj = get_settings()
    (Path(settings_obj.REPORTS_DIR) / f"{rep_id}.pdf").unlink(missing_ok=True)
    (Path(settings_obj.REPORTS_DIR) / f"{rep_id}.xlsx").unlink(missing_ok=True)
    assert client.get(f"/api/reports/{rep_id}/download?format=pdf", headers=headers_a).status_code == 200
    assert client.get(f"/api/reports/{rep_id}/download?format=excel", headers=headers_a).status_code == 200


def test_csv_xlsx_docx_ocr_and_corrupted_pdf_handling(client: TestClient):
    token, _, _ = _register_and_auth(client, "formats@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. CSV upload (INR in Crores)
    csv_data = "Line Item,FY2025\nRevenue,5000\nNet Profit,650\nTotal Debt,1200\n"
    r_csv = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("Bharat_Steel_INR_Crores_FY2025.csv", csv_data.encode("utf-8"), "text/csv")},
        data={"company_name": "Bharat Steel Ltd.", "currency": "INR"},
    )
    assert r_csv.status_code == 201
    assert r_csv.json()["documents"][0]["status"] == "completed"

    # 2. XLSX upload
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Income Statement"
    ws.append(["Metric (USD in millions)", "FY2025"])
    ws.append(["Revenue", 800])
    ws.append(["Net Profit", 95])
    xlsx_buf = io.BytesIO()
    wb.save(xlsx_buf)
    r_xlsx = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("CloudOne_FY2025.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"company_name": "CloudOne Inc."},
    )
    assert r_xlsx.status_code == 201
    assert r_xlsx.json()["documents"][0]["status"] == "completed"

    # 3. DOCX upload
    docx = DocxDoc()
    docx.add_paragraph("Summit Retail Corp Annual Financial Summary (USD in millions)")
    docx.add_paragraph("Revenue: 420.00")
    docx.add_paragraph("Net Profit: 42.00")
    docx_buf = io.BytesIO()
    docx.save(docx_buf)
    r_docx = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("Summit_Retail_FY2025.docx", docx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        data={"company_name": "Summit Retail Corp"},
    )
    assert r_docx.status_code == 201
    assert r_docx.json()["documents"][0]["status"] == "completed"

    # 4. Corrupted PDF handling (must fail gracefully with explicit error_message, not silent success)
    r_bad = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("corrupted_report.pdf", b"%PDF-1.4\nnot-a-valid-pdf-body", "application/pdf")},
    )
    assert r_bad.status_code == 201
    bad_doc = r_bad.json()["documents"][0]
    assert bad_doc["status"] == "failed"
    assert bad_doc["error_message"]

    # 5. Scanned image-only PDF OCR test
    import pymupdf
    img = Image.new("RGB", (900, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 60), "Scanned Annual Report FY2025\nRevenue 950\nNet Profit 120", fill="black")
    img_buf = io.BytesIO()
    img.save(img_buf, format="PNG")
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page(width=900, height=300)
    page.insert_image(page.rect, stream=img_buf.getvalue())
    scanned_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    r_ocr = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"files": ("scanned_statement.pdf", scanned_bytes, "application/pdf")},
        data={"company_name": "Scanned Optics Ltd."},
    )
    assert r_ocr.status_code == 201
    ocr_doc = r_ocr.json()["documents"][0]
    assert ocr_doc["ocr_pages_count"] >= 1


def test_demo_workspace_comparison_trends_and_metric_verification(client: TestClient):
    token, _, _ = _register_and_auth(client, "compare@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    # Seed Demo Workspace
    seed = client.post("/api/financial/demo/seed", headers=headers)
    assert seed.status_code == 200
    assert seed.json()["companies_created"] == 2

    comps = client.get("/api/financial/companies", headers=headers).json()["items"]
    assert len(comps) == 2

    # Multi-company comparison (different currencies -> must emit currency warning without FX rate)
    cmp_no_fx = client.post(
        "/api/companies/compare",
        headers=headers,
        json={"company_ids": [comps[0]["id"], comps[1]["id"]]},
    )
    assert cmp_no_fx.status_code == 200
    assert len(cmp_no_fx.json()["warnings"]) >= 1

    # Trend analysis
    tr = client.get(f"/api/financial/trends?company_id={comps[0]['id']}", headers=headers)
    assert tr.status_code == 200
    assert len(tr.json()["series"]) == 3

    # Human verification & correction of a metric
    metrics = client.get(f"/api/financial/metrics?company_id={comps[0]['id']}", headers=headers).json()["items"]
    target_m = metrics[0]
    upd = client.put(
        f"/api/financial/metrics/{target_m['id']}",
        headers=headers,
        json={"raw_value": 2600.0, "unit_scale": "millions", "is_verified": True},
    )
    assert upd.status_code == 200
    assert upd.json()["is_verified"] is True
    assert upd.json()["normalized_millions"] == 2600.0

    # External market data enables P/E ratio with provenance
    ext = client.post(
        "/api/external/market-data",
        headers=headers,
        json={
            "company_id": comps[0]["id"],
            "ticker": "APEX",
            "provider": "official_ir",
            "source_url": "https://example.com/apex-quote",
            "currency": "USD",
            "reporting_period": "FY2025",
            "share_price": 79.0,
        },
    )
    assert ext.status_code == 201

    # Clear demo workspace
    clr = client.delete("/api/financial/demo", headers=headers)
    assert clr.status_code == 200
    assert len(client.get("/api/financial/companies", headers=headers).json()["items"]) == 0


def test_phone_username_and_otp_login_methods(client: TestClient):
    methods = client.get("/api/auth/methods")
    assert methods.status_code == 200
    assert "phone_number" in methods.json()["password_identifiers"]
    assert "username" in methods.json()["password_identifiers"]

    # 1. Phone-number-only registration (no email) + normalized phone login
    reg_phone = client.post(
        "/api/auth/register",
        json={
            "phone_number": "+91 98765-43210",
            "password": "PhoneUser123!",
            "full_name": "Phone User",
            "role": "analyst",
        },
    )
    assert reg_phone.status_code == 201, reg_phone.text
    assert reg_phone.json()["user"]["phone_number"] == "+919876543210"
    assert reg_phone.json()["user"]["email"] is None

    login_phone = client.post(
        "/api/auth/login",
        json={"identifier": "+919876543210", "password": "PhoneUser123!"},
    )
    assert login_phone.status_code == 200

    # 2. Username-only registration + login
    reg_user = client.post(
        "/api/auth/register",
        json={
            "username": "@Fin_Researcher",
            "password": "UserPass123!",
            "full_name": "Username User",
            "role": "standard",
        },
    )
    assert reg_user.status_code == 201, reg_user.text
    assert reg_user.json()["user"]["username"] == "fin_researcher"

    login_user = client.post(
        "/api/auth/login",
        json={"identifier": "fin_researcher", "password": "UserPass123!"},
    )
    assert login_user.status_code == 200
    tok_user = login_user.json()["access_token"]

    # Update profile to link phone + email
    prof_upd = client.put(
        "/api/users/profile",
        headers={"Authorization": f"Bearer {tok_user}"},
        json={"email": "linked@example.com", "phone_number": "+1 415 555 2671"},
    )
    assert prof_upd.status_code == 200
    assert prof_upd.json()["email"] == "linked@example.com"
    assert prof_upd.json()["phone_number"] == "+14155552671"

    # 3. Passwordless OTP login via phone number
    otp_req = client.post("/api/auth/otp/request", json={"identifier": "+919876543210"})
    assert otp_req.status_code == 200
    dev_code = otp_req.json().get("dev_otp")
    assert dev_code and len(dev_code) == 6

    bad_otp = client.post("/api/auth/otp/verify", json={"identifier": "+919876543210", "code": "000000"})
    assert bad_otp.status_code == 401

    ok_otp = client.post("/api/auth/otp/verify", json={"identifier": "+919876543210", "code": dev_code})
    assert ok_otp.status_code == 200
    assert ok_otp.json()["access_token"]


