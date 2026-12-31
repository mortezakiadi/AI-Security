"""A logging filter that masks personal data and secrets before a record is stored."""
from __future__ import annotations

import logging

from .scanner import mask, scan


class MaskingFilter(logging.Filter):
    """Attach to a handler: handler.addFilter(MaskingFilter()).

    The message is formatted first (so values passed as arguments are masked
    too), then masked, then stored back with no arguments.
    """

    def __init__(self, name=""):
        super().__init__(name)
        self.masked = 0  # how many values this filter has hidden

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        found = scan(msg)
        if found:
            self.masked += len(found)
            record.msg = mask(msg, found)
            record.args = None
        return True
