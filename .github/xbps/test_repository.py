"""Exercise the workflow helper in a temporary Git repository."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HELPER = Path(__file__).with_name("repository.py").resolve()


class RepositoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = self.root / ".github/xbps/packages.txt"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text("first # comment\n\nsecond\n")
        for name in ("first", "second", "dependency"):
            directory = self.root / "srcpkgs" / name
            directory.mkdir(parents=True)
            (directory / "template").write_text(
                f"pkgname={name}\nversion=1.0\nrevision=1\n")
        self.git("init", "-q")
        self.commit()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        *args], cwd=self.root, check=True)

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "test: update fixture")

    def invoke(self, command, **env):
        return subprocess.run(
            [sys.executable, HELPER, command], cwd=self.root,
            env={**os.environ, "PACKAGE": "", "PUBLISH": "", "FORCE": "", **env},
            text=True, capture_output=True)

    def plan(self, **env):
        result = self.invoke("plan", **env)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout.removeprefix("matrix="))["include"]

    def test_invalidation(self):
        initial = self.plan()
        self.assertEqual(initial, self.plan())
        (self.root / "srcpkgs/first/INSTALL").touch()
        self.commit()
        changed = self.plan()
        self.assertNotEqual(initial[0]["hash"], changed[0]["hash"])
        self.assertEqual(initial[1], changed[1])
        (self.root / "srcpkgs/dependency/INSTALL").touch()
        self.commit()
        for old, new in zip(changed, self.plan()):
            self.assertNotEqual(old["hash"], new["hash"])

    def test_selection(self):
        self.assertEqual(len(self.plan(PACKAGE="first")), 1)
        full = self.plan(PACKAGE="second", PUBLISH="true")
        self.assertEqual([p["rebuild"] for p in full], [False, True])
        self.assertTrue(all(p["rebuild"] for p in self.plan(FORCE="true")))
        self.assertNotEqual(self.invoke("plan", PACKAGE="missing").returncode, 0)
        for invalid in ("", "first\nfirst", "../first", "first second", "missing"):
            self.manifest.write_text(invalid)
            self.assertNotEqual(self.invoke("plan").returncode, 0)

    def test_collection(self):
        for item in self.plan():
            path = self.root / "artifacts" / ("unsigned-" + item["name"]) / item["file"]
            path.parent.mkdir(parents=True)
            path.write_bytes(b"fixture")
        old = path.with_name("second-0.9_1.x86_64.xbps")
        path.rename(old)
        self.assertNotEqual(self.invoke("collect").returncode, 0)
        path.write_bytes(b"fixture")
        self.assertNotEqual(self.invoke("collect").returncode, 0)
        old.unlink()
        result = self.invoke("collect")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(list((self.root / "out").iterdir())), 2)

    def test_release_size_is_per_asset(self):
        for item in self.plan():
            path = self.root / "artifacts" / ("unsigned-" + item["name"]) / item["file"]
            path.parent.mkdir(parents=True)
            with path.open("wb") as stream:
                stream.truncate(600 * 2**20)
        result = self.invoke("collect")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1200.0 MiB", result.stdout)

    def test_oversized_asset(self):
        for item in self.plan():
            path = self.root / "artifacts" / ("unsigned-" + item["name"]) / item["file"]
            path.parent.mkdir(parents=True)
            with path.open("wb") as stream:
                stream.truncate(2**31)
        result = self.invoke("collect")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("2 GiB", result.stderr)


if __name__ == "__main__":
    unittest.main()
