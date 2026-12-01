"""Tests for the offline skill validator and the repository wiring."""

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILLS = os.path.join(ROOT, ".agents", "skills")
SCRIPT = os.path.join(SKILLS, "cross-agent-skill-packaging", "scripts", "validate.py")
INSTALL = os.path.join(SKILLS, "cross-agent-skill-packaging", "scripts", "install.sh")
spec = importlib.util.spec_from_file_location("lhs_validate", SCRIPT)
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def make_skill(base, folder, frontmatter, body="# Body\n"):
    path = os.path.join(base, folder)
    os.makedirs(path)
    with open(os.path.join(path, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write("---\n" + frontmatter + "---\n" + body)
    return path


class ValidatorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_repo_skills_are_clean(self):
        for name in sorted(os.listdir(SKILLS)):
            with self.subTest(name):
                res = v.validate_skill(os.path.join(SKILLS, name))
                self.assertEqual(res["errors"], [])
                self.assertEqual(res["warnings"], [])

    def test_good_skill(self):
        p = make_skill(self.tmp, "good-skill",
                       "name: good-skill\ndescription: Does a thing. Use when the user asks for it.\n"
                       "metadata:\n  version: \"1.0\"\n")
        self.assertEqual(v.validate_skill(p)["errors"], [])

    def test_bad_names(self):
        for folder, name in [("Bad", "Bad"), ("a--b", "a--b"), ("-a", "-a"), ("x", "y")]:
            with self.subTest(name):
                p = make_skill(self.tmp, folder, "name: %s\ndescription: Use when testing.\n" % name)
                self.assertTrue(v.validate_skill(p)["errors"])
                shutil.rmtree(p)

    def test_long_description_and_body(self):
        p = make_skill(self.tmp, "long", "name: long\ndescription: %s\n" % ("x" * 1025),
                       body="line\n" * 600)
        errs = " ".join(v.validate_skill(p)["errors"])
        self.assertIn("max 1024", errs)
        self.assertIn("under 500", errs)

    def test_missing_reference_and_warnings(self):
        p = make_skill(self.tmp, "refs", "name: refs\ndescription: Helps with <stuff>.\nfoo: bar\n",
                       body="See references/missing.md\n")
        res = v.validate_skill(p)
        self.assertIn("referenced file not found: references/missing.md", res["errors"])
        warns = " ".join(res["warnings"])
        self.assertIn("non-spec", warns)
        self.assertIn("angle brackets", warns)
        self.assertIn("trigger", warns)

    def test_block_scalar_description(self):
        p = make_skill(self.tmp, "block", "name: block\ndescription: >\n  Folded text.\n  Use when needed.\n")
        res = v.validate_skill(p)
        self.assertEqual(res["errors"], [])

    def test_repo_validate_script(self):
        repo_script = os.path.join(ROOT, "scripts", "validate.py")
        proc = subprocess.run([sys.executable, repo_script, "--strict"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stdout.decode() + proc.stderr.decode())


@unittest.skipIf(shutil.which("bash") is None, "bash not available")
class InstallScriptTest(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.env = dict(os.environ, HOME=self.home)
        self.skill = os.path.join(SKILLS, "weekly-review-coach")

    def tearDown(self):
        shutil.rmtree(self.home)

    def run_install(self, *args):
        return subprocess.run(["bash", INSTALL] + list(args), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def test_dry_run_changes_nothing(self):
        proc = self.run_install(self.skill, "--agent", "all")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(b"DRY RUN", proc.stdout)
        self.assertEqual(os.listdir(self.home), [])

    def test_apply_symlink_and_copy(self):
        proc = self.run_install(self.skill, "--agent", "claude", "--agent", "codex", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        link = os.path.join(self.home, ".claude", "skills", "weekly-review-coach")
        self.assertTrue(os.path.islink(link))
        self.assertTrue(os.path.isfile(os.path.join(self.home, ".agents", "skills",
                                                    "weekly-review-coach", "SKILL.md")))
        project = os.path.join(self.home, "proj")
        os.makedirs(project)
        proc = self.run_install("--from", SKILLS, "--scope", "project", "--project", project,
                                "--agent", "gemini", "--agent", "copilot", "--mode", "copy", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        installed = sorted(os.listdir(os.path.join(project, ".agents", "skills")))
        self.assertEqual(installed, sorted(os.listdir(SKILLS)))
        self.assertFalse(os.path.islink(os.path.join(project, ".agents", "skills", installed[0])))

    def test_existing_is_skipped_without_force(self):
        target = os.path.join(self.home, ".gemini", "skills", "weekly-review-coach")
        os.makedirs(target)
        proc = self.run_install(self.skill, "--agent", "gemini", "--apply")
        self.assertIn(b"exists", proc.stdout)
        self.assertFalse(os.path.islink(target))
        proc = self.run_install(self.skill, "--agent", "gemini", "--apply", "--force")
        self.assertTrue(os.path.islink(target))


if __name__ == "__main__":
    unittest.main()
