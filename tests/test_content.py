"""Content checks for the skills, mainly the two coaching skills.

- frontmatter is valid and consistent with marketplace.json;
- every file a skill's Markdown links to exists, and every bundled file is reachable;
- third-party trademarks only with an ownership note;
- no trademark-derived names ("gtd-*", "woop-*", "Natural Planning Model",
  "Horizons of Focus") in skill names, titles, headings or file names;
- assets/framework.yaml parses (with a tiny YAML subset parser, no PyYAML) and is coherent.
"""

import json
import os
import re
import unittest

from tests.support import ROOT, SKILL_NAMES, SKILL_VALIDATE, SKILLS, load, read
from tests.yaml_subset import YAMLSubsetError, load as yaml_load, load_all

V = load(SKILL_VALIDATE)
COACHING = ["weekly-review-coach", "goal-frameworks-coach"]
FRAMEWORK = os.path.join(SKILLS, "goal-frameworks-coach", "assets", "framework.yaml")
TEXT_EXT = (".md", ".yaml", ".yml", ".json", ".jsonl", ".py", ".sh", ".txt")

# Mark -> owner as it must appear in the ownership note.
TRADEMARKS = {
    "Getting Things Done": "David Allen Company",
    "GTD": "David Allen Company",
    "WOOP": "Gabriele Oettingen",
    "12 Week Year": "Brian P. Moran",
}
FORBIDDEN_NAME = re.compile(r"(^|[^a-z])(gtd|woop)([-_ ]|$)", re.I)
FORBIDDEN_PHRASES = ["Natural Planning Model", "Horizons of Focus"]
MD_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def skill_files(skill):
    base = os.path.join(SKILLS, skill)
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in sorted(files):
            yield os.path.relpath(os.path.join(root, name), base)


def frontmatter(skill):
    fm, body, err = V.parse_frontmatter(read(os.path.join(SKILLS, skill, "SKILL.md")))
    return fm, body, err


def local_links(text):
    for target in MD_LINK.findall(text):
        if re.match(r"^[a-z]+:", target) or target.startswith("#"):
            continue
        yield target.split("#")[0]


class FrontmatterTest(unittest.TestCase):
    def test_every_skill(self):
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            plugins = {p["name"]: p for p in json.load(fh)["plugins"]}
        for skill in SKILL_NAMES:
            with self.subTest(skill):
                fm, body, err = frontmatter(skill)
                self.assertIsNone(err)
                self.assertEqual(set(fm) - V.SPEC_KEYS, set())
                self.assertEqual(fm["name"], skill)
                self.assertRegex(fm["description"], r"\bUse when\b")
                self.assertLessEqual(len(fm["description"]), 1024)
                self.assertEqual(fm["license"], "MIT OR Apache-2.0")
                self.assertEqual(fm["metadata"].get("author"), "little-helper")
                self.assertEqual(fm["metadata"].get("version"), plugins[skill]["version"])
                self.assertTrue(body.lstrip().startswith("# "), "body should start with a heading")

    def test_coaching_descriptions_are_bilingual_triggers(self):
        # Russian users are a target audience: a Cyrillic trigger phrase helps routing.
        for skill in COACHING:
            with self.subTest(skill):
                desc = frontmatter(skill)[0]["description"]
                self.assertTrue(re.search(r"[А-Яа-яЁё]", desc) or skill == "weekly-review-coach", desc)


class LinksTest(unittest.TestCase):
    def test_links_from_skill_md_exist(self):
        for skill in SKILL_NAMES:
            base = os.path.join(SKILLS, skill)
            _, body, _ = frontmatter(skill)
            refs = set(local_links(body)) | {r.rstrip(".") for r in V.REF_RE.findall(body)}
            for ref in sorted(refs):
                with self.subTest(skill=skill, ref=ref):
                    self.assertTrue(os.path.exists(os.path.normpath(os.path.join(base, ref))), ref)

    def test_links_inside_bundled_markdown_exist(self):
        for skill in SKILL_NAMES:
            for rel in skill_files(skill):
                if not rel.endswith(".md") or rel == "SKILL.md":
                    continue
                path = os.path.join(SKILLS, skill, rel)
                for ref in local_links(read(path)):
                    with self.subTest(file="%s/%s" % (skill, rel), ref=ref):
                        self.assertTrue(os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), ref))))

    def test_coaching_files_are_reachable_from_skill_md(self):
        # Every bundled reference/asset is mentioned in SKILL.md, or the agent never loads it.
        for skill in COACHING:
            body = frontmatter(skill)[1]
            for rel in skill_files(skill):
                if rel == "SKILL.md":
                    continue
                with self.subTest(skill=skill, file=rel):
                    self.assertIn(rel.replace(os.sep, "/"), body)

    def test_readme_links_exist(self):
        for ref in local_links(read(os.path.join(ROOT, "README.md"))):
            with self.subTest(ref):
                self.assertTrue(os.path.exists(os.path.join(ROOT, ref)), ref)


