"""Segment a pitch contour into held swaras and glides (meends).

A pitch contour reads, musically, as an alternation of two kinds of material:
stretches where the pitch holds roughly still (a swara) and stretches where it
moves continuously between two pitches (a meend). This module turns the
frame-by-frame contour from pitch.py into that segmentation, working in
cents-space so "how fast is it moving" is measured independent of register.

The classification knob is a slope threshold in cents/second: below it, a
frame counts as *held*; at or above it, *gliding*. ~40 cents/sec is a
reasonable default -- well below a fast taan, comfortably above the natural
wobble of a sustained note or a gentle vibrato.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from swara import nearest_swara_label


@dataclass
class Segment:
    start_time: float
    end_time: float
    kind: str  # "held" | "glide" | "unvoiced"
    start_cents: float | None = None
    end_cents: float | None = None
    label: str = ""  # e.g. "G" for a held swara, "R -> G" for a glide

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time

    @property
    def mid_time(self) -> float:
        return (self.start_time + self.end_time) / 2.0

    @property
    def mid_cents(self) -> float | None:
        if self.start_cents is None or self.end_cents is None:
            return None
        return (self.start_cents + self.end_cents) / 2.0


def _voiced_runs(voiced: np.ndarray):
    """Yield (start_idx, end_idx) [inclusive] for each contiguous voiced run."""
    idx = np.flatnonzero(voiced)
    if idx.size == 0:
        return
    breaks = np.flatnonzero(np.diff(idx) > 1)
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    for s, e in zip(starts, ends):
        yield int(s), int(e)


def _local_slope(times: np.ndarray, cents: np.ndarray) -> np.ndarray:
    """Cents/second slope at each frame, via centered differences."""
    if len(times) < 2:
        return np.zeros_like(cents)
    return np.gradient(cents, times)


def _coalesce_adjacent(raw: list[list]) -> list[list]:
    """Merge consecutive raw entries that ended up with the same kind.

    _merge_short can leave two same-kind entries next to each other (it
    absorbs a short blip into whichever neighbor is longer, but doesn't know
    that neighbor's *other* side might now match too) -- without this pass a
    single continuous meend can come out as several artificially-split glide
    segments.
    """
    if not raw:
        return raw
    out = [list(raw[0])]
    for kind, i0, i1 in raw[1:]:
        if kind == out[-1][0]:
            out[-1][2] = i1
        else:
            out.append([kind, i0, i1])
    return out


def _merge_short(raw: list[list], t: np.ndarray, min_sec: float) -> list[list]:
    """Fold segments shorter than min_sec into their longer neighbor, so a
    couple of noisy frames don't flicker the classification back and forth."""
    if len(raw) <= 1:
        return raw
    changed = True
    while changed and len(raw) > 1:
        changed = False
        for i, (_kind, i0, i1) in enumerate(raw):
            dur = t[i1] - t[i0]
            if dur < min_sec:
                if i == 0:
                    raw[i + 1][1] = i0
                elif i == len(raw) - 1:
                    raw[i - 1][2] = i1
                else:
                    left_dur = t[i0] - t[raw[i - 1][1]]
                    right_dur = t[raw[i + 1][2]] - t[i1]
                    if left_dur >= right_dur:
                        raw[i - 1][2] = i1
                    else:
                        raw[i + 1][1] = i0
                del raw[i]
                changed = True
                break
    return raw


def segment_pitch(
    times: np.ndarray,
    cents: np.ndarray,
    voiced: np.ndarray,
    *,
    slope_thresh: float = 40.0,     # cents/sec: below = held, at/above = gliding
    min_segment_sec: float = 0.12,  # merge anything shorter than this
) -> tuple[list[Segment], np.ndarray]:
    """Classify a pitch contour into held-swara / glide(meend) / unvoiced segments.

    Returns (segments, frame_kind) where frame_kind is a same-length array of
    "held" / "glide" / "unvoiced" labels, one per input frame -- handy for
    building per-kind overlay traces without re-deriving index ranges.
    """
    n = len(times)
    segments: list[Segment] = []
    frame_kind = np.full(n, "unvoiced", dtype=object)
    prev_end = None

    for run_start, run_end in _voiced_runs(voiced):
        gap_start = 0 if prev_end is None else prev_end + 1
        if run_start > gap_start:
            segments.append(Segment(times[gap_start], times[run_start - 1], "unvoiced"))

        t = times[run_start:run_end + 1]
        c = cents[run_start:run_end + 1]
        slope = np.abs(_local_slope(t, c))
        is_glide = slope >= slope_thresh

        # collapse into raw runs of the same class (indices local to this run)
        raw = []
        cur_kind = "glide" if is_glide[0] else "held"
        cur_start = 0
        for i in range(1, len(t)):
            k = "glide" if is_glide[i] else "held"
            if k != cur_kind:
                raw.append([cur_kind, cur_start, i - 1])
                cur_kind, cur_start = k, i
        raw.append([cur_kind, cur_start, len(t) - 1])

        raw = _coalesce_adjacent(_merge_short(raw, t, min_segment_sec))

        for kind, i0, i1 in raw:
            seg_c = c[i0:i1 + 1]
            frame_kind[run_start + i0: run_start + i1 + 1] = kind
            if kind == "held":
                mean_c = float(np.nanmean(seg_c))
                segments.append(Segment(t[i0], t[i1], "held", mean_c, mean_c,
                                         nearest_swara_label(mean_c)))
            else:
                c0, c1 = float(seg_c[0]), float(seg_c[-1])
                segments.append(Segment(
                    t[i0], t[i1], "glide", c0, c1,
                    f"{nearest_swara_label(c0)} -> {nearest_swara_label(c1)}",
                ))

        prev_end = run_end

    if prev_end is not None and prev_end < n - 1:
        segments.append(Segment(times[prev_end + 1], times[-1], "unvoiced"))

    return segments, frame_kind


def segment_track(track, tonic_hz: float, **kwargs) -> tuple[list[Segment], np.ndarray]:
    """Convenience wrapper: segment a PitchTrack (from pitch.py) directly."""
    from swara import hz_to_cents

    cents = hz_to_cents(track.f0_hz, tonic_hz)
    return segment_pitch(track.times, cents, track.voiced, **kwargs)
