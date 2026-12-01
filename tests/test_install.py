"""Tests for cross-agent-skill-packaging/scripts/install.sh.

Every run uses a temporary HOME and project directory, so nothing outside them is
touched. Skipped on Windows-like environments (the installer targets bash on
macOS/Linux) and when bash is missing.
"""

import os
import shutil
import sys
import tempfile
import unittest

from tests.support import INSTALL, SKILL_NAMES, SKILLS, run

WINDOWS_LIKE = os.name == "nt" or sys.platform in ("cygwin", "msys") or "MSYSTEM" in os.environ
PERSONAL = {
    "claude": ".claude/skills", "codex": ".agents/skills", "cursor": ".cursor/skills",
    "copilot": ".copilot/skills", "gemini": ".gemini/skills",
}
PROJECT = {
    "claude": ".claude/skills", "codex": ".agents/skills", "cursor": ".agents/skills",
    "copilot": ".agents/skills", "gemini": ".agents/skills",
}


def tree(path):
    """Every path under `path`, for before/after comparisons."""
    out = []
    for root, dirs, files in os.walk(path):
        for name in dirs + files:
            out.append(os.path.relpath(os.path.join(root, name), path))
    return sorted(out)


@unittest.skipIf(WINDOWS_LIKE, "install.sh targets bash on macOS/Linux")
@unittest.skipIf(shutil.which("bash") is None, "bash not available")
class InstallDryRunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lhs-install-")
        self.home = os.path.join(self.tmp, "home")
        self.project = os.path.join(self.tmp, "project")
        os.makedirs(self.home)
        os.makedirs(self.project)
        self.env = dict(os.environ, HOME=self.home)
        self.skill = os.path.join(SKILLS, "weekly-review-coach")
        self.src = os.path.realpath(self.skill)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def install(self, *args):
        return run(["bash", INSTALL] + list(args), env=self.env, cwd=self.project)

    def assert_untouched(self):
        self.assertEqual(tree(self.home), [])
        self.assertEqual(tree(self.project), [])

    def test_personal_scope_each_agent(self):
        for agent, rel in sorted(PERSONAL.items()):
            with self.subTest(agent):
                code, out, err = self.install(self.skill, "--agent", agent)
                self.assertEqual(code, 0, err)
                dest_dir = os.path.join(self.home, rel)
                dest = os.path.join(dest_dir, "weekly-review-coach")
                self.assertEqual(out.splitlines()[0], "DRY RUN (add --apply to make changes)")
                self.assertIn("symlink: %s -> %s" % (self.src, dest), out)
                self.assertIn("  would run: mkdir -p %s" % dest_dir, out)
                self.assertIn("  would run: ln -s %s %s" % (self.src, dest), out)
                self.assertEqual(out.count("symlink: "), 1)
                self.assert_untouched()

    def test_project_scope_each_agent(self):
        for agent, rel in sorted(PROJECT.items()):
            with self.subTest(agent):
                code, out, err = self.install(self.skill, "--agent", agent, "--scope", "project",
                                              "--project", self.project)
                self.assertEqual(code, 0, err)
                dest = os.path.join(self.project, rel, "weekly-review-coach")
                self.assertIn("symlink: %s -> %s" % (self.src, dest), out)
                self.assert_untouched()

    def test_project_scope_defaults_to_cwd(self):
        code, out, _ = self.install(self.skill, "--agent", "claude", "--scope", "project")
        self.assertEqual(code, 0)
        cwd = os.path.realpath(self.project)
        self.assertTrue(any(line.endswith("-> %s/.claude/skills/weekly-review-coach" % p)
                            for line in out.splitlines() for p in (cwd, self.project)), out)
        self.assert_untouched()

    def test_all_agents_dedupes_shared_dirs(self):
        code, out, _ = self.install(self.skill)  # default: --agent all, personal
        self.assertEqual(code, 0)
        self.assertEqual(out.count("symlink: "), 5)
        code, out, _ = self.install(self.skill, "--agent", "all", "--scope", "project", "--project", self.project)
        self.assertEqual(code, 0)
        dests = sorted(line.split(" -> ")[1] for line in out.splitlines() if line.startswith("symlink: "))
        self.assertEqual(dests, [os.path.join(self.project, ".agents/skills/weekly-review-coach"),
                                 os.path.join(self.project, ".claude/skills/weekly-review-coach")])
        self.assert_untouched()

    def test_copy_mode_and_from_dir(self):
        code, out, _ = self.install("--from", SKILLS, "--agent", "gemini", "--mode", "copy")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("copy: "), len(SKILL_NAMES))
        self.assertEqual(out.count("would run: cp -R "), len(SKILL_NAMES))
        for name in SKILL_NAMES:
            self.assertIn(os.path.join(self.home, ".gemini/skills", name), out)
        self.assert_untouched()

    def test_existing_target_in_dry_run(self):
        target = os.path.join(self.home, ".claude", "skills", "weekly-review-coach")
        os.makedirs(target)
        before = tree(self.home)
        code, out, _ = self.install(self.skill, "--agent", "claude")
        self.assertIn("skip: %s exists (use --force to replace)" % target, out)
        code, out, _ = self.install(self.skill, "--agent", "claude", "--force")
        self.assertIn("would run: rm -rf %s" % target, out)
        self.assertEqual(tree(self.home), before)

    def test_already_linked_is_ok(self):
        self.assertEqual(self.install(self.skill, "--agent", "codex", "--apply")[0], 0)
        code, out, _ = self.install(self.skill, "--agent", "codex")
        self.assertEqual(code, 0)
        self.assertIn("already links to", out)

    def test_paths_with_spaces(self):
        self.home = os.path.join(self.tmp, "my home")
        os.makedirs(self.home)
        self.env["HOME"] = self.home
        code, out, _ = self.install(self.skill, "--agent", "claude")
        self.assertEqual(code, 0)
        self.assertIn("my\\ home", out)  # printf %q quoting in the plan
        self.assertEqual(self.install(self.skill, "--agent", "claude", "--apply")[0], 0)
        self.assertTrue(os.path.islink(os.path.join(self.home, ".claude/skills/weekly-review-coach")))

    def test_refusals(self):
        cases = [
            (["--agent", "vim"], "unknown agent 'vim'"),
            (["--agent", "claude", "--agent", "emacs"], "unknown agent 'emacs'"),
            (["--scope", "global"], "--scope must be personal or project"),
            (["--mode", "hardlink"], "--mode must be symlink or copy"),
            (["--frobnicate"], "unknown option --frobnicate"),
        ]
        for args, message in cases:
            with self.subTest(args):
                code, out, err = self.install(*([self.skill] + args + ["--apply"]))
                self.assertEqual(code, 2, out)
                self.assertIn(message, err)
                self.assert_untouched()
        code, _, err = self.install("--agent", "claude")
        self.assertEqual(code, 2)
        self.assertIn("no skills given", err)
        code, _, err = self.install("--from", os.path.join(self.tmp, "missing"))
        self.assertEqual(code, 2)

    def test_folder_without_skill_md(self):
        empty = os.path.join(self.tmp, "not-a-skill")
        os.makedirs(empty)
        code, out, err = self.install(empty, self.skill, "--agent", "claude")
        self.assertEqual(code, 1)
        self.assertIn("skip: %s has no SKILL.md" % empty, err)
        self.assertIn("symlink: ", out)  # the valid skill is still planned
        self.assert_untouched()

    def test_help(self):
        code, out, _ = self.install("--help")
        self.assertEqual(code, 0)
        self.assertIn("--agent NAME", out)
        self.assert_untouched()


if __name__ == "__main__":
    unittest.main()