class TrademarkTest(unittest.TestCase):
    def files(self):
        for skill in SKILL_NAMES:
            for rel in skill_files(skill):
                if rel.endswith(TEXT_EXT):
                    yield skill, rel, read(os.path.join(SKILLS, skill, rel))
        yield None, "README.md", read(os.path.join(ROOT, "README.md"))

    def test_marks_have_ownership_notes(self):
        checked = 0
        for skill, rel, text in self.files():
            skill_md = read(os.path.join(SKILLS, skill, "SKILL.md")) if skill else ""
            for mark, owner in TRADEMARKS.items():
                if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(mark), text):
                    continue
                checked += 1
                with self.subTest(file="%s/%s" % (skill, rel), mark=mark):
                    in_file = owner in text and re.search(r"trademark", text, re.I)
                    in_skill = owner in skill_md and re.search(r"^## Trademark note", skill_md, re.M)
                    self.assertTrue(in_file or in_skill, "%s mentioned without an ownership note" % mark)
        self.assertGreater(checked, 0, "expected at least one trademark mention to check")

    def test_marks_carry_registered_sign_in_prose(self):
        for skill in COACHING:
            for rel in skill_files(skill):
                if not rel.endswith(".md"):
                    continue
                text = read(os.path.join(SKILLS, skill, rel))
                for mark in ("Getting Things Done", "WOOP", "12 Week Year"):
                    for m in re.finditer(r"(?<![\w-])%s(?![\w-])" % re.escape(mark), text):
                        with self.subTest(file="%s/%s" % (skill, rel), mark=mark, at=m.start()):
                            self.assertEqual(text[m.end():m.end() + 1], "\u00ae")

    def test_coaching_skills_have_trademark_note(self):
        for skill in COACHING:
            with self.subTest(skill):
                body = frontmatter(skill)[1]
                self.assertRegex(body, r"(?m)^## Trademark note$")
                self.assertRegex(body, r"not affiliated with")


class ForbiddenNamesTest(unittest.TestCase):
    def names(self):
        """(where, name) pairs: skill and plugin names, headings, file names, framework names/titles."""
        for skill in SKILL_NAMES:
            yield "skill", skill
            yield "description", frontmatter(skill)[0]["description"]
            for rel in skill_files(skill):
                yield "file", rel
                if rel.endswith(".md"):
                    for heading in re.findall(r"(?m)^#{1,6}\s+(.+)$", read(os.path.join(SKILLS, skill, rel))):
                        yield "heading in %s/%s" % (skill, rel), heading
        with open(os.path.join(ROOT, ".claude-plugin", "marketplace.json"), encoding="utf-8") as fh:
            mp = json.load(fh)
        for plugin in mp["plugins"]:
            yield "plugin", plugin["name"]
            for tag in plugin.get("tags", []):
                yield "tag", tag
        for doc in load_all(read(FRAMEWORK)):
            yield "framework name", doc["name"]
            yield "framework title", doc["title"]

    def test_no_trademark_derived_names(self):
        for where, name in self.names():
            if where.startswith("heading") and name.strip() == "Trademark note":
                continue
            with self.subTest(where=where, name=name):
                self.assertIsNone(FORBIDDEN_NAME.search(name) if where != "description" else
                                  re.search(r"\b(gtd|woop)-", name, re.I))
                for phrase in FORBIDDEN_PHRASES:
                    self.assertNotIn(phrase.lower(), name.lower())

    def test_forbidden_phrases_nowhere(self):
        paths = [os.path.join(ROOT, "README.md"), os.path.join(ROOT, "CONTRIBUTING.md"),
                 os.path.join(ROOT, ".claude-plugin", "marketplace.json")]
        for skill in SKILL_NAMES:
            paths += [os.path.join(SKILLS, skill, rel) for rel in skill_files(skill) if rel.endswith(TEXT_EXT)]
        for path in paths:
            text = read(path).lower()
            for phrase in FORBIDDEN_PHRASES:
                with self.subTest(file=os.path.relpath(path, ROOT), phrase=phrase):
                    self.assertNotIn(phrase.lower(), text)

    def test_detector(self):
        for bad in ["gtd-review", "woop-coach", "GTD weekly", "my-woop", "woop"]:
            self.assertIsNotNone(FORBIDDEN_NAME.search(bad), bad)
        for good in ["weekly-review-coach", "goal-frameworks-coach", "gtdx", "swoop"]:
            self.assertIsNone(FORBIDDEN_NAME.search(good), good)


