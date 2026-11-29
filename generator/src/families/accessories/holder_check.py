"""Independent FreeCAD metrology, print and mechanical screens on requested generator specimens.

    FreeCAD python -B holder_check.py <specimen.step> [...]     check these in turn
    FreeCAD python -B holder_check.py --serve                   one specimen path a stdin line (run.py feeds it), BYE at its end

One process checks many specimens (the imports, the source gates and the neighbouring clamp parts are loaded once).
Every gate is its own named check, on its own line as it starts and ends (BEGIN / PASS / FAIL), so run.py times
and stops each one by itself (<= 30 s each, AGENTS.md); no dense sweep in the default run. The U holder's FE is
split into its mesh, one CalculiX solve a load case (both at once, while the interface loads are computed) and
its screens. The source audits keep their original negatives; these checks add mismatched dimensions, wrong
placement, under-height and beyond-the-range negatives.
"""
import hashlib
import json
import math
import re
import shutil
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_runtime  # noqa: E402,F401
import u_holder as U  # noqa: E402
import ring_holder as R  # noqa: E402
import Part  # noqa: E402
import Mesh  # noqa: E402
import numpy as np  # noqa: E402
from source_checks import load, require, ring_checks  # noqa: E402
from mechanics_fast import summary  # noqa: E402
sys.path.insert(0, str(HERE.parents[2] / 'parity'))
from probes import ray as bore_ray  # noqa: E402

GENERIC = ('generic-front', 'generic-distributed')
# The spreading limit of a non-default U holder: no more than the default holder opens under the same generic front
# load (1.2 kg on the front strip, 30-degree wedge, no friction), within the FE's own mesh variation. The default is
# the qualified part (3x stiffer than cdad0bb under the racket loads, u_holder_check.py); its generator specimen
# u-default measures SPREAD_DEFAULT here, on its production mesh. MESH_TOL is the mesh variation, measured
# (fe_mesh_noise.py): over 16 random-seeded gmsh meshes of one geometry
# (same algorithm, same element size) d40 / d70 range 0.083 / 0.100 % on u-default, 0.100 / 0.122 % on u-standoff-12.7,
# 0.106 / 0.127 % on u-standoff-13.7, 0.178 / 0.117 % on u-wide-long: two parts whose
# spreading differs by less than the
# widest of these cannot be told apart by this model, so the limit is the default's value plus 0.2 % (0.178 % rounded
# up). Mouth gap and stand-off change spreading by less than that (the --full sweep, u_sweep_summary.py:
# 52 stand-off x mouth points at width 70 span d40 0.10 %).
# u-default itself must reproduce SPREAD_DEFAULT within MESH_TOL (re-derive both if the default or the FE changes).
SPREAD_DEFAULT = dict(d70=4.944639, d40=6.205915)
MESH_TOL = .002
SPREAD_LIMIT = {k: round(v * (1 + MESH_TOL), 4) for k, v in SPREAD_DEFAULT.items()}    # d70 4.9545, d40 6.2183
_lock = threading.Lock()


def say(line):
    with _lock:
        print(line, flush=True)


class Gate:
    """One specimen's checks: BEGIN when one starts, PASS / FAIL with its time when it ends; a failure stops the
    specimen's later checks (the worker goes on with the next specimen)."""
    def __init__(self, path):
        self.path, self.name, self.results, self.t0 = path, path.stem, {}, time.monotonic()

    def begin(self, check):
        say(f'BEGIN {self.name} {check}')
        return time.monotonic()

    def end(self, check, start, evidence=None, error=None):
        seconds = time.monotonic() - start
        if error is None and seconds > 30:
            error = f'{seconds:.2f} s exceeds 30 s'
        self.results[check] = dict(seconds=round(seconds, 3), evidence=evidence, **({'error': error} if error else {}))
        say(f'{"FAIL" if error else "PASS"} {self.name} {check} ({seconds:.2f} s){": " + error if error else ""}')
        if error:
            raise AssertionError(f'{check}: {error}')

    def run(self, check, fn):
        start = self.begin(check)
        try:
            evidence = fn()
        except AssertionError as e:
            self.end(check, start, error=str(e)[:1500])
        except Exception as e:  # noqa: BLE001
            self.end(check, start, error=f'crashed: {e!r}\n{traceback.format_exc()[-1500:]}')
        self.end(check, start, evidence)
        return evidence


