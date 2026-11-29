"""Shared provenance for the two halves of an unchanged source entry simulation."""
import hashlib
from pathlib import Path


def signature(path,case,fraction):
    path=Path(path)
    source=Path(__file__).resolve().parents[4]/'scripts/ring_holder.py'
    h=hashlib.sha256()
    for p in (source,path,path.with_suffix('.json')):h.update(p.read_bytes())
    h.update(f'{case}:{float(fraction)}'.encode())
    return h.hexdigest()
