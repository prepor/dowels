"""Negatives of holder_runner.pipeline, on fake workers with a 1 s check limit (the suites' own run first, ~10 s):
a check that runs past the limit is stopped (its worker and the worker's child killed) and fails; a worker that dies
inside a check fails it; a specimen whose FreeCAD stage never ends fails the run; a generator failure keeps the
specimen from the FreeCAD stage and fails the run; a check reporting more than the limit fails. A FreeCAD worker
killed by SIGKILL between checks (after its specimen's ALL PASS and IDLE), a generator
exiting 1 after its IDLE, and a worker exiting 0 without being asked to finish each fail the run, with the exit as
the reason. A generator exiting 0 by itself right after its quota's last IDLE (just
before the runner would retire it; the production U quota, 4, with a 50 ms recording delay), and a generator
or a FreeCAD worker exiting 0 by itself after its last IDLE (just before the final close), each fail the run, three
times each, whatever the timing; and a stage never has more live worker processes than its slots (one slot and two,
quota one). A worker that answers BYE, closes its output and then exits 0 late (past the
check limit) or hangs for good, at its retirement and at the final close, generator and FreeCAD worker, three times
each: each fails within the limit plus a margin, its process gone. Every deadline is
judged when its result is accepted, so a result first seen after its deadline fails though it came in time while a
result callback held the runner: a shutdown exit at retirement and at the final close (the exit 1.2 s after the
request, inside a 1.5 s hold: caught at acceptance), a check's PASS and a worker's READY that came in time (caught by
the watchdog's turn after the hold, and at acceptance with no turn between), and the run past its script budget
after a hold on its last row, three times each. The clean run passes, also with every worker retired after one specimen and
replaced. The independent cases run ten at a time (the self-test's own time).
"""
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import holder_runner as H  # noqa: E402

H.CHECK_LIMIT = 1.0
PY = sys.executable
# The fakes speak the runner's protocol: READY, BEGIN / PASS / FAIL, IDLE a specimen, BYE when their input ends (the
# runner asked them to finish). argv[1] (generator) / argv[2] (FreeCAD): exit 0 by itself after that many IDLEs. Then
# (generator argv[2..4], FreeCAD argv[3..4], its pid file argv[1]): a shutdown mode, 'late' or 'hang', taken by the
# worker that had the named specimen: after its BYE it closes its output and exits 0 after LATE s, or hangs.
GEN = '''import os, sys, time
print("READY", flush=True)
exit_after, seen = int(sys.argv[1]) if len(sys.argv) > 1 else 0, set()
for i, line in enumerate(sys.stdin, 1):
    s = line.strip()
    seen.add(s)
    print(f"BEGIN {s} generator", flush=True)
    if s == "gen-fails":
        print(f"FAIL {s} generator (0.01 s): broken", flush=True)
    else:
        if s.startswith("slow"):
            time.sleep(.1)
        print(f"PASS {s} generator (0.01 s)", flush=True)
        os.write(1, f"BEGIN {s} export\\nPASS {s} export (0.01 s)\\nIDLE\\n".encode())   # the IDLE with it
        if i == exit_after:
            os._exit(0)                              # by itself, right after this IDLE
        if s == "gen-exit-after":
            sys.exit(1)                              # a nonzero exit after its last IDLE
        if s == "gen-exit0-unasked":
            sys.exit(0)                              # a clean exit while more work is due
        continue
    print("IDLE", flush=True)
print("BYE", flush=True)
if len(sys.argv) > 3 and sys.argv[2] and sys.argv[3] in seen:
    os.close(1); os.close(2)
    if sys.argv[2] in ("late", "lateblock"):
        time.sleep(LATE if sys.argv[2] == "late" else 1.2); os._exit(0)
    open(sys.argv[4], "w").write(str(os.getpid())); time.sleep(30)
'''
FC = '''import os, signal, subprocess, sys, time
print("READY", flush=True)
exit_after, seen = int(sys.argv[2]) if len(sys.argv) > 2 else 0, set()
for i, line in enumerate(sys.stdin, 1):
    s = os.path.basename(line.strip())
    seen.add(s)
    if s.startswith("fcslow"):                       # a first check, then a metrology that passes in 0.2 s (in time)
        print(f"BEGIN {s} prep\\nPASS {s} prep (0.01 s)", flush=True)
    print(f"BEGIN {s} metrology", flush=True)
    if s == "hangs":
        open(sys.argv[1], "w").write(str(subprocess.Popen(["sleep", "30"]).pid))   # a solver child too
        time.sleep(30)
    if s == "dies":
        os._exit(3)
    if s.startswith("fcslow") or s.startswith("fclong"):
        time.sleep(.2 if s.startswith("fcslow") else 1.4)
    print(f"PASS {s} metrology ({1.5 if s == 'slow-report' else 0.01} s)", flush=True)
    if s != "never-ends":
        print(f"ALL PASS {s} (0.02 s)", flush=True)
    print("IDLE", flush=True)
    if s == "killed-between":
        os.kill(os.getpid(), signal.SIGKILL)         # between checks, after ALL PASS and IDLE
    if i == exit_after:
        os._exit(0)                                  # by itself, right after this IDLE
print("BYE", flush=True)
if len(sys.argv) > 4 and sys.argv[3] and sys.argv[4] in seen:
    os.close(1); os.close(2)
    if sys.argv[3] in ("late", "lateblock"):
        time.sleep(LATE if sys.argv[3] == "late" else 1.2); os._exit(0)
    open(sys.argv[1], "w").write(str(os.getpid())); time.sleep(30)
'''


