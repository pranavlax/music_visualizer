"""Render a pitch track as an interactive pitch-contour plot.

x = time, y = pitch. A toggle switches the y-axis between:

  - Swara (relative): cents above the chosen tonic Sa, with swara gridlines.
  - Absolute (Hz):    frequency on a log axis, with Western-key gridlines.

When segmentation (see segment.py) is supplied, the contour is split into a
"held swara" trace and a "glide / meend" trace, colored differently, with
text labels on the segments long enough to be worth naming -- so a meend
reads as a distinct, named thing on the chart rather than just "the line
moved". Without segmentation, it falls back to a single plain contour line.

Output is a single self-contained HTML file you can open in any browser.
"""

from __future__ import annotations

import numpy as np

from swara import (
    cents_to_hz,
    hz_to_cents,
    hz_to_note_name,
    key_gridlines,
    nearest_swara_label,
    swara_gridlines,
)

HELD_COLOR = "#1f6feb"   # blue -- held swara
GLIDE_COLOR = "#e8590c"  # orange -- glide / meend

# Only label segments at least this long, so brief passing tones between two
# held notes don't clutter the chart with text.
HELD_LABEL_MIN_SEC = 0.15
GLIDE_LABEL_MIN_SEC = 0.30


def _hover_customdata(hz: np.ndarray, cents: np.ndarray) -> np.ndarray:
    note_names = [hz_to_note_name(f) if np.isfinite(f) else "" for f in hz]
    swara_names = [nearest_swara_label(c) for c in cents]
    return np.column_stack([
        np.where(np.isfinite(hz), hz, np.nan),
        note_names,
        swara_names,
    ])


def _kind_mask(frame_kind: np.ndarray, kind: str, values: np.ndarray) -> np.ndarray:
    """values with everything not matching `kind` blanked to NaN, so the trace
    only draws (and breaks across) that kind's frames."""
    out = np.full(values.shape, np.nan)
    mask = frame_kind == kind
    out[mask] = values[mask]
    return out


def _segment_annotations(segments, *, in_hz: bool, tonic_hz: float) -> list[dict]:
    anns = []
    for seg in segments:
        if seg.kind == "held" and seg.duration >= HELD_LABEL_MIN_SEC:
            color, font_size, yshift = HELD_COLOR, 12, 12
        elif seg.kind == "glide" and seg.duration >= GLIDE_LABEL_MIN_SEC:
            color, font_size, yshift = GLIDE_COLOR, 11, -14
        else:
            continue
        y = cents_to_hz(seg.mid_cents, tonic_hz) if in_hz else seg.mid_cents
        anns.append(dict(
            x=seg.mid_time, y=y, text=seg.label, showarrow=False,
            font=dict(color=color, size=font_size), yshift=yshift,
        ))
    return anns


