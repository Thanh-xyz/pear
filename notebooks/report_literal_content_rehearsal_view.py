"""Synthetic-only report rehearsal, sharing the existing renderer safety oracle.

No browser, network client, user report or model trace is opened. The test
oracle is deliberately imported rather than duplicating its safety rules.
"""
from hashlib import sha256
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

import pandas as pd

from scripts.render_offline_report import main as render_main


ROOT = Path(__file__).resolve().parents[1]
ORACLE = runpy.run_path(str(ROOT / 'tests/test_offline_report_content_safety.py'))
SafetyTree = ORACLE['SafetyTree']
CONTEXTS = ORACLE['CONTEXTS']
PAYLOADS = ORACLE['PAYLOADS'] + (
    r'Toán Việt: \(0 < x > -1\) & $P(A\|B) = \|x\|$; giữ dấu và pipe',
)
SEED = 707  # Fixed fixture enumeration; no random sampling.


def fixture_hash():
    fixture = {'seed': SEED, 'contexts': CONTEXTS, 'payloads': PAYLOADS}
    return sha256(json.dumps(fixture, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def rehearse():
    """Render temporary synthetic files through the real CLI; return parsed evidence.

    HTMLParser character data is a static textContent approximation, not a live
    browser DOM. Documents are returned for regression only, never displayed.
    """
    rows, documents = [], []
    expected_tag = dict(zip(CONTEXTS, ('h1', 'div', 'th', 'td', 'code', 'img')))
    with TemporaryDirectory(prefix='ap707-') as directory:
        root = Path(directory)
        (root / 'local.png').write_bytes(ORACLE['PNG'])
        for payload_id, payload in enumerate(PAYLOADS):
            for context in CONTEXTS:
                case_id = f'p{payload_id:02d}-{context}'
                source = root / f'{case_id}.md'
                source.write_text(ORACLE['markdown_context'](context, payload), encoding='utf-8')
                before = source.read_bytes()
                output = root / f'{case_id}.html'
                assert render_main(['--input', str(source), '--output', str(output),
                                    '--asset-root', str(root)]) == 0
                document = output.read_text(encoding='utf-8')
                tree = SafetyTree(document)
                tree.assert_inert()
                text = ''.join(tree.main_text)
                tags = [tag for tag, _ in tree.tags]
                assert expected_tag[context] in tags
                assert payload in text, case_id
                images = [dict(attrs) for tag, attrs in tree.tags if tag == 'img']
                if context == 'alt':
                    assert len(images) == 1 and images[0]['alt'] == payload
                else:
                    assert not images
                assert source.read_bytes() == before
                assert (root / 'local.png').read_bytes() == ORACLE['PNG']
                rows.append({'case_id': case_id, 'context': context,
                             'payload_original': payload, 'dom_text_observed': text,
                             'content_tag': expected_tag[context],
                             'inert_tags_attributes': True, 'literal_preserved': True,
                             'review_status': 'not_reviewed'})
                documents.append(document)
    frame = pd.DataFrame(rows)
    summary = frame.groupby('context', sort=False).agg(
        cases=('case_id', 'size'), inert=('inert_tags_attributes', 'sum'),
        preserved=('literal_preserved', 'sum')).reset_index()
    metadata = {'seed': SEED, 'fixture_sha256': fixture_hash(), 'cases': len(frame),
                'payloads': len(PAYLOADS), 'contexts': len(CONTEXTS),
                'renderer_sha256': sha256((ROOT / 'scripts/render_offline_report.py').read_bytes()).hexdigest(),
                'oracle_sha256': sha256((ROOT / 'tests/test_offline_report_content_safety.py').read_bytes()).hexdigest()}
    return frame, summary, metadata, documents


def safe_table(frame):
    """Never send raw report HTML or unescaped payloads to notebook rich output."""
    return frame.to_html(index=False, escape=True, max_rows=None, max_cols=None,
                         border=1, render_links=False)
