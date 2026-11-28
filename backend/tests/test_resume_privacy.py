from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_db
from app.models.resume import Resume
from app.routes.resume import router as resume_router
from app.services.r2_storage import SupabaseStorage


@pytest.fixture
def route_app():
    app = FastAPI()
    app.include_router(resume_router)
    return app


@pytest.fixture
def route_client(route_app):
    db = MagicMock()
    route_app.dependency_overrides[get_db] = lambda: db
    return TestClient(route_app), db


def _user():
    return SimpleNamespace(id=7)


def _resume(file_url: str):
    return SimpleNamespace(
        id="resume-uuid",
        user_id=7,
        file_name="resume.pdf",
        file_url=file_url,
        file_size=12,
        file_type="pdf",
        uploaded_at="2026-10-25T00:00:00Z",
    )


@pytest.fixture
def mock_settings():
    with patch("app.services.r2_storage.settings") as mock:
        mock.SUPABASE_URL = "https://test-project.supabase.co"
        mock.SUPABASE_SERVICE_KEY = "test-service-key"
        mock.SUPABASE_BUCKET = "resumes"
        yield mock


@pytest.fixture
def storage(mock_settings):
    return SupabaseStorage()


class TestSupabaseStorageSignedURL:
    """Tests for signed URL generation."""

    def test_create_signed_url_request_format(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"signedURL": "/storage/v1/object/sign/resumes/test_key?token=abc123"}
            mock_post.return_value = mock_response

            result = storage.create_signed_url("user1/test_file.pdf", expires_in=3600)

            # Verify request
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert "https://test-project.supabase.co/storage/v1/object/sign/resumes/user1/test_file.pdf" in call_args[0][0]
            assert call_args[1]["headers"]["Authorization"] == "Bearer test-service-key"
            assert call_args[1]["json"] == {"expiresIn": "3600"}

            # Verify response handling
            assert result == "https://test-project.supabase.co/storage/v1/object/sign/resumes/test_key?token=abc123"

    def test_create_signed_url_requires_auth(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 401
            mock_response.text = "Unauthorized"
            mock_post.return_value = mock_response

            with pytest.raises(Exception, match="Failed to create signed URL"):
                storage.create_signed_url("user1/test_file.pdf")

    def test_create_signed_url_handles_missing_field(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {}  # Missing signedURL
            mock_post.return_value = mock_response

            with pytest.raises(Exception, match="Signed URL not found in response"):
                storage.create_signed_url("user1/test_file.pdf")

    def test_create_signed_url_handles_relative_url(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"signedURL": "/relative/path?token=xyz"}
            mock_post.return_value = mock_response

            result = storage.create_signed_url("user1/test_file.pdf")

            assert result == "https://test-project.supabase.co/storage/v1/relative/path?token=xyz"

    def test_create_signed_url_short_relative_path_gets_storage_v1_prefix(self, storage):
        """Regression: Supabase returns /object/sign/... without /storage/v1 prefix.

        Without the fix, this produced:
            https://project.supabase.co/object/sign/resumes/key?token=...
        which Supabase rejects with 404 "requested path is invalid".
        The correct URL must include /storage/v1/.
        """
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "signedURL": "/object/sign/resumes/user1/resume.pdf?token=tok"
            }
            mock_post.return_value = mock_response

            result = storage.create_signed_url("user1/resume.pdf")

            assert result == (
                "https://test-project.supabase.co"
                "/storage/v1/object/sign/resumes/user1/resume.pdf?token=tok"
            )
            assert "/storage/v1/" in result

    def test_create_signed_url_full_storage_v1_path_not_doubled(self, storage):
        """Regression: /storage/v1/... response must not become /storage/v1/storage/v1/..."""
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {
                "signedURL": "/storage/v1/object/sign/resumes/user1/resume.pdf?token=tok"
            }
            mock_post.return_value = mock_response

            result = storage.create_signed_url("user1/resume.pdf")

            assert result == (
                "https://test-project.supabase.co"
                "/storage/v1/object/sign/resumes/user1/resume.pdf?token=tok"
            )
            assert result.count("/storage/v1") == 1


class TestSupabaseStorageDownloadPrivate:
    """Tests for authenticated private downloads."""

    def test_download_private_uses_auth_headers(self, storage):
        with patch("app.services.r2_storage.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.content = b"file content"
            mock_get.return_value = mock_response

            result = storage.download_private("user1/test_file.pdf")

            mock_get.assert_called_once()
            call_args = mock_get.call_args
            assert "https://test-project.supabase.co/storage/v1/object/resumes/user1/test_file.pdf" in call_args[0][0]
            assert call_args[1]["headers"]["Authorization"] == "Bearer test-service-key"
            assert result == b"file content"

    def test_download_private_fails_on_error(self, storage):
        with patch("app.services.r2_storage.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 404
            mock_response.text = "Not Found"
            mock_get.return_value = mock_response

            with pytest.raises(Exception, match="Failed to download file"):
                storage.download_private("user1/test_file.pdf")

    def test_download_private_uses_url_encoding(self, storage):
        with patch("app.services.r2_storage.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.content = b"content"
            mock_get.return_value = mock_response

            storage.download_private("user 1/test file.pdf")

            call_args = mock_get.call_args
            # Verify URL encoding is applied
            assert "user%201/test%20file.pdf" in call_args[0][0]


class TestSupabaseStorageParseLegacyURL:
    """Tests for legacy URL parsing and validation."""

    def test_parse_valid_legacy_url(self, storage):
        url = "https://test-project.supabase.co/storage/v1/object/public/resumes/user1/uuid_file.pdf"
        result = storage.parse_legacy_url(url)
        assert result == "user1/uuid_file.pdf"

    def test_parse_legacy_url_with_encoding(self, storage):
        url = "https://test-project.supabase.co/storage/v1/object/public/resumes/user%201/file%20name.pdf"
        result = storage.parse_legacy_url(url)
        assert result == "user%201/file%20name.pdf"

    def test_rejects_foreign_host_url(self, storage):
        url = "https://evil-project.supabase.co/storage/v1/object/public/resumes/user1/file.pdf"
        result = storage.parse_legacy_url(url)
        assert result is None

    def test_rejects_wrong_bucket(self, storage):
        url = "https://test-project.supabase.co/storage/v1/object/public/other-bucket/user1/file.pdf"
        result = storage.parse_legacy_url(url)
        assert result is None

    def test_rejects_non_http_string(self, storage):
        result = storage.parse_legacy_url("not-a-url")
        assert result is None

    def test_rejects_empty_string(self, storage):
        result = storage.parse_legacy_url("")
        assert result is None

    def test_rejects_none(self, storage):
        result = storage.parse_legacy_url(None)
        assert result is None


class TestSupabaseStorageUploadReturnsKey:
    """Tests that upload returns storage key, not URL."""

    def test_upload_returns_key(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_post.return_value = mock_response

            result = storage.upload("user1/test_file.pdf", MagicMock(), "application/pdf")

            # Should return the key, not a URL
            assert result == "user1/test_file.pdf"
            # Verify upload URL format
            mock_post.assert_called_once()
            call_args = mock_post.call_args
            assert "/storage/v1/object/resumes/user1/test_file.pdf" in call_args[0][0]


class TestResumeAnalyzerDownloadFile:
    """Tests for ResumeAnalyzer._download_file with privacy changes."""

    def test_download_file_with_storage_key(self):
        from app.services.resume_analyzer import ResumeAnalyzer

        with patch("app.services.r2_storage.get_storage") as mock_get_storage:
            mock_storage = MagicMock()
            mock_get_storage.return_value = mock_storage
            mock_storage.download_private.return_value = b"pdf content"

            result = ResumeAnalyzer._download_file("user1/test_file.pdf")

            mock_get_storage.assert_called_once()
            mock_storage.download_private.assert_called_once_with("user1/test_file.pdf")
            assert result == b"pdf content"

    def test_download_file_with_legacy_valid_url(self):
        from app.services.resume_analyzer import ResumeAnalyzer

        with patch("app.services.r2_storage.get_storage") as mock_get_storage:
            with patch("app.services.r2_storage.settings") as mock_settings:
                mock_settings.SUPABASE_URL = "https://test-project.supabase.co"
                mock_settings.SUPABASE_BUCKET = "resumes"
                mock_settings.SUPABASE_SERVICE_KEY = "test-service-key"

                mock_storage = MagicMock()
                mock_get_storage.return_value = mock_storage
                mock_storage.parse_legacy_url.return_value = "user1/uuid_file.pdf"
                mock_storage.download_private.return_value = b"pdf content"

                result = ResumeAnalyzer._download_file(
                    "https://test-project.supabase.co/storage/v1/object/public/resumes/user1/uuid_file.pdf"
                )

                mock_get_storage.assert_called_once()
                mock_storage.parse_legacy_url.assert_called_once_with(
                    "https://test-project.supabase.co/storage/v1/object/public/resumes/user1/uuid_file.pdf"
                )
                mock_storage.download_private.assert_called_once_with("user1/uuid_file.pdf")
                assert result == b"pdf content"

    def test_download_file_rejects_invalid_legacy_url(self):
        from app.services.resume_analyzer import ResumeAnalyzer

        with patch("app.services.r2_storage.get_storage") as mock_get_storage:
            with patch("app.services.r2_storage.settings") as mock_settings:
                mock_settings.SUPABASE_URL = "https://test-project.supabase.co"
                mock_settings.SUPABASE_BUCKET = "resumes"
                mock_settings.SUPABASE_SERVICE_KEY = "test-service-key"

                mock_storage = MagicMock()
                mock_get_storage.return_value = mock_storage
                mock_storage.parse_legacy_url.return_value = None

                with pytest.raises(ValueError, match="does not match configured Supabase project/bucket"):
                    ResumeAnalyzer._download_file("https://evil.com/storage/v1/object/public/resumes/user1/file.pdf")

    def test_download_file_rejects_none_key(self):
        from app.services.resume_analyzer import ResumeAnalyzer

        with pytest.raises(ValueError, match="No valid storage key"):
            ResumeAnalyzer._download_file(None)

    def test_download_file_rejects_empty_string(self):
        from app.services.resume_analyzer import ResumeAnalyzer

        with pytest.raises(ValueError, match="No valid storage key"):
            ResumeAnalyzer._download_file("")


class TestResumeUploadServiceReturnsKey:
    """Tests that upload service returns storage key."""

    def test_upload_to_r2_returns_key(self):
        from app.services.resume_upload_service import ResumeUploadService

        with patch("app.services.resume_upload_service.get_storage") as mock_get_storage:
            mock_storage = MagicMock()
            mock_get_storage.return_value = mock_storage
            mock_storage.upload.return_value = "user1/uuid_file.pdf"

            service = ResumeUploadService()
            mock_file = MagicMock()
            mock_file.content_type = "application/pdf"
            mock_file.filename = "test.pdf"

            result = service.upload_to_r2(mock_file, 1)

            assert result == "user1/uuid_file.pdf"
            mock_storage.upload.assert_called_once()


class TestResumeRoutesSignedURLGeneration:
    """Route tests for private resume access and signed URL responses."""

    def test_upload_stores_key_and_returns_signed_url(self, route_client):
        client, db = route_client
        stored = _resume("7/new/resume.pdf")
        storage = MagicMock()
        storage.create_signed_url.return_value = "https://test-project.supabase.co/signed/new"
        upload_service = MagicMock()
        upload_service.upload_to_r2.return_value = "7/new/resume.pdf"
        upload_service.create_or_replace_resume.return_value = stored

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.ResumeUploadService", return_value=upload_service), \
             patch("app.routes.resume.get_storage", return_value=storage), \
             patch("app.routes.resume.ResumeAnalyzer.process_resume"), \
             patch("app.routes.resume._trigger_rec_refresh"):
            response = client.post(
                "/resumes/upload",
                headers={"Authorization": "Bearer test-token"},
                files={"file": ("resume.pdf", b"resume bytes", "application/pdf")},
            )

        assert response.status_code == 201
        body = response.json()
        assert body["file_url"] == "https://test-project.supabase.co/signed/new"
        assert set(body) >= {"id", "file_name", "file_url", "file_size", "file_type", "uploaded_at"}
        upload_service.create_or_replace_resume.assert_called_once()
        assert upload_service.create_or_replace_resume.call_args.kwargs["file_url"] == "7/new/resume.pdf"
        storage.create_signed_url.assert_called_once_with("7/new/resume.pdf")

    def test_get_returns_signed_url_for_storage_key(self, route_client):
        client, db = route_client
        db.query.return_value.filter.return_value.first.return_value = _resume("7/existing/resume.pdf")
        storage = MagicMock()
        storage.create_signed_url.return_value = "https://test-project.supabase.co/signed/existing"

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.get_storage", return_value=storage):
            response = client.get(
                "/resumes/me",
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        assert response.json()["file_url"] == "https://test-project.supabase.co/signed/existing"
        storage.create_signed_url.assert_called_once_with("7/existing/resume.pdf")

    def test_get_returns_signed_url_for_valid_legacy_url(self, route_client):
        client, db = route_client
        legacy_url = "https://test-project.supabase.co/storage/v1/object/public/resumes/7/legacy.pdf"
        db.query.return_value.filter.return_value.first.return_value = _resume(legacy_url)
        storage = MagicMock()
        storage.parse_legacy_url.return_value = "7/legacy.pdf"
        storage.create_signed_url.return_value = "https://test-project.supabase.co/signed/legacy"

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.get_storage", return_value=storage):
            response = client.get(
                "/resumes/me",
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        assert response.json()["file_url"] == "https://test-project.supabase.co/signed/legacy"
        storage.parse_legacy_url.assert_called_once_with(legacy_url)
        storage.create_signed_url.assert_called_once_with("7/legacy.pdf")

    def test_get_rejects_invalid_legacy_url(self, route_client):
        client, db = route_client
        db.query.return_value.filter.return_value.first.return_value = _resume(
            "https://evil.example/resumes/7/resume.pdf"
        )
        storage = MagicMock()
        storage.parse_legacy_url.return_value = None

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.get_storage", return_value=storage):
            response = client.get(
                "/resumes/me",
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 500
        assert response.json()["detail"] == "Invalid resume URL format"
        storage.create_signed_url.assert_not_called()

    def test_delete_handles_storage_key(self, route_client):
        client, db = route_client
        db.query.return_value.filter.return_value.first.return_value = _resume("7/delete/resume.pdf")
        storage = MagicMock()

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.get_storage", return_value=storage), \
             patch("app.routes.resume.ResumeUploadService.delete_resume") as delete_resume:
            response = client.delete(
                "/resumes/me",
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        assert response.json() == {"message": "Resume deleted"}
        storage.delete.assert_called_once_with("7/delete/resume.pdf")
        delete_resume.assert_called_once_with(db, 7)

    def test_delete_handles_valid_legacy_url(self, route_client):
        client, db = route_client
        legacy_url = "https://test-project.supabase.co/storage/v1/object/public/resumes/7/legacy.pdf"
        db.query.return_value.filter.return_value.first.return_value = _resume(legacy_url)
        storage = MagicMock()
        storage.parse_legacy_url.return_value = "7/legacy.pdf"

        with patch("app.routes.resume.AuthService.verify_token", return_value=_user()), \
             patch("app.routes.resume.get_storage", return_value=storage), \
             patch("app.routes.resume.ResumeUploadService.delete_resume") as delete_resume:
            response = client.delete(
                "/resumes/me",
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        storage.parse_legacy_url.assert_called_once_with(legacy_url)
        storage.delete.assert_called_once_with("7/legacy.pdf")
        delete_resume.assert_called_once_with(db, 7)


class TestUploadUrlEncoding:
    """Tests for correct URL encoding in all storage operations."""

    def test_signed_url_encodes_special_chars(self, storage):
        with patch("app.services.r2_storage.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = {"signedURL": "/signed"}
            mock_post.return_value = mock_response

            storage.create_signed_url("user/file with spaces.pdf")

            call_args = mock_post.call_args
            assert "file%20with%20spaces.pdf" in call_args[0][0]

    def test_download_private_encodes_special_chars(self, storage):
        with patch("app.services.r2_storage.requests.get") as mock_get:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.content = b"content"
            mock_get.return_value = mock_response

            storage.download_private("user/file with spaces.pdf")

            call_args = mock_get.call_args
            assert "file%20with%20spaces.pdf" in call_args[0][0]

    def test_delete_encodes_special_chars(self, storage):
        with patch("app.services.r2_storage.requests.delete") as mock_delete:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_delete.return_value = mock_response

            storage.delete("user/file with spaces.pdf")

            call_args = mock_delete.call_args
            assert "file%20with%20spaces.pdf" in call_args[0][0]

    def test_legacy_parse_handles_encoded_key(self, storage):
        # URL with encoded key should be parsed correctly
        url = "https://test-project.supabase.co/storage/v1/object/public/resumes/user1/file%20with%20spaces.pdf"
        result = storage.parse_legacy_url(url)
        assert result == "user1/file%20with%20spaces.pdf"


class TestSupabaseIntegrationProbePayload:
    """Tests that the probe payload is a real PDF and uses PDF MIME type."""

    def test_probe_payload_is_valid_minimal_pdf(self):
        from scripts.verify_supabase_storage_integration import CONTENT_TYPE, PDF_PAYLOAD

        assert CONTENT_TYPE == "application/pdf"
        assert PDF_PAYLOAD.startswith(b"%PDF-1.4")
        assert b"/Type /Catalog" in PDF_PAYLOAD
        assert b"/Type /Pages" in PDF_PAYLOAD
        assert b"/Type /Page" in PDF_PAYLOAD
        assert PDF_PAYLOAD.rstrip().endswith(b"%%EOF")


class TestSupabaseIntegrationDiagnostics:
    """Tests that upload failures expose useful, sanitized diagnostics."""

    def test_http_upload_failure_reports_status_and_safe_body(self):
        from scripts.verify_supabase_storage_integration import format_upload_failure

        response = MagicMock(
            status_code=400,
            text='{"statusCode":400,"error":"Invalid key","message":"bad request"}',
        )
        error = Exception("upload failed")
        error.response = response
        result = format_upload_failure(error)
        assert "HTTP 400" in result
        assert "Invalid key" in result
        assert "bad request" in result
        assert "Authorization" not in result
        assert "Bearer" not in result

    def test_exception_failure_reports_type_and_sanitized_message(self):
        from scripts.verify_supabase_storage_integration import format_upload_failure

        result = format_upload_failure(ValueError("service_key=super-secret-token"))
        assert "ValueError" in result
        assert "[redacted]" in result
        assert "super-secret-token" not in result


class TestSupabaseIntegrationPreflight:
    """Tests that preflight never treats unexpected responses as absence."""

    @pytest.fixture
    def preflight(self):
        from scripts.verify_supabase_storage_integration import verify_object_absent
        return verify_object_absent

    def test_absent_object_is_confirmed(self, preflight):
        response = MagicMock(status_code=404)
        with patch("scripts.verify_supabase_storage_integration.requests.get", return_value=response) as mock_get:
            assert preflight("https://test-project.supabase.co/object/resumes/test", {}) == 404
        mock_get.assert_called_once()
        assert mock_get.call_args.kwargs["allow_redirects"] is False

    @pytest.mark.parametrize("status, message", [
        (400, "malformed-request"),
        (401, "authentication/permission"),
        (403, "authentication/permission"),
        (500, "unexpected response"),
    ])
    def test_unexpected_status_is_rejected(self, preflight, status, message):
        response = MagicMock(status_code=status)
        with patch("scripts.verify_supabase_storage_integration.requests.get", return_value=response):
            with pytest.raises(RuntimeError, match=message):
                preflight("https://test-project.supabase.co/object/resumes/test", {})

    def test_successful_response_means_object_exists(self, preflight):
        response = MagicMock(status_code=200)
        with patch("scripts.verify_supabase_storage_integration.requests.get", return_value=response):
            with pytest.raises(RuntimeError, match="existing object"):
                preflight("https://test-project.supabase.co/object/resumes/test", {})

    def test_network_failure_is_rejected(self, preflight):
        import requests
        with patch(
            "scripts.verify_supabase_storage_integration.requests.get",
            side_effect=requests.RequestException("network unavailable"),
        ):
            with pytest.raises(RuntimeError, match="network failure"):
                preflight("https://test-project.supabase.co/object/resumes/test", {})


class TestSupabaseIntegrationCleanupVerification:
    """Tests for exact post-delete absence via the read-only list endpoint."""

    @pytest.fixture
    def verify_absent_by_listing(self):
        from scripts.verify_supabase_storage_integration import verify_object_absent_by_listing
        return verify_object_absent_by_listing

    def test_missing_filename_in_successful_listing_means_absent(self, verify_absent_by_listing):
        response = MagicMock(status_code=200)
        response.json.return_value = [{"name": "another.pdf"}]
        with patch(
            "scripts.verify_supabase_storage_integration.requests.post",
            return_value=response,
        ) as mock_post:
            assert verify_absent_by_listing("https://test-project.supabase.co/list", {}, "integration-tests", "probe.pdf") == 200
        mock_post.assert_called_once()
        assert mock_post.call_args.kwargs["json"]["prefix"] == "integration-tests"

    def test_matching_filename_means_object_still_exists(self, verify_absent_by_listing):
        response = MagicMock(status_code=200)
        response.json.return_value = [{"name": "probe.pdf"}]
        with patch("scripts.verify_supabase_storage_integration.requests.post", return_value=response):
            with pytest.raises(RuntimeError, match="still exists"):
                verify_absent_by_listing("https://test-project.supabase.co/list", {}, "integration-tests", "probe.pdf")

    def test_http_400_is_not_treated_as_deletion(self, verify_absent_by_listing):
        response = MagicMock(status_code=400)
        with patch("scripts.verify_supabase_storage_integration.requests.post", return_value=response):
            with pytest.raises(RuntimeError, match="HTTP 400"):
                verify_absent_by_listing("https://test-project.supabase.co/list", {}, "integration-tests", "probe.pdf")