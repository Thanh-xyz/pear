"""Linux RAM guard for cooperative driver shutdown.

Use ``with RamGuard(on_breach=stop_requested.set) as guard:`` and check
``stop_requested`` before dispatching each request. The no-argument callback
must return promptly. A failed initial check prevents entering the block.
"""

from __future__ import annotations

import logging
import math
import threading
from pathlib import Path
from typing import Callable

DEFAULT_THRESHOLD_MIB = 6 * 1024
DEFAULT_INTERVAL_SECONDS = 5.0
LOG = logging.getLogger(__name__)


def read_mem_available_mib(meminfo_path: str | Path | None = None) -> int:
    """Return whole MiB, rounding Linux's kB (KiB) down."""
    path = Path('/proc/meminfo' if meminfo_path is None else meminfo_path)
    with path.open(encoding='ascii') as stream:
        for line in stream:
            key, _, value = line.partition(':')
            if key == 'MemAvailable':
                fields = value.split()
                if len(fields) == 2 and fields[0].isdigit() and fields[1] == 'kB':
                    return int(fields[0]) // 1024
                break
    raise ValueError(f'Missing or invalid MemAvailable in {path}')


def above_threshold(meminfo_path: str | Path | None = None, *,
                    threshold_mib: int = DEFAULT_THRESHOLD_MIB) -> bool:
    """Equality is safe. Read errors propagate to prevent a silent pass."""
    return read_mem_available_mib(meminfo_path) >= threshold_mib


class RamGuard:
    """Single-use monitor. Signal once for low memory or unreadable telemetry."""

    def __init__(self, *, on_breach: Callable[[], None],
                 threshold_mib: int = DEFAULT_THRESHOLD_MIB,
                 interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
                 meminfo_path: str | Path | None = None):
        if not isinstance(threshold_mib, int) or threshold_mib <= 0:
            raise ValueError('threshold_mib must be a positive integer')
        if not math.isfinite(interval_seconds) or not 0 < interval_seconds <= threading.TIMEOUT_MAX:
            raise ValueError('Invalid interval_seconds')
        self.threshold_mib = threshold_mib
        self.interval_seconds = interval_seconds
        self.meminfo_path = meminfo_path
        self.on_breach = on_breach
        self.breached = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._monitor, name='ram-guard')

    def _check(self) -> None:
        try:
            available = read_mem_available_mib(self.meminfo_path)
        except (OSError, ValueError):
            LOG.exception('ram_read_error')
        else:
            if available >= self.threshold_mib:
                return
            LOG.warning('ram_below_threshold available_mib=%d threshold_mib=%d',
                        available, self.threshold_mib)
        self.breached.set()
        try:
            self.on_breach()
        except Exception:
            LOG.exception('ram_callback_error')

    def _monitor(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            self._check()
            if self.breached.is_set():
                return

    def start(self) -> RamGuard:
        if self._thread.ident is not None or self._stop.is_set() or self.breached.is_set():
            raise RuntimeError('RamGuard is single-use')
        self._check()
        if self.breached.is_set():
            raise MemoryError('RAM preflight failed, see guard log')
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self._thread.ident is not None and self._thread is not threading.current_thread():
            self._thread.join()

    def __enter__(self) -> RamGuard:
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.stop()
