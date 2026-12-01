"""Rule-by-rule tests for both validators on temp-dir fixture repositories.

- .agents/skills/cross-agent-skill-packaging/scripts/validate.py (per-skill rules)
- scripts/validate.py (the same rules for every skill plus repository wiring)

Every fixture is checked with both; their per-skill verdicts must agree.
"""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from tests.support import REPO_VALIDATE, SKILL_VALIDATE, load, write

V = load(SKILL_VALIDATE)
REPO = load(REPO_VALIDATE)

GOOD_DESC = "Does a small thing. Use when the user asks for the small thing."


def frontmatter(name, desc=GOOD_DESC, extra=""):
    return "name: %s\ndescription: %s\n%s" % (name, desc, extra)


def can_symlink():
    tmp = tempfile.mkdtemp()
    try:
        os.symlink(tmp, os.path.join(tmp, "link"))
        return True
    except (OSError, NotImplementedError, AttributeError):
        return False
    finally:
        shutil.rmtree(tmp)


SYMLINKS = can_symlink()


class Fixture(object):
    """A throwaway repository with the same layout as this one."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="lhs-validate-")
        self.skills = os.path.join(self.root, ".agents", "skills")
        self.links = os.path.join(self.root, ".claude", "skills")
        os.makedirs(self.skills)
        os.makedirs(self.links)
        self.plugins = []

    def close(self):
        shutil.rmtree(self.root)

    def skill(self, folder, fm=None, body="# Title\n\nSome text.\n", files=None, link=True, listed=True):
        path = os.path.join(self.skills, folder)
        write(os.path.join(path, "SKILL.md"), "---\n" + (fm if fm is not None else frontmatter(folder)) + "---\n" + body)
        for rel, text in (files or {}).items():
            write(os.path.join(path, rel), text)
        if link and SYMLINKS:
            os.symlink(os.path.join("..", "..", ".agents", "skills", folder), os.path.join(self.links, folder))
        if listed:
            self.plugins.append({"name": folder, "source": "./.agents/skills/" + folder, "skills": ["."]})
        self.marketplace()
        return path

    def marketplace(self, data=None, raw=None):
        path = os.path.join(self.root, ".claude-plugin", "marketplace.json")
        if raw is not None:
            write(path, raw)
            return
        if data is None:
            data = {"name": "fixture", "owner": {"name": "test"}, "plugins": self.plugins}
        write(path, json.dumps(data))


def call(main, argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class BothValidators(unittest.TestCase):
    def setUp(self):
        self.fx = Fixture()

    def tearDown(self):
        self.fx.close()

    def skill_cli(self, strict=False):
        code, out, _ = call(V.main, ["--root", self.fx.skills, "--json"] + (["--strict"] if strict else []))
        return code, json.loads(out)

    def repo_cli(self, strict=False):
        code, out, _ = call(REPO.main, ["--repo", self.fx.root, "--json"] + (["--strict"] if strict else []))
        return code, json.loads(out)

    def verdicts(self, strict=False):
        """Run both validators, assert they agree per skill, return {folder: result}."""
        s_code, s_data = self.skill_cli(strict)
        r_code, r_data = self.repo_cli(strict)
        strip = lambda data: {os.path.basename(r["skill"]): (r["errors"], r["warnings"]) for r in data["results"]}
        self.assertEqual(strip(s_data), strip(r_data))
        if not r_data["repo_problems"]:
            self.assertEqual(s_code, r_code)
        else:
            self.assertEqual(r_code, 1)
        self.repo_problems = r_data["repo_problems"]
        return {os.path.basename(r["skill"]): r for r in s_data["results"]}

    def errors(self, folder, strict=False):
        return self.verdicts(strict)[folder]["errors"]

    def warnings(self, folder):
        return self.verdicts()[folder]["warnings"]


class SkillRulesTest(BothValidators):
    def test_clean_skill(self):
        self.fx.skill("good-skill", frontmatter("good-skill", extra='license: MIT\nmetadata:\n  version: "1.0"\n'))
        res = self.verdicts()["good-skill"]
        self.assertEqual((res["errors"], res["warnings"]), ([], []))

    def test_name_format(self):
        bad = ["Bad-Name", "a--b", "-lead", "trail-", "under_score", "dot.ted", "space d"]
        for name in bad:
            with self.subTest(name):
                self.fx.skill(name.replace(" ", "_") + "-dir", frontmatter(name), link=False, listed=False)
        found = self.verdicts()
        for name in bad:
            with self.subTest(name):
                errs = " ".join(found[name.replace(" ", "_") + "-dir"]["errors"])
                self.assertIn("must use a-z, 0-9 and single hyphens", errs)
        self.fx.skill("ok-2", frontmatter("ok-2"), link=False, listed=False)
        self.assertNotIn("single hyphens", " ".join(self.verdicts()["ok-2"]["errors"]))

    def test_name_length(self):
        n64, n65 = "a" * 64, "b" * 65
        self.fx.skill(n64, link=False, listed=False)
        self.fx.skill(n65, link=False, listed=False)
        found = self.verdicts()
        self.assertEqual(found[n64]["errors"], [])
        self.assertIn("name is 65 chars (max 64)", found[n65]["errors"])

    def test_name_required_and_equals_folder(self):
        self.fx.skill("folder-a", frontmatter("folder-b"), link=False, listed=False)
        self.fx.skill("no-name", "description: %s\n" % GOOD_DESC, link=False, listed=False)
        found = self.verdicts()
        self.assertIn("name 'folder-b' does not match folder 'folder-a'", found["folder-a"]["errors"])
        self.assertIn("name is required", found["no-name"]["errors"])

    def test_description_length(self):
        base = "Use when testing. "
        d1024 = base + "x" * (1024 - len(base))
        self.fx.skill("d-1024", frontmatter("d-1024", d1024), link=False, listed=False)
        self.fx.skill("d-1025", frontmatter("d-1025", d1024 + "y"), link=False, listed=False)
        self.fx.skill("d-empty", "name: d-empty\ndescription:\n", link=False, listed=False)
        found = self.verdicts()
        self.assertEqual(found["d-1024"]["errors"], [])
        self.assertIn("description is 1025 chars (max 1024)", found["d-1025"]["errors"])
        self.assertIn("description is required", found["d-empty"]["errors"])

    def test_description_triggers(self):
        with_trigger = ["Use when the user asks.", "Use it for reports.", "Helps when the user is stuck.",
                        "Triggers: deadlines.", "Use this to plan.", "use if needed"]
        for i, desc in enumerate(with_trigger):
            self.fx.skill("t-%d" % i, frontmatter("t-%d" % i, "Does things. " + desc), link=False, listed=False)
        self.fx.skill("no-trigger", frontmatter("no-trigger", "Does things with dates."), link=False, listed=False)
        found = self.verdicts()
        for i in range(len(with_trigger)):
            self.assertEqual(found["t-%d" % i]["warnings"], [], with_trigger[i])
        self.assertIn("description has no 'Use when ...' trigger phrase", found["no-trigger"]["warnings"])

    def test_description_block_scalars(self):
        self.fx.skill("folded", "name: folded\ndescription: >\n  Folded text.\n  Use when needed.\n",
                      link=False, listed=False)
        self.fx.skill("literal", "name: literal\ndescription: |\n  Line one.\n  Use when needed.\n",
                      link=False, listed=False)
        found = self.verdicts()
        self.assertEqual((found["folded"]["errors"], found["literal"]["errors"]), ([], []))

    def test_description_angle_brackets(self):
        self.fx.skill("angle", frontmatter("angle", "Handles <tags>. Use when needed."), link=False, listed=False)
        self.assertIn("description contains angle brackets (some clients escape them)", self.warnings("angle"))

    def test_body_line_limit(self):
        self.fx.skill("b-499", body="line\n" * 499, link=False, listed=False)
        self.fx.skill("b-500", body="line\n" * 500, link=False, listed=False)
        found = self.verdicts()
        self.assertEqual(found["b-499"]["errors"], [])
        self.assertIn("body is 500 lines (keep under 500; move details to references/)", found["b-500"]["errors"])

    def test_body_token_estimate(self):
        latin = ("x" * 1099 + "\n") * 20          # 22000 chars -> ~5500 tokens
        cyrillic = ("я" * 1299 + "\n") * 10       # 12990 Cyrillic chars -> ~5200 tokens
        short_cyr = ("я" * 999 + "\n") * 10       # ~4000 tokens
        self.fx.skill("latin", body=latin, link=False, listed=False)
        self.fx.skill("cyr", body=cyrillic, link=False, listed=False)
        self.fx.skill("cyr-ok", body=short_cyr, link=False, listed=False)
        found = self.verdicts()
        self.assertTrue(any("tokens" in w for w in found["latin"]["warnings"]))
        self.assertTrue(any("tokens" in w for w in found["cyr"]["warnings"]))
        self.assertFalse(any("tokens" in w for w in found["cyr-ok"]["warnings"]))

    def test_estimate_tokens(self):
        self.assertEqual(V.estimate_tokens("a" * 400), 100)
        self.assertEqual(V.estimate_tokens("я" * 250), 100)
        self.assertEqual(V.estimate_tokens("a" * 40 + "я" * 25), 20)
        self.assertEqual(V.estimate_tokens(""), 0)

    def test_broken_reference_links(self):
        body = ("See [refs](references/guide.md), run `scripts/run.py`, template assets/t.md.\n"
                "Also references/missing.md and scripts/gone.sh.\n")
        self.fx.skill("refs", body=body, files={"references/guide.md": "x", "scripts/run.py": "x",
                                                "assets/t.md": "x"}, link=False, listed=False)
        errs = self.errors("refs")
        self.assertEqual(sorted(errs), ["referenced file not found: references/missing.md",
                                        "referenced file not found: scripts/gone.sh"])

    def test_reference_nesting(self):
        self.fx.skill("nested", body="Read references/a/b.md\n", files={"references/a/b.md": "x"},
                      link=False, listed=False)
        self.assertIn("reference nested more than one level deep: references/a/b.md", self.warnings("nested"))

    def test_frontmatter_shape(self):
        cases = {
            "no-open": ("name: no-open\n", "must start with a '---'"),
            "unclosed": None,
            "indent": ("  name: indent\n", "unexpected indentation"),
            "dup": ("name: dup\nname: dup\ndescription: %s\n" % GOOD_DESC, "duplicate frontmatter key"),
            "garbage": ("name: garbage\n???\n", "cannot parse frontmatter line"),
        }
        for folder, case in cases.items():
            path = os.path.join(self.fx.skills, folder)
            if folder == "no-open":
                write(os.path.join(path, "SKILL.md"), "name: no-open\n---\n# Body\n")
            elif folder == "unclosed":
                write(os.path.join(path, "SKILL.md"), "---\nname: unclosed\n# Body\n")
            else:
                write(os.path.join(path, "SKILL.md"), "---\n" + case[0] + "---\n# Body\n")
        found = self.verdicts()
        self.assertIn("must start with a '---'", found["no-open"]["errors"][0])
        self.assertIn("not closed", found["unclosed"]["errors"][0])
        for folder in ("indent", "dup", "garbage"):
            self.assertIn(cases[folder][1], found[folder]["errors"][0], folder)

    def test_optional_fields(self):
        self.fx.skill("compat", frontmatter("compat", extra="compatibility: %s\n" % ("c" * 501)), link=False, listed=False)
        self.fx.skill("meta", frontmatter("meta", extra="metadata: just-a-string\n"), link=False, listed=False)
        self.fx.skill("extra", frontmatter("extra", extra="version: 1\n"), link=False, listed=False)
        found = self.verdicts()
        self.assertIn("compatibility must be 1-500 chars", found["compat"]["errors"])
        self.assertIn("metadata must be a mapping of string keys to string values", found["meta"]["errors"])
        self.assertTrue(found["extra"]["warnings"][0].startswith("non-spec frontmatter keys version"))

    def test_secret_like_strings(self):
        fake = "AKIA" + "ABCDEFGHIJKLMNOP"
        self.fx.skill("secret", files={"scripts/conf.py": "KEY = '%s'\n" % fake}, link=False, listed=False)
        self.assertTrue(any(w.startswith("possible secret in scripts/conf.py") for w in self.warnings("secret")))

    @unittest.skipUnless(SYMLINKS, "symlinks not available")
    def test_broken_symlink_inside_skill(self):
        path = self.fx.skill("dangling", link=False, listed=False)
        os.symlink(os.path.join(path, "nowhere.md"), os.path.join(path, "dangling.md"))
        self.assertIn("broken symlink: dangling.md", self.warnings("dangling"))

    def test_strict_mode(self):
        self.fx.skill("warn-only", frontmatter("warn-only", "Does things with dates."))
        code_s, _ = self.skill_cli()
        self.assertEqual(code_s, 0)
        self.verdicts(strict=True)
        self.assertEqual(self.skill_cli(strict=True)[0], 1)
        self.assertEqual(self.repo_cli(strict=True)[0], 1)

    def test_missing_skill_md(self):
        os.makedirs(os.path.join(self.fx.skills, "empty"))
        self.assertEqual(V.validate_skill(os.path.join(self.fx.skills, "empty"))["errors"], ["missing SKILL.md"])
        self.assertEqual(V.find_skills(self.fx.skills), [])


@unittest.skipUnless(SYMLINKS, "symlinks not available")
class WiringTest(BothValidators):
    def test_clean_wiring(self):
        self.fx.skill("alpha")
        self.fx.skill("beta")
        self.verdicts()
        self.assertEqual(self.repo_problems, [])
        self.assertEqual(self.repo_cli()[0], 0)

    def test_symlinked_folder_validates_like_the_source(self):
        self.fx.skill("alpha")
        direct = V.validate_skill(os.path.join(self.fx.skills, "alpha"))
        linked = V.validate_skill(os.path.join(self.fx.links, "alpha"))
        self.assertEqual((direct["errors"], direct["warnings"]), (linked["errors"], linked["warnings"]))
        code, out, _ = call(V.main, ["--root", self.fx.links, "--json"])
        self.assertEqual((code, json.loads(out)["errors"]), (0, 0))

    def test_missing_symlink(self):
        self.fx.skill("alpha", link=False)
        self.verdicts()
        self.assertEqual(self.repo_problems, [".claude/skills/alpha is missing or not a symlink"])

    def test_symlink_points_elsewhere(self):
        self.fx.skill("alpha")
        self.fx.skill("beta", link=False)
        os.symlink(os.path.join("..", "..", ".agents", "skills", "alpha"), os.path.join(self.fx.links, "beta"))
        self.verdicts()
        self.assertEqual(self.repo_problems, [".claude/skills/beta points to ../../.agents/skills/alpha"])

    def test_copied_folder_is_not_a_symlink(self):
        self.fx.skill("alpha", link=False)
        shutil.copytree(os.path.join(self.fx.skills, "alpha"), os.path.join(self.fx.links, "alpha"))
        self.verdicts()
        self.assertEqual(self.repo_problems, [".claude/skills/alpha is missing or not a symlink"])

    def test_orphan_symlink(self):
        self.fx.skill("alpha")
        os.symlink(os.path.join("..", "..", ".agents", "skills", "ghost"), os.path.join(self.fx.links, "ghost"))
        self.verdicts()
        self.assertEqual(self.repo_problems, [".claude/skills/ghost has no matching skill in .agents/skills"])

    def test_marketplace_missing_entry(self):
        self.fx.skill("alpha")
        self.fx.skill("beta", listed=False)
        self.verdicts()
        self.assertEqual(self.repo_problems, ["marketplace.json: skill beta is not listed"])

    def test_marketplace_inconsistent_entries(self):
        self.fx.skill("alpha", listed=False)
        self.fx.marketplace({"name": "fx", "owner": {"name": "t"}, "plugins": [
            {"name": "alpha-plugin", "source": "./.agents/skills/alpha"},
            {"name": "abs", "source": "/abs/path"},
            {"name": "ghost", "source": "./.agents/skills/ghost"},
        ]})
        self.verdicts()
        self.assertEqual(self.repo_problems, [
            "marketplace.json: plugin name 'alpha-plugin' differs from folder",
            "marketplace.json: plugin 'abs' source must be a ./relative path",
            "marketplace.json: ./.agents/skills/ghost has no SKILL.md",
        ])

    def test_marketplace_missing_keys_and_bad_json(self):
        self.fx.skill("alpha", listed=False)
        self.fx.marketplace({"plugins": [{"name": "alpha", "source": "./.agents/skills/alpha"}]})
        self.verdicts()
        self.assertEqual(self.repo_problems, ["marketplace.json: missing name", "marketplace.json: missing owner"])
        self.fx.marketplace(raw="{not json")
        self.verdicts()
        self.assertEqual(len(self.repo_problems), 1)
        self.assertTrue(self.repo_problems[0].startswith("marketplace.json: "))

    def test_skill_errors_fail_both(self):
        self.fx.skill("alpha", frontmatter("wrong-name"))
        self.verdicts()
        self.assertEqual(self.skill_cli()[0], 1)
        self.assertEqual(self.repo_cli()[0], 1)

    def test_text_output(self):
        self.fx.skill("alpha", link=False)
        code, out, _ = call(REPO.main, ["--repo", self.fx.root])
        self.assertEqual(code, 1)
        self.assertIn("ok   ", out)
        self.assertIn("repo error: .claude/skills/alpha is missing or not a symlink", out)


class UsageTest(unittest.TestCase):
    def test_usage_errors(self):
        self.assertEqual(call(V.main, [])[0], 2)
        self.assertEqual(call(V.main, ["--root", "/nonexistent/skills"])[0], 2)
        self.assertEqual(call(REPO.main, ["--repo", "/nonexistent/repo"])[0], 2)

    def test_this_repository_agrees(self):
        code_s, out_s, _ = call(V.main, ["--root", os.path.join(REPO.ROOT, ".agents", "skills"), "--json", "--strict"])
        code_r, out_r, _ = call(REPO.main, ["--json", "--strict"])
        data_s, data_r = json.loads(out_s), json.loads(out_r)
        self.assertEqual((code_s, code_r), (0, 0))
        self.assertEqual(data_s["results"], data_r["results"])
        self.assertEqual(data_r["repo_problems"], [])


if __name__ == "__main__":
    unittest.main()
