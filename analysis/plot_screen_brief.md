# How to add a full-screen plot (Bode, FFT) in scope mode: what the code base gives (research brief, 2026-12-12)

From a read-only study of fw/ (nothing built). Line numbers are of that day.

**No screen of ours takes over the scope screen yet.** The meter screen replaces the stock picture only in multimeter
mode (decode_ui.c ~2324); strips do not run there. In scope mode the stock renderer always runs and ours paints over
it: the nearest precedents are the full-width lists (menu_draw MENU_FULL, plog_draw, res_draw), index 2 over x 8..313,
y 22..186.

## Takeover
- Full: stock renderer into FW_FB, then overlay_flush (decode_ui.c ~2360) -> draw_ours(FW_FB) -> fw_flush, every pass.
- Strips: strip_step (strips.c ~313) -> ui_draw -> draw_ours, once for the dry pass (hash) and, if changed, once per
  strip (4 strips of 60 rows). One hook in draw_ours covers both.
- Strip contract: draw only through strip-safe writers (menu_fill, fw_draw_text / stock set_pixel via sp_entry, or an
  own writer using strip_view(fb,&y0,&y1) and strip_mix as panel() and ring_draw do). Issue the same calls in every
  strip; never cull by strip rows (else the frame is marked torn and drawn again). mm_reading writes fb directly: not
  strip-safe.
- The FPGA draws grid and traces in x 11..310, y 20..219 only where the framebuffer has index 0. Fill with index 2
  (black, fixed) to hide them. 1 = white, 2 = black fixed; 3..15 theme colours (5 CH1 yellow, 6 CH2 blue, 8 light
  grey, 9 red, 10 / 12 dim, 11 line, 4 panel).
- Leaving: FW_REDRAW_ALL = 1 or fw_redraw_wave().

## Primitives
- menu_fill(fb, x, y, w, h, colour) (menu.c:27): rectangles, lines, pixels.
- fw_draw_text(x, y, s, font, colour, bg, fb), fw_text_width(s, font); fonts 0, 1, 3, 4 usable (2 and most of 5 are
  overwritten by patch code). text_draw / text_w (menu.c) with '\1' as the degree ring. meter.c statics to copy:
  mm_text, mm_box (1-px frame), mm_choice, mm_softkeys (boxes 76 px wide at x = 2 + 80k, rows 209..239).
- No line / polyline routine. A curve: one menu_fill(x, top, 1, bot - top + 1, c) per column, joined to the previous
  column (the loop of mm_trend, meter.c ~2374-2395).

## Keys
- key_hook -> our_key (decode_ui.c ~2753): Decode list, sm_list_key (scope_lists.c ~1631), lane, Back, sm_menu_key,
  stock. With no list open sm_list_key swallows the soft keys: plot_key must come BEFORE it, guarded by
  !sm_shown(&S.menu) && !(FW_CONFIRM & 1). Pace arrows with arrow_step(). Copy the "right arrow that closed a list
  is still held" check (SM_HELD, ~1653).
- Draw the soft-key labels ourselves (as mm_softkeys); do not rely on the Decode bar (it hides after Menu Time, and
  the Decode settings list lives only while bar_shown(), closed at ~1450): Settings on the plot needs that rule
  extended or a list of its own.
- Back with no list: plot off, fw_redraw_wave(). Lists on top: draw the plot first, then sm_draw / kp_draw.

## Budgets
- About 8192 colour runs a frame (NOTES.md ~438): not checked at build; test t42_runs (test_ui.c ~16253, limit 4000).
  Meter screen 4802, with a list 5943, keyboard 6306. A 1-px vertical line costs 2 runs in every row it crosses:
  few verticals, horizontal grid lines, a joined line for the FFT (not bars).
- Strips: a frame every 0.25 .. 0.37 s at best; keys delay a frame.
- Stack limit 520; worst 512 (decode_task > hunt_tick). Display roots: overlay_flush 480, strip_step 520 at step 30.
  New plot.c must be added to stack_check.py's file list and build_patch.py; helpers noinline, text buffers in leaves.
- RAM: S full; RAM2 6 bytes left after Bode's two; bode_t has ~4 spare bytes. Curve data could use FW_MSC_BUF beyond
  the meter's trend while USB is HID.

## The Horizontal row
- H_XY (scope_lists.c ~520, 555, 586) is a switch; a multi-value row returns sm_text(out, names[v]) | grey and steps
  (v + (dir > 0 ? 1 : N - 1)) % N (as Coupling, ~414, ~474). Turn XY off before FFT / Bode. Tests and the app's sim
  depend on the label "XY mode": test_ui.c ~4863, 4990, 4998; desktop/scopelink/sim.py ~1503.

## Tests
- test_ui.c: fake framebuffer, f_draw_text records drawn[] texts; display_pass (Full), strip_display, menu_pass, tap;
  any_drawn, drawn_is, text_anywhere, fb_pixel, t42_runs. Emulator: Machine, screenshot() (.indices for run counts),
  `:DECode X 1` for Strips.

## Skeleton
1. plot.c: plot_on(), noinline plot_draw(fb), plot_key(key), plot_tick().
2. draw_ours: first scope-mode branch: if plot_on(): plot_draw, then the list on top; return.
3. our_key: plot_key before sm_list_key.
4. decode_task: plot_tick next to meter_scope_tick.
5. scope_lists.c: the row.
6. Tests with t42_runs; an emulator script with Strips.
