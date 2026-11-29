"""The page's hero spec: scenes.spec()'s two room cameras ('room', 'room_m', all three states), what fc_extract.py
extracts for the hero drawings and collide.py checks. build.sh and check.sh write it to the cache.

    python pipeline/hero_spec.py <out.json>
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scenes

s = scenes.spec()
json.dump(dict(s, scenes={k: s['scenes'][k] for k in ('room', 'room_m')}), open(sys.argv[1], 'w'))
