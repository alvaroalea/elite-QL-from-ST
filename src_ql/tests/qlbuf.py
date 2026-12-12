"""Render the game's two QL buffers and the QL screen from a RAM dump (qlemu dump:<file>)."""
import sys, struct
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qlsym
QL = [(0,0,0),(0,0,255),(255,0,0),(255,0,255),(0,255,0),(0,255,255),(255,255,0),(255,255,255)]

def render(data):
    img = np.zeros((256, 256, 3), np.uint8)
    for y in range(256):
        for x in range(256):
            w = y * 128 + (x // 4) * 2
            s = 6 - 2 * (x % 4)
            ev, od = data[w], data[w + 1]
            c = (4 if ev >> (s + 1) & 1 else 0) | (2 if od >> (s + 1) & 1 else 0) | (od >> s & 1)
            img[y, x] = QL[c]
    return Image.fromarray(img).resize((512, 256), Image.NEAREST)

ram = (qlsym.ROOT / 'build/emu/shots' / sys.argv[1]).read_bytes()
syms = qlsym.symbols(); base = qlsym.find_base(ram)
vars_ = syms['vars'] - qlsym.BASE0 + base
def rd32(a): return struct.unpack('>I', ram[a - 0x20000:a - 0x20000 + 4])[0]
for name in ('screen1_ptr', 'screen2_ptr'):
    a = rd32(vars_ + syms[name]); print(name, hex(a))
    render(ram[a - 0x20000:a - 0x20000 + 32768]).save(qlsym.ROOT / f'build/emu/shots/{name}.png')
render(ram[0:32768]).save(qlsym.ROOT / 'build/emu/shots/qlscreen.png')
print('scr_base', hex(rd32(vars_ + syms['scr_base'])), 'visible', hex(rd32(syms['qg_visible'] - qlsym.BASE0 + base)))
