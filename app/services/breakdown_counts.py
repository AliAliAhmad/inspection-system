"""How many times each machine broke down in the last 30 days (Ali, 2026-12-04).

Shown on the "Pick by machine" cards so the planner can see which machine keeps
failing before choosing its work for the week. Ali: "30 days, okay".

The nightly SAP sync already counts BDM orders per machine
(`build_breakdown_index`, 30-day window) for its own priority rule and then
threw the numbers away. It now also saves them here, beside last_pm.json, so
the board can read them. A file on the persistent disk, not a table: no schema
change, rebuilt every night.

Missing or broken file = "not known yet" (`available: False`) — the board shows
"–", never a 0 that would read as "this machine never breaks".
"""

import json
import logging
import os
from datetime import datetime

from flask import current_app

logger = logging.getLogger(__name__)

FILENAME = "breakdowns.json"
WINDOW_DAYS = 30


def _path():
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], "sap_sync")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, FILENAME)


def save(by_machine):
    """Write {plant code: count}. Never raises — a good sync must not fail here."""
    try:
        path = _path()
        tmp = f"{path}.tmp"
        with open(tmp, "w") as handle:
            json.dump(
                {
                    "written_at": datetime.utcnow().isoformat(),
                    "window_days": WINDOW_DAYS,
                    "by_machine": by_machine,
                },
                handle,
            )
        os.replace(tmp, path)
    except Exception as e:  # noqa: BLE001
        logger.warning("Could not save the breakdown counts: %s", e)


def load():
    """{'available', 'written_at', 'window_days', 'by_machine': {code: int}}."""
    empty = {
        "available": False,
        "written_at": None,
        "window_days": WINDOW_DAYS,
        "by_machine": {},
    }
    try:
        with open(_path()) as handle:
            data = json.load(handle)
        by_machine = data.get("by_machine")
        if not isinstance(by_machine, dict):
            raise ValueError("by_machine is not a mapping")
        return {
            "available": True,
            "written_at": data.get("written_at"),
            "window_days": data.get("window_days") or WINDOW_DAYS,
            "by_machine": {str(k): int(v) for k, v in by_machine.items()},
        }
    except FileNotFoundError:
        return empty
    except Exception:
        logger.warning("Breakdown counts unreadable, ignored", exc_info=True)
        return empty
