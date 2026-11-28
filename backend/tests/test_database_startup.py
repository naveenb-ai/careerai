"""
Tests for database startup behavior.

Verifies that Base.metadata.create_all() only runs in development,
never in production environments.
"""

import pytest
from unittest.mock import patch, MagicMock

from app.config import should_run_create_all, Settings


class TestDatabaseStartupBehavior:
    """Test that create_all() is gated by environment."""

    def test_should_run_create_all_in_development(self):
        """create_all() should run in development environment."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "development"
            assert should_run_create_all(mock_settings) is True

    def test_should_run_create_all_in_local(self):
        """create_all() should run when ENVIRONMENT is unset or local."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "local"
            assert should_run_create_all(mock_settings) is True

    def test_should_not_run_create_all_in_production(self):
        """create_all() must NOT run in production."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "production"
            assert should_run_create_all(mock_settings) is False

    def test_should_not_run_create_all_in_beta(self):
        """create_all() must NOT run in beta."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "beta"
            assert should_run_create_all(mock_settings) is False

    def test_should_not_run_create_all_in_prod_alias(self):
        """create_all() must NOT run when ENVIRONMENT='prod'."""
        with patch("app.config.settings") as mock_settings:
            mock_settings.ENVIRONMENT = "prod"
            assert should_run_create_all(mock_settings) is False

    def test_main_does_not_call_create_all_in_production(self):
        """
        Verify that main.py does NOT call Base.metadata.create_all()
        when ENVIRONMENT is production.

        This test uses AST parsing to verify the startup order without
        importing main.py (which would trigger side effects).
        """
        import ast
        from pathlib import Path

        main_path = Path(__file__).resolve().parents[1] / "app" / "main.py"
        with open(main_path, "r", encoding="utf-8") as f:
            source = f.read()

        tree = ast.parse(source)

        # Find any conditional check for should_run_create_all
        has_conditional_create_all = False
        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                # Check if the test involves should_run_create_all
                if isinstance(node.test, ast.Call):
                    if isinstance(node.test.func, ast.Name):
                        if node.test.func.id == "should_run_create_all":
                            has_conditional_create_all = True
                            break

        assert has_conditional_create_all, (
            "main.py must wrap Base.metadata.create_all() in a conditional "
            "that checks should_run_create_all()"
        )
