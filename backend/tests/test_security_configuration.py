import pytest

from app.config import ConfigurationError, Settings, validate_security_configuration


VALID_BETA = {
    "DATABASE_URL": "postgresql://db.example.test:5432/careerai",
    "JWT_SECRET": "a" * 64,
    "ENVIRONMENT": "beta",
    "RATE_LIMIT_ENABLED": True,
    "LOG_LEVEL": "INFO",
    "FRONTEND_URL": "https://beta.example.test",
    "SUPABASE_URL": "https://storage.example.test",
    "SUPABASE_SERVICE_KEY": "service-key-placeholder",
    "SUPABASE_BUCKET": "resumes",
    "RESUME_UPLOADS_ENABLED": True,
}


def make_settings(**overrides):
    values = {**VALID_BETA, **overrides}
    return Settings(_env_file=None, **values)


def assert_rejected(**overrides):
    with pytest.raises(ConfigurationError) as exc_info:
        validate_security_configuration(make_settings(**overrides))
    return str(exc_info.value)


def test_valid_beta_configuration_is_accepted():
    validate_security_configuration(make_settings())


@pytest.mark.parametrize(
    "secret",
    ["short", "secret", "change-me", "development-secret"],
)
def test_weak_or_default_jwt_secret_is_rejected(secret):
    message = assert_rejected(JWT_SECRET=secret)
    assert "JWT_SECRET" in message


def test_missing_required_database_configuration_is_rejected():
    message = assert_rejected(DATABASE_URL="")
    assert "DATABASE_URL" in message


def test_disabled_rate_limiting_is_rejected():
    message = assert_rejected(RATE_LIMIT_ENABLED=False)
    assert "RATE_LIMIT_ENABLED" in message


def test_localhost_cors_origin_is_rejected_in_beta():
    message = assert_rejected(FRONTEND_URL="http://localhost:5173")
    assert "FRONTEND_URL" in message


def test_missing_storage_settings_are_rejected_when_uploads_enabled():
    message = assert_rejected(SUPABASE_URL=None, SUPABASE_SERVICE_KEY=None)
    assert "SUPABASE_URL" in message
    assert "SUPABASE_SERVICE_KEY" in message


def test_storage_is_not_required_when_uploads_are_disabled():
    validate_security_configuration(
        make_settings(
            RESUME_UPLOADS_ENABLED=False,
            SUPABASE_URL=None,
            SUPABASE_SERVICE_KEY=None,
        )
    )


def test_validation_errors_do_not_expose_secret_values():
    secret = "unique-secret-value-that-must-not-appear"
    message = assert_rejected(JWT_SECRET=secret, RATE_LIMIT_ENABLED=False)
    assert secret not in message
    assert "DATABASE_URL" not in message or "postgresql://" not in message
