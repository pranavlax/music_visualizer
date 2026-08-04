#!/usr/bin/env python3
"""Music visualizer -- Phase 1 CLI.

Turn an audio file into an interactive pitch-contour plot (melody as a wave),
with a toggle between absolute pitch (Hz) and relative swara (Sa Re Ga Ma...).

Usage:
    python visualize.py recording.wav --sa C#3
    python visualize.py alaap.mp3 --sa 146.83 -o alaap.html
    python visualize.py recording.wav        # auto-guess Sa from the median pitch

The tonic (--sa) can be a note name like 'C#3' or 'D3', or a frequency in Hz.
If omitted, Sa is guessed as the median voiced pitch (fine for a quick look;
set it explicitly for a meaningful swara axis).
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from pitch import extract_pitch          # noqa: E402
from plot import build_figure, save_html  # noqa: E402
from segment import segment_track        # noqa: E402
from swara import parse_tonic, hz_to_note_name  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description="Visualize melody as a pitch contour.")
    p.add_argument("audio", help="Path to an audio file (.wav, .mp3, ...)")
    p.add_argument("--sa", help="Tonic Sa as a note name (e.g. C#3) or frequency in Hz.")
    p.add_argument("-o", "--out", help="Output HTML path (default: <audio>.html)")
    p.add_argument("--fmin", type=float, default=65.0, help="Lowest pitch to track (Hz).")
    p.add_argument("--fmax", type=float, default=1000.0, help="Highest pitch to track (Hz).")
    # cleanup controls
    p.add_argument("--min-confidence", type=float, default=0.0,
                   help="Drop frames below this pYIN voicing probability (0 = keep all, continuous line).")
    p.add_argument("--smooth", type=int, default=5, metavar="FRAMES",
                   help="Median-smoothing window in frames (0 = off).")
    p.add_argument("--no-octave-fix", action="store_true",
                   help="Disable octave-jump repair.")
    # segmentation controls (held swara vs glide/meend)
    p.add_argument("--no-segment", action="store_true",
                   help="Skip held/meend segmentation; draw a single plain contour line.")
    p.add_argument("--meend-thresh", type=float, default=40.0, metavar="CENTS/SEC",
                   help="Slope above which a frame counts as gliding, not held (default: 40).")
    p.add_argument("--min-segment", type=float, default=0.12, metavar="SECONDS",
                   help="Merge held/glide segments shorter than this (default: 0.12s).")
    args = p.parse_args(argv)

    if not os.path.exists(args.audio):
        p.error(f"File not found: {args.audio}")

    print(f"Analyzing {args.audio} ...", file=sys.stderr)
    track = extract_pitch(
        args.audio,
        fmin=args.fmin,
        fmax=args.fmax,
        min_confidence=args.min_confidence,
        fix_octaves=not args.no_octave_fix,
        median_kernel=args.smooth,
    )

    if args.sa:
        tonic_hz = parse_tonic(args.sa)
        sa_source = f"set to {args.sa}"
    else:
        tonic_hz = track.voiced_median_hz
        sa_source = "auto-guessed from median pitch (pass --sa for accuracy)"
    print(f"Sa = {tonic_hz:.2f} Hz (~{hz_to_note_name(tonic_hz)}), {sa_source}", file=sys.stderr)

    segments = frame_kind = None
    if not args.no_segment:
        segments, frame_kind = segment_track(
            track, tonic_hz,
            slope_thresh=args.meend_thresh,
            min_segment_sec=args.min_segment,
        )
        n_held = sum(1 for s in segments if s.kind == "held")
        n_glide = sum(1 for s in segments if s.kind == "glide")
        print(f"Segmented into {n_held} held swara(s) and {n_glide} glide/meend(s).",
              file=sys.stderr)

    out = args.out or (os.path.splitext(args.audio)[0] + ".html")
    title = f"Pitch contour — {os.path.basename(args.audio)}"
    fig = build_figure(track, tonic_hz=tonic_hz, title=title,
                        segments=segments, frame_kind=frame_kind)
    save_html(fig, out)
    print(f"Wrote {out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
