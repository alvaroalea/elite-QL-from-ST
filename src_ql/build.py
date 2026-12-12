"""Build the Sinclair QL port of the original Atari ST Elite (Python 3.10+).

Game modules: vasm + vlink (bundled in the root tools folder), linked twice at two
different bases to derive the relocation table. Host: XTC68 qcc (from PATH, or --qcc).
Disk image: qltools (from PATH, or --qltools).

Outputs: output_ql/<name>/ (QDOS files) and output_ql/<name>.img (720 KB QL floppy).
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

sys.dont_write_bytecode = True  # keep tools/ free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
import qlassets  # noqa: E402

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT.parent / 'tools'
BUILD = ROOT / 'build'
OUTPUT = ROOT.parent / 'output_ql'
WIN = os.name == 'nt'
BASES = (0x10000000, 0x20000000)
ASSET_FILES = {  # QDOS name used by the game -> source copied unchanged from assets/
    'dcos_dat': 'DCOS.DAT', 'dsin_dat': 'DSIN.DAT',
}
SCREEN_FILES = {'cockpit_pc1': 'cockpit', 'textscr_pc1': 'textscr', 'texture_pc1': 'texture',
                'logo_pc1': 'logo'}  # converted by tools/qlassets.py (gfx/ workflow)
FLAGS = ['-m68000', '-no-opt', '-align', '-allmp', '-spaces', '-nocase',
         '-nowarn=40', '-nowarn=41', '-nowarn=62']
VENDOR = ROOT / 'vendor' / 'QL_GamesAPI'


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(command, log, cwd=BUILD, strict=True):
    result = subprocess.run([str(arg) for arg in command], cwd=cwd,
                            capture_output=True, text=True, errors='replace')
    output = result.stdout + result.stderr
    (BUILD / log).write_text(output, encoding='utf-8')
    if result.returncode:
        raise RuntimeError(f'Command failed ({result.returncode}): {command[0]}\n{output}')
    if strict and re.search(r'^(?:warning|error|fatal error)\s+\d+', output, re.M | re.I):
        raise RuntimeError(f'Unexpected assembler diagnostic; see {BUILD / log}\n{output}')
    return output


def symbols(map_text):
    result = {}
    for value, name in re.findall(r'^\s+0x([0-9a-f]+) ([^: ]+):', map_text, re.M):
        value = int(value, 16)
        result[name] = None if name in result and result[name] != value else value
    return result


def default_tool(name):
    exe = TOOLS / (name + ('.exe' if WIN else ''))
    return exe if exe.is_file() else Path(shutil.which(name) or name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vasm', type=Path, default=default_tool('vasmm68k_mot'))
    parser.add_argument('--vlink', type=Path, default=default_tool('vlink'))
    parser.add_argument('--qcc', default=shutil.which('qcc') or 'qcc')
    parser.add_argument('--qltools', default=shutil.which('qltools') or 'qltools')
    parser.add_argument('--outputname', default='ELITE')
    parser.add_argument('--noprotect', choices=('yes', 'no'), default='no')
    args, extra = parser.parse_known_args()
    for item in extra:  # outputname=NAME, as in the other trees
        key, _, value = item.partition('=')
        check(key in ('outputname', 'noprotect') and value, f'Unknown option: {item}')
        check(key != 'noprotect' or value in ('yes', 'no'), 'noprotect=yes|no')
        setattr(args, key, value)
    args.vasm, args.vlink = args.vasm.resolve(), args.vlink.resolve()
    BUILD.mkdir(parents=True, exist_ok=True)
    game = OUTPUT / args.outputname
    game.mkdir(parents=True, exist_ok=True)
    modules = (ROOT / 'modules.txt').read_text().split()

    defines = [f'-Dnoprotect={int(args.noprotect == "yes")}']

    def assemble(name, fmt='vobj', output=None, extension='.m68'):
        output = output or BUILD / (name + '.o')
        run([args.vasm, *FLAGS, *defines, '-F' + fmt, '-I' + str(BUILD), '-I' + str(ROOT / 'asm'),
             '-o', output, ROOT / 'asm' / (name + extension)], name + '.log')

    # 2D assets (gfx/Original -> gfx/QL-PNG, gfx/QL-Manual wins) and the colour table.
    print('Converting 2D assets (gfx/QL-Manual overrides gfx/QL-PNG)...')
    (BUILD / 'qlpalmap.inc').write_text(qlassets.palmap_inc())
    assets = qlassets.Assets(ROOT)
    (BUILD / 'qlfont.inc').write_text(qlassets.font(assets, (ROOT / 'assets' / 'FONT.DAT').read_bytes()))
    data_files = {}
    for qname, name in SCREEN_FILES.items():
        data_files[qname] = assets.screen(name, (ROOT / 'assets' / qlassets.SCREENS[name]).read_bytes())
    st_bitmaps = (ROOT / 'assets' / 'BITMAPS.IMG').read_bytes()
    game_palette = list(struct.unpack_from('>16H', (ROOT / 'assets' / 'COCKPIT.PC1').read_bytes(), 2))
    data_files['bitmaps_img'] = qlassets.bitmaps(assets, st_bitmaps,
                                                 (ROOT / 'asm' / 'bitlist.m68').read_text(), game_palette)
    if assets.manual_used:
        print('  hand-retouched: ' + ', '.join(assets.manual_used))
    sizes = {'__TEXTSCR_SIZE__': 'textscr_pc1', '__TEXTURE_SIZE__': 'texture_pc1',
             '__LOGO_SIZE__': 'logo_pc1', '__COCKPIT_SIZE__': 'cockpit_pc1',
             '__BITMAPS_SIZE__': 'bitmaps_img'}

    objects = modules + ['qlos', 'qlgfx', 'workspace']
    print(f'Assembling {len(modules)} game modules and the QL interface...')
    print('Novella question: ' + ('disabled' if args.noprotect == 'yes' else 'enabled'))
    for name in objects:
        assemble(name)

    template = (ROOT / 'elite.ld').read_text()
    images, maps = [], []
    for i, base in enumerate(BASES):
        script = BUILD / f'elite-{i}.ld'
        text = template.replace('__BASE__', hex(base))
        for key, qname in sizes.items():
            text = text.replace(key, str((len(data_files[qname]) + 3) & ~3))
        script.write_text(text)
        image = BUILD / f'elite-{i}.img'
        maps.append(symbols(run([args.vlink, '-brawbin1', '-T', script, '-M', '-o', image,
                                 *(BUILD / (n + '.o') for n in objects)], f'elite-{i}.map')))
        images.append(image.read_bytes())
    a, b = images
    syms = maps[0]
    check(len(a) == len(b), 'Link passes differ in size')
    delta = BASES[1] - BASES[0]
    relocs, pos = [], 0
    while pos < len(a):
        if a[pos] == b[pos]:
            pos += 1
            continue
        start = pos & ~1
        check(start + 4 <= len(a), f'Unrelocatable difference at {start:#x}')
        va, vb = struct.unpack_from('>I', a, start)[0], struct.unpack_from('>I', b, start)[0]
        check(vb - va == delta and BASES[0] <= va, f'Non 32-bit relocation at {start:#x}')
        check(start % 2 == 0, f'Odd relocation at {start:#x}')
        relocs.append(start)
        pos = start + 4
    base = BASES[0]
    image = bytearray(a)
    for off in relocs:  # relocate to base 0
        struct.pack_into('>I', image, off, struct.unpack_from('>I', image, off)[0] - base)
    image_size = len(image)
    total = syms['ql_end'] - base
    check(syms['ql_end'] - syms['st_screen'] == 2 * (32768 + 256) and syms['other_screen'] > syms['ram_end'],
          'The screen buffers must be the last 2 x 33024 bytes (host SCREENS_TAIL)')
    check(syms['vars'] + syms['var_size'] == syms['ram_end'], 'Invalid variable area')
    for name, size in syms.items():
        if name.endswith('_used') and name[:-5] + '_vsize' in syms:
            check(size <= syms[name[:-5] + '_vsize'] * 2, f'Variable area overflow: {name}')
    entry = syms['ql_entry'] - base
    cks_start, cks_end = syms['checksum_start'] - base, syms['checksum_end'] - base
    patch = 0
    if syms.get('use_novella') and 'checksum_expected' in syms:
        patch = syms['checksum_expected'] - base
        check(image[patch:patch + 2] == b'\x3d\x7c', 'Unexpected instruction at checksum_expected')
        patch += 2
    header = b'EQL1' + struct.pack('>7I', image_size, total - image_size, entry, len(relocs),
                                   cks_start, cks_end, patch)
    blob = header + b''.join(struct.pack('>I', r) for r in relocs) + image
    (game / 'elite_bin').write_bytes(blob)
    print(f'Linked game image: {image_size:,} bytes code/data, {total - image_size:,} bytes '
          f'workspace, {len(relocs):,} relocations; needs {total / 1024:.0f} KB.')

    # Data files: object data, the unchanged trig tables and the converted 2D assets.
    assemble('objects', 'bin', game / 'objects_img')
    for qname, src in ASSET_FILES.items():
        shutil.copyfile(ROOT / 'assets' / src, game / qname)
    for qname, data in data_files.items():
        (game / qname).write_bytes(data)

    # Host (XTC68). qcc mangles paths containing underscores, so the sources are
    # copied into one build folder and compiled there with plain relative names.
    host = ROOT / 'host'
    hsrc = BUILD / 'hostsrc'
    hsrc.mkdir(exist_ok=True)
    sources = [host / 'host.c', host / 'hostasm.s', VENDOR / 'qlsound' / 'src' / 'psg_board.c',
               VENDOR / 'qlsound' / 'src' / 'psg_play.c', VENDOR / 'qlsound' / 'include' / 'psg.h',
               *(VENDOR / 'qlmouse' / 'src' / n for n in ('qlmouse.c', 'qlmouse_ptr.c', 'qlmouse_hw.s',
                                                          'qlmouse_int.h')),
               VENDOR / 'qlmouse' / 'include' / 'qlmouse.h']
    for src in sources:
        shutil.copyfile(src, hsrc / src.name)
    (hsrc / 'elite').unlink(missing_ok=True)       # qcc can exit with 0 after an error
    run([args.qcc, '-O', '-DPLAT_QL', '-I.', '-o', 'elite',
         *(s.name for s in sources if s.suffix != '.h')], 'host.log', cwd=hsrc, strict=False)
    check((hsrc / 'elite').exists(), f'host compilation failed, see {BUILD / "host.log"}')
    shutil.copyfile(hsrc / 'elite', BUILD / 'elite')
    shutil.copyfile(BUILD / 'elite', game / 'elite')
    (game / 'boot').write_bytes(
        b'10 REMark Elite for the Sinclair QL: change dev$ if the game is on another drive\n'
        b'20 dev$="flp1_"\n30 EXEC_W dev$&"elite"\n')

    # QL floppy image (720 KB), written from the output folder so the names stay short.
    disk = OUTPUT / f'{args.outputname}.img'
    if disk.exists():
        disk.unlink()
    files = ['elite', 'boot', 'elite_bin', 'objects_img', *ASSET_FILES, *data_files]
    run([args.qltools, disk, '-fdd', 'ELITE'], 'disk.log', cwd=game, strict=False)
    run([args.qltools, disk, '-W', *files], 'disk.log', cwd=game, strict=False)
    listing = run([args.qltools, disk, '-d'], 'disk-dir.log', cwd=game, strict=False)
    for name in files:
        check(re.search(rf'^{re.escape(name)}\s', listing, re.M), f'{name} missing from {disk}')
    report = {'image_bytes': image_size, 'workspace_bytes': total - image_size,
              'relocations': len(relocs), 'entry': entry, 'runtime_tested': False,
              'files': {n: (game / n).stat().st_size for n in files}}
    (BUILD / 'verification.json').write_text(json.dumps(report, indent=2) + '\n')
    print(f'Distribution: {game}\nQL floppy image: {disk}')


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        print(f'Build failed: {exc}', file=sys.stderr)
        sys.exit(1)
