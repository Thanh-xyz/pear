import json
import runpy
import socket
import sys

import pytest

from scripts import plan_chain_val_calls as planner


def test_offline_cli(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail('network access')

    monkeypatch.setattr(socket, 'socket', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setitem(sys.modules, 'src.llm_client', None)
    monkeypatch.setattr(sys, 'argv', [planner.__file__])
    runpy.run_path(planner.__file__, run_name='__main__')
    result = json.loads(capsys.readouterr().out)
    assert result['panel']['questions'] == 22
    assert result['panel']['by_label'] == {'2': 12, '3': 10}
    assert result['panel']['questions_sha256'] == '9f03fbdc6580b4cec5017c90b84941ae2a666b1dc9dd1587f012d7ea5f53d4b4'
    assert result['transport_retries_included'] is False
    assert result['transport_attempts'] is None
    for name, repeated, chain_calls, total, pro, flash in [
        ('verify_first_pass', 22, 66, 176, 132, 44),
        ('all_verify_retries', 66, 154, 352, 264, 88),
    ]:
        case = result['scenarios'][name]
        assert case['logical_calls'] == total
        assert case['by_tier'] == {'pro': pro, 'flash': flash}
        assert case['tokens'] is None and case['cost_usd'] is None
        configs = case['configs']
        assert {k: v['logical_calls'] for k, v in configs.items()} == {
            'C0': 22, 'C1': 22, 'C2': chain_calls, 'C2-mix': chain_calls}
        for config in ('C2', 'C2-mix'):
            assert configs[config]['by_step'] == {'analyze': 22, 'solve': repeated, 'verify': repeated}
        assert configs['C2']['by_tier'] == {'pro': chain_calls}
        assert configs['C2-mix']['by_tier'] == {'pro': repeated, 'flash': flash}
        assert configs['C2-mix']['step_tiers'] == {'analyze': 'flash', 'solve': 'pro', 'verify': 'flash'}


def test_zero_retries():
    cases = planner.plan(0)['scenarios']
    assert cases['verify_first_pass'] == cases['all_verify_retries']
    assert cases['all_verify_retries']['logical_calls'] == 176


@pytest.mark.parametrize('bad', [-1, 1.5, True, False, '2', None])
def test_invalid_retry(bad):
    with pytest.raises(ValueError, match='nonnegative'):
        planner.plan(bad)


@pytest.mark.parametrize('filename', ['manifest.json', 'questions.jsonl'])
def test_hash_mismatch(tmp_path, filename):
    for name in ('manifest.json', 'questions.jsonl'):
        raw = (planner.PACKET / name).read_bytes()
        (tmp_path / name).write_bytes(raw + (b' ' if name == filename else b''))
    with pytest.raises(ValueError, match=filename + ' SHA-256'):
        planner.plan(directory=tmp_path)


@pytest.mark.parametrize('change', [{'id': 'a'}, {'split': 'train'}, {'label': 1},
                                    {'label': 2.0}, {'label': '3'}, {'id': None}])
def test_invalid_row(change):
    first = {'id': 'a', 'split': 'val', 'label': 2}
    with pytest.raises(ValueError):
        planner.validate_rows([first, {**first, 'id': 'b', **change}])