_ENV = {}


def env_of(filename, functions, constants=(), **extra):
    """A source gate's functions, read once a process (source_checks.load); `extra` must be constant across specimens."""
    key = (filename, tuple(functions), tuple(constants), tuple(sorted(extra)))
    if key not in _ENV:
        _ENV[key] = load(filename, functions, constants, **extra)
    return _ENV[key]


_NEIGHBOURS = {}


def neighbour(filename):
    if filename not in _NEIGHBOURS:
        _NEIGHBOURS[filename] = Part.read(str(ROOT / 'cad/accessories' / f'{filename}.step'))
    return _NEIGHBOURS[filename]


def negative(fn, reason, why=None):
    """A negative: `fn` must fail; with `why` (a regular expression), for that reason only (the ring rule's)."""
    try:
        fn()
    except AssertionError as e:
        if why and not re.search(why, str(e)):
            raise AssertionError(f'negative [{reason}] failed for another reason than /{why}/: {str(e)[:200]}') from e
        return dict(variant=reason, message=str(e)[:300]) if why else reason
    raise AssertionError(f'negative escaped: {reason}')


class Specimen:
    def __init__(self, path):
        self.path, self.name = path, path.stem
        self.record = json.loads(path.with_suffix('.json').read_text())
        self.p, self.code = self.record['requested'], self.record['code']
        self.beyond = self.record.get('beyond')        # a negative built past the offered range: its screen must fail
        self.sweep = self.record.get('sweep')          # a --full sweep point: metrology, the FE and its screens only
        self.shape, self.mesh = Part.read(str(path)), Mesh.Mesh(str(path.with_suffix('.stl')))
        if self.code == 'u-holder':
            u = self.p['u']
            self.d = dict(U.DESIGN, pocket_w=u['pocketWidth'], opening=u['mouthGap'], pocket_d=u['pocketDepth'],
                          back_y=U.PF + u['standOff'], height=u['height'])
        else:
            # the ring as the generator built it (its record's section, bore, mouth, height and reach); whether that section
            # is the rule's is its own check (record_is_rule, section_follows_rule)
            self.ring_beyond = self.record.get('ringBeyond')
            self.d = R.derive(design_of(self.p), fit=0)
            if self.record.get('ringShift'):           # a broken part: the ring moved toward the plate by hand
                self.d['OY'] += self.record['ringShift']


# The generator's ring section record (holderParams.ts RingSection) in ring_holder.py's DESIGN keys.
TS_KEYS = dict(tRoot='t_root', tTip='t_tip', throatR='throat_r', rootRound='root_round', neckHalf='neck_half',
               lipLength='lip_len', topRound='top_round', bedChamfer='bed_chamfer', neckRound='neck_round',
               neckClear='neck_clear', lipAngle='lip_angle', coverTravel='cover_travel')
GENERATOR_STL_SHA256 = 'b89424aac91e7b127d2333058be5d04c7a043d69d06be4c39a4b73d877a75875'   # ring-default.stl, today's


def design_of(p):
    """ring_holder.py's design of the part the generator built: its item, bore, mouth, height, reach and section record."""
    D, sec = p['itemDiameter'], p['ring']['section']
    return dict(R.DESIGN, item_diameter=D, height=p['ring']['height'], reach=p['ring']['reach'], preload=(D - p['bore']) / 2,
                delta=(D - p['mouth']) / 2, taper=(sec['taperStart'], sec['taperEnd']),
                **{py: sec[ts] for ts, py in TS_KEYS.items()})


def record_is_rule(p):
    """The generator's record of its section is the FreeCAD rule's for its item (ring_holder.ring_section, DESIGN's
    unscaled values): the one rule on both sides, so a record of another section (stale, the default's) fails."""
    D, sec = p['itemDiameter'], p['ring']['section']
    rule = R.ring_section(D)
    want = dict(preload=rule['preload'], opening=rule['delta'], height=rule['height'], reach=rule['reach'],
                taperStart=R.DESIGN['taper'][0], taperEnd=R.DESIGN['taper'][1],
                **{ts: rule.get(py, R.DESIGN.get(py)) for ts, py in TS_KEYS.items()})
    bad = {k: (sec.get(k), v) for k, v in want.items() if not abs(sec.get(k, float('nan')) - v) < 1e-9}
    require(not bad, f'the record\'s section is not the rule\'s for Ø{D:g} (generator vs ring_holder.ring_section): {bad}')
    return dict(item_diameter=D, keys=len(want))