LATE = 1.6                 # s: the late exit after BYE, past the 1 s limit
GEN, FC = GEN.replace('LATE', repr(LATE)), FC.replace('LATE', repr(LATE))
FC_SLOW_READY = FC.replace('print("READY", flush=True)', 'time.sleep(1.4); print("READY", flush=True)', 1)  # (2 s limit)
assert FC_SLOW_READY != FC


def run(specimens, pidfile='/dev/null', quota=(10 ** 9, 10 ** 9), gen_exit=0, fc_exit=0, slots=(1, 1), record=None,
        gen_shutdown=('', ''), fc_shutdown=('', ''), deadline=20, check_limit=None, fc_src=None):
    rows = []
    t = time.time()

    def keep(row):
        rows.append(row)
        if record:
            record(row)
    ok, summary = H.pipeline(specimens, [PY, '-c', GEN, str(gen_exit), *gen_shutdown, pidfile],
                             [PY, '-c', fc_src or FC, pidfile, str(fc_exit), *fc_shutdown], lambda s: s,
                             gen_workers=slots[0], fc_workers=slots[1], fe_slots=1, deadline=deadline, record=keep,
                             quota=quota, check_limit=check_limit)
    return ok, summary, rows, time.time() - t


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


start = time.time()
failures = []
TMP = Path(os.environ.get('TMPDIR', '/tmp'))


def clean():
    ok, summary, rows, _ = run(['a', 'b'])
    return [] if ok and not summary['unfinished'] else [f'the clean run failed: {summary}']


def retired():
    # workers retired at their quota (one specimen each) and replaced: a clean run, every specimen checked, six workers
    ok, summary, rows, _ = run(['a', 'b', 'c'], quota=(1, 1))
    starts = sorted(r['check'] for r in rows if r['check'].endswith(' start'))
    return [] if ok and not summary['unfinished'] and len(starts) == 6 else [
        f'workers retired at their quota: ok {ok}, {summary}, starts {starts}']


def hangs():
    pidfile = TMP / f'holder-runner-check-{os.getpid()}-hangs.pid'
    ok, summary, rows, seconds = run(['hangs'], str(pidfile))
    stopped = [r for r in rows if r['check'] == 'hangs metrology' and not r['ok'] and 'worker stopped' in r.get('output', '')]
    child = int(pidfile.read_text()) if pidfile.exists() else None
    pidfile.unlink(missing_ok=True)
    time.sleep(.2)
    return [] if not ok and stopped and seconds <= 5 and not (child and alive(child)) else [
        f'a check past the limit was not stopped (ok {ok}, {seconds:.1f} s, child alive {child and alive(child)})']


def simple(name, why):
    ok, summary, rows, _ = run([name])
    return [f'{why} passed the run: {summary}'] if ok else []


def exits(why, reason, **kw):
    for _ in range(3):                               # each three times: the exit races the runner's own close
        ok, summary, rows, _ = run(**kw)
        if ok or not any(reason in f for f in summary['failed']):
            return [f'{why}: ok {ok}, failed {summary["failed"]}']
    return []


