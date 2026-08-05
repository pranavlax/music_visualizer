"""Wire a Plotly pitch-contour figure to an inline audio player so the chart
and the recording drive each other:

  - click on the contour     -> seek + play from that time
  - drag the scrub bar below -> scrub playback live, following your cursor
  - audio plays normally     -> a red dotted line sweeps across the chart

Dragging directly on the Plotly chart itself is deliberately *not* wired to
scrubbing: Plotly's default drag interaction is box-zoom, so a click-and-drag
there fights the browser over what a drag means (you get a zoom-select
rectangle instead of, or fighting with, playback scrubbing). Rather than
disable zoom/pan on the chart, this adds a plain, dependency-free scrub bar
underneath it -- its own div with its own mouse/touch handlers, nothing to do
with Plotly's event system, so there's nothing to conflict with.

Streamlit renders `st.audio` and `st.plotly_chart` as separate, sandboxed
components with no way to talk to each other, so this builds everything by
hand as one self-contained HTML block (for `st.iframe` / `st.components.v1.html`).

The audio is embedded as a base64 data URI. That's the simplest thing that
works without turning on Streamlit's static file server, at the cost of
duplicating the audio bytes into the page -- fine for short practice clips;
if long recordings ever make the page sluggish, switch to serving the file
from a static route instead.
"""

from __future__ import annotations

import base64

MIME_BY_SUFFIX = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
    ".m4a": "audio/mp4",
}


def mime_for(suffix: str) -> str:
    return MIME_BY_SUFFIX.get(suffix.lower(), "audio/wav")


def build_synced_player_html(fig, audio_bytes: bytes, suffix: str) -> str:
    """Return an HTML fragment: an audio player + the Plotly chart + a scrub
    bar, all wired together. `fig` is mutated in place (a playhead shape is
    appended to its layout)."""
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    mime = mime_for(suffix)

    existing_shapes = list(fig.layout.shapes or ())
    playhead_idx = len(existing_shapes)
    fig.update_layout(shapes=existing_shapes + [
        dict(type="line", xref="x", yref="paper", x0=0, x1=0, y0=0, y1=1,
             line=dict(color="#d6336c", width=1.5, dash="dot")),
    ])

    plot_html = fig.to_html(include_plotlyjs="cdn", full_html=False, div_id="pitch-plot")

    return f"""
<div style="font-family: -apple-system, sans-serif;">
  <audio id="player" controls style="width:100%; margin-bottom:8px;">
    <source src="data:{mime};base64,{b64}">
    Your browser doesn't support embedded audio.
  </audio>
  {plot_html}

  <div id="scrub-track"
       style="position:relative; height:22px; margin-top:10px; background:#eee;
              border-radius:11px; cursor:pointer; user-select:none;">
    <div id="scrub-fill"
         style="position:absolute; top:0; left:0; height:100%; width:0%;
                background:#f9c9d8; border-radius:11px; pointer-events:none;"></div>
    <div id="scrub-handle"
         style="position:absolute; top:50%; left:0%; width:16px; height:16px;
                margin-top:-8px; margin-left:-8px; border-radius:50%;
                background:#d6336c; box-shadow:0 0 0 2px #fff; pointer-events:none;"></div>
  </div>
  <div style="display:flex; justify-content:space-between; font-size:11px;
              color:#888; margin-top:3px;">
    <span id="scrub-cur">0:00</span>
    <span style="color:#aaa;">drag to scrub</span>
    <span id="scrub-total">0:00</span>
  </div>
</div>
<script>
(function() {{
  const player = document.getElementById('player');
  const plotDiv = document.getElementById('pitch-plot');
  const track = document.getElementById('scrub-track');
  const fill = document.getElementById('scrub-fill');
  const handle = document.getElementById('scrub-handle');
  const curLabel = document.getElementById('scrub-cur');
  const totalLabel = document.getElementById('scrub-total');
  const playheadIdx = {playhead_idx};

  function fmt(t) {{
    if (!isFinite(t) || t < 0) return '0:00';
    const m = Math.floor(t / 60), s = Math.floor(t % 60);
    return m + ':' + String(s).padStart(2, '0');
  }}

  function seekTo(t) {{
    if (typeof t === 'number' && isFinite(t) && t >= 0) {{
      player.currentTime = Math.min(t, player.duration || t);
    }}
  }}

  function movePlayhead(t) {{
    Plotly.relayout(plotDiv, {{
      [`shapes[${{playheadIdx}}].x0`]: t,
      [`shapes[${{playheadIdx}}].x1`]: t,
    }});
  }}

  function updateBar() {{
    const dur = player.duration || 0;
    const frac = dur > 0 ? Math.min(1, player.currentTime / dur) : 0;
    fill.style.width = (frac * 100) + '%';
    handle.style.left = (frac * 100) + '%';
    curLabel.textContent = fmt(player.currentTime);
    totalLabel.textContent = fmt(dur);
  }}

  function fracFromEvent(evt) {{
    const rect = track.getBoundingClientRect();
    const clientX = evt.touches ? evt.touches[0].clientX : evt.clientX;
    return Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
  }}

  let scrubbing = false;
  function scrubFromEvent(evt) {{
    const dur = player.duration || 0;
    seekTo(fracFromEvent(evt) * dur);
    updateBar();
  }}
  track.addEventListener('mousedown', function(e) {{ scrubbing = true; scrubFromEvent(e); }});
  window.addEventListener('mousemove', function(e) {{ if (scrubbing) scrubFromEvent(e); }});
  window.addEventListener('mouseup', function() {{ scrubbing = false; }});
  track.addEventListener('touchstart', function(e) {{ scrubbing = true; scrubFromEvent(e); }});
  window.addEventListener('touchmove', function(e) {{ if (scrubbing) scrubFromEvent(e); }});
  window.addEventListener('touchend', function() {{ scrubbing = false; }});

  // click a point on the contour itself: jump there and start playing
  // (a plain click, not a drag -- doesn't fight Plotly's box-zoom)
  plotDiv.on('plotly_click', function(evt) {{
    if (evt.points && evt.points.length) {{
      seekTo(evt.points[0].x);
      player.play();
    }}
  }});

  player.addEventListener('timeupdate', function() {{ movePlayhead(player.currentTime); updateBar(); }});
  player.addEventListener('loadedmetadata', updateBar);
}})();
</script>
"""