def metrology(s):
    shape, mesh, p = s.shape, s.mesh, s.p
    require(shape.isValid() and len(shape.Solids) == 1, 'one valid solid')
    require(mesh.isSolid() and not mesh.hasNonManifolds() and not mesh.hasNonUniformOrientedFacets(), 'closed oriented STL')
    require(abs(mesh.Volume - shape.Volume) < .002 * shape.Volume, 'STEP/STL volume')
    bb = mesh.BoundBox
    require(abs(bb.ZMin) < 1e-6, 'STL on bed')
    require(bb.XLength <= 325 and bb.YLength <= 320 and bb.ZLength <= 320, 'printer bed 325×320×320')
    if s.code == 'u-holder':
        u = p['u']
        measured = U.measure(shape, s.d)
        for key, expected in [('pocket_w', u['pocketWidth']), ('pocket_d', u['pocketDepth']), ('opening', u['mouthGap']),
                              ('back_face_y', U.PF + u['standOff'])]:
            require(abs(measured[key] - expected) < .01, f'{key}: {measured[key]} != {expected}')
        require(abs(measured['collar_z'][1] - U.BED - u['height']) < .01, 'requested height')
        require(len(shape.Shells) == 3, 'two sealed cavities')
    else:
        probe = env_of('ring_holder_check.py', ['measure_ring'])['measure_ring']
        measured = probe(shape, s.d, R.Z0 + s.d['height'] / 2)
        # the bore on its analytic circle (a ray from the item axis), as source_checks.ring_checks: the sampled outline
        # reads a small bore up to 0.006 mm short (Ø15)
        measured['bore_r'] = bore_ray(shape, (0, s.d['OY'], R.Z0 + s.d['height'] / 2), (1, 0, 0))
        require(abs(2 * measured['bore_r'] - p['bore']) < .01, f'requested bore: {2 * measured["bore_r"]:.4f} != {p["bore"]}')
        require(abs(2 * measured['w_r'] - p['mouth']) < .01, 'requested throat')
        head = shape.common(Part.makeBox(300, 300, 100, U.V(-150, U.PF + .01, -30)))
        require(abs(head.BoundBox.ZLength - p['ring']['height']) < .01, 'requested ring height')
    s.record['source_design'] = s.d
    return measured


def printability(s):
    shape, mesh = s.shape, s.mesh
    if s.code == 'ring-holder':
        env = env_of('ring_holder_check.py', ['print_pose'], ['BRIDGE_ZONE', 'OVERHANG_NZ', 'FIRST_LAYERS'])
        return env['print_pose']([(s.code, mesh, shape)])
    islands = env_of('accessories_check.py', ['edge_island_vertices'])['edge_island_vertices']
    env = env_of('hook_shapes_check.py', ['stl_overhangs'], ['BRIDGES', 'STL_TOL_DEG'],
                 LOCK_Y=U.LOCK_Y, edge_island_vertices=islands)
    bad, starts, bed = env['stl_overhangs'](mesh, U.pose_offset(shape))
    require(not bad and not starts, f'STL support-free: steep facets {bad[:3]}, unsupported vertices {starts[:3]}')
    require(bed > 150, 'bed contact')
    return dict(bed_contact_mm2=bed, triangles=mesh.CountFacets)


