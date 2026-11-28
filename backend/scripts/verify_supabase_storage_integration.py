r"""Manual, destructive-isolated Supabase Storage integration probe.

Run from backend on native Windows only:
    .\venv\Scripts\python.exe scripts\verify_supabase_storage_integration.py

This script creates and deletes exactly one uniquely named temporary PDF object.
It never prints credentials, authorization headers, object keys, signed URLs, or
response bodies. It does not access the database or any resume object.
"""

from __future__ import annotations

import io
import json
import re
import sys
import uuid
from pathlib import Path
from urllib.parse import quote, urlsplit

# When invoked as `python scripts\...` from backend, Python puts scripts/ rather
# than backend/ on sys.path. Add the backend root so the existing app package is
# imported without requiring a dependency or a special shell environment.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import requests

from app.config import settings
from app.services.r2_storage import SupabaseStorage


# Minimal valid one-page PDF with a catalog, pages tree, page, and empty
# content stream. This is an actual PDF payload, not renamed text.
PDF_PAYLOAD = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
    b"/Contents 4 0 R /Resources << >> >>\nendobj\n"
    b"4 0 obj\n<< /Length 0 >>\nstream\n\nendstream\nendobj\n"
    b"trailer\n<< /Root 1 0 R >>\n%%EOF\n"
)
CONTENT_TYPE = "application/pdf"


def report(label: str, outcome: str, status: int | None = None) -> None:
    suffix = f" (HTTP {status})" if status is not None else ""
    print(f"{label}: {outcome}{suffix}")


def fail(message: str) -> None:
    report("integration test", "FAIL")
    print(f"Reason: {message}")
    raise SystemExit(1)


_SENSITIVE_TEXT = re.compile(
    r"(?i)(bearer\s+[^\s,;]+|(?:apikey|service[_-]?key|access[_-]?token|token|secret|password)\s*[:=]\s*[^\s,;}]+)"
)


def sanitize_error_body(body: str) -> str:
    """Return a short diagnostic without credentials, URLs, or object paths."""
    text = (body or "").strip()
    if not text:
        return "empty response body"
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            safe = {
                key: value
                for key, value in parsed.items()
                if str(key).lower() in {"error", "message", "statuscode", "code"}
                and not isinstance(value, (dict, list))
            }
            text = json.dumps(safe, separators=(",", ":")) if safe else "JSON error without safe diagnostic fields"
        else:
            text = "non-object JSON error"
    except (json.JSONDecodeError, TypeError):
        text = text[:160]
    text = _SENSITIVE_TEXT.sub("[redacted]", text)
    text = re.sub(r"https?://\S+", "[redacted-url]", text)
    text = re.sub(r"(?:integration-tests|resumes?)/[^\s,;}]+", "[redacted-path]", text)
    return text[:240]


def format_upload_failure(exc: Exception) -> str:
    """Format upload failures with safe HTTP or exception diagnostics."""
    response = getattr(exc, "response", None)
    if response is not None and getattr(response, "status_code", None) is not None:
        status = response.status_code
        body = sanitize_error_body(getattr(response, "text", ""))
        return f"upload failed (HTTP {status}; {body})"
    message = sanitize_error_body(str(exc))
    return f"upload failed ({type(exc).__name__}; {message})"


def verify_object_absent(object_info_url: str, headers: dict[str, str]) -> int:
    """Verify through object metadata that one exact probe key is absent.

    A 200 means the object exists; only a 404 proves it is absent.
    Authentication, permission, malformed-request, network, and all other
    responses are hard failures and are never treated as proof of absence.
    """
    try:
        response = requests.get(
            object_info_url,
            headers=headers,
            timeout=30,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"object preflight network failure ({type(exc).__name__})") from exc

    status = response.status_code
    if status == 404:
        return status
    if status == 200:
        raise RuntimeError("temporary object preflight found an existing object")
    if status in (401, 403):
        raise RuntimeError(f"object preflight authentication/permission failure (HTTP {status})")
    if status == 400:
        raise RuntimeError("object preflight malformed-request response (HTTP 400)")
    raise RuntimeError(f"object preflight unexpected response (HTTP {status})")


def verify_object_absent_by_listing(
    list_url: str, headers: dict[str, str], folder: str, filename: str
) -> int:
    """Verify exact absence using the read-only Storage list endpoint.

    A successful listing proves absence only when the unique filename is not in
    its containing folder. Any non-200 response, including HTTP 400, fails.
    """
    try:
        response = requests.post(
            list_url,
            headers={**headers, "Content-Type": "application/json"},
            json={
                "prefix": folder,
                "limit": 100,
                "offset": 0,
                "sortBy": {"column": "name", "order": "asc"},
            },
            timeout=30,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"cleanup verification network failure ({type(exc).__name__})") from exc

    if response.status_code != 200:
        raise RuntimeError(
            "cleanup verification list request failed "
            f"(HTTP {response.status_code})"
        )

    try:
        entries = response.json()
    except ValueError as exc:
        raise RuntimeError("cleanup verification returned invalid JSON") from exc
    if not isinstance(entries, list):
        raise RuntimeError("cleanup verification returned an invalid list response")

    if any(isinstance(entry, dict) and entry.get("name") == filename for entry in entries):
        raise RuntimeError("cleanup verification found the temporary object still exists")
    return response.status_code


