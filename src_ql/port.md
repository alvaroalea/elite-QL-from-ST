# Sinclair QL port: results, decisions and pending work

Working notes for the QL port in `src_ql`, written so another session can continue directly.
Plan and dated history: `docs/2026-12-12-sinclair-ql-port-plan.md`. Sound asset survey: `notes_snd.md`.
Last update: 2026-12-12 (night).

## Goal

The original Atari ST Elite running on a Sinclair QL with 640 KB of RAM, a 7.5 MHz MC68008 and
a QSound card, with optional Minerva dual screen (F3/F4). Original gameplay. The original 3D code
is kept; QL_GamesAPI's `ql3d` is not used for now. QL_GamesAPI is used for QSound detection
(`qlsound`); `qltext` is vendored but not used (see Decisions).

`src_ql` started as a copy of `src_orig` (not `src_atari`): no enhanced-version features.

## Build, run and test

- Build: `./build_ql.sh [noprotect=yes] [outputname=NAME]` → `src_ql/build.py`.
  Needs `tools/vasmm68k_mot`, `tools/vlink`, XTC68 `qcc` and `qltools` on the PATH.
- Outputs: `output_ql/ELITE/` (QDOS files) and **`output_ql/ELITE.img`** (720 KB QL floppy; mount
  as `flp1_`, `LRUN flp1_boot`). The current output was built with `noprotect=yes`.
