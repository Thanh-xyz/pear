"""Synthetic dtype rehearsal through the production PhoBERTRouter loader.

Only fixture construction, recording and presentation live here; input validation
and conversion are exclusively performed by src.routers.phobert.
"""
import builtins
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from src.routers.phobert import PhoBERTRouter


NAMES = ['input_ids', 'attention_mask', 'token_type_ids']
FIXTURE = [
    dict(case='int32', types=['int32'] * 3, order=NAMES, value=2**31-1),
    dict(case='int64', types=['int64'] * 3, order=NAMES, value=2**63-1),
    dict(case='mixed', types=['int32', 'int64', 'int32'], order=NAMES, value=17),
    dict(case='reversed_names', types=['int64', 'int32', 'int32'], order=NAMES[::-1], value=29),
    dict(case='overflow_int32', types=['int32'] * 3, order=NAMES, value=2**31),
    dict(case='overflow_int64', types=['int64'] * 3, order=NAMES, value=2**63),
    dict(case='unsupported_dtype', types=['float', 'int64', 'int64'], order=NAMES, value=17),
]
FIXTURE_HASH = hashlib.sha256(json.dumps(FIXTURE, sort_keys=True).encode()).hexdigest()


def encoded_values(case):
    return {'input_ids': [[0, case['value']]], 'attention_mask': [[1, 1]],
            'token_type_ids': [[0, 1]]}


def _blocked(*args, **kwargs):
    raise AssertionError('Network or real backend forbidden in offline dtype rehearsal')


def run_rehearsal():
    """Return case outcomes and actual session feed ledger, restoring all patches."""
    outcomes, ledger = [], []
    for case in FIXTURE:
        recorded = []
        metadata = dict(zip(NAMES, case['types']))

        class Tokenizer:
            @classmethod
            def from_pretrained(cls, directory, **kwargs):
                assert kwargs == {'local_files_only': True}
                return cls()

            def __call__(self, batch, **kwargs):
                assert batch == ['synthetic tokens']
                assert kwargs == dict(padding=True, truncation=True, max_length=8, return_tensors='np')
                return {name: np.array(values, dtype=np.uint64)
                        for name, values in encoded_values(case).items()}

        class Session:
            def __init__(self, path, *, providers):
                assert providers == ['CPUExecutionProvider']

            def get_inputs(self):
                return [SimpleNamespace(name=n, type=f'tensor({metadata[n]})')
                        for n in case['order']]

            def run(self, outputs, feed):
                assert outputs is None
                recorded.append({n: a.copy() for n, a in feed.items()})
                return [np.zeros((1, 3))]

        ort, transformers = ModuleType('onnxruntime'), ModuleType('transformers')
        ort.InferenceSession = Session
        transformers.AutoTokenizer = Tokenizer
        fake = {'onnxruntime': ort, 'transformers': transformers}
        original_import = builtins.__import__

        def guarded_import(name, *args, **kwargs):
            if name in fake:
                return fake[name]
            if name.split('.')[0] in {'onnxruntime', 'transformers', 'torch', 'huggingface_hub', 'pyvi'}:
                return _blocked()
            return original_import(name, *args, **kwargs)

        with TemporaryDirectory(prefix='ap714-', dir='/tmp/opencode') as directory, ExitStack() as stack:
            # A placeholder is required by the real path resolver, never parsed.
            (Path(directory) / 'model.onnx').write_bytes(b'synthetic, not an ONNX graph')
            stack.enter_context(patch.dict(sys.modules, fake))
            stack.enter_context(patch('builtins.__import__', guarded_import))
            for target in ('socket.socket.connect', 'socket.socket.connect_ex',
                           'socket.create_connection', 'socket.getaddrinfo'):
                stack.enter_context(patch(target, _blocked))
            router = PhoBERTRouter(model_dir=directory, backend='onnx', device='cpu',
                                   word_segment=False, max_length=8)
            try:
                scores = router.predict_proba(['synthetic tokens'])
            except (ValueError, RuntimeError) as error:
                status, reason = 'rejected', str(error)
            else:
                np.testing.assert_array_equal(scores, [[.5, .5, .5]])
                status, reason = 'accepted', 'none'
        outcomes.append(dict(case=case['case'], status=status, session_runs=len(recorded),
                             reason=reason, source='synthetic', review_status='not_reviewed'))
        for run, feed in enumerate(recorded, 1):
            for name, array in feed.items():
                limits = np.iinfo(array.dtype)
                ledger.append(dict(case=case['case'], run=str(run), input=name,
                                   metadata=f'tensor({metadata[name]})', source_dtype='uint64',
                                   feed_dtype=array.dtype.name, values=json.dumps(array.tolist()),
                                   target_min=str(limits.min), target_max=str(limits.max)))
    return pd.DataFrame(outcomes), pd.DataFrame(ledger)


def reconcile(outcomes, ledger):
    """Compare every displayed feed cell to the independent synthetic fixture."""
    expected_outcomes, expected_feeds = [], []
    for i, case in enumerate(FIXTURE):
        valid = i < 4
        expected_outcomes.append((case['case'], 'accepted' if valid else 'rejected', '1' if valid else '0'))
        if not valid:
            continue
        metadata = dict(zip(NAMES, case['types']))
        for name in case['order']:
            dtype = metadata[name]
            # Explicit mathematical bounds avoid deriving expectations from actual feeds.
            bits = 32 if dtype == 'int32' else 64
            expected_feeds.append(dict(case=case['case'], run='1', input=name,
                                       metadata=f'tensor({dtype})', source_dtype='uint64', feed_dtype=dtype,
                                       values=json.dumps(encoded_values(case)[name]),
                                       target_min=str(-(2**(bits-1))), target_max=str(2**(bits-1)-1)))
    assert list(outcomes[['case', 'status', 'session_runs']].astype(str).itertuples(index=False, name=None)) == expected_outcomes
    assert outcomes.source.eq('synthetic').all()
    assert outcomes.review_status.eq('not_reviewed').all()
    assert ledger.astype(str).to_dict('records') == expected_feeds
    rejected = outcomes.set_index('case')
    for case, text in [('overflow_int32', 'outside the int32 range'),
                       ('overflow_int64', 'outside the int64 range'),
                       ('unsupported_dtype', 'unsupported dtype metadata')]:
        assert text in rejected.loc[case, 'reason']
    return True
