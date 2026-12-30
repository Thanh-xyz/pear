"""AP10302 integration tests exercise the real AP10102 checker and plotting CLI."""
from hashlib import sha256
import json

import matplotlib
matplotlib.use('Agg')
from PIL import Image
import pytest

from scripts import plot_chain_val_panel as plotting
from scripts import summarize_chain_val_panel as checker


@pytest.fixture
def input_files(tmp_path, monkeypatch):
    panel_dir = tmp_path / 'panel'
    panel_dir.mkdir()
    questions = [{'id': f'Q{i:02}', 'split': 'val', 'label': 3 if i < 10 else 2,
                 'question': f'fixture question {i}', 'answer': 'answer'} for i in range(22)]
    question_bytes = ''.join(json.dumps(row) + '\n' for row in questions).encode()
    (panel_dir / 'questions.jsonl').write_bytes(question_bytes)
    manifest = {'split': 'val', 'ids': 22, 'by_label': {'2': 12, '3': 10},
                'output_sha256': {'questions.jsonl': sha256(question_bytes).hexdigest()}}
    manifest_bytes = json.dumps(manifest).encode()
    (panel_dir / 'manifest.json').write_bytes(manifest_bytes)
    monkeypatch.setattr(checker.panel, 'MANIFEST_SHA256', sha256(manifest_bytes).hexdigest())

    records = []
    scope = {q['id']: [q.get(k) for k in ('question', 'label', 'answer', 'gold', 'gold_answer', 'answer_type')]
             for q in questions}
    payload = {'scope_count': 22, 'scope_sha256': checker._digest(scope), 'split': 'val',
               'configs': list(checker.CONFIGS)}
    bound_manifest = {'schema_version': 1, 'payload': payload, 'fingerprint': checker._digest(payload)}
    fp = bound_manifest['fingerprint']
    specs = {
        'C0': (22, 22, 0.10, 1),       # eligible, all verify_loops=1
        'C1': (22, 1, 0.20, 0),        # full cost but only one graded result
        'C2': (11, 11, None, 2),       # incomplete coverage and cost
        'C2-mix': (22, 0, 0.40, None)  # cost complete but no grade or verify telemetry
    }
    checkpoints = []
    for config in checker.CONFIGS:
        count, graded, cost, loops = specs[config]
        path = tmp_path / f'{config}.jsonl'
        shard = []
        for i, question in enumerate(questions[:count]):
            is_graded = i < graded
            shard.append({'id': question['id'], 'split': 'val', 'label': question['label'],
                          'config': config, 'manifest_sha256': fp, 'final_text': 'synthetic answer',
                          'correct': bool(i % 2) if is_graded else None,
                          'cost_usd': cost, 'latency_s': 0.5,
                          'verify_loops': loops})
        path.write_text(''.join(json.dumps(row) + '\n' for row in shard), encoding='utf-8')
        checkpoints.append(path)
    sidecar = checkpoints[0].with_name(checkpoints[0].name + '.manifest.json')
    sidecar.write_text(json.dumps(bound_manifest), encoding='utf-8')
    return panel_dir, checkpoints


def test_cli_uses_ap10102_and_emits_verified_artifacts(input_files, tmp_path):
    panel_dir, checkpoints = input_files
    out = tmp_path / 'output'
    args = ['--panel', str(panel_dir), '--output-dir', str(out), '--simulated']
    for checkpoint in checkpoints:
        args.extend(['--checkpoint', str(checkpoint)])
    assert plotting.main(args) == 0

    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['simulated'] is True
    assert manifest['expected_per_config'] == 22
    assert len(manifest['checkpoints']) == 4
    assert all(item['status'] == 'present' and item['sha256'] for item in manifest['checkpoints'])
    assert manifest['checkpoints'][0]['sidecar_sha256'] == sha256(
        checkpoints[0].with_name(checkpoints[0].name + '.manifest.json').read_bytes()).hexdigest()
    assert manifest['plot']['accuracy_vs_cost']['plotted_configs'] == ['C0']
    assert manifest['plot']['accuracy_vs_cost']['skipped_configs'] == ['C1', 'C2', 'C2-mix']
    assert 'insufficient grades (1/22)' in manifest['plot']['accuracy_vs_cost']['excluded_reasons']['C1']
    assert manifest['plot']['verify_rounds_histogram']['configs'] == list(checker.CONFIGS)
    assert manifest['plot']['verify_rounds_histogram']['total_samples'] == 55
    assert manifest['verify_denominator'] == 'known verify_loops observations; missing = 22 - known'
    eligibility = json.loads((out / 'plot_eligibility.json').read_text())
    assert [(r['config'], r['verify_known'], r['verify_missing']) for r in eligibility] == [
        ('C0', 22, 0), ('C1', 22, 0), ('C2', 11, 11), ('C2-mix', 0, 22)]

    required = {'accuracy_vs_cost.png', 'verify_rounds_histogram.png', 'panel_data.csv',
                'plot_eligibility.json', 'manifest.json'}
    assert required == {p.name for p in out.iterdir()}
    for name in ('accuracy_vs_cost.png', 'verify_rounds_histogram.png'):
        image = Image.open(out / name)
        image.verify()
        assert (out / name).read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    for name, record in manifest['artifacts'].items():
        assert sha256((out / name).read_bytes()).hexdigest() == record['sha256']


def test_accuracy_uses_correct_over_graded_and_rejects_partial_grading(input_files, tmp_path):
    panel_dir, checkpoints = input_files
    result = checker.summarize(checkpoints, directory=panel_dir, simulated=True)
    c0 = result['rows'][0]
    assert c0['accuracy'] == c0['correct'] / c0['graded']
    assert c0['accuracy'] == 11 / 22
    assert result['rows'][1]['panel_mean_cost_usd'] == pytest.approx(0.20)
    assert result['rows'][1]['graded'] == 1
    out = tmp_path / 'partial-grade-output'
    plotting.render(result, out)
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['plot']['accuracy_vs_cost']['plotted_configs'] == ['C0']
    assert 'insufficient grades (1/22)' in manifest['plot']['accuracy_vs_cost']['excluded_reasons']['C1']


def test_rejects_non_new_output_directory(input_files, tmp_path):
    panel_dir, checkpoints = input_files
    summary = checker.summarize(checkpoints, directory=panel_dir, simulated=True)
    output = tmp_path / 'existing'
    output.mkdir()
    with pytest.raises(FileExistsError):
        plotting.render(summary, output)
