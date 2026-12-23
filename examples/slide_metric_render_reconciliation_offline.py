"""Synthetic CSV -> manifest -> rendered DOM binding, never data certification.

Use ``write_fixture(tmp_path)`` then ``run_harness(tmp_path, targets)``. All
fixtures belong in a caller-owned temporary directory. No production outline,
HTML, report/results, model, network, Markdown parser or rounding is used here.
Targets are a separate harness contract; the production manifest is unchanged.
An unbound claim or held-out placeholder is unresolved/WARN, not a fabricated 0.
"""

from dataclasses import dataclass, field
from html.parser import HTMLParser
import json
from pathlib import Path
import re

from scripts.check_slide_metric_provenance import validate_manifest
from scripts.render_offline_slides import render_outline


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    def text(self):
        return ''.join(c.text() if isinstance(c, Node) else c for c in self.children)

    def descendants(self, tag=None, css_class=None):
        for child in self.children:
            if isinstance(child, Node):
                if ((tag is None or child.tag == tag) and
                        (css_class is None or css_class in
                         child.attrs.get('class', '').split())):
                    yield child
                yield from child.descendants(tag, css_class)


class DOM(HTMLParser):
    """Parse actual rendered HTML, not a text search of the document."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.root = Node('document')
        self.stack = [self.root]
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
                       'link', 'meta', 'param', 'source', 'track', 'wbr'}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


@dataclass(frozen=True)
class Target:
    """Exact table/row/cell identity inside the claim's slide-content only."""

    metric_label: str
    scope_label: str
    headers: tuple = ('Metric', 'Scope', 'Value', 'Unit')


def reconcile(provenance, html, targets):
    """Bind validated claims to unique table cells; never certify source quality.

    Equality is exact after trimming outer cell whitespace. Units must occupy
    their own cell in the same row. Caption, notes, unrelated cells/slides and
    duplicate candidate rows cannot satisfy a binding. Unknown target coverage
    is WARN; an explicitly targeted but missing/wrong/ambiguous cell is FAIL.
    """
    result = {'status': 'WARN', 'official_verification': 'not_performed',
              'evidence_kind': 'synthetic',
              'scope': 'value_binding_only_not_data_quality',
              'provenance': provenance, 'checks': [], 'unresolved': [],
              'findings': []}
    dom = DOM(html).root
    slides = list(dom.descendants('section', 'slide'))
    expected_ids = [f'slide-{i}' for i in range(1, 17)]
    if [s.attrs.get('id') for s in slides] != expected_ids:
        result['findings'].append('expected_16_unique_ordered_slides')
    for slide_id in provenance['uncovered_slide_ids']:
        result['unresolved'].append({'slide_id': slide_id, 'reason': 'uncovered_slide'})
    for slide in slides:
        for content in slide.descendants(css_class='slide-content'):
            for token in sorted(set(re.findall(r'\[PENDING_(?:VAL|TEST)_RESULT\]',
                                               content.text()))):
                result['unresolved'].append({'slide_id': slide.attrs.get('id'),
                                             'reason': 'placeholder', 'token': token})
    claim_ids = {c.get('claim_id') for c in provenance['checks']}
    for extra in sorted(set(targets) - claim_ids):
        result['unresolved'].append({'claim_id': extra, 'reason': 'target_without_claim'})
    for claim in provenance['checks']:
        check = {'claim_id': claim.get('claim_id'), 'slide_id': claim.get('slide_id'),
                 'status': 'FAIL'}
        result['checks'].append(check)
        if claim['status'] != 'PASS':
            check['reason'] = 'invalid_provenance'
            continue
        if claim['evidence_kind'] != 'synthetic':
            check['reason'] = 'synthetic_only_harness'
            continue
        target = targets.get(claim['claim_id'])
        if target is None:
            check.update(status='WARN', reason='unbound_claim')
            result['unresolved'].append(dict(check))
            continue
        match = re.fullmatch(r'S(0[1-9]|1[0-6])', claim['slide_id'])
        sections = [s for s in slides if match and
                    s.attrs.get('id') == f'slide-{int(match[1])}']
        contents = [c for s in sections for c in
                    s.descendants(css_class='slide-content')]
        candidates = []
        if len(sections) == len(contents) == 1:
            for table in contents[0].descendants('table'):
                headers = tuple(c.text().strip() for c in table.descendants('th'))
                if headers != target.headers:
                    continue
                for row in table.descendants('tr'):
                    cells = [c.text().strip() for c in row.children
                             if isinstance(c, Node) and c.tag == 'td']
                    if len(cells) == 4 and cells[:2] == [target.metric_label,
                                                                       target.scope_label]:
                        candidates.append(cells)
        check['candidate_count'] = len(candidates)
        if len(candidates) != 1:
            check['reason'] = 'missing_or_ambiguous_metric_cell'
        else:
            cells = candidates[0]
            check.update(observed_display=cells[2], observed_unit=cells[3])
            if cells[2] != claim['display_value']:
                check['reason'] = 'rendered_value_mismatch'
            elif cells[3] != claim['unit']:
                check['reason'] = 'rendered_unit_mismatch'
            else:
                check['status'] = 'PASS'
    failed = (provenance['status'] == 'FAIL' or result['findings'] or
              any(c['status'] == 'FAIL' for c in result['checks']))
    result['status'] = 'FAIL' if failed else 'WARN' if result['unresolved'] else 'PASS'
    return result


