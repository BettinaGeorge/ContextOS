"""Run with: python3 -m unittest scripts/docs/test_docs_tools.py"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import handoff_facts  # noqa: E402
import scope_guard  # noqa: E402


class HandoffFactsTest(unittest.TestCase):
    def test_single_head_and_multiple_heads(self):
        with tempfile.TemporaryDirectory() as d:
            v = Path(d)
            (v / "a.py").write_text('"""first"""\nrevision: str = "a1"\ndown_revision = None\n')
            (v / "b.py").write_text('"""second"""\nrevision: str = "b2"\ndown_revision: str | None = "a1"\n')
            self.assertEqual(handoff_facts.alembic_head(v), ("b2", "second"))
            (v / "c.py").write_text('"""branch"""\nrevision: str = "c3"\ndown_revision: str | None = "a1"\n')
            self.assertTrue(handoff_facts.alembic_head(v)[0].startswith("MULTIPLE HEADS"))

    def test_block_is_replaced_in_place_and_is_idempotent(self):
        text = "# H\n\n## Current state\n\n- live\n"
        once = handoff_facts.updated(text, handoff_facts.START + "\nX\n" + handoff_facts.END)
        twice = handoff_facts.updated(once, handoff_facts.START + "\nY\n" + handoff_facts.END)
        self.assertIn("\nY\n", twice)
        self.assertNotIn("\nX\n", twice)
        self.assertEqual(twice.count(handoff_facts.START), 1)
        self.assertTrue(twice.endswith("- live\n"))

    def test_repository_block_is_current(self):
        text = handoff_facts.HANDOFF.read_text()
        self.assertEqual(handoff_facts.updated(text, handoff_facts.facts_block()), text)


class ScopeGuardTest(unittest.TestCase):
    ROADMAP = "## Phase 2.5\n- [ ] 004 coverage map\n"

    def test_new_spec_folder_unknown_to_the_master_spec_fails(self):
        ok, msg = scope_guard.verdict([("A", "specs/005-drift/spec.md")], set(), "", self.ROADMAP, self.ROADMAP)
        self.assertFalse(ok)
        self.assertIn("specs/005-drift/", msg)

    def test_spec_folder_mentioned_in_roadmap_passes_even_if_prd_changed_earlier(self):
        changes = [("A", "specs/004-coverage/spec.md")]
        self.assertTrue(scope_guard.verdict(changes, set(), "", self.ROADMAP, self.ROADMAP)[0])

    def test_adr_must_be_referenced_somewhere(self):
        changes = [("A", "docs/decisions/ADR-011-x.md")]
        self.assertFalse(scope_guard.verdict(changes, set(), "", "", "")[0])
        self.assertTrue(scope_guard.verdict(changes, set(), "", "", "see ADR-011")[0])

    def test_opt_out_phrase_passes(self):
        changes = [("A", "docs/decisions/ADR-011-x.md")]
        self.assertTrue(scope_guard.verdict(changes, set(), "Scope: no change, a refactor", "", "")[0])

    def test_adding_files_to_an_existing_spec_folder_is_fine(self):
        changes = [("A", "specs/004-x/validation.md"), ("M", "backend/src/a.py")]
        self.assertTrue(scope_guard.verdict(changes, {"004-x"}, "", "", "")[0])

    def test_a_range_is_not_a_mention(self):
        changes = [("A", "specs/002-x/spec.md")]
        self.assertFalse(scope_guard.verdict(changes, set(), "", "specs 001-003", "")[0])


if __name__ == "__main__":
    unittest.main()
