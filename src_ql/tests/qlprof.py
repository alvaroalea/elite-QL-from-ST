"""Summarise build/emu/shots/profile.json by game routine (needs a RAM dump to find the base)."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qlsym
ROOT = Path(__file__).resolve().parents[1]
prof = json.loads((ROOT / 'build/emu/shots/profile.json').read_text())
ram = (ROOT / 'build/emu/shots' / sys.argv[1]).read_bytes()
base = qlsym.find_base(ram)
text = (ROOT / 'build' / 'elite-0.map').read_text()
labels = sorted((int(v, 16) - qlsym.BASE0 + base, n) for v, n in re.findall(r'^\s+0x([0-9a-f]+) ([^: ]+):', text, re.M)
                if int(v, 16) >= qlsym.BASE0)
import bisect
keys = [a for a, _ in labels]
total = prof['elapsed_cycles']
by = {}
for e in prof['entries']:
    a = e['address']
    i = bisect.bisect_right(keys, a) - 1
    name = labels[i][1] if i >= 0 and a < base + 0x16000 else ('ROM/host' if a < 0x20000 or a < base else 'host/other')
    by[name] = by.get(name, 0) + e['cycles']
print(f'elapsed {total:,} cycles ({total/7.5e6:.2f} s at 7.5 MHz)')
for name, c in sorted(by.items(), key=lambda x: -x[1])[:30]:
    print(f'{c/total*100:6.2f}%  {name}')