def build_figure(track, tonic_hz: float, title: str = "Pitch contour",
                  segments=None, frame_kind=None):
    """Return a Plotly Figure for a PitchTrack, defaulting to the swara view.

    If `segments`/`frame_kind` (from segment.segment_track) are given, the
    contour is drawn as two colored traces (held swara / glide-meend) with
    labels; otherwise a single plain contour line is drawn.
    """
    import plotly.graph_objects as go

    times = track.times
    hz = track.f0_hz
    cents = hz_to_cents(hz, tonic_hz)
    customdata = _hover_customdata(hz, cents)

    hovertemplate = (
        "t = %{x:.2f}s<br>"
        "%{customdata[0]:.1f} Hz (%{customdata[1]})<br>"
        "swara ≈ %{customdata[2]}<extra></extra>"
    )

    # Gridlines for each mode.
    finite_hz = hz[np.isfinite(hz)]
    if finite_hz.size:
        fmin, fmax = float(np.nanmin(finite_hz)), float(np.nanmax(finite_hz))
        # pad an octave-ish so the contour isn't jammed against the frame
        fmin *= 0.9
        fmax *= 1.1
    else:
        fmin, fmax = 65.0, 1000.0

    swara_lines = swara_gridlines(octaves_below=1, octaves_above=2)
    # only keep swara gridlines within the data's cent range
    cmin, cmax = hz_to_cents(np.array([fmin, fmax]), tonic_hz)
    swara_lines = [g for g in swara_lines if cmin <= g.value <= cmax]
    key_lines = key_gridlines(fmin, fmax)

    fig = go.Figure()

    if segments is not None and frame_kind is not None:
        held_cents = _kind_mask(frame_kind, "held", cents)
        glide_cents = _kind_mask(frame_kind, "glide", cents)
        held_hz = _kind_mask(frame_kind, "held", hz)
        glide_hz = _kind_mask(frame_kind, "glide", hz)

        fig.add_trace(go.Scattergl(
            x=times, y=held_cents, mode="lines",
            line=dict(color=HELD_COLOR, width=3),
            connectgaps=False, customdata=customdata,
            hovertemplate=hovertemplate, name="held swara",
        ))
        fig.add_trace(go.Scattergl(
            x=times, y=glide_cents, mode="lines",
            line=dict(color=GLIDE_COLOR, width=2.5),
            connectgaps=False, customdata=customdata,
            hovertemplate=hovertemplate, name="glide (meend)",
        ))
        y_by_mode = {
            "swara": [held_cents, glide_cents],
            "hz": [held_hz, glide_hz],
        }
        annotations_swara = _segment_annotations(segments, in_hz=False, tonic_hz=tonic_hz)
        annotations_hz = _segment_annotations(segments, in_hz=True, tonic_hz=tonic_hz)
    else:
        fig.add_trace(go.Scattergl(
            x=times, y=cents, mode="lines",
            line=dict(color=HELD_COLOR, width=2),
            connectgaps=False, customdata=customdata,
            hovertemplate=hovertemplate, name="pitch",
        ))
        y_by_mode = {"swara": [cents], "hz": [hz]}
        annotations_swara, annotations_hz = [], []

    def axis(title_text, tickvals, ticktext, axis_type, rng=None):
        return dict(
            title=title_text,
            tickmode="array",
            tickvals=tickvals,
            ticktext=ticktext,
            type=axis_type,
            range=rng,
            gridcolor="rgba(0,0,0,0.12)",
            zeroline=False,
        )

    swara_axis = axis(
        f"Swara (cents above Sa = {tonic_hz:.1f} Hz)",
        [g.value for g in swara_lines],
        [g.label for g in swara_lines],
        "linear",
    )
    hz_axis = axis(
        "Frequency (Hz)",
        [g.value for g in key_lines],
        [g.label for g in key_lines],
        "log",
        rng=[np.log10(fmin), np.log10(fmax)],
    )

    fig.update_layout(
        title=title,
        xaxis=dict(title="Time (s)", gridcolor="rgba(0,0,0,0.08)"),
        yaxis=swara_axis,
        annotations=annotations_swara,
        plot_bgcolor="white",
        template="simple_white",
        margin=dict(l=80, r=30, t=70, b=50),
        showlegend=segments is not None,
        legend=dict(x=1.0, y=1.12, xanchor="right", yanchor="top", orientation="h"),
        updatemenus=[
            dict(
                type="buttons",
                direction="right",
                x=0.0, y=1.12, xanchor="left", yanchor="top",
                buttons=[
                    dict(
                        label="Swara (relative)",
                        method="update",
                        args=[{"y": y_by_mode["swara"]},
                              {"yaxis": swara_axis, "annotations": annotations_swara}],
                    ),
                    dict(
                        label="Absolute (Hz)",
                        method="update",
                        args=[{"y": y_by_mode["hz"]},
                              {"yaxis": hz_axis, "annotations": annotations_hz}],
                    ),
                ],
            )
        ],
    )
    return fig


def save_html(fig, out_path: str) -> str:
    fig.write_html(out_path, include_plotlyjs="cdn")
    return out_path