def main() -> int:
    base_url = (settings.SUPABASE_URL or "").strip().rstrip("/")
    bucket = (settings.SUPABASE_BUCKET or "").strip()
    service_key = (settings.SUPABASE_SERVICE_KEY or "").strip()

    parsed = urlsplit(base_url)
    if parsed.scheme != "https" or not parsed.hostname:
        fail("configured Supabase URL is missing or is not an HTTPS URL")
    if not bucket:
        fail("configured Supabase bucket is empty")
    if not service_key:
        fail("configured Supabase service credential is missing")

    storage = SupabaseStorage()
    # The key is intentionally outside any user-id prefix and clearly marked as
    # a probe object. It is generated once and used for every operation below.
    key = f"integration-tests/careerai-storage-probe-{uuid.uuid4()}.pdf"
    object_url = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/{quote(key, safe='')}"
    object_info_url = (
        f"{base_url}/storage/v1/object/info?bucket={quote(bucket, safe='')}"
        f"&path={quote(key, safe='')}"
    )
    list_url = f"{base_url}/storage/v1/object/list/{quote(bucket, safe='')}"
    key_folder, key_filename = key.rsplit("/", 1)
    bucket_url = f"{base_url}/storage/v1/bucket/{quote(bucket, safe='')}"
    auth_headers = {
        "Authorization": f"Bearer {service_key}",
        "apikey": service_key,
    }
    uploaded = False

    print("Supabase Storage integration probe: starting")
    print(f"project configuration: verified (HTTPS host; bucket configured as {bucket!r})")
    print("temporary object: unique key generated (value suppressed)")

    try:
        # Verify that the configured bucket exists and is accessible with the
        # configured service credential before probing the temporary object.
        try:
            bucket_response = requests.get(bucket_url, headers=auth_headers, timeout=30)
        except requests.RequestException as exc:
            fail(f"could not verify configured bucket ({type(exc).__name__})")
        if bucket_response.status_code != 200:
            fail(
                "configured bucket verification failed "
                f"(received HTTP {bucket_response.status_code})"
            )
        report("configured bucket verification", "PASS", bucket_response.status_code)

        # Guard against accidental collision. Only metadata 404 proves that
        # this exact object is absent; every other result stops before upload.
        try:
            preflight_status = verify_object_absent(object_info_url, auth_headers)
        except RuntimeError as exc:
            fail(str(exc))
        report("temporary object preflight", "PASS", preflight_status)

        try:
            storage.upload(key, io.BytesIO(PDF_PAYLOAD), CONTENT_TYPE)
            uploaded = True
        except Exception as exc:
            fail(format_upload_failure(exc))
        report("upload", "PASS")

        try:
            signed_url = storage.create_signed_url(key, expires_in=120)
        except Exception as exc:
            fail(f"signed URL creation failed ({type(exc).__name__})")
        signed_parts = urlsplit(signed_url)
        if signed_parts.scheme != "https" or not signed_parts.hostname:
            fail("signed URL response was not a valid HTTPS URL")
        report("signed URL creation", "PASS")

        try:
            signed_response = requests.get(signed_url, timeout=30)
        except requests.RequestException as exc:
            fail(f"signed URL retrieval failed ({type(exc).__name__})")
        if signed_response.status_code != 200 or signed_response.content != PDF_PAYLOAD:
            fail(
                "signed URL retrieval returned an unexpected response "
                f"(HTTP {signed_response.status_code})"
            )
        report("signed URL retrieval", "PASS", signed_response.status_code)

        try:
            private_payload = storage.download_private(key)
        except Exception as exc:
            fail(f"authenticated private download failed ({type(exc).__name__})")
        if private_payload != PDF_PAYLOAD:
            fail("authenticated private download returned an unexpected payload")
        report("authenticated private download", "PASS")

        try:
            deleted = storage.delete(key)
        except Exception as exc:
            fail(f"delete failed ({type(exc).__name__})")
        if not deleted:
            fail("delete method did not report success")
        uploaded = False
        report("delete", "PASS")

        # The object-info GET endpoint returns HTTP 400 for this deployment
        # after deletion. Use the read-only Storage list endpoint instead;
        # HTTP 200 plus no exact filename proves this unique object is absent.
        try:
            cleanup_status = verify_object_absent_by_listing(
                list_url, auth_headers, key_folder, key_filename
            )
        except RuntimeError as exc:
            fail(str(exc))
        report("cleanup verification", "PASS", cleanup_status)

        report("integration test", "PASS")
        return 0
    finally:
        # Only attempt cleanup when this run completed an upload and has not
        # already deleted it. Never touch any other object.
        if uploaded:
            try:
                cleanup_ok = storage.delete(key)
                if cleanup_ok:
                    report("finally cleanup", "PASS")
                else:
                    report("finally cleanup", "FAIL")
                    print("Reason: delete method did not report success")
            except Exception as exc:
                report("finally cleanup", "FAIL")
                print(f"Reason: delete raised {type(exc).__name__}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("integration test: INTERRUPTED")
        sys.exit(130)