- Private emulator runner (never the user's sQLux session or `~/src/sQLux-mcp/build/floppy.img`):
  `python3 src_ql/tests/qlemu.py <actions>`. It copies ROMs, writes its own `sqlux.ini` (Minerva
  1.98, TK2, QSound v1.94, RAMTOP 768 = 640 KB, Hermes IPC ROM) and copies `ELITE.img` into
  `src_ql/build/emu/`, then drives sQLux through the sQLux MCP launcher module
  (`~/src/sQLux-mcp/tools/sqlux-mcp.py`).
  - Actions: `wait:<s>`, `key:<SDL name>[+shift][:hold_ms]`, `down:<QL key code hex>` /
    `up:<code>` (codes in `~/src/sQLux-mcp/include/qlkeys.h`, e.g. N = 06, 1 = 1b, F1 = 39),
    `shot:<png>`, `dump:<file>` (RAM $20000-$BFFFF), `prof:<s>` (cycle profile), `mem:<hex>:<len>`,
    `mmove:<dx>,<dy>` and `mbtn:<left,right|none>` (emulated mouse).
  - `key:F3` instead of `key:F1` boots Minerva with the dual screen (system variables at
    `$30000`); sQLux emulates the `$18063` screen switch.
  - Speed: `QL_SPEED=1.0 ... dump:a.dmp wait:20 dump:b.dmp`, then `tests/qlfps.py a.dmp b.dmp 20`
    (frames shown, counter `qg_frames`).
  - `QL_MOUSE=QIMSI` (or `QIMI`, `ICE`) adds the emulated mouse; QIMSI takes the ROM port, so TK2
    is left out.
  - `QL_SPEED=0` runs unthrottled (fast tests), `QL_SPEED=1.0` is a real 7.5 MHz QL.
    `QL_NOIPCROM=1` drops the IPC ROM line.
  - Typical session: `key:F1 wait:22 down:06 wait:1 up:06 wait:4 down:06 wait:1 up:06 wait:15 shot:a.png`
    (Minerva F1, then N twice: leaves the attract sequence, status screen). Then `key:1:500` launches.
- Inspection helpers (read the `dump:` file): `tests/qlsym.py <dump> sym[:size]...` (finds the load
  address, prints variables from `build/elite-0.map`), `tests/qlprof.py <dump>` (profile by routine),
  `tests/qlbuf.py <dump>` (renders both game buffers and the QL screen to PNG).

## Architecture (as built)

### Game image and host

- The game stays 68000 assembly (vasm/vlink): the 39 original modules + `asm/qlos.m68` (host
  interface) + `asm/qlgfx.m68` (Mode 8 drawing).
- `build.py` links twice (`elite.ld` template, bases `$10000000` and `$20000000`), diffs the images
  and writes `elite_bin`: header `EQL1`, sizes, entry, relocation count, checksum region and
  patch offset, then 32-bit relocation offsets, then the image. Buffer sizes in `elite.ld`
  (`__TEXTSCR_SIZE__` etc.) are filled from the converted asset sizes.
- `host/host.c` + `host/hostasm.s` (XTC68): finds the device holding `elite_bin` (argument, then
  `DATA_USE`, `PROG_USE`, `flp1_`, `flp2_`, `win1_`, `mdv1_`, `mdv2_`, `ram1_`), allocates one
  block (`MT.ALCHP`), loads, zeroes the workspace, relocates, recomputes the original anti-hack
  checksum and patches `checksum_expected` (the protection stays active), remembers the screen
  mode and sets Mode 8, installs a 50 Hz polled task (`MT.LPOLL`) and jumps to `ql_entry` with
  A0 = host table.
- Exit (`h_exit`, host table `ht_exit`): removes the mouse interrupt and the poll task, leaves
  screen 0 on display, silences the sound card, restores the screen mode and removes the job
  (`MT.FRJOB`). Checked in sQLux: after "Quit program" and after three wrong Novella answers
  SuperBASIC is back and responds.
- qcc mangles paths containing `_`: `build.py` copies the host sources into
  `build/hostsrc/` and compiles there with plain names.
- Host table v2 (`struct ql_host`, offsets `ht_*` in `qlos.m68`): exit, open, read, write, close,
  dir_first, dir_next, keys, psg descriptor, psg clock factor, game 50 Hz entry (offset 44, also
  read by `hostasm.s`), load base, mouse, dual-screen system variables.
- `HOST_CALL` (qlos) switches to the host's C stack; never used from the interrupt.

### QDOS services (`qlos.m68`), no TOS calls left

The TOS layer (GEMDOS/BIOS/XBIOS emulated with the TOS stack layout through the `q_bdos`,
`q_bios`, `q_ext_bios` macros) is gone. The game calls register-based routines:

| Routine | Arguments | Replaces |
| --- | --- | --- |
| `ql_open` | A0 = QDOS name without device, D1 = 0 read / 1 new (overwrite) → D0 channel or error | Fopen, Fcreate |
| `ql_read`, `ql_write` | D1 = channel, A0 = buffer, D2 = length → D0 bytes or error | Fread, Fwrite |
| `ql_close` | D1 = channel | Fclose |
| `ql_dir_first`, `ql_dir_next` | A0 = extension (first only), A1 = 36-byte entry | Fsetdta, Fsfirst, Fsnext |
| `ql_exit` | — | the ST reset in `shut_down` |
| `ql_set_palette` | A0 = 16 ST colour words | XBIOS Setpalette |
| `ql_random` | → D0 24-bit | XBIOS Random |

- Removed without replacement: Super (the game runs as a QDOS job in user mode), Setexec of the
  critical error handler, Cursconf, Physbase (`ql_buf1`), Cconws (only the run-time variable
  overflow report; `build.py` checks the variable areas at build time).
- The host opens files with `IO.OPEN` (`OLD_SHARE` / `NEW_OVER`) and moves data with
  `IO.FSTRG` / `IO.SSTRG` (`host_io` in `hostasm.s`); results are QDOS error codes. The game
  uses QDOS names (`cockpit_pc1`, `<NAME>_cdr`); the host only adds the device.
- `disk.m68` shows QDOS error messages (table indexed by -error, `err_corrupt` = -23 for a short
  commander file). The catalog entry holds the name in capitals at +0 and the file name at +10.
- Former ST hardware: palette changes go to `st_palette` (shadow, no visible effect; see Pending
  A.3), the frame clock is `st_frclock`, the VBL queue is replaced by `ql_vbl_on`.

### Keyboard

- `ql_keyscan` (called from `read_key` and `check_keys`, at most once per 50 Hz frame, never in
  the interrupt) reads the 8 KEYROW rows through the host and feeds changes to the original
  `key_change` as ST make/break codes (`ql_scan_codes`). SHIFT+F1–F5 = F6–F10, CTRL+LEFT =
  Backspace. The console queue is flushed so SuperBASIC does not get the keys.
- The game's own cursor keys + SPACE still drive the cross-hair cursor (as on the ST).

### Mouse

- Hardware mouse through the vendored `qlmouse` (QL_GamesAPI): the host calls `qmo_detect()`
  (QIMSI, then mICE, then QIMI; hardware only, so no keyboard emulation fights the game's keys),
  `qmo_init(…, QMO_MODE8)`, wide bounds (no movement lost at the edges), pointer not drawn, and
  for QIMSI/mICE `qmo_irq_on()` (50 Hz reading of the FIFO/port). `qmo_shutdown()` runs in
  `h_exit` and `fatal` (the job removes itself, so `atexit` never runs).
- `h_mouse` (host table `ht_mouse`) returns dx, dy and buttons since the last call;
  `ql_keyscan` calls it once per frame and feeds the game as the ST IKBD mouse packets did (the
  removed `process_mouse`): `move_x`/`move_y` += movement, key states `$77`/`$78` = left/right
  button.
  Counts are used 1:1 as ST pixels, like the ST.
- Verified in sQLux with the emulated QIMSI: the cursor moves on the disk menu and a left click
  selects an icon ("Are you sure?" box). QIMI and mICE are untested in the game.

### Sound

- `ql_psg_write` replaces the PSG write: 16-register shadow (the game reads the mixer back),
  ports 14/15 ignored, mixer masked to `$3F`, tone/noise/envelope periods rescaled from 2 MHz to
  the card clock (factor `psg_k` = clock × 4096 / 2 MHz; QSound 750 kHz). QSound is written inline
  through its 6821 PIA; other boards through the qlsound C writer.
- Detection: `psg_search()` from the vendored `qlsound` (QSound, QLiont/Next, PiStorm, QIMSI).
- Verified only that the registers are written (music shadow values change). Nothing has been
  heard: the private emulator runs with dummy audio.

### Drawing (`qlgfx.m68`)

- Logical screen stays ST 320 × 200; mapped to Mode 8 256 × 256: `qg_xmap[x] = x*4/5`,
  `qg_ymap[y] = ceil(y*256/200)` (ST row y = QL rows ymap[y]..ymap[y+1]-1).
- The game's two screens (`ql_buf1` = physbase, `ql_buf2`):
  - Minerva booted with F3/F4 (dual screen, system variables at `$30000`): `$20000` and
    `$28000`. `qg_show` only switches the displayed screen (bit 7 of `$18063`, copy in
    `SV_MCSTA`); nothing is copied or mirrored (`qg_visible` = -1). The host leaves out the
    two RAM buffers, which are the last 2 × 33024 bytes of the workspace (`elite.ld`,
    `SCREENS_TAIL` in `host.c`, checked by `build.py`); 391 KB are needed instead of 456 KB.
  - Otherwise two RAM buffers (`st_screen`, `other_screen`); `qg_show` copies the shown buffer
    to `$20000`, only the rows that may differ. Each buffer has 256 row flags: `$FF` = drawn on
    since its last show (set by every primitive through `qg_dirty_ptr`, which `qg_draw` sets for
    its buffer, and by `qg_mark_addr` for other writers), `2` = the other buffer was copied to
    that screen row (compared with the screen first; equal rows are skipped, which stops rows
    bouncing between the buffers). A whole copy every 64 shows is a safety net for unmarked
    writers. Any new code writing into a buffer must mark its rows (`qg_mark_addr`).
  - `qg_draw` runs a primitive on `scr_base` and, when that buffer is the one copied to the
    screen, again on `$20000` (mirror; the other buffer's flags are set).
- The ST computed "other screen + 16384" as `(scr_base + 16384) ^ flip_screen`, valid only for
  32 KB aligned screens; on the QL the error/confirm/keypad/laser boxes saved their background
  over the game variables (random "Game Over"). Now `(scr_base ^ flip_screen) + 16384`.
- `qg_clear_view` clears the 3D window each frame (edges by `qg_fill`, middle with `MOVEM`).
  `qg_fill` writes the middle of a row with unrolled `MOVE.L`.
- `tumble_letters` (attract) prints its two copyright lines once, keeps the two QL row bands
  (`qg_rows_save`) and copies them back each frame (`qg_rows_load`): with black paper, printed
  right after the window clear, that is the same picture.
- Primitives: `qg_fill` (rectangle, even/odd row patterns, replace or XOR, clipped),
  `qg_plot`, `qg_line` (Bresenham), `qg_char` (6 × 10 glyph in the 6/7 × 10/11 cell of an ST
  8 × 8 cell, paper 0 transparent), `qg_sprite` (bitmap at any pixel, clip window, background
  save), `qg_region_sync`, `qg_copy_rows`; ST-coordinate wrappers `qg_st_fill/line/plot`.
- Radar (`radar.m68`): each trace is drawn in Mode 8 (2-pixel body, 4-pixel head scaled by
  `qg_xmap`, ST lines mapped by `qg_ymap`, clipped to the radar rows as on the ST). The save
  records keep the QL address, 128, rows − 1 and two words (8 pixels) per row.
- Planet data screen: `planet_line` copies the textured planet pixel by pixel with
  `qg_span_copy` (Mode 8, any phase) from the texture expanded in the other buffer. The ST bit
  copy wrote plane data into the QL buffer, setting flash bits (flickering horizontal stripes).
- Charts (`galaxy.m68`): planet discs and range circles are drawn in the other buffer and turned
  into sprites by `build_sprite`; the local chart circle uses `qg_st_plot_free` (only on black
  pixels); planet labels look for a free (black) area in the QL buffer and are placed with
  `locate`. `qg_st_line` draws a horizontal ST line as the whole band of QL rows of that ST row
  (shapes filled with lines, such as the planet discs, had gaps between rows).
- `graphics.m68` now uses them: clear_image, swap_screen, plotxy, line, horiz_line (new entry:
  D0 x left, D1 y, D2 x right), block (dual flag fills the other buffer too), xor, circles,
  solid_polygon (`poly_spans`), draw_screen (PackBits Mode 8). The ST-only routines (blitter,
  vert_line, mask_plot, blt_column, mask_column, inv_column, dot_to_addr) are removed.
- Missile indicators (`cockpit.m68 inst_missiles`): 10 × 6 boxes drawn with `block` (white
  outline with a black inside = empty, solid green / magenta / red); the ST sprite definitions are
  gone.
- Scrolling credits (`action.m68`, key `W` in flight): a strip of three Mode 8 byte lanes per row
  (green/flash, red/blue, mask; 56 bytes each, 10 rows) in the action variables. Each frame every
  lane row is shifted left by 4 bits (2 pixels) and `qg_strip` (qlgfx) copies the 208 visible
  pixels (QL x 24–231, edge pixels kept) to the screen on display through `qg_draw_on`, marking
  the rows. Each character is a `qg_font` glyph in a 6-pixel cell, orange ink on opaque black,
  so a cell takes three steps. Checked in sQLux with RAM buffers and with the dual screen.
- Colours: ST colour → QL colour by the 512-byte table `build/qlpalmap.inc` (rule in
  `tools/qlassets.py: st_to_ql`: greys 3–7 white, 1–2 blue; otherwise every component ≥ 70 % of
  the brightest). `XBIOS Setpalette` remaps (`qg_palette`); direct palette writes do not.
- `COLOUR_PTR` points at plane masks (`colour_masks` or `panel_colours`): `qg_mask_index` decodes
  the ST index; panels use the even-line and odd-line colours as a QL checkerboard (the ST fills
  panels with one colour on even lines and another on odd lines).
- `display_char` (bios) draws through `qg_char`; column/row logic unchanged. `locate` and
  `text_colour` only store the position and colours (no ST text address or colour masks).
- Sprites (`sprites.m68`): `draw_sprite`, `remove_sprite`, `restore_background`, `build_sprite`
  rewritten, the ST sprite code removed; `VIDEO_PTR/SP_WIDTH/SP_DEPTH` now mean first saved word, word columns − 1, QL rows − 1,
  and are always set (needed for `put_bitmap`). `draw_sprite` keeps A5 (the original did; e.g.
  `label_laser` relies on it).
- The QLGFX temporaries (`qg_temps`..`qg_temps_end`) are saved and restored around the 50 Hz
  interrupt, which also draws (clock, cursor).

### 2D assets (`tools/qlassets.py`, `gfx/`)

- `gfx/Original/<kind>/` (ST decode) → `gfx/QL-PNG/<kind>/` (automatic, regenerated every build)
  → `gfx/QL-Manual/<kind>/` (hand retouches, same size, QL colours; they win) and
  `gfx/GIMP/<kind>/*.xcf` (layers QL-Manual, QL-Auto, one `dither <method>` layer per method of
  `tools/qldither.py` (the QL_SCUMM `lab_rooms.py` engine: blur, LANCZOS, CIELAB; NONE, ORD=4,
  ORD=8, ATK=8, ATK=50, ATK, FLOYD=50, FLOYD), Original; created once, never overwritten).
  The build prints which QL-Manual files were used.
- `screens/`: cockpit, textscr, texture, logo, title (title not used yet). Encoded as `$80 'Q'`,
  the original 16-word palette, then the 32 KB Mode 8 screen in PackBits.
  The user has retouched `QL-Manual/screens/textscr.png`.
- `font/font.png`: 96 glyphs, 6 × 10 cells (ST columns 0,1,2,3|4,5,6; rows y*8/10) →
  `build/qlfont.inc`. The original 8 × 8 font (`ELITE_CHRSET`) is no longer in the game image:
  its 768 bytes are `assets/FONT.DAT`, read only by the build.
- `bitmaps/`: one sheet per group, cells of the group's largest size, 1-pixel opaque black
  separators (also at top and left), transparency = alpha. Groups follow `asm/bitlist.m68`, merged
  by `SHEET_OF` and by prefix: `bit_heads` (bit_h_*), `bit_bodies` (bit_b_*), `bit_arrows`,
  `bit_disk_icons` (save, load, catalog, ram_save, default), `bit_options` (digits, yes, on, off,
  fast, slow), `bit_cockpit_chars` (echar, schar), `bit_radar_marks` (infront, behind). 26 sheets.
- Bitmap scaling keeps the first non-transparent ST pixel of the 1–2 columns/rows each QL pixel
  covers, so thin text survives. Bitmaps are converted with the cockpit palette.
- Bitmap format in `bitmaps_img`: offset table (relocated by `read_bitmaps`), then per bitmap a
  12-byte header (ST width in words, ST depth, bytes per lane, QL rows, QL width, 0) and per row
  the mask, green/flash and red/blue byte lanes (drawn at any pixel by shifting).
- `DCOS.DAT` and `DSIN.DAT` are copied unchanged; `objects_img` is assembled from `objects.m68`.

## Decisions (and why)

| Decision | Reason |
| --- | --- |
| Keep the 68000 game, add a small C host | Original algorithms unchanged; C host gives QDOS, files and QL_GamesAPI. |
| Relocate with a two-pass link diff | QDOS loads jobs anywhere; the code is full of absolute addresses. |
| QDOS services with register arguments instead of TOS emulation | Started as TOS emulation at the macro level (few call sites); replaced so that no TOS conventions, ST names or GEMDOS error codes remain. |
| Mode 8, whole screen, x 0.8 / y 1.28 | Same proportions as the ST picture on a 4:3 display; 8 colours. |
| Map at the primitives, keep 320 × 200 logic | Cockpit, text and radar positions stay the original ones. |
| Native drawing instead of converting the ST buffer | The C conversion took 82 % of the time; even in assembly it would cost ~0.2–0.3 s per frame. |
| Minerva dual screen when booted with F3/F4, else two RAM buffers + changed-row copy | The copy took 20 % of the time; RAM buffers keep every QL working. |
| 3D kept in ST coordinates (mapped at the primitives) | Native QL coordinates would save about 3 % (measured); not worth the rewrite. |
| Mirror drawing to `$20000` when drawing on the shown buffer | The game draws straight on the displayed screen in menus. |
| Checkerboard for the two-colour panel fills | Closer to the ST mix than horizontal stripes on 8 colours. |
| Own 6 × 10 font instead of qltext | The text is positioned on the scaled ST grid per glyph; a direct glyph blit is simpler and faster. |
| Pre-converted QL bitmaps (not runtime conversion) | Follows the QL-Manual workflow; costs 39 KB more than the ST data. |
| `BITMAPS.IMG` loaded in one read | The original byte-by-byte expansion took ~40 s on a 7.5 MHz QL. |
| `noprotect=` build option | Same as `src_atari`: skips only the novella question for testing. |

## Speed of the attract sequence (7.5 MHz, sQLux, `tests/qlfps.py`, 20 s from 16 s after boot)

| Build | fps |
| --- | --- |
| RAM buffers, whole copy every frame (with the fill and text changes) | 5.0 |
| RAM buffers, changed rows only | 5.5 |
| Minerva dual screen (F3) | 6.8 |

With the dual screen the profile is `qg_fill` 29 %, ROM/host 12 %, `qg_clear_view` 10.6 %,
`poly_spans` 5 %, `qg_st_fill` 4 %, `transform` 3 %.

### Earlier profile (before the dual screen, changed rows, fill and text changes)

`qg_fill` 30 % (mostly its word loop `move.w d3,(a1)+`: the per-frame window clear and polygon
interiors), `qg_copy_rows` 20 % (32 KB buffer → screen copy per frame), ROM/host 10.6 %, `qg_char`
7 % (text reprinted every frame), `poly_spans` 2.6 %. The ST → QL coordinate mapping
(`qg_st_fill` + clamps) is about 2.5 % and the perspective division about 1 %: drawing the 3D
natively in QL coordinates would save only a few per cent. The large gains are the screen copy
(Minerva dual screen, or copying only changed rows) and a long-word fill loop.

## Results so far (sQLux)

- Boots and loads in about 20 s at 7.5 MHz; memory need 457 KB (85 KB image + 383 KB workspace).
- Native Mode 8: attract sequence (3D "ELITE" letters, Cobra Mk III), "Load new commander?",
  status screen (text, Cobra picture, laser and missile labels), launch, flight view (planet,
  sights, view label, cockpit).
- Profile in flight at 7.5 MHz with the planet on screen: `qg_fill` 27 %, `qg_copy_rows` 13 %,
  ROM/host 8 %, `poly_spans` 6.5 %, `qg_sprite` 5 %, `qg_st_fill` 3 %, `qg_line` 2.6 %. The frame
  rate has not been measured yet. Unthrottled, the game spends 88 % in its 10 fps limiter.

## Pending

### Done on 2026-12-12 (ST code audit, first round)

Every module was searched for ST screen addresses and sizes, palette writes, ST hardware
registers, TOS calls and ST data formats. Done:

- A.1 Missile indicators drawn with `block` (were ST sprite definitions).
- A.2 Scrolling credits in Mode 8 (were planar ST rows at an ST address).
- A.4 `shut_down` (Quit, Novella failure, anti-hack check) calls `ql_exit` instead of jumping
  through the ROM reset vector.
- A.5 Commanders on QDOS: QDOS names, QDOS error codes and messages. Checked in sQLux: save
  (`TEST_cdr`, 256 bytes, on the disk image), catalog (name, planet, time, score) and loading an
  unknown name ("Commander NOPE not found on this disk"). Loading an existing commander was not
  clicked through (same open/read path as the catalog). Write-protect and disk-full messages not
  provoked.
- All TOS calls replaced by QDOS services (see Architecture); TOS function and ST hardware
  equates removed from `common.def`, so any new use is an assembly error.
- Dead ST code removed: com-link loader (`rx_byte`, `rx_word`, `read_byte`, `read_word`), run-time
  variable check, trace handler, ST keyboard/MIDI interrupt and IKBD packet handlers, MONST exit
  and trap handlers, ST graphics and sprite stubs and tables (`dot_to_addr`, `mult_by_320`,
  `bit_masks`, `edge_masks`, sprite rotate variables), text address and colour masks
  (`text_addr`, `char_colour_masks`, `ink_ptr`, `paper_ptr`, `charset_ptr`), the host's ST
  screen conversion (`present`) and `print`, `build.py expand_bitmaps`, the ST loader
  (`loader.m68`, `boot.s`), the ST tests and tools with their archive checksums
  (`original-*.json`), `a.out`, `host/host.o`, `__pycache__`.
- The image shrank from 88,760 to 85,008 bytes. The protected build still passes the checksum
  (the host recomputes it).

### Still pending

#### A. Still wrong on the QL

1. **Palette effects only change the shadow `st_palette`** (no visible effect; ST palette format):
   - `except.m68 colour_cycle`: `engine_pulse` (colour 14 `pulse`, engine glow in flight),
     `flash_colour` (red/white `pulse` on text screens: cursor, highlighted text, "** PAUSED **"
     in `c_ink,pulse`), `strobe_colours` (`well_done` logo).
   - `pdata.m68` (inhabitant picture): colours written to `st_palette`; the body/head bitmaps
     are pre-converted with fixed colours, so a recolour has to happen when drawing (a colour
     substitution in `qg_sprite`, or one QL-Manual bitmap variant per colour set).
   - `graphics.m68 blank_screen` (used by `prepare_text` and `novella`): clears `st_palette`
     only. With the changed-row copy the redraw happens in the hidden buffer, so it may be fine
     as it is; check for a visible half-drawn screen.
   Options per effect: the Mode 8 flash attribute (fixed rate), redrawing the few items that use
   `pulse` in two QL colours, or static colours (current behaviour).
2. Status screen clock: reported earlier with the "Game Time" label and box missing; in the
   2026-12-12 night screenshots (sQLux, RAM buffers) the box, label and digits are correct.
   Recheck on other screens and with the dual screen before closing it.

#### B. ST conventions kept on purpose (no action)

Logical 320 × 200 coordinates mapped at the primitives; ST make/break scan codes fed to
`key_change` (the QL keyboard matrix is translated in `ql_keyscan`); the 16-entry ST palette in
the screen files and `ql_set_palette` used only to choose QL colours (`qg_palette`,
`qg_default_pal`); PSG register writes rescaled to the card clock; 50 Hz frame timing
(`flyback`, `frame_count`, `st_frclock`). The steering tables still list the ST joystick
pseudo-keys `$73`–`$76`; they are never set (QL joysticks are read as keys) and the mouse table
is always used because `device(a6)` stays 0.

#### C. QL-specific gaps

- QL joysticks are read as keys: CTL1 = cursor keys + SPACE, CTL2 = F1–F5. The cursor keys
  steer, but SPACE is not a fire key in flight (fire = `A` or mouse button; `joystick_steer` /
  `mouse_steer` in `action.m68`), and CTL2 would change views. Option: add the SPACE scan code
  (`$39`) to the fire lists (input mapping only).
- Title picture (`TITLE.PC1`, shown by the ST loader, which is no longer in this tree; the
  picture is converted by `qlassets.py` but unused).
- Memory: 457 KB needed (640 KB QL); document the minimum expansion. Unexpanded QLs cannot run it.
- After quitting, SuperBASIC's windows keep the size the job left; the mode is restored but the
  windows are not redrawn (cosmetic).
- Real hardware: Minerva screen switch timing, QSound audio, mouse interfaces other than QIMSI,
  QDOS error paths on real drives (write protect, disk full).

#### Next steps (order)

1. A.1 palette effects: inhabitant recolour first (wrong colours), then a `pulse` strategy.
2. A.2 recheck the clock.
3. C: SPACE as fire (if wanted), title picture, flight frame rate, real QL test.

### Bugs seen

- Fixed 2026-12-12: busy-wait loops that only tested `button_pressed` (error box, confirm box,
  laser mount choice in `equip.m68`) hung the mouse and keys: on the ST the IKBD interrupt kept
  the cursor alive, on the QL `ql_keyscan` must be called. Each loop now calls it. Any new loop
  waiting for input must do the same.
- Fixed 2026-12-12: the error box (`bit_error_box`) is ST grey with white text; grey maps to QL
  white, so the text was invisible. `gfx/QL-Manual/bitmaps/bit_error_box.png` has a black
  interior (the GIMP file was regenerated from it).
- Fixed 2026-12-12: `qg_ymap` was wrong for ST y ≥ 128 (signed overflow in `qg_init`), so all
  text and fills in the lower half went to the wrong rows (disk menu labels and prompt piled up
  on one line). `prepare_cockpit` and the galaxy chart copied only 32000 bytes (ST size) of a
  32768-byte QL buffer, so the last 6 rows (the "ELITE" label) differed between the two buffers
  and flickered in the attract sequence; this was a buffer mismatch, not a redraw speed issue.
- Fixed 2026-12-12: `disk_error` could close a stale channel ID (the catalog never set D6 before
  its first error; after a close D6 kept the old ID). `close_file` now sets D6 = -1 and the
  catalog starts with D6 = -1, so no other job's channel can be closed.
- Text is drawn into `scr_base` at print time; the ST computed the address at `locate` time.

### Not done

- Palette cycling (pulse colour 14, engine glow, cursor flash, logo strobe) and the inhabitant
  colours: see Pending A.1.
- Minerva dual screen: not tested on a real QL (sQLux only). The screen switch is not
  synchronised with the frame flyback (possible tearing).
- Speed: `qg_fill` per-span overhead (polygons call it once per ST row), `qg_draw` saves 14
  registers per call, `qg_st_fill` clamps; the flight frame rate has not been measured.
- The title picture (`TITLE.PC1`), the `well_done` logo strobe, sound heard on real hardware.
- Real QL test (only sQLux so far).
