from __future__ import annotations

import unittest
from pathlib import Path

from studyhelp.analysis import build_resource_recommendations, generate_quiz
from studyhelp.content import load_source, load_uploaded_file
from studyhelp.server import analyze_source


ROOT = Path(__file__).resolve().parent.parent


class StudyAtlasSmokeTests(unittest.TestCase):
    def test_relative_text_path_auto_detects_text(self) -> None:
        source = load_source("auto", str(ROOT / "sample_notes.txt"))
        self.assertEqual(source.resolved_type, "text")
        self.assertIn("backpropagation", source.text.lower())
        self.assertGreaterEqual(int(source.metadata.get("lineCount", 0)), 1)

    def test_uploaded_text_file_extracts_content(self) -> None:
        source = load_uploaded_file(
            "auto",
            "notes.md",
            "text/markdown",
            b"## Revision\nUnderstand activation functions and gradient flow.",
        )
        self.assertEqual(source.resolved_type, "text")
        self.assertIn("activation", source.text.lower())

    def test_archive_analysis_has_quiz_and_recommendations(self) -> None:
        session = analyze_source("archive", str(ROOT / "sample_bundle.zip"), "revise key points")
        self.assertGreaterEqual(len(session.quiz), 3)
        self.assertGreaterEqual(len(session.resources), 6)

    def test_generate_quiz_has_minimum_questions_for_short_text(self) -> None:
        quiz = generate_quiz("This source explains neural networks.", [], "Neural networks optimize weights.")
        self.assertGreaterEqual(len(quiz), 3)
        self.assertTrue(all(question.prompt for question in quiz))

    def test_recommendations_include_multimedia(self) -> None:
        recommendations = build_resource_recommendations([], "Linear Algebra", "exam preparation")
        self.assertGreaterEqual(len(recommendations), 6)
        types = {item["type"] for item in recommendations}
        self.assertIn("Video", types)
        self.assertIn("Audio", types)


if __name__ == "__main__":
    unittest.main()
