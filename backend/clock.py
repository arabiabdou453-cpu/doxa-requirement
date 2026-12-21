"""Single time source. Seed overrides it to backdate history; everything else calls now()."""
from datetime import datetime
from typing import Optional

_override: Optional[datetime] = None


def now() -> datetime:
    return _override or datetime.now().replace(microsecond=0)


def set_clock(dt: Optional[datetime]) -> None:
    global _override
    _override = dt
