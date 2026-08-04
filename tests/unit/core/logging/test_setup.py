import logging
from pathlib import Path

from aurex.core.logging import configure_logging


def test_configures_rotating_json_log_file(tmp_path: Path) -> None:
    logger = configure_logging(log_directory=tmp_path)
    logger.info("test structured log", extra={"correlation_id": "test"})
    assert (tmp_path / "aurex.jsonl").exists()
    # Prevent handler state from leaking from this process-specific test.
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)
    logging.shutdown()
