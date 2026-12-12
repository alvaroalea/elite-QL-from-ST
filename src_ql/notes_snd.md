# Atari ST sound and music assets (reference notes)

Findings from a survey of the Atari ST sound code, written so another session can
use them without re-deriving them. All paths are relative to the repository root.
Line numbers refer to `src_atari` as surveyed on 2026-12-12; re-check them with
`grep` before relying on exact numbers.

## Key fact: there are no audio files

The Atari ST version has **no samples, no `.SND`/`.YM`/module files and no binary
sound assets**. `src_atari/assets` contains only graphics and tables. All music and
effects are synthesised on the YM2149 PSG (AY-3-8912 compatible; the driver was
adapted from the MSX version) by register writes from the VBL interrupt (50 Hz PAL).
The "assets" are data tables and effect parameters inside the assembly source.

PSG registers: `psg_select`/`psg_read` = `$ff8800`, `psg_write` = `$ff8802`
(`src_atari/asm/common.def:122-124`).

## Files

| File | Content |
|---|---|
| `src_atari/asm/music.m68` | The only music score: *The Blue Danube* (`blue_danube`) |
| `src_atari/asm/sounds.m68` | Sound driver: music player, all effects, continuous sounds, tone table |
| `src_atari/asm/notes.m68` | Note name constants: `c1`=0 … `b6`=71, `rest`=72, `end_sect`=73 |
| `src_atari/asm/common.def:347-368` | Effect index constants `sfx_keyclick` … `sfx_launch` |
| `src_atari/asm/common.def:29-30` | Build option `aifiresound` (AI laser sound, default 0) |
| `src_atari/asm/macros.m68:208` | `q_sfx NAME` macro: `move #sfx_NAME,d0` / `jsr fx` |
| `src_orig/asm/music.m68`, `src_orig/asm/sounds.m68` | Preserved original versions (music identical to `src_atari`) |
| `resources/elite_atarist_source.zip` | Historical archive: `MUSIC.M68`, `MUSIC.LTX`, `SOUNDS.M68`, `SOUNDS.LTX`, `NOTES.M68`, `NOTES.BAS` (tokenised BASIC that generated `notes.m68`). Do not modify. |

## Music: The Blue Danube (Johann Strauss II)

- Label `blue_danube`, `src_atari/asm/music.m68:18`.
- Header: `dc.w 3` channels, then per channel `dc.l theme_N` + `dc.w volume`
  (volumes 8, 8, 7). Voice 1 = melody, voice 2 = harmony, voice 3 = waltz bass.
- Each `theme_N` is a list of section pointers ending in 0:
  `section_0x, section_1x, section_2x, section_3x, section_2x, delay` (x = a/b/c).
- Section data: byte pairs `note,length`, terminated by `end_sect`.
  - Note = index into `tone_periods` (`notes.m68` names), or `rest`.
  - Player (`play`, `sounds.m68:901`): period counter = `2*length - 1` VBLs, so
    length 8 = 16 VBLs = 0.32 s (one waltz beat); 24 = one bar.
  - Length + 128 = "break": the note is shortened by one VBL and followed by a
    one-VBL rest (articulation for repeated notes).
- `delay` = `rest,127,end_sect` (pause at the end; the tune does not loop).
- Tone table `tone_periods`, `sounds.m68:2345`: 6 octaves x 12 PSG periods
  (2 MHz clock). `c1` = period 1911 ≈ 65.4 Hz, i.e. scientific C2.
- Fade: `start_fade` (`sounds.m68:1094`) lowers each voice's volume every
  `fade_rate` (15) VBLs.
- While music plays (`sound_type = 1`), `fx` ignores all effect requests.

Where it is started / stopped:

| Place | Action |
|---|---|
| `src_atari/asm/attract.m68:120` | Title/attract screen: `start_tune`; `start_fade` at `attract.m68:304` |
| `src_atari/asm/auto.m68:682` | Docking computer switched on: `start_tune` |
| `src_atari/asm/auto.m68:639` | Docking computer switched off: `start_fade` |
| `src_atari/asm/main.m68:767` | After docking: `start_fade` |
| `src_atari/asm/effects.m68:1431` | `well_done` (reaching Elite rating): `start_tune` |

## Effects driver

- Entry point `fx` (`sounds.m68:287`): `d0` = effect index; looks up
  `fx_vectors` (`sounds.m68:2365`), allocates one of 3 channels
  (`allocate_channel`), runs the `fx_xxx` setup routine. A per-VBL `service`
  routine (`do_xxx`) then animates the effect.
- Setup routines use the `set_fx` macro (`sounds.m68:146`) to build a parameter
  list (`tone`, `volume`, `duration`, `cycle`, `direction`, `service`, `flagptr`,
  `noise_on`, `envelope`, `noise_tone`, `hold`, `done`) interpreted by
  `setup_vectors` (`sounds.m68:2357`).
- Tuning constants: `sounds.m68:23-53`.
- Effects are skipped if `f_fx` (Effects OFF), music playing, or `hold_sound`.
  Exception (`src_atari` only): hyperspace, ECM and the energy-bomb flash start
  their own timers in `fx` before the Effects check, so gameplay/visuals still run.

## Effect table (`fx_vectors`, `sounds.m68:2365`)

