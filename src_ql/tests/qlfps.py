"""Frames shown between two RAM dumps made by qlemu.py (QG_FRAMES counter).

  python3 src_ql/tests/qlfps.py <dump1> <dump2> <seconds between them>
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qlsym

syms = qlsym.symbols()
counts = []
for name in sys.argv[1:3]:
    ram = (qlsym.ROOT / 'build' / 'emu' / 'shots' / name).read_bytes()
    addr = syms['qg_frames'] - qlsym.BASE0 + qlsym.find_base(ram)
    counts.append(struct.unpack('>I', ram[addr - 0x20000:addr - 0x20000 + 4])[0])
secs = float(sys.argv[3])
print(f'{counts[1] - counts[0]} frames in {secs:g} s = {(counts[1] - counts[0]) / secs:.2f} fps')
