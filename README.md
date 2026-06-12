# Music Visualizer

A tool to visualize melody and harmony as **pitch over time**, with support for
Indian classical music (raags, meends). See [PLAN.md](PLAN.md) for the full
architecture and roadmap.

## Core idea
Plot the **pitch contour** (fundamental frequency vs time), not a raw waveform —
that's the only view where meends (glides between swaras) are visible. The y-axis
toggles between absolute pitch (Hz / keys) and relative swara (Sa Re Ga Ma...,
measured in cents above a chosen tonic Sa).

## Status
Phase 1 (file in → interactive pitch-contour plot). See PLAN.md §7.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Layout
```
src/        pitch extraction, swara math, plotting
samples/    small test clips (most audio is gitignored)
notebooks/  exploration / scratch
```
