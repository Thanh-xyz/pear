"""Two real clean kernels per notebook; exact, unrounded semantic comparison."""
import copy
import hashlib

import nbformat
import pytest

from examples.notebook_semantic_repro_offline import (
    ROOT, NOTEBOOKS, assert_no_errors, assert_semantically_equal, execute_semantics,
)


@pytest.fixture(scope='module', params=NOTEBOOKS)
def repeated(request, tmp_path_factory):
    source = ROOT / 'notebooks' / request.param
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    parent = tmp_path_factory.mktemp('ap248')
    first = execute_semantics(request.param, parent / 'first')
    second = execute_semantics(request.param, parent / 'second')
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    return request.param, first, second


def test_two_clean_kernels_match(repeated):
    name, first, second = repeated
    assert_semantically_equal(first, second)
    if name == NOTEBOOKS[0]:
        assert len(first['fixture']['rows']) == 144
        assert len(first['tables']['strata_table']['data']) == 6
        assert len(first['reliability']) == 9
        assert first['reliability']['pro/source_B']['ece'] is None
    else:
        assert first['result']['n_paired'] == 5
        assert len(first['metric_rows']) == 3


def test_metric_mutation_is_detected(repeated):
    name, first, second = repeated
    changed = copy.deepcopy(second)
    if name == NOTEBOOKS[0]:
        changed['reliability']['local/aggregate']['brier'] += 1e-12
    else:
        changed['result']['metrics']['cost_usd']['mean_delta'] += 1e-12
    with pytest.raises(AssertionError, match='semantic results differ'):
        assert_semantically_equal(first, changed)


def test_runtime_metadata_and_png_are_not_metrics():
    def runtime(count, timestamp, png):
        nb = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell('pass')])
        nb.cells[0].execution_count = count
        nb.metadata['runtime_timestamp'] = timestamp
        nb.cells[0].outputs = [nbformat.v4.new_output(
            'display_data', data={'image/png': png})]
        return nb
    first = runtime(1, '2026-01-01', 'YWJj')
    second = runtime(7, '2026-12-23', 'ZGVm')
    assert first != second
    assert_no_errors(first)
    assert_no_errors(second)
    # Neither runtime notebook metadata nor MIME image bytes enter the payload.
    assert_semantically_equal({'metric': .12345678901234567},
                              {'metric': .12345678901234567})
    second.cells[0].outputs.append(nbformat.v4.new_output(
        'error', ename='ValueError', evalue='offline failure', traceback=[]))
    with pytest.raises(AssertionError, match='error output'):
        assert_no_errors(second)
