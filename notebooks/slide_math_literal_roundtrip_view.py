"""Synthetic literal-text rehearsal using the real offline slide renderer.

No browser, math engine, network, outline, gold, or held-out metrics are used.
HTMLParser performs the one and only character-reference decode.
"""

from collections import Counter
from hashlib import sha256
from html import escape, unescape
from html.parser import HTMLParser

import pandas as pd

from scripts.render_offline_slides import render_blocks


def fixtures():
    """Return fresh synthetic Markdown and independent expected text-node lists."""
    inline = r'$\frac{x_{i+1}^{2}}{\sqrt{a_b}} \leq \alpha$; \(x < y & z > 0\)'
    display = '\\[\n' + r'\sum_{k=0}^{n} a_k = \beta^{2}' + '\n\\]'
    unicode = 'Tiếng Việt: nghiệm αᵢ ≤ βⱼ ≥ γ² ≠ 0; √2 ∈ ℝ; −∞ < τ < ∞'
    entities = 'x &lt; y &amp; z &#x2264; t &amp;lt; u &quot;v&quot;'
    markup = ('<script>alert("synthetic")</script> '
              '<img src="https://invalid.example/math.png" onerror="alert(1)"> '
              '<svg onload="alert(2)"><text>α</text></svg> '
              '<iframe src="https://invalid.example/frame"></iframe>')
    header = r'$x_i < y^2$'
    cell = r'$\frac{a_i}{b^2}$ & α ≤ β; x\|y; `a|b`; &lt;'
    table = f'| {header} | Literal |\n| --- | --- |\n| {cell} | {markup} |'
    fenced = '```latex\n' + display + '\n' + entities + '\n```'
    return [
        {'case': 'inline_latex', 'markdown': inline, 'expected': [('pre', inline)]},
        {'case': 'display_latex', 'markdown': display, 'expected': [('pre', display)]},
        {'case': 'unicode_vi_math', 'markdown': unicode, 'expected': [('pre', unicode)]},
        {'case': 'entity_looking', 'markdown': entities, 'expected': [('pre', entities)]},
        {'case': 'table_cells', 'markdown': table,
         'expected': [('th', header), ('th', 'Literal'), ('td', cell), ('td', markup)]},
        {'case': 'markup_looking', 'markdown': markup, 'expected': [('pre', markup)]},
        {'case': 'fenced_multiline', 'markdown': fenced, 'expected': [('pre', fenced)]},
    ]


class TextNodes(HTMLParser):
    """Collect exact pre/th/td text, not normalized or substring-matched HTML."""

    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.elements = []
        self.nodes = []
        self.active = []
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.elements.append({'tag': tag, 'attrs': dict(attrs)})
        if tag in ('pre', 'th', 'td'):
            self.active.append((tag, []))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_data(self, data):
        for _, chunks in self.active:
            chunks.append(data)

    def handle_endtag(self, tag):
        if self.active and self.active[-1][0] == tag:
            name, chunks = self.active.pop()
            self.nodes.append([name, ''.join(chunks)])


def collect():
    records = []
    for fixture in fixtures():
        source = fixture['markdown']
        rendered = render_blocks(source)
        doc = TextNodes(rendered)
        expected = [list(node) for node in fixture['expected']]
        records.append({
            'case': fixture['case'], 'markdown': source, 'html': rendered,
            'source_sha256': sha256(source.encode('utf-8')).hexdigest(),
            'expected': expected, 'decoded': doc.nodes, 'elements': doc.elements,
            'roundtrip': expected == doc.nodes, 'review_status': 'not_reviewed',
        })
    return records


def negative_controls(records):
    """Mutate copies of decoded text: neither fixture nor renderer is changed."""
    rows = []
    for case, mutation in [('inline_latex', 'drop_backslashes'),
                           ('entity_looking', 'double_decode')]:
        record = next(row for row in records if row['case'] == case)
        # A missing node must be reported by reconciliation, not crash its view.
        original = record['decoded'][0][1] if record['decoded'] else ''
        changed = original.replace('\\', '') if mutation == 'drop_backslashes' else unescape(original)
        rows.append({'case': case, 'mutation': mutation,
                     'expected': record['expected'][0][1], 'mutated': changed,
                     'mismatch_detected': changed != record['expected'][0][1]})
    return rows


def tables(records):
    summaries, comparisons, ledger = [], [], []
    for row in records:
        expected, decoded = row['expected'], row['decoded']
        summaries.append({'case': row['case'], 'expected_nodes': len(expected),
                          'decoded_nodes': len(decoded),
                          'roundtrip': expected == decoded,
                          'source_sha256': row['source_sha256'],
                          'review_status': row['review_status']})
        for index in range(max(len(expected), len(decoded))):
            left = expected[index] if index < len(expected) else None
            right = decoded[index] if index < len(decoded) else None
            comparisons.append({'case': row['case'], 'node_index_0based': index,
                                'expected': repr(left), 'decoded': repr(right),
                                'roundtrip': left == right})
        counts = Counter(element['tag'] for element in row['elements'])
        for tag in sorted(set(counts) | {'script', 'img', 'svg', 'iframe'}):
            ledger.append({'case': row['case'], 'tag': tag,
                           'actual_element_count': counts[tag],
                           'fixture_markup_became_element':
                               tag in {'script', 'img', 'svg', 'iframe'} and counts[tag] > 0})
    return tuple(pd.DataFrame(rows) for rows in
                 (summaries, comparisons, ledger, negative_controls(records)))


def escaped_source(source):
    """Only this escaped wrapper may be displayed; raw renderer HTML is inert data."""
    return '<pre>' + escape(source) + '</pre>'


def frame_html(frame):
    return frame.to_html(index=False, escape=True)
