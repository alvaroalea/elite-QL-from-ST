"""Inspect game variables in a RAM dump made by qlemu.py (dump:<file>)."""
import re, struct, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
BASE0 = 0x10000000

def symbols():
    text = (ROOT / 'build' / 'elite-0.map').read_text()
    out = {}
    for v, n in re.findall(r'^\s+0x([0-9a-f]+) ([^: ]+):', text, re.M):
        out.setdefault(n, int(v, 16))
    return out

def find_base(ram):
    """Load address of the game image: search for a relocation-free 64-byte window."""
    img = (ROOT.parent / 'output_ql' / 'ELITE' / 'elite_bin').read_bytes()
    nrel = struct.unpack('>I', img[16:20])[0]
    rel = set(struct.unpack_from(f'>{nrel}I', img, 32))
    code = img[32 + 4 * nrel:]
    for off in range(0x1000, len(code) - 64, 0x100):
        if any(r + 4 > off and r < off + 64 for r in range(off - 4, off + 64) if r in rel):
            continue
        sig = code[off:off + 64]
        i = ram.find(sig)
        if i >= 0 and ram.find(sig, i + 1) < 0:
            return 0x20000 + i - off
    return None


if __name__ == '__main__':
    ram = (ROOT / 'build' / 'emu' / 'shots' / sys.argv[1]).read_bytes()
    syms = symbols(); base = find_base(ram); print('base', hex(base))
    def rd(addr, n): return ram[addr - 0x20000: addr - 0x20000 + n]
    vars_ = syms['vars'] - BASE0 + base
    for item in sys.argv[2:]:
        name, _, size = item.partition(':'); size = int(size or 4)
        if name in syms:
            v = syms[name]
            addr = v - BASE0 + base if v >= BASE0 else vars_ + v   # rs offsets are relative to vars
            print(f'{name:16s} @{addr:06x}: {rd(addr, size).hex()}')
        else:
            print(name, 'unknown')
