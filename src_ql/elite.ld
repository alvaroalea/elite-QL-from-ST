/* Sinclair QL layout. build.py links the image twice, replacing __BASE__ with two
   different addresses, and derives the relocation table from the differences.
   Module order and buffer sizes follow the original ELITE.LNK; the ST's second
   screen no longer needs 32 KB alignment and the QL host interface (qlbss) goes first. */
SECTIONS
{
  . = __BASE__;
  .text : { *(text) }
  .bss (NOLOAD) : {
    . = ALIGN(4);
    *(qlbss)
    . = ALIGN(4);
    textscr = .;
    *(workspace)
    . = textscr + __TEXTSCR_SIZE__;
    . = ALIGN(4);
    hyper_buffer = .;  . = . + 1024;  /* QL: saved words of the hyperspace cursor */
    left_arm = .;      . = . + 200 * 2;
    right_arm = .;     . = . + 200 * 2;
    save1_buffer = .;  . = . + 4096;
    max1 = .;
    save2_buffer = .;  . = . + 4096;
    max2 = .;
    bitmaps = .;       . = . + __BITMAPS_SIZE__;
    . = ALIGN(4);
    texture = .;       . = . + __TEXTURE_SIZE__;
    . = ALIGN(4);
    obj_data = .;      . = . + 20156;
    logo = .;          . = . + __LOGO_SIZE__;
    . = ALIGN(4);
    dust_cos = .;      . = . + 57 * 128 * 2;
    dust_sin = .;      . = . + 57 * 128 * 2;
    cockpit = .;       . = . + __COCKPIT_SIZE__;
    . = ALIGN(4);
    vars = .;
    . = . + var_size;
    ram_end = .;
    /* QL: the game's two Mode 8 buffers, last, so that the host can leave them out
       when Minerva's dual screen ($20000/$28000) is used (build.py checks the size). */
    . = ALIGN(4);
    st_screen = .;     . = . + 32768 + 256;
    other_screen = .;  . = . + 32768 + 256;
    ql_end = .;
  }
}
