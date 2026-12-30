"""Synthetic AP10101 integration tests only. No external reviews or judge calls."""
from hashlib import sha256
import json

import pytest

from eval.tutor_blind_review import build_blind_review
from eval.tutor_review_packet import RUBRIC_CRITERIA, compute_packet_agreement
from scripts import summarize_tutor_val_agreement as cli
from tests.test_import_tutor_val_blind_ratings import panel, returned, run


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def prepare(returned, tmp_path, *, constant=False, fixture_side=None, change_hint=False):
    paths, _, mapping, packet = returned
    args = ['--packet', str(paths['packet']), '--coverage', str(paths['coverage'])]
    for side in ('human', 'judge'):
        # Fresh mock sheet, never promote the fixture rows from AP10101.
        sheet, _ = build_blind_review(packet, seed=mapping['seed'])
        kind = 'fixture' if side == fixture_side else side
        for i, row in enumerate(sheet):
            value = 3 if constant else 1 + i % 5
            if change_hint and side == 'judge' and row['mode'] == 'hint':
                value = 1 + value % 5
            row.update(reviewer_kind=kind, reviewer='synthetic-test-only-' + kind,
                       review_status='reviewed', scores=dict.fromkeys(RUBRIC_CRITERIA, value))
        if side == 'judge':
            sheet.reverse()
        paths['sheet'].write_text(json.dumps(sheet))
        run(paths, tmp_path / side, kind)
        args.extend(['--' + side, str(tmp_path / side)])
    return args + ['--output', str(tmp_path / 'summary')]


def test_agreement_reordered_and_sealed(returned, tmp_path, capsys):
    args = prepare(returned, tmp_path)
    paths, _, _, packet = returned
    capsys.readouterr()
    cli.main(args)
    out = tmp_path / 'summary/agreement.json'
    result = load(out)
    assert json.loads(capsys.readouterr().out) == result['coverage']
    assert 'synthetic-test-only' not in out.read_text()
    assert result['packet_hash'] == packet['packet_hash']
    hashes = {key: digest(paths[key]) for key in ('packet', 'coverage')}
    for side in ('human', 'judge'):
        for name in ('ratings', 'manifest'):
            hashes[f'{side}_{name}'] = digest(tmp_path / side / (name + '.json'))
    assert result['input_sha256'] == hashes
    assert result['all'] == compute_packet_agreement(
        packet, load(tmp_path / 'human/ratings.json'), load(tmp_path / 'judge/ratings.json'),
        config='C3')
    assert result['same_family_bias_note'] == result['all']['same_family_bias_note']
    for group, n in [(result['all'], 40), (result['by_mode']['full'], 20),
                     (result['by_mode']['hint'], 20)]:
        assert group['n_samples'] == n
        assert set(group['by_criterion']) == set(RUBRIC_CRITERIA)
        for stats in group['by_criterion'].values():
            assert stats['n_pairs'] == n
            assert stats['exact_agreement'] == 1
            assert stats['pearson'] == pytest.approx(1)
    before = digest(out)
    with pytest.raises(FileExistsError):
        cli.main(args)
    assert digest(out) == before


def test_mode_tables_are_independent(returned, tmp_path):
    cli.main(prepare(returned, tmp_path, change_hint=True))
    result = load(tmp_path / 'summary/agreement.json')
    for group, fraction in [(result['all'], 0.5), (result['by_mode']['full'], 1),
                            (result['by_mode']['hint'], 0)]:
        for stats in group['by_criterion'].values():
            assert stats['exact_agreement'] == fraction


@pytest.mark.parametrize('returned', [('hint',)], indirect=True)
def test_constant_scores_and_missing_mode(returned, tmp_path):
    cli.main(prepare(returned, tmp_path, constant=True))
    result = load(tmp_path / 'summary/agreement.json')
    coverage = result['coverage']
    assert (coverage['expected_ids'], coverage['expected_invocations']) == (20, 40)
    assert coverage['eligible_by_mode'] == {'hint': 20, 'full': 0}
    assert coverage['missing'] == coverage['eligible'] == 20
    assert coverage['paired_ids'] == 0
    assert result['all']['n_samples'] == 20
    for mode, n in [('hint', 20), ('full', 0)]:
        for stats in result['by_mode'][mode]['by_criterion'].values():
            assert stats['n_pairs'] == n
            assert stats['pearson'] is stats['spearman'] is None
            assert stats['exact_agreement'] == (1 if n else None)


@pytest.mark.parametrize('side', ['human', 'judge'])
def test_fixture_not_a_reviewer(returned, tmp_path, side):
    args = prepare(returned, tmp_path, fixture_side=side)
    with pytest.raises(ValueError, match='manifest'):
        cli.main(args)
    assert not (tmp_path / 'summary').exists()


@pytest.mark.parametrize('name', ['packet', 'coverage'])
def test_invalid_seal_even_if_file_hashes_match(returned, tmp_path, name):
    args = prepare(returned, tmp_path)
    path = returned[0][name]
    obj = load(path)
    if name == 'packet':
        obj['items'][0]['payload']['response'] = 'changed'
    else:
        obj['packet_hash'] = '0' * 64
    path.write_text(json.dumps(obj))
    for side in ('human', 'judge'):
        manifest_path = tmp_path / side / 'manifest.json'
        manifest = load(manifest_path)
        manifest['input_sha256'][name] = digest(path)
        manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        cli.main(args)
    assert not (tmp_path / 'summary').exists()


@pytest.mark.parametrize('case', ['packet', 'coverage', 'packet_hash', 'ratings_sha256',
                                  'config', 'split', 'rubric_version', 'by_mode', 'n_ratings',
                                  'by_reviewer_kind', 'mapping', 'sheet', 'reference_mapping'])
def test_reject_bad_provenance(returned, tmp_path, case):
    args = prepare(returned, tmp_path)
    path = tmp_path / 'human/manifest.json'
    manifest = load(path)
    if case in ('packet', 'coverage'):
        # Valid JSON and semantic seal, but different bytes than both imports.
        original = returned[0][case]
        original.write_bytes(original.read_bytes() + b' ')
    elif case in manifest['input_sha256']:
        manifest['input_sha256'][case] = 'bad'
    else:
        manifest[case] = '0' * 64
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        cli.main(args)
    assert not (tmp_path / 'summary').exists()


@pytest.mark.parametrize('case', ['duplicate', 'missing', 'payload_hash', 'id', 'mode', 'config',
                                  'review_status', 'reviewer_kind', 'scores', 'bad_score'])
def test_reject_invalid_rows_even_with_updated_digest(returned, tmp_path, case):
    args = prepare(returned, tmp_path)
    path = tmp_path / 'judge/ratings.json'
    rows = load(path)
    if case == 'duplicate':
        rows[-1] = rows[0]
    elif case == 'missing':
        rows.pop()
    elif case == 'scores':
        rows[0]['scores'].popitem()
    elif case == 'bad_score':
        rows[0]['scores'][next(iter(RUBRIC_CRITERIA))] = 6
    else:
        rows[0][case] = 'fixture' if case == 'reviewer_kind' else 'changed'
    path.write_text(json.dumps(rows))
    manifest_path = path.with_name('manifest.json')
    manifest = load(manifest_path)
    manifest['ratings_sha256'] = digest(path)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        cli.main(args)
    assert not (tmp_path / 'summary').exists()
