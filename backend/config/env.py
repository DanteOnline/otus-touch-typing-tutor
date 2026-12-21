import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

INSECURE_EXAMPLE_SECRETS = frozenset(
    {
        "dev-insecure-secret-change-in-production",
        "dev-internal-secret-change-in-production",
        "generate-a-random-secret-here",
    }
)

TEST_SECRET_DEFAULTS = {
    "DJANGO_SECRET_KEY": "test-django-secret-key-not-for-production",
    "INTERNAL_API_SECRET": "test-internal-api-secret-not-for-production",
}


def load_env_file(path: Path) -> None:
    if not path.is_file():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip('"').strip("'")


def is_pytest_running() -> bool:
    return "pytest" in sys.modules


def apply_test_secret_defaults(*, running_tests: bool) -> None:
    if not running_tests:
        return
    for name, value in TEST_SECRET_DEFAULTS.items():
        os.environ.setdefault(name, value)


def require_secret(name: str, *, allow_insecure: bool) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"{name} must be set in the environment")
    if not allow_insecure and value in INSECURE_EXAMPLE_SECRETS:
        raise ImproperlyConfigured(
            f"{name} must not use the example value from .env.example"
        )
    return value
