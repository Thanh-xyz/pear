"""AP569: clean execution under network/model guards and actual output parity."""
import base64
from pathlib import Path

import nbformat
from nbclient import NotebookClient

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/phobert_sigmoid_rank_saturation_offline.ipynb'

GUARD = '''
import importlib.abc
import socket
import sys
def blocked(*args, **kwargs):
    raise AssertionError('AP569 forbids network/model downloads')
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'transformers', 'onnxruntime', 'pyvi', 'requests', 'httpx', 'openai', 'anthropic', 'huggingface_hub'}:
            blocked()
sys.meta_path.insert(0, NoModels())
for name in ('connect', 'connect_ex'):
    setattr(socket.socket, name, blocked)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex', 'gethostbyaddr'):
    setattr(socket, name, blocked)
from src.routers.phobert import PhoBERTRouter
for name in ('_load_local_checkpoint', '_load_pytorch_logits_fn', '_load_onnx_logits_fn'):
    setattr(PhoBERTRouter, name, blocked)
from examples import phobert_sigmoid_rank_saturation_offline as helper
expected = helper.run_diagnostic()
original = helper.run_diagnostic
calls = []
def spy():
    calls.append(1)
    return original()
helper.run_diagnostic = spy
'''

CHECK = '''
assert calls == [1]
assert manifest == expected[0]
pd.testing.assert_frame_equal(fixture, expected[1])
pd.testing.assert_frame_equal(summary, expected[2])
assert provenance['review_status'] == 'not_reviewed'
assert provenance['synthetic_only'] and not provenance['model_inference_measured']
assert provenance['seed'] is None and len(source_sha256) == 64
assert len(fixture) == 24 and fixture.question_id.nunique() == 8
assert len(summary) == 12 and len(pair_trace) == 48
assert score_view().review_status.eq('not_reviewed').all()
assert len(score_view('positive_saturation', 'pro')) == 4
assert score_view('missing').empty
copy = score_view()
copy.loc[0, 'logit'] = -999
pd.testing.assert_frame_equal(fixture, expected[1])
for row in pair_trace.itertuples():
    group = fixture[fixture.scenario.eq(row.scenario) & fixture.tier.eq(row.tier)].set_index('question_id')
    assert group.loc[row.positive_id, 'correctness'] == 1
    assert group.loc[row.negative_id, 'correctness'] == 0
    assert row.positive_score == group.loc[row.positive_id, row.score]
    assert row.negative_score == group.loc[row.negative_id, row.score]
for scenario in ('moderate_control', 'positive_saturation'):
    for tier, auc in [('local', 1.), ('flash', 0.), ('pro', .5)]:
        rows = summary[summary.scenario.eq(scenario) & summary.tier.eq(tier)].set_index('score')
        assert rows.loc['logit', 'auc_pairwise'] == auc
        saturated = scenario == 'positive_saturation'
        assert rows.loc['probability', 'auc_sklearn'] == (.5 if saturated else auc)
        assert rows.loc['probability', 'tied_cross_label'] == (4 if saturated else 0)
        assert rows.loc['probability', 'tied_all_pairs'] == (6 if saturated else 0)
for ax, scenario in zip(axes, ('moderate_control', 'positive_saturation')):
    group = fixture[fixture.scenario.eq(scenario) & fixture.tier.eq('local')]
    np.testing.assert_array_equal(ax.lines[0].get_xdata(), group.logit)
    np.testing.assert_array_equal(ax.lines[0].get_ydata(), group.probability)
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert ax.get_ylim()[0] == 0 and len(ax.texts) == 4
assert all(ax.lines[0].get_ydata() == 1)
'''


def test_clean_kernel_guarded_execution_and_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(GUARD))
    nb.cells.append(nbformat.v4.new_code_cell(CHECK))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                             resources={'metadata': {'path': str(ROOT)}}).execute()
    codes = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    images = [base64.b64decode(o.data['image/png']) for o in outputs
              if 'image/png' in o.get('data', {})]
    assert len(images) == 1 and images[0].startswith(b'\x89PNG\r\n\x1a\n')
    assert sum('text/html' in o.get('data', {}) for o in outputs) == 4
