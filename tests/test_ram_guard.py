import threading
from unittest.mock import Mock

import pytest

from scripts.ram_guard import (
    DEFAULT_THRESHOLD_MIB, RamGuard, above_threshold, read_mem_available_mib,
)


def write_ram(path, kib):
    temp = path.with_suffix('.tmp')
    temp.write_text(f'MemFree: 1 kB\nMemAvailable:  {kib} kB\n')
    temp.replace(path)


@pytest.mark.parametrize('delta, safe', [(-1, False), (0, True), (1024, True)])
def test_threshold(tmp_path, delta, safe):
    path = tmp_path / 'meminfo'
    assert DEFAULT_THRESHOLD_MIB == 6144
    kib = 6144 * 1024 + delta
    write_ram(path, kib)
    assert read_mem_available_mib(path) == kib // 1024
    assert above_threshold(path) is safe
    assert above_threshold(path, threshold_mib=3072)


def test_preflight(tmp_path):
    path = tmp_path / 'meminfo'
    write_ram(path, 7000 * 1024)
    callback = Mock()
    with pytest.raises(MemoryError):
        with RamGuard(meminfo_path=path, threshold_mib=7001, on_breach=callback):
            pytest.fail('Unsafe driver start')
    callback.assert_called_once_with()


@pytest.mark.parametrize('missing', [False, True])
def test_monitor(tmp_path, caplog, missing):
    path = tmp_path / 'meminfo'
    write_ram(path, 8192 * 1024)
    signal = threading.Event()
    callback = Mock(side_effect=signal.set)
    before = threading.active_count()
    with RamGuard(meminfo_path=path, on_breach=callback, interval_seconds=0.02) as guard:
        assert threading.active_count() == before + 1
        if missing:
            path.unlink()
        else:
            write_ram(path, 3517 * 1024)
        assert signal.wait(2)
        assert guard.breached.is_set()
        guard.stop()
    callback.assert_called_once_with()
    assert threading.active_count() == before
    if missing:
        assert 'ram_read_error' in caplog.text
        assert 'ram_below_threshold' not in caplog.text
    else:
        assert 'ram_below_threshold available_mib=3517 threshold_mib=6144' in caplog.text


def test_stop_without_breach(tmp_path):
    path = tmp_path / 'meminfo'
    write_ram(path, 6144 * 1024)
    before = threading.active_count()
    callback = Mock()
    with RamGuard(meminfo_path=path, on_breach=callback) as guard:
        assert guard.interval_seconds == 5
    callback.assert_not_called()
    assert threading.active_count() == before
