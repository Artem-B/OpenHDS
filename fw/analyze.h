/* Analysis modes on the stopped capture (fw/analyze.c). They follow the decoders in the Mode list
 * and run like a decode: once on the capture on screen, or on every capture while hunting.
 *   Meas  timing and shape of the decode channel (and the other one if it is on): frequency,
 *         period, duty, +width, rise / fall time, overshoot / preshoot, CH1 -> CH2 delay and
 *         phase, the gain and phase of CH2 against CH1 by a sine fit (line 4), min..max over the captures of a run
 *   Math  CH1-CH2, CH1+CH2 or the average of the decode channel, drawn as reference trace R4
 *   FFT   spectrum of the decode channel (Hann or rectangular window), drawn as R4
 *   Mask  pass / fail of each capture against an envelope learnt from one capture (Learn key),
 *         drawn as R4; the hunt stops at the first failing capture (logs failures with Log On)
 *   Pulse the software pulse trigger: Learn takes the shortest and longest high and low time and
 *         the two levels from a good capture; the hunt then stops at the first capture with a time
 *         shorter or longer than that by more than an eighth (and 1.5 samples), or with a runt (a
 *         pulse that leaves one level by a quarter of the swing and comes back without reaching
 *         the other). Options: Any, Short, Long, Runt. Draws nothing into R4.
 *   Bode  gain and phase of CH2 against CH1 over frequency: the scope's generator (a sine, its output on, on the
 *         circuit's input and CH1; the circuit's output on CH2) is stepped from Start to Stop on a log grid, one
 *         single shot a point (the hunt of decode_ui.c takes them), the time base and both V/div chosen per point
 *         and put back at the end; the generator is made a sine with its output on for the sweep. The result is
 *         drawn on a screen of its own (ana_plot_bode; decode_ui.c plot_draw). Options: 5, 10, 20 points a decade.
 * plus a DMX / RDM test signal for the built-in generator (SCPI :DECode GEN).
 *
 * State lives in a caller-provided block (the decoder's event arrays, unused meanwhile); larger
 * work buffers in the firmware's FIL sector buffer while no file is open.
 */
#ifndef ANALYZE_H
#define ANALYZE_H

#include <stdint.h>
#include "proto.h"

enum { M_MEAS = P_COUNT, M_MATH, M_FFT, M_MASK, M_PULSE, M_BODE, M_END };
#define ANA_STATE_SIZE 288           /* bytes the caller provides, 4-byte aligned */
#define ANA_LINES 254                /* lines ana_line can have (FFT: its five peaks from line 3 on; Meas: 0 .. 4; Bode: 3 and its points, 251 at most) */

typedef void (*feed_fn)(void *ctx, int8_t s);
typedef void (*feed2_fn)(void *ctx, int8_t a, int8_t b);
/* decode_ui.c: one readout pass over the first n samples of the stopped acquisition */
uint32_t fifo_read(int ch, uint32_t n, feed_fn feed, void *ctx);
uint32_t fifo_read2(uint32_t n, feed2_fn feed, void *ctx);      /* CH1 and CH2 interleaved */

void        ana_reset(void *st);                                 /* clear results and statistics */
/* analyse the capture (n samples at rate Sa/s, decode channel ch); 1 = stop the hunt */
int         ana_run(void *st, int mode, int opt, int ch, uint32_t n, uint32_t rate);
/* overlay / report line 0..3 into out (PKT_LINE bytes); 0 = nothing on that line */
int         ana_line(const void *st, int mode, int opt, int ch, unsigned line, char *out);
int         ana_has(const void *st, int mode, int opt, int ch, unsigned line, char *scratch);   /* is there such a line (cheap for Bode) */
int         ana_learn(void *st, int opt, int ch, uint32_t n);    /* Mask: envelope; 0 = failed */
int         ana_learn_pulse(void *st, int ch, uint32_t n, uint32_t rate);   /* Pulse: the limits; 0 = failed */
void        ana_ref_off(void);                                   /* hide R4 again */
const char *ana_name(int mode);
const char *ana_opt(int mode, int opt);                          /* option label */
int         ana_opts(int mode);                                  /* number of options (>= 1) */
void        gen_signal(int kind);                                /* GEN_* */
/* (step 53) a waveform from the PC: gen_clear, then gen_run per run (returns the new table position), then gen_play:
 * the rest of the table at `code`, one table sample per `ns` nanoseconds (the caller checks 40 .. 1000000) */