| # | Constant | Setup / service (line) | Sound | Triggered from (`q_sfx`) |
|---|---|---|---|---|
| 0 | `sfx_keyclick` | `fx_keyclick` (1636) / `mark_time` | Short tone, hardware envelope | `bios.m68:939` (`get_key`), `action.m68:181,185,194,429` |
| 1 | `sfx_locked` | `fx_locked` (1672) / `mark_time` | Fixed short beep (tone 50, vol 12) | `vector.m68:1008,1016` (`check_sights`), `except.m68:92` (`vblank`), `cargo.m68:728` |
| 2 | `sfx_explosion` | `fx_explosion` (1691) / `do_explosion` (1701) | Random noise, volume decays 15→0 | `combat.m68:164,745,1178`, `flight.m68:1170`, `logic.m68:874` |
| 3 | `sfx_laser` | `fx_multi_laser` (1725) / `do_multi_laser` (1735) | Envelope ramp + rising tone period | `combat.m68:1532` (`fire`); `logic.m68:639` only if `aifiresound` |
| 4 | `sfx_shields` | `fx_shields` (1753) / `do_shields` (1764) | Noise sweep 0→25 | `combat.m68:149,963` |
| 5 | `sfx_alert` | `fx_alert` (1783) / `do_alert` (1793) | Tone sweep 300→150 | `combat.m68:1391` (enemy missile), `except.m68:78` |
| 6 | `sfx_error` | `fx_error` (1812) / `do_error` (1822) | Two-tone beep 512 then 768 | `bios.m68:1346,1968`, `auto.m68:702`, `cargo.m68:754`, `cockpit.m68:884`, `combat.m68:212`, `flight.m68:1350`, `galaxy.m68:1928`, `main.m68:545`, `pdata.m68:407` |
| 7 | `sfx_hexagon` | `fx_hexagon` (1843) / `do_hexagon` (1850) | Tone tied to `hex_tone` (station tunnel) | **Unused** (no caller) |
| 8 | `sfx_ecm` | `fx_ecm` (1877) / `do_ecm` (1888) | Tone oscillating 100↔200, 20 cycles; held channel | `combat.m68:115` (`engage_ecm`), `logic.m68:760` |
| 9 | `sfx_hit` | `fx_hit` (1930) / `do_hit` (1940) | Falling noise sweep | `combat.m68:1226` (`scramble`) |
| 10 | `sfx_spacejump` | `fx_spacejump` (1957) / `do_spacejump` (1969) | "Whiplash": tone + noise, decaying | `flight.m68:971` (`torus`) |
| 11 | `sfx_missile` | `fx_missile` (2011) / `do_missile` (2022) | Noise with decaying volume | `combat.m68:1806`, `flight.m68:1430`, `main.m68:1201` |
| 12 | `sfx_hyperspace` | `fx_warp` (2049) / `do_warp1`, `do_warp2` | Phase 1 ramped tones (250 VBLs), phase 2 noise | `effects.m68:772` (`hyperspace_effect`) |
| 13 | `sfx_cargo` | `fx_cargo` (2113) / `do_cargo` (2124) | Two tones (80, 120) | `flight.m68:1315` (`salvage_message`) |
| 14 | `sfx_bomb` | `fx_bang` (2182) / `do_bang` → `do_bomb` (2158) | Rising noise, then decaying noise | `combat.m68:2807` |
| 15 | `sfx_doors` | `fx_doors` (2220) / `do_doors` (2232) | Hangar door ramp tone | **Unused** (no caller) |
| 16 | `sfx_teletype` | `fx_teletype` (1653) / `mark_time` | Teletype tick | `bios.m68:495` (`print_string`) |
| 17 | `sfx_launch` | `fx_launch` (2249) / `do_launch` (2264) | **New in `src_atari`**: 4.68 s engine spool-up, tone + noise with `launch_flutter` | `effects.m68:223` (`launch_sequence`) |

Notes:
- Index 14 points to `fx_bang`, not `fx_bomb`; `fx_bomb` (2147) is not in the table.
- `fx_slam` (`sounds.m68:~2313`) is inside `ifne 0` and is still unported Z80 code
  from the MSX version.
- `src_orig` table has entries 0–16 only (no `fx_launch`).

## Continuous sounds (new in `src_atari`, not in `src_orig`)

Updated every VBL, outside `fx_vectors`:

| Routine (line) | Sound |
|---|---|
| `update_beam_sound` (`sounds.m68:800`) | Held Beam laser (tone 316) or Military laser (tone 176), modulated by `beam_modulation` (`sounds.m68:896`); reserves one channel |
| `update_rcs_sound` (`sounds.m68:588`) | Soft noise hiss while rolling/pitching; disabled by `f_no_rcs`; expendable channel |
| `update_engine_sound` (`sounds.m68:691`) | Tone-only motor while Space or `/` held, pitch from `speed` |
| `stop_rcs_sound`, `prepare_rcs_frame`, `publish_rcs_sound` (`sounds.m68:519-588`) | Frame-level control of the RCS/engine requests |

## Possible follow-up work

- Export `blue_danube` to MIDI by parsing `music.m68` (MIDI note = note index
  + 36, since index 0 sounds at ≈ 65.4 Hz = C2 = MIDI 36; one tick = 1/50 s).
- Render each effect to WAV by emulating the YM2149 and the `do_xxx` service
  routines at 50 Hz.
