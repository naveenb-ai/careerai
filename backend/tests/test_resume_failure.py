import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock
from app.main import app
from app.models.resume import Resume

client = TestClient(app)

def test_resume_status_failure_handling():
    # Test that get_resume_status correctly returns processing_failed status and detail
    with patch("app.routes.resume.AuthService.verify_token") as mock_verify, \
         patch("app.routes.resume.Session") as mock_session_cls:

        mock_user = MagicMock()
        mock_user.id = 1
        mock_verify.return_value = mock_user

        mock_db = MagicMock()
        mock_resume = Resume(
            id="12345678-1234-1234-1234-123456781234",
            user_id=1,
            file_name="resume.pdf",
            file_url="resumes/1/resume.pdf",
            file_size=1024,
            file_type="pdf",
            processing_failed=True,
            failure_detail="Simulated PDF parsing crash"
        )
        mock_db.query.return_value.filter.return_value.first.return_value = mock_resume
        # If any secondary query runs (like ResumeAnalysis), return None
        mock_db.query.return_value.filter.return_value.all.return_value = []

        # Override get_db dependency or mock db fixture behavior
        from app.database import get_db
        app.dependency_overrides[get_db] = lambda: mock_db

        response = client.get("/api/resumes/status", headers={"Authorization": "Bearer testtoken"})
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "failed"
        assert "Simulated PDF parsing crash" in data["detail"]

        app.dependency_overrides.clear()