def placements(s):
    # For these vertical holders the head's XY footprint is constant through lift-off. Use its exact bounding box
    # to prove separation; only intersect actual solids when the boxes meet. The interface is unscaled and narrower.
    shape, p = s.shape, s.p
    head = shape.common(Part.makeBox(300, 300, 100, U.V(-150, U.PF + .01, -30)))
    bb = head.optimalBoundingBox(False, False)
    height = p['u']['height'] if s.code == 'u-holder' else p['ring']['height']
    width = p['u']['pocketWidth'] + 24 if s.code == 'u-holder' else bb.XLength
    rule = 0 if width + 1 <= 90 else height + 51

    def paired(dz, pitch=90):
        gap_x = pitch - bb.XLength
        gap_z = dz - height - 50
        require(gap_x >= 1 - 1e-6 or gap_z >= 1 - 1e-6, f'pair: neither footprint nor full 50 mm lift clears (x {gap_x}, z {gap_z})')
    paired(rule)
    negative(lambda: paired(0, bb.XLength - .1), 'overlapping pair on a narrower pitch')
    if rule:
        negative(lambda: paired(rule - 1), 'height-only separation forgets lift clearance')
    gaps = {}
    for filename in ('hook-j', 'clamp-front', 'clamp-rear', 'cover'):
        ob0 = neighbour(filename).BoundBox
        for sign in (-1, 1):
            # the neighbour moved one pitch along x: only its box is needed (translated exactly)
            xmin, xmax = ob0.XMin + sign * 90, ob0.XMax + sign * 90
            # Empty neighbouring parts are separated throughout the upward lift by the horizontal footprint.
            gap = max(xmin - bb.XMax, bb.XMin - xmax, ob0.YMin - bb.YMax, bb.YMin - ob0.YMax)
            require(gap >= .3, f'neighbour {filename}: horizontal clearance {gap}')
            gaps[f'{filename}/{sign}'] = gap
    return dict(pair_vertical_separation_mm=rule, lift_mm=50, width_mm=width, neighbour_gaps_mm=gaps)


def u_screens(s, fe, strength=None):
    """The generic-load screens on the solved cases: collar stresses (sustained x1, momentary x2), the vertical sag,
    and (non-default holders) the spreading limit; with `strength`, the interface and clamp loads too."""
    env = env_of('u_holder_check.py', ['_fe_screen', '_iface_screen', 'clamp_load'], RH=U,
                 CLAMP_LIMITS=dict(hang_lock=1.6, hang_rod=1.1, set_down=3.1))
    rows = {f'x{factor}': env['_fe_screen'](fe, factor, limits) for factor, limits in [(1, U.SUSTAINED), (2, U.MOMENTARY)]}
    for case, c in fe['cases'].items():
        require(c['down'] <= 2, f'{case}: generic vertical sag {c["down"]:.3f} mm > 2 mm')
    front = fe['cases']['generic-front/none']
    if s.name == 'u-default':
        for k, ref in SPREAD_DEFAULT.items():
            require(abs(front[k] - ref) <= MESH_TOL * ref, f'the default holder {k} {front[k]:.6f} mm is no longer its '
                    f'recorded {ref} mm (within the {100 * MESH_TOL:g} % mesh variation): re-derive SPREAD_DEFAULT')
    for k, limit in SPREAD_LIMIT.items():
        require(front[k] <= limit, f'generic front load spreads {k} {front[k]:.4f} mm, more than the qualified default '
                f'holder ({SPREAD_DEFAULT[k]} mm + {100 * MESH_TOL:g} % mesh variation = {limit} mm)')
    return dict(stress=rows, spread=dict(default=SPREAD_DEFAULT, mesh_tolerance=MESH_TOL, limit=SPREAD_LIMIT,
                                         measured={k: front[k] for k in SPREAD_LIMIT},
                                         margin={k: SPREAD_LIMIT[k] - front[k] for k in SPREAD_LIMIT}), sag_limit_mm=2.0)


