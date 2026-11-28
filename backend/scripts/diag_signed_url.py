"""Targeted diagnostic for Supabase signed URL 404.
Captures request/response details without exposing secrets or credentials.
Run from backend dir: .\\venv\\Scripts\\python.exe scripts\\diag_signed_url.py
"""
import io
import json
import sys
import uuid
from pathlib import Path
from urllib.parse import quote, urlsplit, parse_qs

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import requests
from app.config import settings
from app.services.r2_storage import SupabaseStorage

# Minimal valid PDF (same as probe script PDF_PDF_PAYLOAD)
PDF_PAYLOAD = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
    b"/Contents 4 0 R /Resources << >> >>\nendobj\n"
    b"4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)

def mask(url):
    """Return path+sanitized-query from a URL, no token value."""
    p = urlsplit(url)
    qs = parse_qs(p.query)
    keys = sorted(qs.keys())
    return f"{p.path}?<keys:{','.join(keys)}>" if keys else p.path

def safe_body(text, limit=200):
    """Return sanitized snippet of response body."""
    if not text:
        return "(empty)"
    try:
        d = json.loads(text)
        if isinstance(d, dict):
            return json.dumps({k: v for k, v in d.items()
                               if k.lower() in {"error","message","statuscode","code","hint","details"}
                               and not isinstance(v, (dict,list))})
    except Exception:
        pass
    return text[:limit]

def run():
    storage = SupabaseStorage()
    key = f"integration-tests/diag-{uuid.uuid4()}.pdf"
    bucket = storage.bucket
    base_url = storage.url

    print("=== Supabase Signed URL Diagnostic ===")
    print(f"Bucket: {bucket!r}")
    print(f"Key structure: integration-tests/diag-<uuid>.pdf")
    print()

    uploaded = False
    try:
        # ── 1. Upload ────────────────────────────────────────────────────────
        upload_path = f"/storage/v1/object/{bucket}/{quote(key)}"
        print(f"[1] Upload")
        print(f"    POST {upload_path}")
        upload_url = f"{base_url}{upload_path}"
        headers = {**storage.headers, "Content-Type": "application/pdf", "x-upsert": "true"}
        r = requests.post(upload_url, headers=headers, data=PDF_PAYLOAD)
        print(f"    Response: HTTP {r.status_code}")
        if r.status_code not in (200, 201):
            print(f"    Body: {safe_body(r.text)}")
            print("ABORT: upload failed")
            return
        uploaded = True
        print()

        # ── 2. Sign request ──────────────────────────────────────────────────
        sign_path = f"/storage/v1/object/sign/{bucket}/{quote(key)}"
        print(f"[2] Create Signed URL")
        print(f"    POST {sign_path}")

        # Test expiresIn as STRING (current code)
        payload_str = {"expiresIn": str(120)}
        print(f"    Body (string): {json.dumps(payload_str)}")
        r_str = requests.post(f"{base_url}{sign_path}", headers=storage.headers, json=payload_str)
        print(f"    Response (string expiresIn): HTTP {r_str.status_code}")
        signed_url_str = None
        if r_str.status_code in (200, 201):
            data = r_str.json()
            raw = data.get("signedURL", "")
            print(f"    signedURL field: {raw!r}")
            if raw.startswith("/"):
                signed_url_str = f"{base_url}{raw}"
            else:
                signed_url_str = raw
            print(f"    Constructed URL (masked): {mask(signed_url_str)}")
        else:
            print(f"    Error body: {safe_body(r_str.text)}")

        # Test expiresIn as INT (alternative)
        payload_int = {"expiresIn": 120}
        print(f"    Body (int):    {json.dumps(payload_int)}")
        r_int = requests.post(f"{base_url}{sign_path}", headers=storage.headers, json=payload_int)
        print(f"    Response (int expiresIn):    HTTP {r_int.status_code}")
        signed_url_int = None
        if r_int.status_code in (200, 201):
            data = r_int.json()
            raw = data.get("signedURL", "")
            print(f"    signedURL field: {raw!r}")
            if raw.startswith("/"):
                signed_url_int = f"{base_url}{raw}"
            else:
                signed_url_int = raw
            print(f"    Constructed URL (masked): {mask(signed_url_int)}")
        else:
            print(f"    Error body: {safe_body(r_int.text)}")
        print()

        # ── 3. Retrieve both signed URLs ─────────────────────────────────────
        print(f"[3] Signed URL Retrieval (no auth header)")
        for label, url in [("string-expiresIn", signed_url_str), ("int-expiresIn", signed_url_int)]:
            if not url:
                print(f"    [{label}] skipped (no URL)")
                continue
            r = requests.get(url, timeout=30)
            print(f"    [{label}] HTTP {r.status_code}", end="")
            if r.status_code == 200:
                print(f"  len={len(r.content)}")
            else:
                print(f"  body: {safe_body(r.text)}")
        print()

        # ── 4. Authenticated download (baseline) ─────────────────────────────
        download_path = f"/storage/v1/object/{bucket}/{quote(key)}"
        print(f"[4] Authenticated Private Download (baseline)")
        print(f"    GET {download_path}")
        r = requests.get(f"{base_url}{download_path}", headers=storage.headers, timeout=30)
        print(f"    HTTP {r.status_code}", end="")
        if r.status_code == 200:
            print(f"  len={len(r.content)}")
        else:
            print(f"  body: {safe_body(r.text)}")
        print()

    finally:
        if uploaded:
            del_path = f"/storage/v1/object/{bucket}/{quote(key)}"
            r = requests.delete(f"{base_url}{del_path}", headers=storage.headers)
            print(f"[cleanup] DELETE {del_path}  HTTP {r.status_code}")

if __name__ == "__main__":
    run()