class FrameworkYamlTest(unittest.TestCase):
    RRULE = re.compile(r"^FREQ=(DAILY|WEEKLY|MONTHLY|YEARLY)(;(INTERVAL=\d+|BYDAY=((-?\d)?(MO|TU|WE|TH|FR|SA|SU),?)+"
                       r"|BYMONTHDAY=-?\d+|BYMONTH=\d+))*$")
    SOURCES = {"manual", "sheet", "query", "git", "calendar", "actions"}

    @classmethod
    def setUpClass(cls):
        cls.docs = load_all(read(FRAMEWORK))
        cls.skill = os.path.join(SKILLS, "goal-frameworks-coach")

    def test_parses_into_framework_documents(self):
        names = [d["name"] for d in self.docs]
        self.assertEqual(names, ["project-planning", "smart-check", "okr", "mental-contrasting", "twelve-week-cycle"])
        self.assertEqual(len(set(names)), len(names))
        # The data is JSON-compatible: nothing YAML-only survives the parse.
        self.assertEqual(json.loads(json.dumps(self.docs)), self.docs)

    def test_fields(self):
        for doc in self.docs:
            with self.subTest(doc["name"]):
                self.assertRegex(doc["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
                self.assertIsInstance(doc["title"], str)
                self.assertTrue(doc["fits"] and all(isinstance(f, str) for f in doc["fits"]))
                self.assertTrue(all(isinstance(c, str) for c in doc["checks"]))
                self.assertLessEqual(len(doc["intake"]), 5)
                for q in doc["intake"]:
                    self.assertEqual(set(q), {"id", "ask", "ask_ru"}, q)
                    self.assertRegex(q["ask_ru"], r"[А-Яа-яЁё]")
                if doc.get("layer"):
                    continue
                self.assertTrue(os.path.isfile(os.path.join(self.skill, doc["plan_template"])))
                self.assertRegex(doc["review"]["cadence"], self.RRULE)
                self.assertTrue(doc["review"]["questions"])
                for metric in doc["metrics"]:
                    self.assertIn(metric["source"], self.SOURCES)

    def test_every_framework_has_a_reference(self):
        body = frontmatter("goal-frameworks-coach")[1]
        for doc in self.docs:
            ref = "references/%s.md" % doc["name"]
            with self.subTest(doc["name"]):
                self.assertTrue(os.path.isfile(os.path.join(self.skill, ref)))
                self.assertIn(ref, body)

    def test_check_names_are_explained(self):
        refs = " ".join(read(os.path.join(self.skill, "references", f))
                        for f in os.listdir(os.path.join(self.skill, "references")))
        for doc in self.docs:
            for check in doc["checks"]:
                with self.subTest(framework=doc["name"], check=check):
                    self.assertIn("`%s`" % check, refs)

    def test_trademarks_in_notes_only(self):
        for doc in self.docs:
            for key in ("name", "title"):
                for mark in TRADEMARKS:
                    self.assertNotIn(mark.lower(), doc[key].lower())


class YamlSubsetParserTest(unittest.TestCase):
    def test_supported_subset(self):
        text = ("# comment\na: 1\nb: \"x: y # not a comment\"  # comment\nc: [1, 'two', {d: 3.5}]\n"
                "e:\n  - f\n  - {g: true, h: null}\n  - i: 1\n    j: [k]\nl:\n- m\nn: ''\n---\nsecond: doc\n")
        docs = load_all(text)
        self.assertEqual(docs[0], {"a": 1, "b": "x: y # not a comment", "c": [1, "two", {"d": 3.5}],
                                   "e": ["f", {"g": True, "h": None}, {"i": 1, "j": ["k"]}], "l": ["m"], "n": ""})
        self.assertEqual(docs[1], {"second": "doc"})
        self.assertEqual(yaml_load("q: \"It's \\\"ok\\\"\"\n"), {"q": 'It\'s "ok"'})

    def test_rejects_unsupported_or_broken(self):
        for bad in ["a: &x 1\n", "a: *x\n", "a: !tag 1\n", "a: |\n  text\n", "a: [1, 2\n", "a: 1\na: 2\n",
                    "a:\n\tb: 1\n", "a: 'open\n", "  a: 1\nb: 2\n", "just text\n"]:
            with self.subTest(bad):
                with self.assertRaises(YAMLSubsetError):
                    load_all(bad)


if __name__ == "__main__":
    unittest.main()