def u_mechanics(g, s):
    """FE mesh; both generic cases solved at once (each its own CalculiX in a solver slot) while the interface and clamp
    loads are computed here; then the screens. A beyond-the-range negative solves the front case only and must fail."""
    work = Path(tempfile.mkdtemp(prefix=f'fe-{s.name}-'))
    try:
        cases = GENERIC[:1] if s.beyond else GENERIC
        held = []

        def mesh():
            held.append(U.fe_prepare(s.shape, s.d, work, cases=cases, mus=('none',)))
            return dict(nodes=len(held[0]['X']), elements=len(held[0]['E']), cases=list(cases))
        g.run('FE mesh', mesh)
        job = held[0]
        t0 = time.time()
        blocks, errors, threads = [None] * len(job['steps']), [None] * len(job['steps']), []

        def solve(k):
            name, start = f'FE {job["steps"][k]["case"]}', [None]

            def started():
                start[0] = g.begin(name)
            try:
                blocks[k] = U.fe_solve(job, k, started=started, timeout=30)
                g.end(name, start[0], U.fe_collect(dict(job, steps=[job['steps'][k]]), [blocks[k]], t0)['cases'])
            except AssertionError as e:
                errors[k] = e
            except Exception as e:  # noqa: BLE001
                errors[k] = e
                try:
                    g.end(name, start[0] or g.begin(name), error=f'crashed: {e!r}')
                except AssertionError:
                    pass
        for k in range(len(job['steps'])):
            threads.append(threading.Thread(target=solve, args=(k,)))
            threads[-1].start()
        strength = None
        try:
            if not s.beyond and not s.sweep:
                strength = g.run('interface and clamp loads', lambda: u_loads(s))
        finally:
            for t in threads:
                t.join()
        bad = [e for e in errors if e is not None]
        if bad:
            raise bad[0]
        fe = U.fe_collect(job, blocks, t0)
        if s.beyond:
            reason = g.run('generic-load screen fails (negative)', lambda: u_negative(s, fe))
            return dict(fe=fe, negative=reason)
        screens = g.run('FE screens', lambda: u_screens(s, fe))
        return dict(fe=fe, screens=screens, loads=strength, load_kg=1.2, neck_slope_degrees=30, friction=0,
                    note='Linear beam/FE screens; no load rating. Shallower neck slopes are outside this wedge assumption.')
    finally:
        shutil.rmtree(work, ignore_errors=True)


def u_loads(s):
    strength = U.load_report(s.shape, s.d)
    env = env_of('u_holder_check.py', ['_fe_screen', '_iface_screen', 'clamp_load'], RH=U,
                 CLAMP_LIMITS=dict(hang_lock=1.6, hang_rod=1.1, set_down=3.1))
    env['measured_loads'] = lambda part, design: strength
    env['_iface_screen'](strength, False); env['_iface_screen'](strength, True)
    return dict(clamp=env['clamp_load'](s.shape, s.d), interface=strength)


def u_negative(s, fe):
    try:
        u_screens(s, fe)
    except AssertionError as e:
        return dict(variant=s.beyond, failed_as_required=True, message=str(e)[:400])
    raise AssertionError(f'negative escaped: {s.beyond} passes the generic-load screen')


# The source's seven contact cases (ring_holder.snap_report: nominal friction 0 / 0.3 / 0.5, loose 0 / 0.3, tight 0.5
# centred and 0.5 mm off-centre) and its screens at their limits (ring_holder_check.py strain_limits and snap_hold): snap
# and held strain over all seven, the loose frictionless retention and grip, the nominal pull-out and push, the tight push.
SEVEN = [('nominal', 0.0, 0.0), ('nominal', 0.3, 0.0), ('nominal', 0.5, 0.0), ('loose', 0.0, 0.0), ('loose', 0.3, 0.0),
         ('tight', 0.5, 0.0), ('tight', 0.5, R.OFFSET)]


def ring_cases(s, failures=None):
    """The seven contact cases and their screens (each case its exact symmetry reduction, mechanics_fast); with
    `failures` (a negative), every failure is collected, not raised."""
    model = R.snap_model(s.shape, s.d)
    require(abs(model['b'] - s.p['ring']['height']) < 1e-9, 'mechanics follows requested ring height')
    rows = {}

    def screen(ok, category, message):
        if failures is None:
            require(ok, message)
        elif not ok:
            failures.setdefault(category, message)
    for name, mu, offset in SEVEN:
        kw = dict(R.CASES[name], d_barrel=s.p['itemDiameter'] + (.1 if name == 'tight' else -.1 if name == 'loose' else 0))
        r = summary(model, mu=mu, e=offset, **kw)
        key = f'{name}_mu{mu}_e{offset}'
        screen(r['eps_max'] <= R.STRAIN_SNAP_MAX and r['seat_eps'] <= R.STRAIN_HOLD_MAX, 'snap/held strain',
               f'{key}: snap/held strain {100 * r["eps_max"]:.3f} / {100 * r["seat_eps"]:.3f} %')
        if name == 'tight':
            screen(r['push_max'] <= 80, 'push', f'{key}: push force {r["push_max"]:.1f} N > 80 N')
        if key == 'nominal_mu0.3_e0.0':
            screen(r['push_max'] <= 50, 'push', f'{key}: push force {r["push_max"]:.1f} N > 50 N')
            screen(r['pull_max'] >= 25, 'pull', f'nominal pull-out retention {r["pull_max"]:.2f} N < 25 N')
        if key == 'loose_mu0.0_e0.0':
            screen(r['pull_max'] >= 8, 'retention', f'frictionless retention {r["pull_max"]:.2f} N < 8 N')
            screen(r['hug_per_arm'] >= 2, 'hug', f'grip {r["hug_per_arm"]:.2f} N a side < 2 N')
        rows[key] = r
    require(len(rows) == 7, f'{len(rows)} contact cases run, not the seven')
    s.model = model
    return rows