def lingers(why, kind, mode, moment, n):
    """BYE, its output closed, then a late exit 0 or a hang, at its retirement or at the final close: the run fails
    with the overrun as the reason within the limit plus a margin, and the process is gone."""
    pidfile = TMP / f'holder-runner-check-{os.getpid()}-{kind}-{mode}-{moment}-{n}.pid'
    pidfile.unlink(missing_ok=True)
    shutdown = (mode, 'a')                           # the worker that had specimen a misbehaves at its shutdown
    kw = dict(specimens=['a', 'b'], quota=(1, 1)) if moment == 'retirement' else dict(specimens=['a'])
    ok, summary, rows, seconds = run(pidfile=str(pidfile), **kw, **({'gen_shutdown': shutdown} if kind == 'generator'
                                                                     else {'fc_shutdown': shutdown}))
    pid = int(pidfile.read_text()) if pidfile.exists() else None
    pidfile.unlink(missing_ok=True)
    time.sleep(.2)
    if ok or not any(f'{kind} worker 1 did not exit within' in f for f in summary['failed']) or seconds > H.CHECK_LIMIT + 3 or (pid and alive(pid)):
        return [f'{why} (run {n + 1}): ok {ok}, {seconds:.2f} s, failed {summary["failed"]}, process alive {pid and alive(pid)}']
    return []


def blocked(why, target, mark, n, hold=1.5, path='', **kw):
    """A result callback that holds the runner `hold` s on the first row matching `mark` while the result `target` (a
    prefix, or a tuple of them) comes in time, or a worker exits late, inside the hold: the result, first seen after
    its deadline, must fail, and with `path` in its reason when the case pins how it is caught. Run n of three."""
    held = []

    def keep(row):
        if not held and re.fullmatch(mark, row['check']):
            held.append(row['check']); time.sleep(hold)
    ok, summary, rows, seconds = run(record=keep, **kw)
    if not held:
        return [f'{why} (run {n + 1}): no row {mark} to hold (ok {ok}, failed {summary["failed"]})']
    if ok or not any(f.startswith(target) and path in f for f in summary['failed']):
        return [f'{why} (run {n + 1}): ok {ok}, {seconds:.2f} s, failed {summary["failed"]}']
    return []


ACCEPTED = 'judged when its result was accepted'


slow_export = lambda row: time.sleep(.05) if row['check'].endswith('export') else None  # noqa: E731  (the 50 ms recording delay)
cases = [clean, retired, hangs] + [
    (lambda n=n, w=w: simple(n, w)) for n, w in (('dies', 'a worker dying inside a check'),
                                                ('never-ends', 'a specimen whose checks never end'),
                                                ('gen-fails', 'a generator failure'),
                                                ('slow-report', 'a check reporting more than the limit'))] + [
    (lambda a=a: exits(*a[:2], **a[2])) for a in (
        ('a FreeCAD worker killed by SIGKILL between checks', 'exited (-9', dict(specimens=['killed-between'])),
        ('a generator exiting 1 after IDLE', 'generator worker 1 exited (1)', dict(specimens=['gen-exit-after'])),
        ('a generator exiting 0 unasked', 'without being asked', dict(specimens=['gen-exit0-unasked', 'b'])),
        # An exit of its own (status 0) just before the runner asks for it is never a shutdown
        ('a generator exiting 0 by itself just before its retirement (quota 4)', ' exited (0)',
         dict(specimens=list('abcdefgh'), quota=(4, 12), gen_exit=4, record=slow_export)),
        ('a generator exiting 0 by itself just before the final close', ' exited (0)',
         dict(specimens=['a', 'b'], gen_exit=2, record=slow_export)),
        ('a FreeCAD worker exiting 0 by itself just before the final close', ' exited (0)',
         dict(specimens=['a', 'b'], fc_exit=2)))] + [
    # BYE, output closed, then a late exit or a hang: stopped and failed, at both moments
    (lambda a=a: lingers(*a)) for a in (
        (f'a {kind} worker that answers BYE, closes its output and {"exits 0 late" if mode == "late" else "hangs"} at its '
         f'{moment}', kind, mode, moment, n)
        for kind in ('generator', 'FreeCAD') for mode in ('late', 'hang') for moment in ('retirement', 'final close')
        for n in range(3))] + [
    # Every deadline judged when its result is accepted, after a result callback held the runner.
    # ACCEPTED: caught by finish() at acceptance itself, no watchdog turn between (the late worker's exit accepted
    # before its watchdog; a READY or PASS read after a hold in another worker's exit, that worker after it in the
    # turn: spawn order); the others: by the watchdog's turn after the hold. Scaled: 1 s limit, or 2 s with a 2.5 s hold.
    (lambda a=a, n=n: blocked(*a[:3], n, **a[3])) for n in range(3) for a in (
        ('a shutdown exit at retirement, 1.2 s after the request, first seen after a held callback',
         'generator worker 1 shutdown', 'fcslow-a metrology',
         dict(specimens=['fcslow-a', 'b'], quota=(1, 1), gen_shutdown=('lateblock', 'fcslow-a'), path=ACCEPTED)),
        ('a shutdown exit at the final close, 1.2 s after the request, first seen after a held callback',
         'generator worker 1 shutdown', 'fcslow-a metrology',
         dict(specimens=['fcslow-a'], gen_shutdown=('lateblock', 'fcslow-a'), path=ACCEPTED)),
        ("a check's PASS in time (0.2 s) but first seen after a held callback (on the check before it)",
         'fcslow-a metrology', 'fcslow-a prep', dict(specimens=['fcslow-a'])),
        ("a check's PASS in time (1.4 s of 2) but accepted after a held callback in another worker's exit",
         'fclong-a metrology', 'generator worker 2 shutdown',
         dict(specimens=['fclong-a', 'b'], quota=(1, 10 ** 9), check_limit=2.0, hold=2.5, path=ACCEPTED)),
        ("a worker's READY in time but first seen after a held callback (on the other generator's READY)",
         ('generator worker 1 start', 'generator worker 2 start'), r'generator worker \d start',
         dict(specimens=['a', 'b'], slots=(2, 1))),
        ("a worker's READY in time (1.4 s of 2) but accepted after a held callback in another worker's exit",
         'FreeCAD worker 1 start', 'generator worker 2 shutdown',
         dict(specimens=['a', 'b'], quota=(1, 10 ** 9), check_limit=2.0, hold=2.5, fc_src=FC_SLOW_READY, path=ACCEPTED)),
        ('the run, past its 1.5 s budget after a held callback on its last row', 'script budget',
         'FreeCAD worker 1 shutdown', dict(specimens=['a'], deadline=1.5)))]


