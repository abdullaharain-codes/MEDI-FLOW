from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from mediflow.core.config import Settings

pytestmark = pytest.mark.unit

_SRC = Path(__file__).resolve().parents[2] / "src"


def test_no_app_or_settings_created_at_import_time() -> None:
    clean_env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"DATABASE_URL", "MIGRATOR_DATABASE_URL", "REDIS_URL", "TEST_DATABASE_URL"}
    }
    clean_env["PYTHONPATH"] = str(_SRC)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import mediflow.main, mediflow.worker",
        ],
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "mediflow.main:app" not in result.stdout


def test_settings_never_reads_env_file() -> None:
    assert not Settings.model_config.get("env_file")