def ring_entry(s, solver=None):
    """Hand-held entry over the full catch range (ring_holder_check.py snap_entry_range: nominal and tight, 1/3, 2/3 and all
    of the measured mouth's catch, the hand's 4 N/mm), at its 1.5 % limit, on the generator's part. The source's entry
    solver must actually run: every call is counted, and the check fails unless it ran once a row (an
    entry solver replaced by one that raises had left the check passing, never called). `solver`: the negatives' stand-in."""
    env = env_of('ring_holder_check.py', ['snap_entry_range', 'measure_ring'])
    real, calls = R.simulate_entry, []

    def counted(*a, **k):
        calls.append(1)
        return (solver or real)(*a, **k)
    R.simulate_entry = counted
    try:
        ev = env['snap_entry_range'](shape=s.shape, d=s.d, model=s.model)
    finally:
        R.simulate_entry = real
    require(len(calls) == len(ev['rows']) == 6, f'the entry solver ran {len(calls)} times for {len(ev["rows"])} rows, not once for each of six')
    return dict(ev, solver_calls=len(calls))


def ring_entry_negatives(s):
    """Two stand-ins for the entry solver, each required to fail the entry check for its own reason: one that raises (the
    check must not pass on a solver that cannot run) and a sweep that never calls the solver (rows from nowhere)."""
    def raises(*a, **k):
        raise RuntimeError('entry solver stand-in: not run')
    out = {}
    try:
        ring_entry(s, raises)
        raise AssertionError('negative escaped: an entry solver that raises passed the entry check')
    except RuntimeError as e:
        require('not run' in str(e), f'wrong failure: {e}')
        out['a solver that raises'] = str(e)
    real = R.entry_sweep
    def fake(model, d, k_hand=R.K_HAND, offsets=None, cases=('nominal', 'tight'), table=None):
        c = R.catch_range(d)                        # plausible rows over the whole catch range, no solver run
        rows = [dict(case=n, mu=.3, offset=o, k_hand=k_hand, eps=0., push=0., pull=0., barrel_x_max=0., peak_theta_deg=0.)
                for n in cases for o in (c / 3, 2 * c / 3, c)]
        return dict(catch=c, offsets=[c / 3, 2 * c / 3, c], k_hand=k_hand, rows=rows, worst=dict(rows[-1]))
    R.entry_sweep = fake
    try:
        try:
            ring_entry(s)
            raise RuntimeError('negative escaped: an entry sweep that never calls the solver passed')
        except AssertionError as e:
            require('ran 0 times' in str(e), f'wrong failure: {e}')
            out['a sweep that never calls the solver'] = str(e)
    finally:
        R.entry_sweep = real
    return out


def ring_section_record(s):
    """The section the generator built is the rule's for its item, measured on the part and in its record."""
    env = env_of('ring_holder_check.py', ['section_follows_rule'])
    return dict(record=record_is_rule(s.p), measured=env['section_follows_rule'](s.shape, s.d))


def ring_clearances(s):
    """The source's clearances on the generator's part: clamp front, cover (its 4 mm forward + 60 mm down removal),
    rod, item against the clamp, the pump's thin tube example."""
    return ring_env()['clearances'](s.shape, s.d)


