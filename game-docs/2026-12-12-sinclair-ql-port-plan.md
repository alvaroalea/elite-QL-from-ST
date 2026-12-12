# Sinclair QL port of the original Atari ST Elite (`src_ql`)

Date: 2026-12-12. Status: in progress (milestones 1 and 2 done; see Progress).

## Goal

Make `src_ql` (a copy of the preserved original Atari ST source, `src_orig`) build and run on a
Sinclair QL:

- QL with 640 KB of RAM (128 KB internal + 512 KB expansion), MC68008 at 7.5 MHz.
- QSound card (AY-3-8912 at 750 kHz behind a 6821 PIA) for music and effects.
- Optional hardware double buffering on Minerva started with F3/F4 (second screen at `$28000`).
- Original gameplay. 3D drawing keeps the original algorithms (`vector.m68`, `graphics.m68`),
  re-targeted to the QL screen; QL_GamesAPI's `ql3d` is not used for now.
- QL_GamesAPI (`~/src/QL_GamesAPI`) is used for QSound detection (`qlsound`) and text output (`qltext`).

## Architecture

The game stays 68000 assembly assembled with vasm and linked with vlink. A small C host
(XTC68 `qcc`) owns everything QDOS-specific and the QL_GamesAPI code:

```
host (C, qcc)                         game image (asm, vasm + vlink)
  QDOS job, MODE 8, memory     ──▶      loaded into one MT.ALCHP block,
  loads ELITE_BIN + relocation           relocated by the host (32-bit fixups)
  50 Hz poll task  ───────────────▶     vblank (sound, clocks, cursor)
  keyboard matrix (KEYROW)  ──────▶     virtual ACIA: ST make/break codes → key_change
  qlsound psg_search → PIA base ──▶     psg_output writes through the QSound PIA
  qltext, files, exit services  ◀──     service table (pointer passed at entry)
```

- **Relocation.** vlink links the image twice (two different base addresses); the build compares the
  two raw images and emits a table of 32-bit fixup offsets. The host applies them after loading.
  The original checksum protection sums relocated code, so the host recomputes the sum after
  relocation and patches the expected value (`checksum_expected`), keeping the protection active.
- **Fixed addresses removed.** `elite.ld` no longer places the program at `$12000`; the ST second
  screen buffer is dropped (QL screens are `$20000`/`$28000` or a RAM back buffer).
- **Services.** The game calls the host through a table of entry points (register-based glue in
  assembly, C functions behind it). The host never runs game code except the entry point and
  the 50 Hz hook.

## Screen

QL Mode 8: 256 × 256, 8 colours, 4 bits per pixel (2 bytes per 4 pixels, 128 bytes per line).

The ST low-resolution screen (320 × 200, 16-colour palette) is mapped to the whole QL screen with
the same proportions as on a 4:3 display: **x × 0.8, y × 1.28**. The game keeps its 320 × 200
logical coordinates; the QL drawing layer maps them:

- Vertices of lines, polygons and circles are transformed before rasterising in QL space.
- Pre-scaled 2D assets are drawn at mapped positions.
- Text: the 40 × 25 grid of 8 × 8 cells becomes 6-pixel columns and 10-pixel rows drawn with qltext.
- ST palettes (cockpit, text screen, logo, title) are mapped to the 8 QL colours with one lookup
  table per palette. Palette cycling (engine glow, pulse colour) is approximated by redrawing or by
  the QL flash attribute; exact cycling is impossible with a fixed palette.

Double buffering: with Minerva dual-screen mode (system variables at `$30000` or above) the game
draws into the hidden screen and flips with bit 7 of `$18063` (shadowed in `SV_MCSTA`). Otherwise it
draws into a 32 KB RAM buffer and copies the 3D window to `$20000` on each frame.

## 2D assets

Following the usual QL workflow (toolkit copied from `QL_SpaceCrusade/herramientas/ql/graficos`):

```
src_ql/gfx/Original/   PNG decoded from the ST files (PC1, BITMAPS.IMG, character set)
src_ql/gfx/QL-PNG/     automatic: scaled 0.8 × 1.28, 8 QL colours (regenerated, not edited)
src_ql/gfx/GIMP/       .xcf with layers original / dither variants / QL-Auto / QL-Manual (created once, never overwritten)
src_ql/gfx/QL-Manual/  hand-retouched PNGs; when present they take precedence at build time
```

The build converts the selected PNG of each asset (manual if present, otherwise automatic) into the
QL binaries the game loads.

## Sound

`qlsound`'s `psg_search()` finds the QSound card; the host passes the PIA base to the game. The
original sound driver (`sounds.m68`) is kept; `psg_output` writes through the PIA, and tone
periods are rescaled from the ST's 2 MHz YM2149 clock to QSound's 750 kHz (× 3/8). Noise periods
and envelope periods are rescaled the same way. Without a card the game runs silently.

