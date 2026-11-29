"""The site's venv as requirements.txt pins it, asked of the interpreter itself (lib.sh's need_venv runs it before every
script; about 0.05 s):
  - it is a venv, and its Python is PYTHON_VERSION (sys.version_info, not the venv's config);
  - its installed distributions (the .dist-info and .egg-info in its site-packages) are exactly requirements.txt's:
    none missing, none extra (pip / setuptools neither: setup.sh installs none), each at its pinned version;
  - each distribution's files are in place: every path its RECORD lists is a regular file (missing, or a directory in
    a file's place, fails; no hashes: that would take seconds).

    python -I -S venv_check.py requirements.txt 3.14.7
    (-I: no user site, no PYTHONPATH; -S: no site module, the venv's site-packages read here directly: faster, and
     nothing a .pth file adds runs first)

Prints one line a problem and exits 1, or exits 0 silently. Its negatives: venv_negatives.sh.
"""
import os, sys


def norm(name):                                  # PEP 503 (re.sub(r'[-_.]+', '-', name).lower(), without importing re)
    n = name.lower().replace('_', '-').replace('.', '-')
    while '--' in n:
        n = n.replace('--', '-')
    return n


def headers(path):
    """Name and Version from a METADATA / PKG-INFO file (its header ends at the first blank line)"""
    got = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            if not line.strip():
                break
            key, _, value = line.partition(':')
            if key in ('Name', 'Version') and key not in got:
                got[key] = value.strip()
    return got.get('Name', ''), got.get('Version', '')


def recorded(record):
    """the paths a RECORD lists (rows of path,hash,size: the path may hold commas, quoted then)"""
    for line in record.splitlines():
        if line.strip():
            path = line.rsplit(',', 2)[0]
            if len(path) > 1 and path[0] == path[-1] == '"':
                path = path[1:-1].replace('""', '"')
            yield path


req, want_py = sys.argv[1], sys.argv[2]
pins = {}
for line in open(req):
    line = line.split('#')[0].strip()
    if line:
        name, _, version = line.partition('==')
        pins[norm(name)] = version.strip()

out = []
have_py = '.'.join(map(str, sys.version_info[:3]))
if have_py != want_py:
    out.append(f'Python {have_py}, not {want_py} ({sys.executable})')
if sys.prefix == sys.base_prefix:
    out.append(f'{sys.executable} is not a venv')
site = os.path.join(sys.prefix, 'lib', f'python{sys.version_info[0]}.{sys.version_info[1]}', 'site-packages')
have = {}                                        # name: [(version, its .dist-info folder or None for an .egg-info)]
try:
    entries = sorted(os.listdir(site))
except OSError:
    entries = []
    out.append(f'no site-packages at {site}')
for e in entries:
    full = os.path.join(site, e)
    if e.endswith('.dist-info') and os.path.isdir(full):
        meta = os.path.join(full, 'METADATA')
        name, version = headers(meta) if os.path.isfile(meta) else (e[:-len('.dist-info')], '?')
        have.setdefault(norm(name), []).append((version, full))
    elif e.endswith('.egg-info'):
        info = os.path.join(full, 'PKG-INFO') if os.path.isdir(full) else full
        name, version = headers(info) if os.path.isfile(info) else (e[:-len('.egg-info')], '?')
        have.setdefault(norm(name), []).append((version, None))
for name, want in sorted(pins.items()):
    ds = have.get(name)
    if not ds:
        out.append(f'{name}: missing (pinned {want})')
        continue
    versions = sorted({v for v, _ in ds})
    if versions != [want]:
        out.append(f'{name}: {" and ".join(versions)} installed, pinned {want}')
    for _, d in ds:
        rec = os.path.join(d, 'RECORD') if d else None
        if not rec or not os.path.isfile(rec):
            out.append(f'{name}: no RECORD (not installed by a package installer)')
            continue
        with open(rec, encoding='utf-8', errors='replace') as fh:
            bad = [p for p in recorded(fh.read()) if not os.path.isfile(os.path.join(site, p))]
        if bad:
            first = os.path.join(site, bad[0])
            out.append(f'{name}: {len(bad)} of its recorded files missing or not a file, e.g. {bad[0]}'
                       f' ({"a directory" if os.path.isdir(first) else "missing"})')
for name in sorted(set(have) - set(pins)):
    out.append(f'{name}: installed ({have[name][0][0]}) but not in requirements.txt')
for p in out:
    print(p)
sys.exit(1 if out else 0)
