"""Private sQLux runner for testing the QL port (never the user's emulator session).

Creates src_ql/build/emu with its own sqlux.ini, ROM copies and a copy of the QL floppy
image, starts sQLux headless (SDL dummy video and audio) through the sQLux MCP launcher
module, and runs a small script of actions:

  python3 src_ql/tests/qlemu.py wait:8 key:F1 wait:20 shot:boot.png key:1 wait:5 shot:a.png

Actions: wait:<seconds>, key:<SDL name>[+shift|+ctrl|+alt], shot:<png> (saved in
build/emu/shots), mem:<hexaddr>:<len> (hex dump), mmove:<dx>,<dy> (relative mouse move),
mbtn:<left|right|middle,...|none> (mouse buttons held). Environment: SQLUX (executable),
SQLUX_MCP (launcher script), SQLUX_ROMS (ROM folder), QL_MOUSE=QIMSI|QIMI|ICE (emulated
mouse; QIMSI replaces the TK2 ROM in the ROM port).
"""
import importlib.util
import base64
import os
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
EMU = ROOT / 'build' / 'emu'
HOME = Path.home()
SQLUX = Path(os.environ.get('SQLUX', HOME / 'src/sQLux-mcp/build/sqlux'))
LAUNCHER = Path(os.environ.get('SQLUX_MCP', HOME / 'src/sQLux-mcp/tools/sqlux-mcp.py'))
ROMS = Path(os.environ.get('SQLUX_ROMS', HOME / 'src/sQLux-mcp/build/roms'))
DISK = ROOT.parent / 'output_ql' / 'ELITE.img'

INI = """SYSROM = MIN198.rom
ROMPORT = TK236.rom
SOUND = 4
QSROM = Qsound_V1.94.rom
QSFREC = 750000
RAMTOP = 768
SPEED = {speed}
FAST_STARTUP = 1
SKIP_BOOT = 0
IPC_ROM = Hermes2_20_rom
BOOT_DEVICE = flp1
DEVICE = flp1,floppy.img,qdos-native
SHADER = 0
FILTER = 0
"""


def load_launcher():
    spec = importlib.util.spec_from_file_location('sqlux_mcp', LAUNCHER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(actions):
    speed = os.environ.get('QL_SPEED', '1.0')
    (EMU / 'roms').mkdir(parents=True, exist_ok=True)
    (EMU / 'shots').mkdir(exist_ok=True)
    for rom in ('MIN198.rom', 'TK236.rom', 'Qsound_V1.94.rom', 'Hermes2_20_rom'):
        shutil.copyfile(ROMS / rom, EMU / 'roms' / rom)
    ini = INI.format(speed=speed)
    mouse = os.environ.get('QL_MOUSE')
    if mouse:
        ini += f'MOUSE = {mouse}\n'
        if mouse.upper() == 'QIMSI':
            ini = ini.replace('ROMPORT = TK236.rom\n', '')
    if os.environ.get('QL_NOIPCROM'):
        ini = ini.replace('IPC_ROM = Hermes2_20_rom\n', '')
    (EMU / 'sqlux.ini').write_text(ini)
    shutil.copyfile(DISK, EMU / 'floppy.img')
    mcp = load_launcher()
    os.environ['SDL_VIDEODRIVER'] = 'dummy'
    os.environ['SDL_AUDIODRIVER'] = 'dummy'
    emulator = mcp.Emulator([str(SQLUX), '-f', 'sqlux.ini'], str(EMU))
    try:
        for action in actions:
            kind, _, arg = action.partition(':')
            if kind == 'wait':
                time.sleep(float(arg))
            elif kind == 'key':
                arg, _, hold = arg.partition(':')  # key:<name>[+mod][:hold_ms]
                name, *mods = arg.split('+')
                print(mcp.call_tool(emulator, 'press_key', {'key': name, 'modifiers': mods,
                                                            'hold_ms': int(hold or 100)}))
            elif kind in ('down', 'up'):  # down:<QL key code, hex> / up:<code> (sQLux include/qlkeys.h)
                print(mcp.call_tool(emulator, 'key_event', {'code': int(arg, 16), 'pressed': kind == 'down'}))
            elif kind == 'mmove':
                dx, dy = (int(v) for v in arg.split(','))
                print(mcp.call_tool(emulator, 'mouse_move', {'dx': dx, 'dy': dy}))
            elif kind == 'mbtn':
                held = [] if arg in ('', 'none') else arg.split(',')
                print(mcp.call_tool(emulator, 'mouse_buttons', {'buttons': held}))
            elif kind == 'shot':
                result = mcp.call_tool(emulator, 'capture_screen', {})
                for item in result.get('content', []):
                    if item.get('type') == 'image':
                        out = EMU / 'shots' / arg
                        out.write_bytes(base64.b64decode(item['data']))
                        print('saved', out)
                        break
                else:
                    print('no image:', result)
            elif kind == 'dump':  # dump:<file>: RAM $20000-$BFFFF to build/emu/shots/<file>
                data = bytearray()
                for addr in range(0x20000, 0xC0000, 0x10000):
                    data += emulator.request(mcp.MEMORY, addr, 0x10000)
                (EMU / 'shots' / arg).write_bytes(data)
                print('dumped', arg)
            elif kind == 'prof':  # prof:<seconds>: profile and save build/emu/shots/profile.json
                mcp.call_tool(emulator, 'profile_start', {})
                time.sleep(float(arg))
                result = mcp.call_tool(emulator, 'profile_dump', {'top': 400})
                mcp.call_tool(emulator, 'profile_stop', {})
                import json
                (EMU / 'shots' / 'profile.json').write_text(json.dumps(result['structuredContent']))
                print('profile saved')
            elif kind == 'mem':
                addr, length = arg.split(':')
                result = mcp.call_tool(emulator, 'read_memory', {'address': '0x' + addr, 'length': int(length)})
                for item in result.get('content', []):
                    if item.get('type') == 'text':
                        print(item['text'][:400])
            else:
                raise SystemExit(f'unknown action {action}')
    finally:
        emulator.close()


if __name__ == '__main__':
    main(sys.argv[1:])
