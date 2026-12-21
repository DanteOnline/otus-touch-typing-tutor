import os
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from config.env import (
    apply_test_secret_defaults,
    is_pytest_running,
    load_env_file,
    require_secret,
)


def test_load_env_file_sets_missing_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "# comment",
                "",
                "NEW_SECRET=from-file",
                "QUOTED_VALUE=\"quoted\"",
                "ALREADY_SET=from-file",
                "NO_EQUALS",
                "=empty-key",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ALREADY_SET", "from-os")
    monkeypatch.delenv("NEW_SECRET", raising=False)
    monkeypatch.delenv("QUOTED_VALUE", raising=False)

    load_env_file(env_file)

    assert os.environ["NEW_SECRET"] == "from-file"
    assert os.environ["QUOTED_VALUE"] == "quoted"
    assert os.environ["ALREADY_SET"] == "from-os"


def test_load_env_file_ignores_missing_path(tmp_path: Path):
    load_env_file(tmp_path / "missing.env")


def test_require_secret_returns_value(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "unique-production-secret")
    assert (
        require_secret("DJANGO_SECRET_KEY", allow_insecure=False)
        == "unique-production-secret"
    )


def test_require_secret_rejects_missing(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    with pytest.raises(ImproperlyConfigured, match="DJANGO_SECRET_KEY"):
        require_secret("DJANGO_SECRET_KEY", allow_insecure=True)


def test_require_secret_rejects_example_value_when_insecure_disallowed(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv(
        "DJANGO_SECRET_KEY", "dev-insecure-secret-change-in-production"
    )
    with pytest.raises(ImproperlyConfigured, match="example value"):
        require_secret("DJANGO_SECRET_KEY", allow_insecure=False)


def test_require_secret_allows_example_value_for_local_dev(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv(
        "INTERNAL_API_SECRET", "dev-internal-secret-change-in-production"
    )
    assert (
        require_secret("INTERNAL_API_SECRET", allow_insecure=True)
        == "dev-internal-secret-change-in-production"
    )


def test_apply_test_secret_defaults_sets_missing_values(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.delenv("INTERNAL_API_SECRET", raising=False)

    apply_test_secret_defaults(running_tests=True)

    assert os.environ["DJANGO_SECRET_KEY"]
    assert os.environ["INTERNAL_API_SECRET"]


def test_apply_test_secret_defaults_noop_outside_tests(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    apply_test_secret_defaults(running_tests=False)
    assert "DJANGO_SECRET_KEY" not in os.environ


def test_is_pytest_running():
    assert is_pytest_running() is True


def test_is_pytest_running_false(monkeypatch: pytest.MonkeyPatch):
    modules = {name: module for name, module in sys.modules.items() if name != "pytest"}
    monkeypatch.setattr(sys, "modules", modules)
    assert is_pytest_running() is False