def ring_env():
    return env_of('ring_holder_check.py', ['clearances', 'cover_path'], ['EPS', 'COVER_TRAVEL'], FRONT=neighbour('clamp-front'),
                  COVER=neighbour('cover'), REF=neighbour('hook-j'))


def ring_beyond_screens(s):
    """A Ring holder past the offered range (holderCases RingBeyond): every screen run, each failure collected by name;
    the screens its case names must be among them (it is caught where the case says)."""
    failures = {}
    if s.ring_beyond.get('shift'):                  # a ring moved by hand into the cover's path: the cover's path only
        try:
            ring_env()['cover_path'](s.shape)
        except AssertionError as e:
            failures['cover'] = str(e)[:300]
        missing = [w for w in s.ring_beyond.get('expect', []) if w not in failures]
        require(not missing, f'negative escaped: {s.name} is not caught by {missing}')
        return dict(variant=s.ring_beyond, shift_mm=s.record['ringShift'], failures=failures)
    for category, fn in (('section', lambda: env_of('ring_holder_check.py', ['section_follows_rule'])['section_follows_rule'](s.shape, s.d)),
                         ('record', lambda: record_is_rule(s.p)), ('cover', lambda: ring_clearances(s))):
        try:
            fn()
        except AssertionError as e:
            failures[category] = str(e)[:300]
    ring_cases(s, failures)
    probe = env_of('ring_holder_check.py', ['measure_ring'])['measure_ring'](s.shape, s.d, R.Z0 + s.d['height'] / 2)
    if probe['wrap'] < 235.0:
        failures['wrap'] = f'wrap {probe["wrap"]:.1f} deg < 235'
    bearing = s.shape.common(Part.makeBox(200, 200, 100, U.V(-100, R.PLATE_FRONT_Y + s.d['extension'], -50)))
    top = sum(f.Area for f in bearing.Faces if abs(f.BoundBox.ZMin - (R.Z0 + s.d['height'])) < 1e-6 and f.BoundBox.ZLength < 1e-6)
    if not top > 120:
        failures['head bearing face'] = f'head bearing face {top:.1f} mm² <= 120'
    for f in ring_checks(s.shape, s.d, s.p['itemDiameter'], s.model)['failures']:
        failures.setdefault(f.split(':')[0], f[:300])
    want = s.ring_beyond.get('expect', [])
    missing = [w for w in want if w not in failures]
    require(not missing, f'negative escaped: {s.name} is not caught by {missing} (failures: {sorted(failures)})')
    return dict(variant=s.ring_beyond, expected=want, failures=failures)


def default_stl_bytes(s, data=None):
    """The generator's default Ring holder STL is today's, byte for byte (its digest pinned before the ring rule)."""
    data = s.path.with_suffix('.stl').read_bytes() if data is None else data
    digest = hashlib.sha256(data).hexdigest()
    require(digest == GENERATOR_STL_SHA256, f'the default Ring holder STL drifted: {digest[:12]} != {GENERATOR_STL_SHA256[:12]}')
    return dict(sha256=digest, bytes=len(data))


def ring_envelope(s):
    envelope = ring_checks(s.shape, s.d, s.p['itemDiameter'], s.model)
    require(not envelope['failures'], str(envelope['failures']))
    return envelope


def ring_negative_height():
    thin, td = R.build_shape(dict(R.DESIGN, height=30))
    failure = ring_checks(thin, td, td['item_diameter'], R.snap_model(thin, td))
    require(bool(failure['failures']), '30 mm ring height must fail the same mechanics screen')
    return dict(variant='30 mm ring height', failures=failure['failures'])


def ring_negative_diameter(diameter, case, mu, offset):
    # the default section (DESIGN's) at another item: at Ø30 the section reused for a smaller ring (the ring rule)
    excluded, ed = R.build_shape(dict(R.DESIGN, item_diameter=diameter, height=37, reach=53.2))
    em = R.snap_model(excluded, ed)
    kw = dict(R.CASES[case], d_barrel=diameter + (.1 if case == 'tight' else -.1))
    screen = summary(em, mu=mu, e=offset, **kw)
    reason = 'push above 80 N' if diameter == 30 else 'frictionless pull below 8 N'
    require(screen['push_max'] > 80 if diameter == 30 else screen['pull_max'] < 8, f'{diameter} mm exclusion escaped')
    return dict(variant=f'item diameter {diameter} mm', reason=reason, measured=screen)