## Input

Each frame the host reads the QL keyboard matrix (KEYROW via `MT.IPCOM`) and turns changes into ST
make/break scan codes, fed to the original `key_change` routine, so the ST key tables and ASCII
handling remain intact. The QL has no ST mouse; the cursor is driven by keys first and by
`qlmouse` later.

## Disk

Data files are loaded through host services from the start device (`flp1_` by default or the
device passed to `EXEC_W`). Commander files use QDOS file names. The ST file selector
(`f_sfirst`/`f_snext`) is replaced by a QDOS directory read.

## Milestones

1. Build on Linux: `build_ql.sh` → `src_ql/build.py`; vasm/vlink game image with relocation
   table; `qcc` host; QL disk image `output_ql/ELITE.img` and folder `output_ql/ELITE/`.
2. Host and boot: QDOS job, Mode 8, load and relocate, services, 50 Hz hook, keyboard, exit.
3. Drawing layer in Mode 8: clear, flip/copy, plot, lines, polygons, circles, blocks, XOR, text.
4. Asset pipeline and loaders: cockpit, text screen, logo, title, bitmaps, sprites, character set.
5. Screens: cockpit instruments, radar, charts, menus, title and attract sequences.
6. QSound.
7. Disk: commander save/load and directory listing.
8. Speed on a real 7.5 MHz QL and Minerva F3 dual screen.

## Testing

The emulator is run privately (own sQLux instance, configuration and disk copies under
`src_ql/build/`), never the user's session. Real-hardware behaviour is reported as untested
until the user confirms it.

## Progress

### 2026-12-12: milestones 1 and 2

- `build_ql.sh` → `src_ql/build.py`: 39 original modules + `qlos.m68`, two links (bases
  `$10000000`/`$20000000`), 2,577 32-bit relocations, `elite_bin` (85.5 KB image + 343 KB
  workspace = 418 KB), host `elite` (qcc), `output_ql/ELITE.img`. `noprotect=yes` skips the
  novella question.
- `BITMAPS.IMG` is expanded at build time (mask + four planes per word, as the original loader did
  byte by byte); loading dropped from ~40 s to ~20 s on a 7.5 MHz QL.
- In sQLux (Minerva 1.98, TK2, 640 KB, QSound v1.94, `tests/qlemu.py`) the game boots, shows the
  novella question, runs the attract sequence (filled Cobra Mk III, music register writes
  through `ql_psg_write`), accepts keys and reaches the docked status screen.
- Not yet checked: audible sound (the private emulator runs with dummy audio), saving/loading
  commanders, flight, a real QL.

### Measurements and consequences

- Profile of the attract sequence at 7.5 MHz: 82 % of the time in the host's C conversion of the
  ST buffer, ~5 % in the game. One loop of the attract sequence takes about 1.4 s, so a key
  press shorter than that may be missed. Tests use `QL_SPEED=0` (unthrottled) meanwhile.
- An assembly converter would still cost an estimated 0.2–0.3 s per frame for the 3D window
  alone (decode four bitplanes, drop one ST pixel in five, palette lookup, 68008 byte bus).
  **Decision: draw natively in Mode 8** (milestone 3 onwards). The ST buffer and the conversion
  stay only as a bring-up path until every primitive and screen is native.
- ST polygons are filled with two-line stipples: `solid_polygon` uses colour mask *c* on even
  lines and *c* + 1 on odd lines (`colour_masks`, 8 bytes per colour). The native fill must
  reproduce the pairs with QL colours (a 2 × 2 QL stipple table per ST colour pair).
- Callers that compute ST screen addresses themselves (`dot_to_addr`, `mult_by_320`, `160`
  strides) are in `graphics`, `bios` (text), `sprites`, `cockpit`, `radar`, `galaxy`, `pdata`,
  `action`, `main`, `equip`, `effects` and `data`; each needs a Mode 8 version.

### Next steps

1. Native Mode 8 drawing layer in `graphics.m68` with the 320 × 200 → 256 × 256 mapping
   (clear, spans with stipples, lines, plots, circles, XOR), screen pointers for the QL back
   buffer (RAM copy, or the Minerva second screen).
2. Text with the QL character set (6 × 10 cells) and the asset pipeline for `COCKPIT.PC1`,
   `TEXTSCR.PC1`, `TEXTURE.PC1`, `LOGO.PC1` and `BITMAPS.IMG` (Original → QL-PNG → QL-Manual).
3. Sprites, radar, instruments, charts; then drop the ST buffer and the conversion.

### 2026-12-12 (later): native Mode 8 drawing

- `asm/qlgfx.m68` is the QL drawing layer: tables `qg_xmap`/`qg_ymap` (320 × 200 → 256 × 256),
  ST colour → QL colour (`build/qlpalmap.inc`, rules in `tools/qlassets.py: st_to_ql`), filled
  rectangles with two row patterns (`qg_fill`), plot, Bresenham line, character (`qg_char`,
  6 × 10 QL font in a 6/7 × 10/11 cell), sprites (`qg_sprite`) and buffer copies.