def run_harness(root, targets, *, rendered_html=None):
    """Read only local fixture inputs; injected HTML permits renderer fault tests."""
    root = Path(root)
    provenance = validate_manifest(root, 'manifest.json')
    html = (render_outline((root / 'outline.md').read_text(encoding='utf-8'))
            if rendered_html is None else rendered_html)
    return reconcile(provenance, html, targets)


def write_fixture(root):
    """Create exclusively new synthetic files in an existing private tmp_path."""
    root = Path(root)
    definitions = [
        ('accuracy', 'fraction', '0.925', '0.92', 'half_even', 2),
        ('latency_ms', 'ms', '12.345', '12.35', 'half_up', 2),
        ('cost', 'USD/request', '0.00125', '0.0012', 'half_even', 4),
    ]
    claims, targets, slides = [], {}, []
    csv = ['run_id,model,accuracy,latency_ms,cost,unit,evidence_kind']
    for i, (metric, unit, raw, display, mode, decimals) in enumerate(definitions, 1):
        model = f'toy-{metric}'
        values = ['fixture-01', model, '', '', '', unit, 'synthetic']
        values[i + 1] = raw
        csv.append(','.join(values))
        claim_id = f'synthetic-{metric}'
        claims.append(dict(claim_id=claim_id, slide_id=f'S{i:02}', metric=metric,
                           source='synthetic.csv', row={'run_id': 'fixture-01',
                                                        'model': model},
                           unit=unit, display_value=display,
                           rounding={'mode': mode, 'decimals': decimals},
                           evidence_kind='synthetic'))
        targets[claim_id] = Target(metric, f'train-fixture n=8 {model}')
    for number in range(1, 17):
        content = 'Synthetic preparation only; no measured claim.'
        if number <= 3:
            claim = claims[number - 1]
            target = targets[claim['claim_id']]
            content = ('| Metric | Scope | Value | Unit |\n|---|---|---|---|\n'
                       f'| {target.metric_label} | {target.scope_label} | '
                       f'{claim["display_value"]} | {claim["unit"]} |')
        if number == 12:
            content += '\n[PENDING_VAL_RESULT] [PENDING_TEST_RESULT]'
        slides.append(f'### Slide {number} — Synthetic {number}\n\n'
                      f'**Nội dung trên slide**\n{content}\n\n'
                      '**Trực quan/Biểu đồ**\nSynthetic caption, not evidence.\n\n'
                      '**Ghi chú người nói (Speaker Notes)**\n'
                      'Decoys: 0.92 fraction; 12.35 ms; 0.0012 USD/request.\n')
    files = {'synthetic.csv': '\n'.join(csv) + '\n',
             'manifest.json': json.dumps({'version': 1,
                                          'slide_ids': [f'S{i:02}' for i in range(1, 17)],
                                          'claims': claims}, indent=2),
             'outline.md': '# Synthetic offline evidence only\n\n' + '\n'.join(slides)}
    for name, text in files.items():
        with (root / name).open('x', encoding='utf-8') as stream:
            stream.write(text)
    return targets
