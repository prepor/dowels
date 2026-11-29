"""The FreeCAD checks' records: what a check found is committed (cad/checks.json, cad/*/checks.json,
cad/accessories/*-checks.json); what changes from run to run is not.

write(path, report, ok=...) writes the whole report, timings included, to the ignored out/records/ at the same path
(out/records/cad/wall-clamp/checks.json: each run's own, failed runs too), and the committed record at `path` without
its per-run fields: every key that holds a time in seconds (`seconds`, `started_within_seconds`, `fe_seconds`, ...).
The committed record is written only by a run that passed, and only when what it records differs from what `path`
holds, compared as data (key order and number formatting alone never rewrite it). So a default run leaves `git status`
clean unless what the check found changed, and a run that failed (a slow machine included) leaves the record as the
last passing run wrote it; its report is in out/records/. An opt-in run (--full, --fresh) and a run of a subset of
the gates (--gates) write only there (commit=False, with why): the committed record is the default run's. The record keeps every field that pins its producers'
sources (the *_sha256 inputs).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / 'out' / 'records'
PER_RUN = re.compile(r'(^|_)seconds$')


def recorded(x):
    """A report without its per-run fields (PER_RUN keys, at any depth)."""
    if isinstance(x, dict):
        return {k: recorded(v) for k, v in x.items() if not (isinstance(k, str) and PER_RUN.search(k))}
    if isinstance(x, (list, tuple)):
        return [recorded(v) for v in x]
    return x


def write(path, report, *, ok, commit=True, why='an opt-in run', indent=2, default=None, allow_nan=True, root=ROOT, runs=RUNS):
    """Write a check's report (see the module's docstring). Returns what happened to the committed record, for the
    check's last line: 'unchanged', 'updated', 'written' (it was not there), 'kept (the run failed)' or 'kept (<why>)'
    when commit is false (an opt-in run, a subset of the gates)."""
    if root == ROOT:
        selftest()
    path = Path(path).resolve()
    run = runs / path.relative_to(root)
    run.parent.mkdir(parents=True, exist_ok=True)
    dump = lambda x: json.dumps(x, indent=indent, default=default, allow_nan=allow_nan) + '\n'  # noqa: E731
    run.write_text(dump(report))
    if not ok:
        return 'kept (the run failed)'
    if not commit:
        return f'kept ({why})'
    text = dump(recorded(report))
    try:
        old = json.loads(path.read_text())
    except (OSError, ValueError):
        old = None
    if old is not None and old == json.loads(text):
        return 'unchanged'
    path.write_text(text)
    return 'written' if old is None else 'updated'


def say(path, how):
    """The line a check prints about its records."""
    rel = Path(path).resolve().relative_to(ROOT)
    return f'record {rel}: {how}; this run in full (timings too): {(RUNS / rel).relative_to(ROOT)}'


_TESTED = []


def selftest():
    """The rule's negatives, once a process, in a temporary folder: a run differing only in its timings, in key order or
    in number formatting leaves the record; a failed run leaves it; an opt-in run leaves it; a real change rewrites it;
    the run's own report keeps the timings. Raises AssertionError when any of them does not hold."""
    if _TESTED:
        return
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        root = Path(t).resolve()
        rec, runs = root / 'cad' / 'x-checks.json', root / 'out' / 'records'
        rec.parent.mkdir()
        w = lambda r, ok=True, **k: write(rec, r, ok=ok, root=root, runs=runs, **k)  # noqa: E731
        base = dict(seconds=12.3, gates={'a': dict(status='PASS', seconds=[1.0, 2.0], area=1.5),
                                         'b': dict(status='PASS', started_within_seconds=0.4)}, failed=[])
        assert w(base) == 'written' and 'seconds' not in rec.read_text(), 'the record holds a timing'
        assert json.loads((runs / 'cad' / 'x-checks.json').read_text())['seconds'] == 12.3, "the run's report lost its timing"
        before = rec.read_bytes()
        slower = dict(base, seconds=99.9, gates={'b': dict(status='PASS', started_within_seconds=7.0),
                                                 'a': dict(status='PASS', seconds=[9.0], area=1.50)})
        assert w(slower, indent=1) == 'unchanged' and rec.read_bytes() == before, 'timings, key order or formatting rewrote it'
        broken = dict(base, gates=dict(base['gates'], a=dict(status='FAIL', area=1.5)), failed=['a'])
        assert w(broken, ok=False) == 'kept (the run failed)' and rec.read_bytes() == before, 'a failed run rewrote it'
        assert w(dict(base, full=True), commit=False) == 'kept (an opt-in run)' and rec.read_bytes() == before, 'an opt-in run rewrote it'
        assert w(dict(base, gates=dict(base['gates'], a=dict(status='PASS', area=1.6)))) == 'updated' and \
            '1.6' in rec.read_text(), 'a real change was not recorded'
    _TESTED.append(True)


if __name__ == '__main__':
    selftest()
    print('records: a run differing only in timings, key order or formatting leaves the record; a failed run leaves it; '
          'an opt-in run leaves it; a real change rewrites it (negatives pass)')


def selection(args, order):
    """The gates a run selects (--gates a,b,...): (the names, or None for every gate; why it is refused, or '').
    Refused: a name that is not a gate, and a selection that names none (a run of nothing is never a pass)."""
    if '--gates' not in args:
        return None, ''
    at = args.index('--gates') + 1
    names = args[at].split(',') if at < len(args) else []
    unknown = [n for n in names if n not in order]
    if unknown or not names:
        return names, f"--gates {','.join(names) or '(nothing)'}: {'not a gate: ' + ', '.join(repr(n) for n in unknown) if unknown else 'no gate named'}; the gates: {', '.join(order)}"
    return names, ''


def selection_selftest(order):
    """selection()'s negatives, on every run: an unknown name, an empty selection, a missing value; and a real one."""
    assert selection(['--gates', 'not_a_gate'], order)[1], 'an unknown gate is accepted'
    assert selection(['--gates', ''], order)[1], 'an empty selection is accepted'
    assert selection(['--gates'], order)[1], 'a missing selection is accepted'
    assert selection(['--gates', order[0]], order) == ([order[0]], ''), 'a real gate is refused'
    assert selection([], order) == (None, ''), 'a run of every gate is refused'
