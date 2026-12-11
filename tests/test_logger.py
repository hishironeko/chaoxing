import os
import subprocess
import sys
from pathlib import Path


def test_terminal_sink_filters_debug_logs(tmp_path: Path) -> None:
    project_root = Path(__file__).resolve().parents[1]
    source = (
        "from loguru import logger\n"
        "import api.logger\n"
        "logger.debug('terminal-debug-probe')\n"
        "logger.info('terminal-info-probe')\n"
        "logger.remove()\n"
    )
    environment = {**os.environ, "PYTHONPATH": str(project_root)}

    result = subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True,
        check=True,
        cwd=tmp_path,
        env=environment,
        text=True,
        timeout=15,
    )

    assert "terminal-debug-probe" not in result.stderr
    assert "terminal-info-probe" in result.stderr
