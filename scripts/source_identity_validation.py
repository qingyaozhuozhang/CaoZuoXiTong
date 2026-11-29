#!/usr/bin/env python3
"""Offline checks for source identity in exported and relocated source trees."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from source_identity import describe_sources, read_version, source_digest


class SourceIdentityValidation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="ludp-source-identity-")
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "checkout"
        for name, content in {
            "VERSION": "1.1.0-dev\n", "Proj40/Makefile": "all:\n",
            "Proj40/ludp.c": "/* fixture */\n", "scripts/source_identity.py": "# fixture\n",
            ".github/workflows/ci.yml": "# fixture CI\n",
        }.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")

    def test_export_without_git_has_same_identity_at_another_path(self):
        original = describe_sources(self.root)
        exported = self.base / "gitlab-source-export"
        shutil.copytree(self.root, exported)
        (self.root / ".git").mkdir()
        (self.root / ".git/HEAD").write_text("ref: refs/heads/test\n", encoding="utf-8")
        self.assertEqual(original, describe_sources(self.root))
        self.assertEqual(original, describe_sources(exported))
        self.assertEqual(original["project_version"], "1.1.0-dev")
        self.assertIn("VERSION", original["source_sha256"])
        self.assertIn("scripts/source_identity.py", original["source_sha256"])

    def test_source_bytes_and_path_change_digest_but_outputs_do_not(self):
        original = describe_sources(self.root)["source_digest"]
        (self.root / "README.md").write_text("documentation", encoding="utf-8")
        (self.root / "Proj40/ludp.o").write_bytes(b"generated binary")
        self.assertEqual(original, describe_sources(self.root)["source_digest"])
        source = self.root / "Proj40/ludp.c"
        source.write_text("/* different fixture */\n", encoding="utf-8")
        changed = describe_sources(self.root)["source_digest"]
        self.assertNotEqual(original, changed)
        source.rename(source.with_name("renamed.c"))
        self.assertNotEqual(changed, describe_sources(self.root)["source_digest"])

    def test_version_change_is_part_of_source_identity(self):
        original = describe_sources(self.root)
        (self.root / "VERSION").write_text("1.1.0\n", encoding="utf-8")
        released = describe_sources(self.root)
        self.assertEqual(released["project_version"], "1.1.0")
        self.assertNotEqual(original["source_digest"], released["source_digest"])
        (self.root / "VERSION").write_text("not-a-version\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            read_version(self.root)

    def test_canonical_digest_is_sorted_and_rejects_invalid_manifest(self):
        a, b = hashlib.sha256(b"a").hexdigest(), hashlib.sha256(b"b").hexdigest()
        expected = hashlib.sha256(f"{a}  a.c\n{b}  b.c\n".encode("utf-8")).hexdigest()
        self.assertEqual(source_digest({"b.c": b, "a.c": a}), expected)
        for invalid in ({}, None, {"../a.c": a}, {"a.c": "invalid"}, {"a.c\nb.c": b}):
            with self.subTest(manifest=invalid), self.assertRaises(ValueError):
                source_digest(invalid)

    def test_cli_reads_export_without_git_and_rejects_missing_version(self):
        script = self.root / "scripts/source_identity.py"
        shutil.copy2(Path(__file__).with_name("source_identity.py"), script)
        result = subprocess.run([sys.executable, str(script), "--json"], cwd=self.base,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), describe_sources(self.root))
        (self.root / "VERSION").unlink()
        failed = subprocess.run([sys.executable, str(script), "--json"], cwd=self.base,
                                text=True, capture_output=True)
        self.assertEqual(failed.returncode, 1)
        self.assertFalse(failed.stdout)


if __name__ == "__main__":
    unittest.main()
