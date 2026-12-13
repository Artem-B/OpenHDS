# Bode plot on the scope: design (draft for approval, 2026-12-12)

Asked for in Discussions #6. The desktop app has a Bode page; this puts a smaller one on the scope itself.
Mockup: `analysis/bode_mockup/bode_sheet.png` (a drawing, not firmware output).

## What it is for

Someone at the bench with a filter, an amplifier or a transformer wants to see how its gain and phase change with
frequency, without a PC. The scope's own generator drives the circuit, CH1 looks at the circuit's input, CH2 at its
output, and the scope steps the frequency and draws gain and phase against it.

## Goals

- A new analysis mode **Bode** in the Mode row, after Pulse. S models only (it needs the generator).
- One sweep from Start to Stop on a log grid, gain in dB and phase in degrees per point.
- The two curves on the plot at its full width, the main numbers on the result line, the rest in Details.
- The scope is put back as it was after the sweep, and after Stop in the middle of one.
- No new RAM. The points live where the other analysis modes keep their state (288 bytes); the curves live in the
  reference traces.

## Not in this version

- Markers or a cursor on the curve (Details lists every point instead).
- Saving a sweep to the drive, and reading it over USB (a later step: `:DECode?` could list the points).
- Averaging several shots per point, linear sweeps, more than one sweep overlaid.
- Anything the app does beyond this (margins, comparison with a saved sweep).

## What would make it a failure

- The generator output coming on without the user having confirmed it.
- A sweep that leaves the scope changed (time base, V/div, trigger, generator frequency) without saying so.
- Numbers that look exact where the measurement is not: a point whose output is lost in the noise must say so.

## How it works for the user

1. Wiring, said in USING.md and in a note when the mode is chosen: Gen Out to the circuit's input and to CH1; the
   circuit's output to CH2.
2. Mode = Bode. Settings (a list, as the other modes' options): **Start**, **Stop**, **Points per decade** (5, 10, 20),
   **Amplitude**, **Gain scale** (5, 10, 20 dB/div), **Start sweep**. Frequencies and the amplitude are typed with the
   keypad the scope already has for values.
3. **Start sweep** (or the Run soft key): the first press shows "Gen output goes ON: right again"; the second starts.
   The generator must already play a sine: the mode never changes the waveform, and says "Set the generator to Sine"
   otherwise.
4. While it sweeps, the result line counts: `BODE 18/31 5.01kHz -10.4dB -72°`, and the curves grow from the left.
   Run/Stop or Back ends it early; what was measured stays.
5. At the end: `BODE 31/31 -3dB 1.59kHz -45°` (the corner found, or the peak for a band-pass, or just the gain
   range when there is neither). Details: the sweep's settings, corner / peak / slope, then every point.

## Approaches

| | A. Curves as reference traces (recommended) | B. Our own plot in the UI layer | C. One point only |
|---|---|---|---|
| What | Gain into reference trace R4, phase into R3, as FFT and Math already draw into R4. The display chip draws them | The firmware draws axes and curves itself over the plot area | Meas gets "gain and phase of CH2 against CH1 at the generator's frequency"; the user steps the frequency by hand |
| RAM | none new (the traces' own 300 bytes each) | a line buffer or none, but many colour runs | none |
| Flash | least | most (line drawing, labels) | very little |
| Looks | two curves at full width, the scope's own grid; axis labels only at the plot's edge | free: real axes, labels | no plot |
| Cost | R3 and R4 are taken while Bode is the mode (R4 already is by FFT and Math) | the display chip's limit of about 8192 colour runs a frame, and redraw time with Strips | - |

**Choice: A**, built in two steps, the first of which is C: step 1 measures one point (it proves the arithmetic on
the real scope and is useful by itself), step 2 adds the sweep, the curves and the list. B is kept for later if the
plot's edge labels turn out too poor.

## The measurement

- Per point: the generator's frequency is set, the time base chosen so that at least 8 periods are in the record,
  a wait of a few periods for the circuit to settle, one single shot, both channels read from the same capture.
- Gain and phase by correlating each channel with a sine and a cosine of the known frequency over a whole number of
  periods (one "bin" of a Fourier transform, where the frequency is known: no FFT needed). Gain = CH2 amplitude /
  CH1 amplitude with both V/div and probe factors; phase = CH2's angle minus CH1's.
- V/div: a channel that clips or uses less than about a division gets another V/div and the shot is repeated, at most
  four times, as in the app.
- A point whose CH2 amplitude is under about 2 ADC codes is marked `low` and drawn, but not used for the corner.
- Stored per point: gain in 0.1 dB and phase in 0.1 degrees (two 16-bit numbers). 288 bytes hold a header and up to
  60 points: 6 decades at 10 per decade.

## Limits to state in the docs

- About 40 dB below the input before a point is `low` (8-bit sampling), more when the input is large.
- A point takes roughly a second; under 100 Hz the periods themselves take longer.
- The top frequency is the generator's for the model.
- CH1 and CH2 share the ground: no floating measurements.

## Open, to be found out while building

- Calling OWON's set-frequency routine from our main-loop code (the app goes through the command parser).
- The stack depth of the fit (limit 520 bytes) and the flash it costs (21.1 KB free; guess 4 to 6 KB).
- Whether the reference trace R3 can be drawn in a second colour of ours, or shares R4's.
- The V4.10.0 target: the generator addresses are not in its table yet.

## Tests

- Host: the fit against computed sines (known gain and phase, noise, clipping, a low point), the log grid, the corner
  and peak finder, against the app's `bode.py` on the same inputs.
- Emulator: the sweep's sequence and the restore, the lists, the pictures.
- Scope: an RC low-pass (1 kOhm, 100 nF: corner 1.59 kHz) between Gen Out and CH2, compared with the app's sweep.

## Changed 2026-12-12 (after the first sweeps on the scope): screens of their own

The user, on seeing the curves as two thin reference traces over the live scope screen: "i want its own screen like
when you swap between xy and normal. for both bode and fft"; "instead of calling it display we need to let the user
know that it is xy bode fft"; "since we have our own bode screen now lets have everything work from there so you
dont have to swap modes". Mockups: `analysis/bode_mockup/plot_sheet.png` (make2.py).

- **Picking:** the Horizontal list's "XY mode" row becomes **"XY / FFT / Bode"** with the values Off, XY, FFT, Bode.
  FFT and Bode open a screen of ours in place of the scope screen; Off (or Back) returns to it.
- **The Bode screen:** the plot fills the screen. Frequency on a log axis along the bottom with a line per decade;
  gain (one colour) against a dB scale on the left, phase (another colour) against a degree scale on the right; a
  marker moved with left / right and a line under the plot with the marker's frequency, gain and phase, and the
  corner. Soft keys Run / Stop, Marker, Details, Settings. The curves are drawn by the firmware (approach B of the
  table above after all): the reference traces R3 and R4 are no longer used by Bode.
- **The FFT screen:** the spectrum over the full width, 0 to half the sample rate along the bottom, dB on the left,
  the strongest peaks numbered, the same marker and line (with THD), the same soft keys.
- **The generator from the Bode screen:** the sweep sets Sine, the amplitude (a row in its settings) and switches
  the output on by itself, and puts waveform, amplitude and output back afterwards. Because the output comes on from
  the scope, Run asks once: "Gen output goes ON: Run again". (This replaces ruling (1) of step 2, which left the
  generator's settings alone.)
- The steps: the generator control; the plot screen and its marker for Bode; the same screen for FFT; the row.
