"""AudiationSeq demonstration.

Builds one lesson protocol (major tonality, duple meter, tonic
function, difficulty 2), arranges its first pattern as a five-layer
Orff ensemble, scores a synthetic student response with one wrong
pitch, and writes the protocol (CSV/JSON), a multi-track MIDI file, a
MusicXML score and a summary figure to ``examples/output/``.

Run from the repository root:  python examples/run_demo.py
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from audiationseq import (  # noqa: E402
    PatternConfig,
    arrange_orff,
    build_lesson,
    generate_rhythm_pattern,
    generate_tonal_pattern,
    score_response,
    write_midi,
    write_musicxml,
    write_protocol_csv,
    write_protocol_json,
)

OUT = os.path.join(os.path.dirname(__file__), "output")
os.makedirs(OUT, exist_ok=True)

cfg = PatternConfig(tonality="major", meter="duple", function="tonic",
                    difficulty=2, seed=42)
steps = build_lesson(cfg, n_patterns=4)
write_protocol_csv(steps, os.path.join(OUT, "protocol.csv"))
write_protocol_json(steps, os.path.join(OUT, "protocol.json"), cfg)

first = steps[0]
parts = arrange_orff(first.tonal, first.rhythm, cfg, layers=5)
write_midi(parts, os.path.join(OUT, "ensemble.mid"), tempo_bpm=cfg.tempo_bpm)
write_musicxml(parts, os.path.join(OUT, "ensemble.musicxml"),
               title="AudiationSeq demo pattern (major, tonic, duple)")

# Synthetic response: correct rhythm, one pitch raised by a semitone.
response = list(first.tonal.midi)
response[1] += 1
score = score_response(first.tonal, response, first.rhythm,
                       first.rhythm.onsets, identified_function="tonic")

# Generation throughput check.
start = time.perf_counter()
for seed in range(10_000):
    sub = PatternConfig(seed=seed, difficulty=3)
    generate_tonal_pattern(sub)
    generate_rhythm_pattern(sub)
elapsed = time.perf_counter() - start

summary = {
    "config": vars(cfg),
    "lesson_steps": len(steps),
    "stages": sorted({s.stage for s in steps}),
    "first_pattern_degrees": first.tonal.degrees,
    "first_pattern_solfege": first.tonal.solfege,
    "first_pattern_midi": first.tonal.midi,
    "ensemble_parts": [p.name for p in parts],
    "synthetic_response_score": score,
    "generation_10000_patterns_seconds": round(elapsed, 3),
}
with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as fh:
    json.dump(summary, fh, indent=2)
print(json.dumps(summary, indent=2))

# Figure: piano-roll of the five ensemble layers.
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(len(parts), 1, sharex=True,
                             figsize=(8, 1.4 * len(parts)))
    for ax, part in zip(axes, parts):
        for note, onset, dur, label in zip(
                part.midi, part.onsets, part.durations,
                part.labels or [""] * len(part.onsets)):
            y = note if note is not None else 60
            ax.barh(y, dur, left=onset, height=0.6)
            ax.text(onset + dur / 2, y, label, ha="center", va="center",
                    fontsize=7)
        ax.set_ylabel(part.name.split(" (")[0], fontsize=8)
        ax.tick_params(labelsize=7)
    axes[-1].set_xlabel("Macrobeats")
    fig.suptitle("AudiationSeq: one Gordon pattern, five Orff layers")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "fig_ensemble.png"), dpi=200)
    print("figure written")
except ImportError:
    print("matplotlib not installed; figure skipped")
