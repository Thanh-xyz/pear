import hashlib
import json

import pytest

from scripts import export_val_diagnostics_report as report


ROWS = {'paired.csv': 15, 'pairs.csv': 10, 'distance.csv': 25, 'inventory.csv': 55}


@pytest.fixture
def source(tmp_path, monkeypatch):
    root = tmp_path / 'inputs'
    scopes = {
        'paired.csv': dict(mode='offline_assigned_val_only', val_excluded=18),
        'pairs.csv': dict(mode='offline_val_diagnostic_only', val_excluded_upstream=18),
        'distance.csv': dict(split='val', val_excluded=18),
        'inventory.csv': dict(assumptions=['Fixed assigned-val choices only; fixture'], val_excluded=18),
    }
    for name, (_, folder, schema, keys, _) in report.TABLES.items():
        directory = root / folder
        directory.mkdir(parents=True)
        lines = [schema.replace(' ', ',')]
        for first, second in sorted(keys):
            n, solved = report.PANELS.get(second, (475, 465))
            values = dict(assigned_n=n, panel_ids=n, all_wrong_n=n-solved,
                          solvable_denominator=solved, solvable_n=solved, groups_n=solved,
                          exact_n=solved, exact_rate=1)
            metrics = [str(values.get(field, 0)) for field in schema.split()[2:]]
            lines.append(','.join([first, second, *metrics]))
        raw = ('\r\n'.join(lines) + '\r\n').encode()
        (directory / name).write_bytes(raw)
        meta = dict(val_assigned=475, output_sha256={name: hashlib.sha256(raw).hexdigest()}, **scopes[name])
        manifest = json.dumps(meta).encode()
        (directory / 'manifest.json').write_bytes(manifest)
        monkeypatch.setitem(report.PINS, folder, hashlib.sha256(manifest).hexdigest())
    return root


def test_synthetic_package(source, tmp_path):
    out = tmp_path / 'out'
    meta = report.export(out, source)
    assert report.export(out, source) == meta
    assert json.loads((out / 'manifest.json').read_bytes()) == meta
    assert {p.name for p in out.iterdir()} == set(ROWS) | {'manifest.json'}
    for name, count in ROWS.items():
        raw = (source / report.TABLES[name][1] / name).read_bytes()
        assert (out / name).read_bytes() == raw
        assert meta['outputs'][name]['rows'] == count
        assert meta['outputs'][name]['sha256'] == hashlib.sha256(raw).hexdigest()


@pytest.mark.skipif(not all((report.SOURCE / spec[1] / file).is_file()
                            for name, spec in report.TABLES.items() for file in (name, 'manifest.json')),
                    reason='Integration requires local AP9961–AP9964 audit CSVs and manifests')
def test_real_package(tmp_path):
    meta = report.export(tmp_path)
    assert report.export(tmp_path) == meta
    assert meta['split'] == 'val' and meta['cost_usd'] is None
    assert len(meta['inputs_sha256']) == 8
    for path, digest in meta['inputs_sha256'].items():
        assert hashlib.sha256((report.ROOT / path).read_bytes()).hexdigest() == digest
    for folder in (tmp_path, report.OUTPUT):
        assert {p.name for p in folder.iterdir()} == set(ROWS) | {'manifest.json'}
        assert json.loads((folder / 'manifest.json').read_bytes()) == meta
        for name, rows in ROWS.items():
            item = meta['outputs'][name]
            raw = (folder / name).read_bytes()
            assert raw == (report.ROOT / item['source']).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == item['sha256']
            assert item['rows'] == rows == len(raw.splitlines()) - 1
            assert item['keys'] == raw.decode().splitlines()[0].split(',')[:2]
            assert item['denominator']


@pytest.mark.parametrize('bad', ['manifest.json', 'inventory.csv'])
def test_hash(source, tmp_path, bad):
    path = source / 'val-missing-slot-inventory' / bad
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError, match='SHA-256'):
        report.export(tmp_path / 'out', source)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('bad,error', [
    ('schema', 'schema'), ('keys', 'keys'), ('val scope', 'val scope'), ('denominator', 'denominator'),
    ('truncated', 'schema width'), ('extra', 'schema width'),
    *((value, 'metric') for value in ('empty', 'NaN', 'inf', '-1', '1.5', '9999')),
])
def test_rehashed_invalid_input(source, tmp_path, monkeypatch, bad, error):
    folder = 'val-missing-slot-inventory'
    path = source / folder / 'inventory.csv'
    manifest = path.with_name('manifest.json')
    meta = json.loads(manifest.read_bytes())
    lines = path.read_text().splitlines()
    if bad == 'schema':
        lines = [line.rsplit(',', 1)[0] for line in lines]
    elif bad == 'keys':
        lines[-1] = lines[-2]
    elif bad == 'denominator':
        lines[1] = lines[1].replace('475', '493')
    elif bad == 'val scope':
        meta['split'] = 'test'
    elif bad == 'truncated':
        lines[-1] = lines[-1].rsplit(',', 1)[0]
    elif bad == 'extra':
        lines[-1] += ',0'
    else:
        lines[-1] = lines[-1].rsplit(',', 1)[0] + ',' + ('' if bad == 'empty' else bad)
    path.write_text('\n'.join(lines) + '\n')
    meta['output_sha256'][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(meta))
    monkeypatch.setitem(report.PINS, folder, hashlib.sha256(manifest.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match=error):
        report.export(tmp_path / 'out', source)
    assert not (tmp_path / 'out').exists()


@pytest.mark.parametrize('field,value', [('agreement_a', 'NaN'), ('exact_rate', '-0.2'),
                                         ('ci95_low', '-1.1'), ('delta_lower_bound', '1.01')])
def test_invalid_fraction(field, value):
    assert not report.valid_metric(field, value, 475, 465)


def test_conflict_preflight(tmp_path, source):
    out = tmp_path / 'out'
    out.mkdir()
    path = out / 'inventory.csv'
    path.write_bytes(b'keep')
    with pytest.raises(FileExistsError):
        report.export(out, source)
    assert list(out.iterdir()) == [path] and path.read_bytes() == b'keep'
