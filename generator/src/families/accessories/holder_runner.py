"""The holder dimension suites (run.py u-dimensions / ring-dimensions): a two-stage pipeline of long-lived workers.

Generator workers (holder_build.ts --serve, one OCCT each) build the specimens, each handed the next one when
idle; a specimen's FreeCAD checks start as soon as its export passes, on FreeCAD workers (holder_check.py --serve,
the imports and neighbouring parts loaded once). Every worker prints each of its checks as it starts and ends
(BEGIN / PASS / FAIL); here each check is timed from its own BEGIN and stopped at 30 s (the worker and its solver
children are killed: that check fails, the rest of that worker's specimen too), so a check gets its own budget
however many share a process. A worker's start (imports, OCCT) is a check of its own. The U holder's CalculiX
solves share DOWEL_FE_SLOTS solver slots across the workers (memory). Every check prints its time and the load.

Shutdown is a handshake: the runner closes a worker's input (asked to finish, its time recorded) and the worker,
seeing the end of its input, answers BYE and exits 0. Only that is an expected exit. An exit or a BYE that came
before the request (seen by the reader before it, or already over when the request is made), an exit without BYE,
or any nonzero status fails the run, whatever the worker was doing (a worker exiting by itself
just before its retirement was once taken for a requested shutdown). A stage never has more live worker processes than
its slots: a retired or stopped worker counts until it has exited, then its replacement starts. Times: monotonic.

A worker's end is its process's exit, never the end of its output: it stays watched (no unbounded wait anywhere,
every wait has a timeout) until poll() shows it has exited. Once it is asked to finish or its output has ended, it
must have exited within the check limit, or it is stopped and fails the run (a worker that
answered BYE, closed its output and then lingered or hung was once waited for without a deadline). The script budget
holds throughout, including every shutdown. The only blocking reads are the daemon reader threads (never joined);
a worker is written one line at a time, only while it is idle, so a write never fills its pipe.

Every deadline is judged when its result is accepted (a worker that exited 31 s after being
asked to finish once passed, because a result callback had held the loop past the 30 s check until the exit was in).
The rule: a result first observed after its deadline is late and fails, conservatively, even if it may have come in
time while the runner was busy. One helper, overdue(), judges them all, and every deadline is an open entry of its
worker (`open`: its start until READY, each check from BEGIN, its shutdown from the request or the end of its
output), settled by finish() whether the watchdog stops it while waiting or its result (READY, PASS / FAIL, the
exit) is accepted; an exit is accepted before its worker's watchdog runs, and workers are visited in spawn order.
The script budget is judged by the same helper, at every turn of the loop and at the verdict.
"""
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

CHECK_LIMIT = 30.0
LINE = re.compile(r'^(BEGIN|PASS|FAIL) (.+?)(?: \(([\d.]+) s\))?(?:: (.*))?$')


def overdue(since, limit, at=None):
    """Seconds past a deadline (`limit` s after `since`) at the moment `at` (default: now, read here), > 0 when late:
    the one judge of every deadline in this runner, while it waits and when a result is accepted."""
    return (time.monotonic() if at is None else at) - since - limit


class Worker:
    def __init__(self, label, cmd, env, events):
        self.label, self.cmd = label, cmd
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, bufsize=1, start_new_session=True, env=env)
        self.open, self.items, self.log, self.ready, self.dead, self.closed = {}, [], [], False, False, False
        self.closed_at, self.bye, self.early, self.eof_at, self.exited_at = None, False, '', None, None
        self.open[f'{label} start'] = (time.monotonic(), os.getloadavg()[0])
        threading.Thread(target=self._read, args=(events,), daemon=True).start()

    def _read(self, events):
        for line in self.proc.stdout:
            events.put((self, line.rstrip('\n'), time.monotonic()))
        events.put((self, None, time.monotonic()))

    def send(self, item):
        self.items.append(item)
        try:
            self.proc.stdin.write(item + '\n')
            self.proc.stdin.flush()
        except OSError:                                     # it has gone: its exit fails the run (with this item)
            pass

    def close(self):
        """Asked to finish (its input closed, the time recorded): the only way a worker may exit, and only by answering
        BYE and then status 0. A process already gone at this moment exited unasked, whatever its status."""
        if self.closed:
            return
        code = self.proc.poll()
        if code is not None:
            self.early = self.early or f'had already exited ({code}) when it was asked to finish'
        self.closed, self.closed_at = True, time.monotonic()
        self.shutdown_from(self.closed_at)
        if not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass

    def shutdown_from(self, at):
        """Its shutdown is a deadline like a check: open from the request or the end of its output, the earlier."""
        name = f'{self.label} shutdown'
        t0, load = self.open.get(name, (at, os.getloadavg()[0]))
        self.open[name] = (min(t0, at), load)

    def kill(self):
        self.dead = True
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):     # its group gone (macOS: EPERM once the leader has exited)
            try:
                self.proc.kill()
            except OSError:
                pass

    @property
    def idle(self):
        return self.ready and not self.dead and not self.busy and not self.closed and len(self.items) < self.quota

    busy = None
    quota = 10 ** 9                                         # specimens before it is retired (asked to finish)


