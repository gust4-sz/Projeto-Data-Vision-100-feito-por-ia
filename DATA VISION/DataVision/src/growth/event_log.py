"""Eventos operacionais JSON sem credenciais, conteúdo importado ou URLs."""
import json
import logging
import os
from datetime import datetime, timezone


logger = logging.getLogger("datavision.events")
logger.setLevel(os.getenv("DATAVISION_LOG_LEVEL", "INFO").upper())
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False


def event(level, name, **fields):
    logger.log(level, "%s", json.dumps({"ts": datetime.now(timezone.utc).isoformat(),
        "event": name, "level": logging.getLevelName(level), **fields}, ensure_ascii=False))