void        gen_clear(void);
unsigned    gen_run(unsigned at, unsigned code, unsigned n);
void        gen_play(unsigned at, unsigned code, uint32_t ns);
/* Bode (analyze.c "Bode"): begin with the indexes of Start and Stop (0 .. BODE_FREQS - 1: 10 Hz .. 20 MHz in 1-2-5
 * steps) and the option; 0 = it cannot start (line 0 says why). arm: 1 = take the next shot now (the circuit has had
 * its time). force: 1 = the shot did not come, force a trigger. end: the scope as it was, after ana_run returned 1 or
 * a stop by hand, called with the scope running (a stopped one does not take a slower time base); harmless twice.
 * ftext: a frequency's name. */
#define BODE_FREQS 20
#define BODE_F0_DEFAULT 3            /* 100 Hz */
#define BODE_F1_DEFAULT 15           /* 1 MHz */
int         ana_bode_begin(void *st, unsigned f0, unsigned f1, int opt);
int         ana_bode_arm(void *st);
/* after ana_run has fitted a capture: the V/div, the point and the next frequency, from a place with little stack
 * under it (the stock routines it calls need their own); 1 = the sweep has ended, call ana_bode_end */
int         ana_bode_step(void *st);     /* 0, 1 = ended, 2 = call ana_bode_tune */
void        ana_bode_tune(void *st);     /* after a begin that returned 1, and after a step that returned 2 */
int         ana_bode_force(void *st);
void        ana_bode_end(void *st);
char       *ana_bode_ftext(char *p, unsigned idx);
/* the Bode plot into the screen's plot area (the caller has filled the screen): the axes for the sweep that is shown,
 * else for Start f0 and Stop f1; the curves; the marker at point mk (1 ..; 0 = none) and the line under the plot */
void        ana_plot_bode(uint8_t *fb, const void *st, unsigned f0, unsigned f1);
unsigned    ana_bode_points(const void *st);
/* the FFT's plot screen: the spectrum of the last run. opt as S.aopt: bits 0, 1 the window, bits 2, 3 the scale
 * (0 = 10, 1 = 5, 2 = 20 dB a division), bits 4, 5 the average (0 off, 1 over 4, 2 over 16 captures) */
void        ana_plot_fft(uint8_t *fb, const void *st, int opt);
unsigned    ana_fft_marker(void *st, int op);
int         ana_fft_wait(void *st, int arm);
char       *ana_gen_ampl_text(char *p);
void        ana_gen_ampl_step(int dir);
unsigned    ana_bode_marker(void *st, int op);
int         ana_bode_zoom(void *st);
int         ana_bode_zoomed(const void *st);
int         ana_vratio_q8(void);                                 /* CH2 V/div / CH1 V/div, x256 */
/* Where sample i of the record is on screen, in 1/16 of a plot column from the left edge of column
 * 0, by the firmware's window (first sample, samples per column); limited to +-32000. The plot has
 * columns 0..299. -32768 if the window's values are not usable. */
int         ana_col16(int32_t i);
/* (item 10) The trigger's sample index in the record: depth / 2 - K - offset x samples per division, K = 64 at 8K and
 * 48 at 4K (measured on an HDS2202S, 2026-12-06: analysis/NOTES.md "Trigger position in the true record"); offset =
 * hpos / 25 divisions (FW_HPOS), samples per division = rate x the time base named by `tb` ("500us", "1.0ms", "5.0ns",
 * "1.0s"). ANA_NO_TRIG for a name it cannot read, a rate of 0 or an index past +-2^31. */
#define ANA_NO_TRIG INT32_MIN
int32_t     ana_trig_index(uint32_t depth, uint32_t rate, const char *tb, int32_t hpos);

enum { GEN_OFF, GEN_DMX, GEN_RDM, GEN_INV };                     /* INV: the DMX frame upside down */

#endif
