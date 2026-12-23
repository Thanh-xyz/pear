"""Fresh-interpreter import smoke tests; no UI, lifespan or inference is run."""
from pathlib import Path
import os
import subprocess
import sys
import textwrap

import pytest


ROOT = Path(__file__).resolve().parents[1]
TIMEOUT_S = 30

# Run with -I (ignore ambient Python paths/site customizations from the user)
# and -B (do not create bytecode). Install guards BEFORE importing any target.
CHILD = textwrap.dedent(r"""
    import builtins
    import importlib
    import importlib.abc
    import os
    from pathlib import Path
    import socket
    import sys

    root, scenario = sys.argv[1:]
    sys.path.insert(0, root)
    blocked = {'torch', 'transformers', 'onnxruntime', 'gradio'}
    attempts = []

    def forbidden(kind, detail):
        message = 'OFFLINE_BOUNDARY: ' + kind + ': ' + str(detail)
        attempts.append(message)
        raise AssertionError(message)

    def check_import(name):
        if any(name == item or name.startswith(item + '.') for item in blocked):
            forbidden('import', name)

    assert not any(name.split('.')[0] in blocked for name in sys.modules)
    original_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        check_import(name)
        return original_import(name, *args, **kwargs)

    class ImportBlocker(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            check_import(fullname)
            return None

    builtins.__import__ = guarded_import
    sys.meta_path.insert(0, ImportBlocker())
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def audit(event, args):
        if event in {'socket.connect', 'socket.bind', 'socket.getaddrinfo',
                     'socket.sendto', 'socket.sendmsg', 'subprocess.Popen',
                     'os.system', 'sqlite3.connect', 'os.mkdir', 'os.remove',
                     'os.rename', 'os.rmdir', 'os.link', 'os.symlink',
                     'os.truncate'}:
            forbidden(event, args[0] if args else '')
        if event == 'open':
            path, mode, flags = args
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (
                isinstance(flags, int) and flags & write_flags
            ):
                forbidden('file write', path)

    sys.addaudithook(audit)
    if scenario == 'create_app':
        # Package __init__ may re-export lightweight classes. Guard actual
        # construction, including the module-level app created during import.
        backend_modules = {'proxy.pipeline', 'proxy.store', 'src.llm_client',
                           'src.routers.phobert', 'src.cache'}

        def guard_constructor(frame, event, arg):
            if (event == 'call' and frame.f_code.co_name == '__init__'
                    and frame.f_globals.get('__name__') in backend_modules):
                forbidden('backend constructor', frame.f_globals['__name__'])

        sys.setprofile(guard_constructor)
    before = sorted(str(p) for p in Path.cwd().rglob('*'))
    if scenario.startswith('import:'):
        importlib.import_module(scenario.partition(':')[2])
    elif scenario == 'create_app':
        module = importlib.import_module('proxy.app')
        app = module.create_app()
        assert callable(app)
    elif scenario.startswith('negative_import:'):
        # Exercise both import machinery entry points, independently of install.
        name = scenario.partition(':')[2]
        if name == 'torch':
            __import__(name)
        else:
            importlib.import_module(name)
    elif scenario == 'negative_connect':
        with socket.socket() as sock:
            sock.connect(('127.0.0.1', 9))
    elif scenario == 'negative_server':
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
    elif scenario == 'negative_write':
        Path('forbidden.db').write_text('must not be written')
    elif scenario == 'negative_db':
        import sqlite3
        sqlite3.connect('forbidden.db')
    elif scenario == 'negative_constructor':
        # Same profiling guard as create_app, without invoking a real backend.
        def reject_constructor(frame, event, arg):
            if event == 'call' and frame.f_code.co_name == '__init__':
                forbidden('backend constructor', 'negative control')
        sys.setprofile(reject_constructor)
        class SyntheticBackend:
            def __init__(self):
                pass
        SyntheticBackend()
    else:
        raise AssertionError('Unknown scenario: ' + scenario)
    assert not attempts, 'Caught forbidden side effects: ' + repr(attempts)
    assert before == sorted(str(p) for p in Path.cwd().rglob('*'))
    assert not any(name.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'gradio'}
                   for name in sys.modules)
    print('OFFLINE_BOUNDARY_OK: ' + scenario)
""")


def run_child(tmp_path, scenario):
    try:
        result = subprocess.run(
            [sys.executable, '-I', '-B', '-c', CHILD, str(ROOT), scenario],
            cwd=tmp_path,
            # No inherited provider credentials, PYTHONPATH, or model cache HOME.
            env={'PATH': os.defpath, 'HOME': str(tmp_path),
                 'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1'},
            text=True, capture_output=True, timeout=TIMEOUT_S, check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail(f'Fresh interpreter timed out after {TIMEOUT_S}s: {scenario}')
    assert list(tmp_path.iterdir()) == [], 'Child created an artifact in its working directory'
    return result


@pytest.mark.parametrize('module', [
    'proxy.app', 'proxy.pipeline', 'demo.app', 'src.routers.phobert',
])
def test_import_in_fresh_offline_interpreter(tmp_path, module):
    scenario = 'import:' + module
    result = run_child(tmp_path, scenario)
    assert result.returncode == 0, f'{scenario}\n{result.stdout}\n{result.stderr}'
    assert f'OFFLINE_BOUNDARY_OK: {scenario}' in result.stdout


def test_unused_create_app_has_no_backend_store_or_artifacts(tmp_path):
    result = run_child(tmp_path, 'create_app')
    assert result.returncode == 0, f'create_app\n{result.stdout}\n{result.stderr}'
    assert 'OFFLINE_BOUNDARY_OK: create_app' in result.stdout


@pytest.mark.parametrize('scenario,marker', [
    *[('negative_import:' + name, 'import: ' + name)
      for name in ('torch', 'transformers', 'onnxruntime', 'gradio')],
    ('negative_connect', 'socket.connect'),
    ('negative_server', 'socket.bind'),
    ('negative_write', 'file write'),
    ('negative_db', 'sqlite3.connect'),
    ('negative_constructor', 'backend constructor'),
])
def test_negative_control_is_a_visible_child_failure(tmp_path, scenario, marker):
    result = run_child(tmp_path, scenario)
    assert result.returncode != 0, f'Guard failed to reject {scenario}'
    assert 'OFFLINE_BOUNDARY: ' + marker in result.stderr, result.stderr
    assert 'OFFLINE_BOUNDARY_OK:' not in result.stdout