def pipeline(specimens, gen_cmd, fc_cmd, step_of, gen_workers, fc_workers, fe_slots, deadline, record, check_limit=None,
             quota=(10 ** 9, 10 ** 9)):
    """Run the specimens through both stages; returns (ok, rows). `record(row)` prints and keeps a finished check.
    check_limit: each check's limit (default CHECK_LIMIT, 30 s; the opt-in --full sweeps allow more). quota: (generator,
    FreeCAD) specimens a worker takes before it is retired (asked to finish: a clean exit) and a fresh one started in its
    place: a long-lived OCCT worker leaks ~70 MB of wasm heap a U build and failed after ~55 (the --full sweep)."""
    CHECK_LIMIT = check_limit or globals()['CHECK_LIMIT']
    events = queue.Queue()
    slot_dir = tempfile.mkdtemp(prefix='dowel-fe-slots-')
    env = {**os.environ, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'VECLIB_MAXIMUM_THREADS': '1',
           'DOWEL_FE_SLOT_DIR': slot_dir, 'DOWEL_FE_SLOTS': str(fe_slots)}
    gens, fcs, alive = [], [], {}                    # alive: an ordered set (spawn order: the same turn every run)
    pools = dict(gen=(gens, 'generator', gen_cmd, quota[0], gen_workers), fc=(fcs, 'FreeCAD', fc_cmd, quota[1], fc_workers))
    # every specimen may need a fresh worker in each stage, plus the first ones: one that keeps failing stops there
    spawn_cap = 2 * len(specimens) + gen_workers + fc_workers

    def spawn(kind):
        pool, name, cmd, q, _ = pools[kind]
        w = Worker(f'{name} worker {len(pool) + 1}', cmd, env, events)
        w.quota = q
        pool.append(w); alive[w] = None
    todo, ready, exported, finished, failed = list(specimens), [], set(), set(), []
    t_start = time.monotonic()

    def finish(w, check, ok, reported=None, message=''):
        """The one place a deadline's result is accepted: judged now, at acceptance (overdue), and by the time the
        worker reported for itself; either over the limit fails, however the result was in time to the worker."""
        t0, l0 = w.open.pop(check)
        now = time.monotonic()
        seconds = now - t0
        worst = max(seconds, float(reported or 0))           # timed here and by the worker: either over fails
        if ok and (overdue(t0, CHECK_LIMIT, now) > 0 or float(reported or 0) > CHECK_LIMIT):
            ok, message = False, (('its exit first seen ' if check.endswith(' shutdown') else '')
                                  + f'{worst:.2f} s exceeds {CHECK_LIMIT:g} s (judged when its result was accepted)')
        row = dict(check=check, worker=w.label, ok=ok, seconds=round(seconds, 2),
                   reported_seconds=None if reported is None else float(reported), load=[l0, os.getloadavg()[0]])
        if not ok:
            row['output'] = '\n'.join(w.log[-40:] + ([message] if message else []))
            failed.append(f'{check}: {message}' if message else check)
        record(row)

    def dispatch():
        in_flight = sum(1 for g in gens if g.busy and not g.dead)
        for kind, want in (('gen', len(todo)), ('fc', len(ready) + len(todo) + in_flight)):
            pool, _, _, _, n = pools[kind]
            # every worker process counts until it has exited (busy on its quota's last specimen, retired, stopped):
            # the slots are a real cap on the stage's processes (memory); the replacement starts after the exit
            live = [w for w in pool if w in alive]
            for _ in range(min(n, want) - len(live)):       # replace retired / dead workers while work remains
                if len(gens) + len(fcs) < spawn_cap:
                    spawn(kind)
        for w in gens:
            if w.idle and todo:
                w.busy = todo.pop(0); w.send(w.busy)
        for w in fcs:
            if w.idle and ready:
                w.busy = ready.pop(0); w.send(step_of(w.busy))
        in_flight = sum(1 for g in gens if g.busy and not g.dead)
        for w in gens:                                      # retired at its quota, or nothing left to build
            if w.ready and not w.busy and not w.closed and (len(w.items) >= w.quota or not todo):
                w.close()
        for w in fcs:                                       # at its quota, or nothing left to check, nor to come
            if w.ready and not w.busy and not w.closed and (len(w.items) >= w.quota or (not todo and not ready and not in_flight)):
                w.close()

    for _ in range(min(gen_workers, len(specimens))):
        spawn('gen')
    for _ in range(min(fc_workers, len(specimens))):
        spawn('fc')
    EOF_GRACE = 1.0          # s: a process gone whose output has not ended (a child holding it) is judged after this

    def ended(w, code):
        """Its process has exited (status `code`): judge the exit, then hand its work on."""
        alive.pop(w, None)
        try:                                                # anything it left in its process group
            os.killpg(w.proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        # Any exit but the one asked for (input closed by us, then BYE, then status 0) fails the run, whatever the
        # worker was doing: idle between specimens, killed by a signal, a nonzero status after its last IDLE, or an
        # exit of its own just before it would have been retired. A worker this runner stopped (w.dead) has
        # already failed. Its shutdown deadline is settled here, at acceptance (finish): an exit first seen after
        # it is late, however the process may have timed it.
        expected = w.closed and w.bye and code == 0 and not w.early
        why = None
        if (not w.dead and not expected) or (w.busy and not w.dead):
            why = (f'{w.label} exited ({code}{", a signal" if code < 0 else ""})'
                   + (f': it {w.early}' if w.early else '')
                   + ('' if w.closed else ' without being asked to finish')
                   + (' without answering BYE' if w.closed and not w.bye and not w.early else '')
                   + (f' before finishing {w.busy}' if w.busy else ''))
        shutdown = f'{w.label} shutdown'
        if shutdown in w.open and w.dead:
            w.open.pop(shutdown)                            # stopped by this runner: that is already its failure
        elif shutdown in w.open:
            finish(w, shutdown, why is None, message=why or '')
        elif why:                                           # gone without its output ending (EOF_GRACE)
            failed.append(why)
            record(dict(check=f'{w.label} exit', worker=w.label, ok=False, seconds=0, load=[os.getloadavg()[0]] * 2,
                        output='\n'.join(w.log[-40:] + [why])))
        for check in list(w.open):
            finish(w, check, False, message=f'worker exited ({code}) inside the check')
        w.busy = None
        dispatch()

    while alive:
        for w in list(alive):
            code = w.proc.poll()                            # bounded: never wait()
            if code is not None:
                w.exited_at = w.exited_at or time.monotonic()
                if w.eof_at is not None or overdue(w.exited_at, EOF_GRACE) > 0:
                    ended(w, code)                          # its exit accepted: its shutdown judged now (finish)
                    continue
            # the watchdog: every deadline still open (start, check, shutdown), each judged at its own reading of the clock
            for check, (t0, _) in list(w.open.items()):
                if not w.dead and overdue(t0, CHECK_LIMIT) > 0:
                    gone = w.proc.poll() is not None                # exited, but seen only now: late all the same
                    w.kill()
                    if check.endswith(' shutdown'):
                        message = (f'{w.label} did not exit within {CHECK_LIMIT:g} s of '
                                   + ('being asked to finish' if w.closed_at is not None and w.closed_at <= t0 else 'its output ending')
                                   + ('' if not w.bye else ' (after its BYE)')
                                   + (f'; its exit first seen {overdue(t0, 0):.2f} s after (late)' if gone else '; worker stopped'))
                    else:
                        message = f'Check exceeded {CHECK_LIMIT:g} seconds; worker stopped.'
                    finish(w, check, False, message=message)
        if overdue(t_start, deadline) > 0:
            for w in alive:
                w.kill()
                for check in list(w.open):
                    finish(w, check, False, message=f'script budget {deadline:g} s exceeded; worker stopped.')
            failed.append(f'script budget {deadline:g} s')
            for w in alive:                                 # killed: reaped, but never waited for unbounded
                try:
                    w.proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    pass
            break
        try:
            w, line, t = events.get(timeout=.05)
        except queue.Empty:
            continue
        if line is None:                                    # its output ended: judged once its process has exited
            w.eof_at = t
            if w.closed and t < w.closed_at:
                w.early = w.early or 'exited before it was asked to finish (its output ended before the request)'
            if w in alive:
                w.shutdown_from(t)                          # from now it has the check limit to exit
            continue
        w.log.append(line)
        if line == 'READY':
            w.ready = True
            if f'{w.label} start' in w.open:                # (its start may already have failed: stopped at the limit)
                finish(w, f'{w.label} start', True)
        elif line == 'BYE':                                 # its answer to the request, read after it was made
            if not w.closed or t < w.closed_at:
                w.early = w.early or 'said BYE before it was asked to finish'
            else:
                w.bye = True
        elif line == 'IDLE':
            w.busy = None
        else:
            m = LINE.match(line)
            if m:
                kind, check, reported, message = m.groups()
                if kind == 'BEGIN':
                    w.open[check] = (t, os.getloadavg()[0])
                elif check in w.open:
                    finish(w, check, kind == 'PASS', reported, message or '')
                    name = check.split(' ')[0]
                    if kind == 'PASS' and check == f'{name} export':
                        exported.add(name); ready.append(name)
            elif line.startswith('ALL PASS '):
                finished.add(line.split()[2])
        dispatch()
    # the budget, judged at the verdict too: a run whose last result came in only after it is over budget
    if overdue(t_start, deadline) > 0 and not any(f.startswith('script budget') for f in failed):
        failed.append(f'script budget {deadline:g} s (exceeded when the run was accepted, {time.monotonic() - t_start:.2f} s)')
    shutil.rmtree(slot_dir, ignore_errors=True)
    missing = [s for s in specimens if s not in finished]
    if missing:
        failed.append(f'not checked to the end: {missing}')
    return not failed, dict(failed=failed, unfinished=missing, seconds=round(time.monotonic() - t_start, 2))