def guarded(case):
    try:
        return case()
    except Exception as e:  # noqa: BLE001  (a runner that crashes fails its case, never the whole self-test silently)
        return [f'a case crashed the runner: {e!r}']


with ThreadPoolExecutor(max_workers=10) as pool:
    for found in pool.map(guarded, cases):
        failures += found
# A stage's live worker processes never exceed its slots: counted at every start and every specimen handed over
peak = {}
Real = H.Worker


class Counting(Real):
    started = []

    def __init__(self, label, *args, **kw):
        super().__init__(label, *args, **kw)
        Counting.started.append(self)
        self.count()

    def count(self):
        kind = self.label.split()[0]
        n = sum(1 for w in Counting.started if w.label.split()[0] == kind and w.proc.poll() is None)
        peak[kind] = max(peak.get(kind, 0), n)

    def send(self, item):
        self.count()
        return super().send(item)


H.Worker = Counting
for slots, specimens in (((1, 1), ['slow-a', 'slow-b', 'slow-c', 'slow-d']), ((2, 2), [f'slow-{k}' for k in range(6)])):
    peak.clear(); Counting.started = []
    ok, summary, rows, _ = run(specimens, quota=(1, 1), slots=slots)
    if not ok or peak.get('generator', 0) > slots[0] or peak.get('FreeCAD', 0) > slots[1]:
        failures.append(f'{slots} slots, quota one: ok {ok}, {summary["failed"]}, live peaks {peak}')
H.Worker = Real
for f in failures:
    print('FAIL', f)
print(f'{"FAIL" if failures else "PASS"} holder runner negatives: a check past the limit stopped with its worker and solver, '
      f'a dying worker, a never-ending specimen, a generator failure, a slow report, a SIGKILL between checks, a generator '
      f'exit 1 after IDLE, an unasked exit 0, an exit of its own just before retirement and before the final close, a '
      f'late exit or a hang after BYE and closed output at retirement and at the final close, and a shutdown exit, a '
      f'PASS, a READY and the verdict first seen after their deadline behind a held callback: each fails; retired '
      f'workers replaced cleanly, never more live workers than slots ({len(cases) + 2} cases, {time.time() - start:.2f} s)')
sys.exit(1 if failures else 0)