SOURCES = [Path(__file__), ROOT / 'scripts/u_holder.py', ROOT / 'scripts/ring_holder.py', ROOT / 'scripts/ring_holder_check.py',
           HERE / 'mechanics_fast.py', HERE / 'source_checks.py']


def check(path):
    g, held = Gate(path), []

    def read():
        held.append(Specimen(path))
        return dict(volume=held[0].shape.Volume, triangles=held[0].mesh.CountFacets, beyond=held[0].beyond)
    g.run('read', read)
    s = held[0]
    if not (s.code == 'ring-holder' and s.ring_beyond and s.ring_beyond.get('shift')):   # (a ring moved by hand: no request)
        g.run('metrology', lambda: metrology(s))
    if s.code == 'ring-holder' and s.ring_beyond:
        g.run('screens catch it (negative)', lambda: ring_beyond_screens(s))
    elif s.beyond or s.sweep:
        g.results['mechanics'] = u_mechanics(g, s)
    else:
        g.run('STL support-free', lambda: printability(s))
        g.run('neighbours and pairs', lambda: placements(s))
        if s.code == 'u-holder':
            g.results['mechanics'] = u_mechanics(g, s)
        else:
            g.run('section and its record are the rule', lambda: ring_section_record(s))
            g.run('seven contact cases', lambda: ring_cases(s))
            if s.p['itemDiameter'] < R.RULE_FULL:   # below Ø35 here (from Ø35 up: run.py ring-entry's fit corners, the audit)
                g.run('hand entry, full catch range', lambda: ring_entry(s))
                if path.stem == f'ring-{R.RING_ITEM_RANGE[0]:g}':
                    g.run('negative entry solvers never run', lambda: ring_entry_negatives(s))
            g.run('envelope screens', lambda: ring_envelope(s))
            g.run('cover path, rod and item clearances', lambda: ring_clearances(s))
            if path.stem == 'ring-default':
                g.run('default STL byte for byte', lambda: default_stl_bytes(s))
                g.run('negative default STL with one byte changed', lambda: negative(lambda: default_stl_bytes(
                    s, (lambda b: b[:200] + bytes([b[200] ^ 1]) + b[201:])(s.path.with_suffix('.stl').read_bytes())),
                    'one byte changed', r'^the default Ring holder STL drifted: '))
                g.run('negative stale section record (the default\'s section for Ø25)', lambda: negative(lambda: record_is_rule(
                    dict(s.p, itemDiameter=25.0)), 'the default section recorded for a Ø25 ring',
                    r"^the record's section is not the rule's for Ø25 "))
                g.run('negative 30 mm ring height', ring_negative_height)
                g.run('negative default section on a Ø30 ring (item diameter 30 mm)', lambda: ring_negative_diameter(30, 'tight', .5, .5))
                g.run('negative item diameter 45 mm', lambda: ring_negative_diameter(45, 'loose', 0, 0))
    elapsed = time.monotonic() - g.t0
    report = dict(case=path.stem, seconds=elapsed, gates=g.results, source_sha256={
        str(f.relative_to(ROOT)) if f.is_relative_to(ROOT) else str(f): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in SOURCES + [path]}, ok=True)
    path.with_suffix('.checks.json').write_text(json.dumps(report, indent=1, default=lambda v: v.tolist() if isinstance(v, np.ndarray) else float(v)) + '\n')
    say(f'ALL PASS {path.stem} ({elapsed:.2f} s)')


def main():
    failed = False
    say('READY')
    paths = [a for a in sys.argv[1:] if a != '--serve']
    if not paths and '--serve' not in sys.argv:        # nothing to check is never a pass
        sys.exit('FAIL holder_check.py: name a STEP file, or --serve')
    for a in paths:
        try:
            check(Path(a).resolve())
        except AssertionError:
            failed = True
    if '--serve' in sys.argv:
        for line in sys.stdin:
            if line.strip():
                try:
                    check(Path(line.strip()).resolve())
                except AssertionError:
                    failed = True
            say('IDLE')
        say('BYE')                                     # the end of its input: the runner asked it to finish
    sys.exit(1 if failed else 0)


main()
