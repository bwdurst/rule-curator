#!/usr/bin/env python3
"""Build a self-contained Rule Curator HTML file from a rules JSON document.

Reads curator-template.html (which contains the placeholder token
__RULE_CURATOR_DATA__) and a rules JSON file, validates it, injects the data
inline, and writes one self-contained HTML file the user can open offline.

Standard library only; no third-party packages, so it runs in any environment.

    python build_curator.py rules.json -o rule-curator.html
    python build_curator.py rules.json --audit-id    # print the audit id only
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path

PLACEHOLDER = "__RULE_CURATOR_DATA__"
REQUIRED_KEYS = ("meta", "categories", "rules")

# Rule ids end up in HTML attributes and localStorage keys; category colors end
# up in style attributes. The template escapes both, but reject anything odd
# here too so a malformed rules.json fails loudly at build time.
ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
COLOR_RE = re.compile(r"^(#[0-9a-fA-F]{3,8}|[A-Za-z]+)$")

# The fixed audit taxonomy from SKILL.md step 4, verbatim.
AUDIT_CATEGORIES = (
    "Redundant",
    "Stale / superseded",
    "Misfiled",
    "Low-yield ritual",
    "Not actionable",
    "Brittle",
    "Conflicts",
)
LOADED_VALUES = ("always", "on-demand")


def fail(message):
    """Report a problem clearly and exit non-zero instead of punting."""
    print(f"build_curator: error: {message}", file=sys.stderr)
    sys.exit(1)


def approx_tokens(text):
    """Rough token count: characters / 4, rounded up. Labeled approximate in the UI."""
    return (len(text) + 3) // 4


def audit_id(data):
    """Stable id for one audit: meta.auditId if given, else a hash of its identity.

    Rebuilding the same rules.json yields the same id, so decisions saved in the
    browser survive a rebuild. FNV-1a 64 over title, generated date and the
    sorted rule ids; the template computes the same hash for a hand-loaded file.
    """
    meta = data["meta"]
    if meta.get("auditId"):
        return str(meta["auditId"])
    basis = "\n".join([
        str(meta.get("title") or ""),
        str(meta.get("generated") or ""),
        ",".join(sorted(r["id"] for r in data["rules"])),
    ])
    h = 0xCBF29CE484222325
    for byte in basis.encode("utf-8"):
        h ^= byte
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def validate(data):
    """Fail on any shape or content problem the UI or the apply step would trip on."""
    if not isinstance(data, dict):
        fail("rules JSON must be an object with meta / categories / rules")
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        fail(f"rules JSON missing required key(s): {', '.join(missing)}")
    if not isinstance(data["meta"], dict):
        fail("rules JSON 'meta' must be an object")
    if not isinstance(data["rules"], list):
        fail("rules JSON 'rules' must be a list")
    if not isinstance(data["categories"], list):
        fail("rules JSON 'categories' must be a list")

    category_ids = set()
    for cat in data["categories"]:
        cat_id = cat.get("id") if isinstance(cat, dict) else None
        if not isinstance(cat_id, str) or not cat_id:
            fail(f"each category needs a string id, got: {cat!r}")
        category_ids.add(cat_id)
        color = cat.get("color")
        if color is not None and (not isinstance(color, str) or not COLOR_RE.fullmatch(color)):
            fail(f"category color must be a hex literal or CSS color name, got: {color!r}")

    seen_ids = set()
    for rule in data["rules"]:
        rule_id = rule.get("id") if isinstance(rule, dict) else None
        if not isinstance(rule_id, str) or not ID_RE.fullmatch(rule_id):
            fail(f"rule id must match [A-Za-z0-9_-]+, got: {rule_id!r}")
        if rule_id in seen_ids:
            fail(f"duplicate rule id: {rule_id!r}")
        seen_ids.add(rule_id)

    for rule in data["rules"]:
        rid = rule["id"]
        text = rule.get("text")
        if not isinstance(text, str) or not text.strip():
            fail(f"rule {rid}: 'text' (the rule's verbatim source text) is required")
        if rule.get("category") not in category_ids:
            fail(f"rule {rid}: category {rule.get('category')!r} is not a declared category id")
        if rule.get("loaded") not in LOADED_VALUES:
            fail(f"rule {rid}: 'loaded' must be one of {', '.join(LOADED_VALUES)}, "
                 f"got: {rule.get('loaded')!r}")
        note, audit_cat = rule.get("auditNote"), rule.get("auditCategory")
        if note and not audit_cat:
            fail(f"rule {rid}: has auditNote but no auditCategory")
        if audit_cat and not note:
            fail(f"rule {rid}: has auditCategory but no auditNote")
        if audit_cat and audit_cat not in AUDIT_CATEGORIES:
            fail(f"rule {rid}: auditCategory {audit_cat!r} is not one of: "
                 f"{', '.join(AUDIT_CATEGORIES)}")
        if rule.get("proposedText") and not note:
            fail(f"rule {rid}: proposedText is only allowed on a rule with an auditNote")
        related = rule.get("related", [])
        if not isinstance(related, list) or any(r not in seen_ids or r == rid for r in related):
            fail(f"rule {rid}: 'related' must list other existing rule ids, got: {related!r}")

    patterns = data["meta"].get("patterns", [])
    if not isinstance(patterns, list):
        fail("meta.patterns must be a list")
    for pat in patterns:
        if not isinstance(pat, dict) or not pat.get("name") or not pat.get("fix"):
            fail(f"each meta.patterns entry needs name, rules and fix, got: {pat!r}")
        rules = pat.get("rules")
        if not isinstance(rules, list) or not rules or any(r not in seen_ids for r in rules):
            fail(f"pattern {pat['name']!r}: 'rules' must list existing rule ids, got: {rules!r}")
    return data


def load_rules(path):
    if not path.is_file():
        fail(f"rules file not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        fail(f"rules file is not valid JSON ({path}): {exc}")
    return validate(data)


def load_template(path):
    if not path.is_file():
        fail(
            f"template not found: {path}\n"
            "Pass --template or run from the skill directory next to "
            "curator-template.html."
        )
    text = path.read_text(encoding="utf-8")
    if PLACEHOLDER not in text:
        fail(f"template is missing the {PLACEHOLDER} placeholder: {path}")
    return text


def embed(data):
    """Serialize for safe inline embedding inside a <script> element.

    Works on a copy: stamps meta.auditId (the UI's localStorage namespace and
    the id exports carry) and each rule's approxTokens, leaving the input
    unchanged. Escaping <, >, & to their JSON unicode forms keeps the payload
    valid JSON while making it impossible for rule text containing '</script>'
    to break out of the script element.
    """
    out = copy.deepcopy(data)
    out["meta"]["auditId"] = audit_id(data)
    for rule in out["rules"]:
        rule["approxTokens"] = approx_tokens(rule["text"])
    raw = json.dumps(out, ensure_ascii=False, indent=2)
    return raw.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a self-contained Rule Curator HTML file.")
    parser.add_argument("rules", type=Path, help="path to the rules JSON file")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("rule-curator.html"),
        help="output HTML path (default: rule-curator.html)",
    )
    parser.add_argument(
        "-t", "--template", type=Path,
        default=Path(__file__).resolve().parent / "curator-template.html",
        help="template path (default: curator-template.html next to this script)",
    )
    parser.add_argument(
        "--audit-id", action="store_true",
        help="print the audit id for this rules file and exit (to check an export against it)",
    )
    args = parser.parse_args(argv)

    data = load_rules(args.rules)
    if args.audit_id:
        print(audit_id(data))
        return
    template = load_template(args.template)
    html = template.replace(PLACEHOLDER, embed(data))
    args.output.write_text(html, encoding="utf-8")

    print(f"Wrote {args.output} ({len(data['rules'])} rules, audit id {audit_id(data)}). "
          "Open it in a browser.")


if __name__ == "__main__":
    main()