- The game's two screens are two 32 KB Mode 8 buffers. `swap_screen` copies the drawn buffer to
  `$20000` (`qg_show`); drawing into the buffer on display is applied to `$20000` too (`qg_draw`).
  The ST buffer and the host's C conversion are no longer used.
- `graphics.m68` primitives (clear, swap, plot, line, spans, circles, blocks, XOR, polygons,
  `draw_screen`), `display_char` and the sprite routines now call QLGFX. Panel colours are decoded
  from the ST plane masks (`qg_mask_index`): even/odd line colours become a QL checkerboard.
- The QLGFX temporaries are saved around the 50 Hz interrupt, which also draws (clock, cursor).
- 2D assets: `gfx/Original` → `gfx/QL-PNG` (+ `gfx/GIMP/*.xcf` created once) with `gfx/QL-Manual`
  taking precedence; screens (PC1) are stored as PackBits-compressed Mode 8; bitmaps are grouped
  per `bitlist.m68` group in one sheet each (cells separated by 1-pixel black lines, also at the
  top and left) and stored as mask / green-flash / red-blue byte lanes, drawn at any pixel by
  shifting. Bitmap downscaling keeps the first non-transparent ST pixel so text survives.
- Checked in sQLux: attract sequence with the 3D ELITE letters and the Cobra, status screen,
  launch and flight view (planet, sights, view label, cockpit).

Pending in the native path:

- Instrument details (`cockpit.m68` sights/bars code with ST addresses),
  charts (`galaxy.m68` plotting, cursor and copy), `pdata.m68` texture copies, the scrolling
  message (`action.m68`), `equip.m68`/`effects.m68`/`main.m68` spots that use ST addresses.
- Status screen clock: "Game Time" label and box are missing and the digits are partly cleared.
- Palette cycling (pulse colour, engine glow, logo strobe) is not reproduced; inhabitant
  colours (`pdata.m68` palette writes) need a recolour when drawing.

### 2026-12-12 (later): disk menu, attract flicker, radar, mouse

- `qg_ymap` was wrong for ST y >= 128 (signed overflow when building it); text and fills in the
  lower half of the screen landed on the wrong rows (disk menu labels and the name prompt).
- The attract-sequence flicker of the bottom rows was a buffer mismatch: `prepare_cockpit` (and
  the galaxy chart) copied 32000 bytes (ST size) of a 32768-byte QL buffer.
- Radar traces are now drawn in Mode 8 with their own save/restore records.
- Hardware mouse (QIMSI first, also mICE and QIMI) through the vendored `qlmouse`, fed to the
  game like the ST IKBD mouse packets. Checked in sQLux with the emulated QIMSI.

### 2026-12-12 (evening): popups, planet texture, speed

- Planet data texture copied in Mode 8 (`qg_span_copy`); the ST bit copy set flash bits.
- Busy-wait loops on `button_pressed` now read keys and mouse; the error box has a black
  interior (QL-Manual retouch) so its white text shows.
- "Other screen + 16384" assumed 32 KB aligned screens and wrote popup backgrounds over the game
  variables (random "Game Over"); fixed.
- Speed: Minerva dual screen (F3, no copy), changed-row copy otherwise, faster fills and window
  clear, attract copyright lines cached. Attract: 5.0 → 5.5 fps (copy), 6.8 fps (dual screen).

### 2026-12-12 (night): QDOS services, ST leftovers removed

- The TOS layer is gone: register-based QDOS services in `qlos.m68` (`ql_open`, `ql_read`,
  `ql_write`, `ql_close`, `ql_dir_first`/`ql_dir_next`, `ql_exit`, `ql_set_palette`,
  `ql_random`); the host uses `IO.OPEN`, `IO.FSTRG`/`IO.SSTRG` and returns QDOS error codes.
  Files use QDOS names; the disk menu shows QDOS error messages. Host table version 2 (no
  `print`, no ST screen conversion).
- "Quit program", the Novella failure and the anti-hack check return to QDOS (were an ST reset);
  the host restores the screen mode.
- Missile indicators drawn with `block`; the scrolling credits are a Mode 8 strip shifted by
  bit shifts (`qg_strip`).
- Removed: the com-link loader, ST keyboard/MIDI interrupt and IKBD packet code, MONST and trap
  handlers, ST graphics and sprite stubs and tables, ST text address and colour masks, the ST
  loader, ST tests and tools. The 8 × 8 source font moved to `assets/FONT.DAT` (build only).
- Checked in sQLux: attract, status, flight, credits (RAM buffers and dual screen), commander
  save, catalog and "not found", quit and Novella failure back to SuperBASIC.

