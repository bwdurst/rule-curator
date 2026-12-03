"""Unit tests for build_curator.py (standard library unittest).

    python -m unittest discover -s tests
"""

import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build_curator as bc  # noqa: E402


def sample():
    return {
        "meta": {"title": "Test audit", "generated": "2026-12-03"},
        "categories": [{"id": "proj", "label": "Project", "color": "#336699"}],
        "rules": [
            {"id": "C1", "category": "proj", "title": "One", "summary": "s",
             "text": "- Rule one verbatim.", "source": "CLAUDE.md > Workflow",
             "loaded": "always", "agentImpact": "i"},
            {"id": "C2", "category": "proj", "title": "Two", "summary": "s",
             "text": "- Rule two verbatim, a little longer.", "source": "CLAUDE.md > Workflow",
             "loaded": "on-demand", "agentImpact": "i",
             "auditNote": "duplicates C1", "auditCategory": "Redundant",
             "proposedText": "- Rule two, shorter.", "related": ["C1"]},
        ],
    }


class ValidationTests(unittest.TestCase):
    def assertFails(self, data, fragment):
        err = io.StringIO()
        with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
            bc.validate(data)
        self.assertEqual(cm.exception.code, 1)
        self.assertIn(fragment, err.getvalue())

    def test_sample_is_valid(self):
        bc.validate(sample())

    def test_meta_not_object(self):
        d = sample(); d["meta"] = ["x"]
        self.assertFails(d, "'meta' must be an object")

    def test_missing_text(self):
        d = sample(); del d["rules"][0]["text"]
        self.assertFails(d, "'text'")

    def test_blank_text(self):
        d = sample(); d["rules"][0]["text"] = "   "
        self.assertFails(d, "'text'")

    def test_audit_note_without_category(self):
        d = sample(); del d["rules"][1]["auditCategory"]
        self.assertFails(d, "auditNote but no auditCategory")

    def test_audit_category_without_note(self):
        d = sample(); d["rules"][0]["auditCategory"] = "Brittle"
        self.assertFails(d, "auditCategory but no auditNote")

    def test_audit_category_not_in_taxonomy(self):
        d = sample(); d["rules"][1]["auditCategory"] = "Outdated"
        self.assertFails(d, "is not one of")

    def test_every_taxonomy_name_accepted(self):
        for name in bc.AUDIT_CATEGORIES:
            d = sample(); d["rules"][1]["auditCategory"] = name
            bc.validate(d)

    def test_unknown_rule_category(self):
        d = sample(); d["rules"][0]["category"] = "nope"
        self.assertFails(d, "not a declared category id")

    def test_bad_loaded(self):
        d = sample(); d["rules"][0]["loaded"] = "sometimes"
        self.assertFails(d, "'loaded'")

    def test_proposed_text_on_healthy_rule(self):
        d = sample(); d["rules"][0]["proposedText"] = "x"
        self.assertFails(d, "proposedText")

    def test_related_unknown_id(self):
        d = sample(); d["rules"][1]["related"] = ["Z9"]
        self.assertFails(d, "'related'")

    def test_pattern_unknown_id(self):
        d = sample(); d["meta"]["patterns"] = [{"name": "p", "rules": ["C1", "Z9"], "fix": "f"}]
        self.assertFails(d, "existing rule ids")

    def test_pattern_valid(self):
        d = sample(); d["meta"]["patterns"] = [{"name": "p", "rules": ["C1", "C2"], "fix": "f"}]
        bc.validate(d)

    def test_bad_rule_id(self):
        d = sample(); d["rules"][0]["id"] = "C 1"
        self.assertFails(d, "rule id must match")

    def test_duplicate_rule_id(self):
        d = sample(); d["rules"][1]["id"] = "C1"
        self.assertFails(d, "duplicate rule id")

    def test_bad_color(self):
        d = sample(); d["categories"][0]["color"] = "red;background:url(x)"
        self.assertFails(d, "category color")


class AuditIdTests(unittest.TestCase):
    def test_stable_across_calls_and_rule_order(self):
        a = sample()
        b = sample(); b["rules"].reverse()
        self.assertEqual(bc.audit_id(a), bc.audit_id(a))
        self.assertEqual(bc.audit_id(a), bc.audit_id(b))

    def test_different_audits_differ(self):
        base = bc.audit_id(sample())
        d = sample(); d["meta"]["generated"] = "2026-12-04"
        self.assertNotEqual(base, bc.audit_id(d))
        d = sample(); d["meta"]["title"] = "Other"
        self.assertNotEqual(base, bc.audit_id(d))
        d = sample(); d["rules"][1]["id"] = "C3"
        self.assertNotEqual(base, bc.audit_id(d))

    def test_explicit_audit_id_wins(self):
        d = sample(); d["meta"]["auditId"] = "habitsmith-2026-12"
        self.assertEqual(bc.audit_id(d), "habitsmith-2026-12")

    def test_known_value(self):
        # Pinned so the template's JS port of the hash can be checked against it.
        self.assertEqual(bc.audit_id(sample()), "01bcc06de075ca13")


class EmbedTests(unittest.TestCase):
    def test_embed_leaves_input_unchanged(self):
        d = sample()
        before = copy.deepcopy(d)
        bc.embed(d)
        self.assertEqual(d, before)

    def test_embed_stamps_id_and_tokens(self):
        d = sample()
        out = json.loads(bc.embed(d))
        self.assertEqual(out["meta"]["auditId"], bc.audit_id(d))
        self.assertNotIn("buildId", out["meta"])
        self.assertEqual(out["rules"][0]["approxTokens"], bc.approx_tokens(d["rules"][0]["text"]))

    def test_embed_is_stable(self):
        self.assertEqual(bc.embed(sample()), bc.embed(sample()))

    def test_script_breakout_escaped(self):
        d = sample(); d["rules"][0]["text"] = "</script><script>alert(1)</script>"
        self.assertNotIn("</script>", bc.embed(d))

    def test_approx_tokens(self):
        self.assertEqual(bc.approx_tokens(""), 0)
        self.assertEqual(bc.approx_tokens("abcd"), 1)
        self.assertEqual(bc.approx_tokens("abcde"), 2)


class MainTests(unittest.TestCase):
    def test_build_and_rebuild_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            rules = Path(tmp) / "rules.json"
            rules.write_text(json.dumps(sample()), encoding="utf-8")
            out1, out2 = Path(tmp) / "a.html", Path(tmp) / "b.html"
            with contextlib.redirect_stdout(io.StringIO()):
                bc.main([str(rules), "-o", str(out1)])
                bc.main([str(rules), "-o", str(out2)])
            self.assertEqual(out1.read_text(encoding="utf-8"), out2.read_text(encoding="utf-8"))
            self.assertNotIn(bc.PLACEHOLDER, out1.read_text(encoding="utf-8"))

    def test_audit_id_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            rules = Path(tmp) / "rules.json"
            rules.write_text(json.dumps(sample()), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                bc.main([str(rules), "--audit-id"])
            self.assertEqual(buf.getvalue().strip(), bc.audit_id(sample()))


if __name__ == "__main__":
    unittest.main()
