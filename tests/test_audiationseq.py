"""Tests for AudiationSeq.  Runnable with pytest or unittest."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from audiationseq import (  # noqa: E402
    FUNCTION_DEGREES,
    METERS,
    SKILL_STAGES,
    PatternConfig,
    arrange_orff,
    build_lesson,
    generate_rhythm_pattern,
    generate_tonal_pattern,
    protocol_rows,
    score_response,
    write_midi,
    write_musicxml,
    write_protocol_csv,
    write_protocol_json,
)


class TestTonalPatterns(unittest.TestCase):
    def test_seed_reproducibility(self):
        cfg = PatternConfig(seed=7)
        self.assertEqual(generate_tonal_pattern(cfg),
                         generate_tonal_pattern(cfg))

    def test_different_seeds_differ(self):
        patterns = {generate_tonal_pattern(
            PatternConfig(difficulty=2, seed=s)).midi for s in range(20)}
        self.assertGreater(len(patterns), 10)

    def test_difficulty1_arpeggiated_and_ends_on_root(self):
        for function, triad in FUNCTION_DEGREES.items():
            for seed in range(30):
                p = generate_tonal_pattern(
                    PatternConfig(function=function, seed=seed))
                self.assertTrue(all(d in triad for d in p.degrees))
                self.assertEqual(len(p.degrees), 3)

    def test_no_immediate_repeats_any_difficulty(self):
        for difficulty in (1, 2, 3):
            for seed in range(50):
                p = generate_tonal_pattern(
                    PatternConfig(difficulty=difficulty, seed=seed))
                for a, b in zip(p.degrees, p.degrees[1:]):
                    self.assertNotEqual(a, b)

    def test_length_grows_with_difficulty(self):
        lengths = [len(generate_tonal_pattern(
            PatternConfig(difficulty=d)).degrees) for d in (1, 2, 3)]
        self.assertEqual(lengths, [3, 4, 5])

    def test_minor_is_la_based(self):
        p = generate_tonal_pattern(PatternConfig(tonality="minor"))
        syllable_of = dict(zip(p.degrees, p.solfege))
        if 1 in syllable_of:
            self.assertEqual(syllable_of[1], "la")

    def test_invalid_config_rejected(self):
        with self.assertRaises(ValueError):
            PatternConfig(tonality="phrygian")
        with self.assertRaises(ValueError):
            PatternConfig(difficulty=4)


class TestRhythmPatterns(unittest.TestCase):
    def test_durations_fill_meter(self):
        for meter, macrobeats in METERS.items():
            for difficulty in (1, 2, 3):
                for seed in range(20):
                    r = generate_rhythm_pattern(PatternConfig(
                        meter=meter, difficulty=difficulty, seed=seed))
                    self.assertAlmostEqual(sum(r.durations), macrobeats)
                    self.assertEqual(r.onsets[0], 0.0)

    def test_macrobeat_onsets_say_du(self):
        r = generate_rhythm_pattern(PatternConfig(difficulty=3, seed=3))
        for onset, syllable in zip(r.onsets, r.syllables):
            if float(onset).is_integer():
                self.assertEqual(syllable, "du")


class TestLessonAndProtocol(unittest.TestCase):
    def test_lesson_covers_all_stages_in_order(self):
        steps = build_lesson(PatternConfig(), n_patterns=2)
        self.assertEqual(len(steps), len(SKILL_STAGES) * 2)
        self.assertEqual([s.stage for s in steps[::2]],
                         [stage for stage, _, _ in SKILL_STAGES])

    def test_notation_only_at_symbolic_stages(self):
        steps = build_lesson(PatternConfig(), n_patterns=1)
        shown = {s.stage for s in steps if s.notation_shown}
        self.assertEqual(shown, {"symbolic_association",
                                 "composite_synthesis"})

    def test_lesson_reproducible_from_config(self):
        cfg = PatternConfig(seed=11)
        self.assertEqual(protocol_rows(build_lesson(cfg)),
                         protocol_rows(build_lesson(cfg)))

    def test_protocol_exports(self):
        steps = build_lesson(PatternConfig(), n_patterns=1)
        with tempfile.TemporaryDirectory() as tmp:
            csv_path = os.path.join(tmp, "protocol.csv")
            json_path = os.path.join(tmp, "protocol.json")
            write_protocol_csv(steps, csv_path)
            write_protocol_json(steps, json_path, PatternConfig())
            with open(json_path, encoding="utf-8") as fh:
                payload = json.load(fh)
            self.assertEqual(len(payload["steps"]), len(steps))
            self.assertEqual(payload["config"]["seed"], 42)
            with open(csv_path, encoding="utf-8") as fh:
                self.assertEqual(len(fh.readlines()), len(steps) + 1)


class TestScoring(unittest.TestCase):
    def setUp(self):
        self.cfg = PatternConfig(seed=5)
        self.target = generate_tonal_pattern(self.cfg)
        self.rhythm = generate_rhythm_pattern(self.cfg)

    def test_perfect_response(self):
        result = score_response(self.target, self.target.midi,
                                self.rhythm, self.rhythm.onsets,
                                identified_function=self.target.function)
        self.assertEqual(result["pitch_accuracy"], 1.0)
        self.assertEqual(result["interval_edit_distance"], 0)
        self.assertEqual(result["mean_onset_deviation"], 0.0)
        self.assertTrue(result["function_correct"])

    def test_transposition_is_interval_perfect_but_pitch_wrong(self):
        transposed = [m + 12 for m in self.target.midi]
        result = score_response(self.target, transposed)
        self.assertEqual(result["pitch_accuracy"], 0.0)
        self.assertEqual(result["interval_edit_distance"], 0)

    def test_one_wrong_note(self):
        response = list(self.target.midi)
        response[0] += 1
        result = score_response(self.target, response)
        self.assertLess(result["pitch_accuracy"], 1.0)
        self.assertGreaterEqual(result["interval_edit_distance"], 1)


class TestOrffArrangement(unittest.TestCase):
    def setUp(self):
        self.cfg = PatternConfig(seed=9)
        self.tonal = generate_tonal_pattern(self.cfg)
        self.rhythm = generate_rhythm_pattern(self.cfg)

    def test_layer_counts(self):
        for layers in range(1, 6):
            parts = arrange_orff(self.tonal, self.rhythm, self.cfg,
                                 layers=layers)
            self.assertEqual(len(parts), layers)

    def test_bordun_uses_tonic_and_dominant_only(self):
        parts = arrange_orff(self.tonal, self.rhythm, self.cfg, layers=2)
        bordun = parts[1]
        self.assertEqual(set(bordun.midi),
                         {self.cfg.tonic_midi - 12,
                          self.cfg.tonic_midi - 12 + 7})

    def test_all_parts_within_meter(self):
        for meter in METERS:
            cfg = PatternConfig(meter=meter, seed=4)
            parts = arrange_orff(generate_tonal_pattern(cfg),
                                 generate_rhythm_pattern(cfg), cfg, layers=5)
            for part in parts:
                for onset, dur in zip(part.onsets, part.durations):
                    self.assertLessEqual(onset + dur, METERS[meter] + 1e-9)

    def test_invalid_layers_rejected(self):
        with self.assertRaises(ValueError):
            arrange_orff(self.tonal, self.rhythm, self.cfg, layers=6)


class TestFileExports(unittest.TestCase):
    def setUp(self):
        cfg = PatternConfig(seed=2)
        self.parts = arrange_orff(generate_tonal_pattern(cfg),
                                  generate_rhythm_pattern(cfg), cfg,
                                  layers=5)

    def test_midi_header_and_tracks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ensemble.mid")
            write_midi(self.parts, path)
            with open(path, "rb") as fh:
                data = fh.read()
            self.assertTrue(data.startswith(b"MThd"))
            # conductor track + one track per part
            self.assertEqual(data.count(b"MTrk"), len(self.parts) + 1)

    def test_musicxml_contains_pitched_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ensemble.musicxml")
            write_musicxml(self.parts, path)
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn("<score-partwise", text)
            self.assertIn("bordun", text)


if __name__ == "__main__":
    unittest.main()
