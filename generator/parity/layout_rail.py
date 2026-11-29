"""Rail C's split rule against RC's own: scripts/rail_clamp.py wall_pieces(n) for n = 1 .. 10 (RC's K_MAX 3, its PITCH
and END) and the generator's layouts (out/rail/build.json datums ALL_LAYOUTS, at RC's defaults: pitch 90, 300 mm bed)
must be the same pieces: codes, rods, extents, end kinds, dummy grooves. FreeCAD's Python (rail_clamp imports FreeCAD):

    /Applications/FreeCAD.app/Contents/Resources/bin/python parity/layout_rail.py [--out out]

Negative, every run: RC's split at K_MAX 2 must differ. Exits 1 on a difference or a negative that does not fail.
"""
import json
import os
import sys
import time
from pathlib import Path

T0 = time.time()
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'scripts'))
import rail_clamp as RC  # noqa: E402


def norm(pieces):
    return [dict(code=p['code'], rods=[round(x, 6) for x in p['rods']], x0=round(p['x0'], 6), x1=round(p['x1'], 6),
                 left=p['left'], right=p['right'], grooves=[round(g, 6) for g in p['grooves']]) for p in pieces]


def main():
    out = Path(sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else os.environ.get('DOWEL_OUT', HERE.parent / 'out')).resolve()
    build = json.loads((out / 'rail' / 'build.json').read_text())
    d = build['datums']
    assert d['PITCH'] == RC.PITCH and d['MAX_LEN'] == RC.L_MAX and d['HW'] == RC.END, 'build.json not at RC defaults'
    gen = {l['n']: norm(l['pieces']) for l in d['ALL_LAYOUTS']}
    bad = []
    for n in range(1, 11):
        fc = norm(RC.wall_pieces(n))
        if fc != gen.get(n):
            bad.append(f'n={n}: RC {[p["code"] for p in fc]} vs generator {[p["code"] for p in gen.get(n, [])]}')
        print(f'{"PASS" if fc == gen.get(n) else "FAIL"} n={n}: {" + ".join(p["code"] for p in fc)}')
    k_max = RC.K_MAX
    RC.K_MAX = 2
    neg = [n for n in range(1, 11) if norm(RC.wall_pieces(n)) != gen.get(n)]
    RC.K_MAX = k_max
    ok_neg = bool(neg)
    print(f'{"PASS" if ok_neg else "FAIL"} negative: RC at K_MAX 2 differs at n = {neg}')
    status = 'PASS' if not bad and ok_neg else 'FAIL'
    (out / 'rail' / 'parity-layout.json').write_text(json.dumps(dict(status=status, differences=bad, negative_differs_at=neg,
                                                                     seconds=round(time.time() - T0, 1)), indent=1) + '\n')
    print(f'{status} parity-layout rail: RC wall_pieces(1..10) {"=" if not bad else "!="} the generator\'s split '
          f'({time.time() - T0:.1f} s)')
    sys.exit(0 if status == 'PASS' else 1)


if __name__ == '__main__':
    main()
