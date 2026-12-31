"""Format log lines with the fields of `extra`.

14:02:11 INFO search.progress checked=1500/2000 generated=12 matches=31 prefilter_servers=1 warm_servers=2
"""

from __future__ import annotations

import logging


_STANDARD_FIELDS = frozenset(logging.LogRecord('', 0, '', 0, '', None, None).__dict__) | {'message', 'asctime'}


def configureLogging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(FieldFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler])


### vocabulary #########################################################################################################


class FieldFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        extra = {key: value for key, value in record.__dict__.items() if key not in _STANDARD_FIELDS}
        fields = ' '.join(f'{key}={value}' for key, value in sorted(extra.items()))
        clock_time = self.formatTime(record, '%H:%M:%S')
        return f'{clock_time} {record.levelname} {record.getMessage()} {fields}'.rstrip()
