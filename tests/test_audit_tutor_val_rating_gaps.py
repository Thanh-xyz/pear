"""Offline synthetic sheets only; role strings exercise validation, not real reviews."""
import json

import pytest

from eval.tutor_review_packet import RUBRIC_CRITERIA
from scripts import audit_tutor_val_rating_gaps as cli
from tests.test_import_tutor_val_blind_ratings import panel, returned, run
from tests.test_summarize_tutor_val_agreement import digest, load, prepare


def test_signed_gaps_despite_equal_totals(returned, tmp_path, capsys):
    paths, sheet, _, packet = returned
    args = ['--packet', str(paths['packet']), '--coverage', str(paths['coverage'])]
    for side in ('human', 'judge'):
        for row in sheet:
            # The criteria cancel within every response; modes differ on the same IDs.
            values = (1, 5, 3, 3)
            if side == 'judge':
                values = (5, 1, 3, 3) if row['mode'] == 'full' else (1, 5, 2, 4)
            row.update(scores=dict(zip(RUBRIC_CRITERIA, values)), reviewer_kind=side,
                       reviewer='private-test-only-' + side)
        paths['sheet'].write_text(json.dumps(sheet))
        run(paths, tmp_path / side, side)
        sheet.reverse()
        args.extend(['--' + side, str(tmp_path / side)])
    args.extend(['--output', str(tmp_path / 'summary')])
    capsys.readouterr()
    cli.main(args)
    out = tmp_path / 'summary/rating_gaps.json'
    result = load(out)
    assert json.loads(capsys.readouterr().out) == result['coverage']
    assert result['packet_hash'] == packet['packet_hash']
    assert result['gap'] == 'judge_minus_human'
    assert result['same_family_bias_note']
    hashes = {k: digest(paths[k]) for k in ('packet', 'coverage')}
    for side in ('human', 'judge'):
        for file in ('ratings', 'manifest'):
            hashes[f'{side}_{file}'] = digest(tmp_path / side / (file + '.json'))
    assert result['input_sha256'] == hashes
    for private in ('private-test-only', '"question"', '"response"', '"gold_answer"',
                    '"reviewer"', '"mapping"', '"payload_hash"', sheet[0]['review_id']):
        assert private not in out.read_text()

    for scope, n in [(result['all'], 40), (result['by_mode']['full'], 20),
                     (result['by_mode']['hint'], 20)]:
        assert set(scope['by_criterion']) == set(RUBRIC_CRITERIA)
        for stats in scope['by_criterion'].values():
            assert set(stats['histogram']) == {str(i) for i in range(-4, 5)}
            assert sum(stats['histogram'].values()) == stats['n_pairs'] == n
            assert stats['equal'] + stats['judge_higher'] + stats['judge_lower'] == n
    all_stats = result['all']['by_criterion']
    for c, delta in zip(RUBRIC_CRITERIA, (4, -4, -1, 1)):
        stats = all_stats[c]
        assert stats['histogram'][str(delta)] == stats['equal'] == 20
        assert stats['mae'] == abs(delta) / 2
        assert stats['abs_ge_2'] == (20 if abs(delta) >= 2 else 0)
        assert stats['rates'] == {'equal': .5, 'judge_higher': .5 if delta > 0 else 0,
                                  'judge_lower': .5 if delta < 0 else 0,
                                  'abs_ge_2': stats['abs_ge_2'] / 40}
        mode = 'full' if abs(delta) == 4 else 'hint'
        assert result['by_mode'][mode]['by_criterion'][c]['histogram'][str(delta)] == 20
    with pytest.raises(FileExistsError):
        cli.main(args)


@pytest.mark.parametrize('returned', [('full',)], indirect=True)
def test_missing_mode_and_reversed_variable_scores(returned, tmp_path):
    cli.main(prepare(returned, tmp_path))
    result = load(tmp_path / 'summary/rating_gaps.json')
    assert result['coverage']['missing'] == 20
    assert result['all'] == result['by_mode']['full']
    for stats in result['all']['by_criterion'].values():
        assert stats['equal'] == stats['n_pairs'] == 20
        assert stats['mae'] == 0
    for stats in result['by_mode']['hint']['by_criterion'].values():
        assert sum(stats['histogram'].values()) == stats['n_pairs'] == 0
        assert stats['mae'] is None and all(x is None for x in stats['rates'].values())


def test_two_point_boundary():
    stats = cli._stats([-2, 2, 1, -1, 0])
    assert stats['abs_ge_2'] == 2 and stats['mae'] == 1.2


@pytest.mark.parametrize('case', ['packet', 'coverage', 'same_sheet', 'ratings_sha256',
                                  'rubric_version', 'reviewer_kind', 'payload_hash',
                                  'duplicate', 'bad_score'])
def test_reject_before_writing(returned, tmp_path, case):
    args = prepare(returned, tmp_path)
    manifest_path = tmp_path / 'judge/manifest.json'
    manifest = load(manifest_path)
    if case in ('packet', 'coverage'):
        path = returned[0][case]
        path.write_bytes(path.read_bytes() + b' ')
    elif case == 'same_sheet':
        human = load(tmp_path / 'human/manifest.json')
        manifest['input_sha256']['sheet'] = human['input_sha256']['sheet']
    elif case in ('ratings_sha256', 'rubric_version'):
        manifest[case] = '0' * 64
    else:
        path = tmp_path / 'judge/ratings.json'
        rows = load(path)
        if case == 'duplicate':
            rows[0] = rows[1]
        elif case == 'bad_score':
            rows[0]['scores']['clarity'] = 6
        else:
            rows[0][case] = 'private-invalid'
        path.write_text(json.dumps(rows))
        manifest['ratings_sha256'] = digest(path)
    manifest_path.write_text(json.dumps(manifest))
    with pytest.raises(SystemExit, match=r'^Invalid review evidence; check packet, coverage and both imports\.$'):
        cli._entrypoint(args)
    assert not (tmp_path / 'summary').exists()
