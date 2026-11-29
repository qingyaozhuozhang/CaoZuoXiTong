#!/usr/bin/env python3
"""Offline evaluation regressions; fixtures never compile or execute C probes."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import auto_tune
import evaluate
import evaluation_support as support


class EvaluationValidation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="ludp-evaluation-fixture-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.output = self.root / "results"
        self.addCleanup(patch.stopall)
        for module in (support, auto_tune, evaluate):
            patch.object(module, "ROOT", self.root).start()
        self.stdout, self.stderr = io.StringIO(), io.StringIO()
        self.calls = []

    def invoke(self, module, extra=()):
        argv = [module.__name__, "--rounds", "2", "--iterations", "100",
                "--output", str(self.output), *extra]
        with patch.object(sys, "argv", argv), redirect_stdout(self.stdout), redirect_stderr(self.stderr):
            return module.main()

    def fake_command(self, command, **kwargs):
        env = kwargs.get("env") or {}
        val = env.get("LUDP_BULK_IO")
        self.calls.append((list(command), val))
        if "benchmark.py" in command:
            directory = Path(command[command.index("--output") + 1])
            data = {"correctness": True, "performance": True,
                    "samples": [{"mode": "return", "insert_ms": 1.0 if val == "1" else 1.1}],
                    "paired_overhead_ns": {"entry": 150.0, "return": 300.0}, "skipped": []}
            (directory / "benchmark.json").write_text(json.dumps(data), encoding="utf-8")
            (directory / "benchmark.log").write_text(f"fixture samples bulk={val}\n", encoding="utf-8")
            (directory / "benchmark.md").write_text("fixture report\n", encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, f"fixture output bulk={val}\n")

    @unittest.skipUnless(shutil.which("make"), "make is required for the text-only rebuild fixture")
    def test_rebuild_replaces_newer_cached_product_despite_inherited_dry_run(self):
        # The old product is newer than its input, so ordinary make reuses it.
        # The recipe copies text only; no compiler, ptrace or kernel API runs.
        (self.root / "Makefile").write_text("all: product\nproduct: input\n\tcp input product\n", encoding="utf-8")
        (self.root / "input").write_text("normal build fixture\n", encoding="utf-8")
        product = self.root / "product"
        product.write_text("old UBSan fixture\n", encoding="utf-8")
        os.utime(self.root / "input", (1000000000, 1000000000))
        os.utime(product, (1000000001, 1000000001))
        with patch.dict(os.environ, {"MAKEFLAGS": "-n", "MFLAGS": "-n",
                                    "MAKEOVERRIDES": "CFLAGS=-fsanitize=undefined",
                                    "GNUMAKEFLAGS": "-n", "CFLAGS": "-O2"}):
            env = support.evaluation_environment()
            self.assertTrue(all(key not in env for key in
                                ("MAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "GNUMAKEFLAGS")))
            self.assertEqual(env["CFLAGS"], "-O2")
            output = support.create_output(self.output)
            with redirect_stdout(self.stdout):
                self.assertEqual(support.rebuild(output, env), 0)
        self.assertEqual(product.read_text(encoding="utf-8"), "normal build fixture\n")
        self.assertIn("cp input product", (output / "build.log").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((output / "build-environment.json").read_text())["CFLAGS"], "-O2")

    def test_repeated_evaluations_keep_previous_results(self):
        with patch.object(support.subprocess, "run", side_effect=self.fake_command):
            self.assertEqual(self.invoke(evaluate), 0)
            first = next(self.output.iterdir())
            snapshot = {p.name: p.read_bytes() for p in first.iterdir()}
            self.assertEqual(self.invoke(evaluate), 0)
        self.assertEqual(len(list(self.output.iterdir())), 2)
        self.assertEqual(snapshot, {p.name: p.read_bytes() for p in first.iterdir()})
        self.assertIn("benchmark-run.log", snapshot)
        self.assertIn("tests.log", snapshot)

    def test_command_start_failure_is_persisted(self):
        output = support.create_output(self.output)
        with redirect_stdout(self.stdout):
            code = support.run_logged([str(self.root / "missing-command")], output / "failure.log")
        self.assertNotEqual(code, 0)
        self.assertIn("cannot execute", (output / "failure.log").read_text(encoding="utf-8"))

    def test_evaluation_correctness_failure_prevents_benchmark(self):
        def fail_check(command, **kwargs):
            result = self.fake_command(command, **kwargs)
            return subprocess.CompletedProcess(command, 1, "fixture check failed\n") if command == ["make", "check"] else result
        with patch.object(support.subprocess, "run", side_effect=fail_check):
            self.assertEqual(self.invoke(evaluate), 1)
        output = next(self.output.iterdir())
        self.assertIn("failed", (output / "tests.log").read_text(encoding="utf-8"))
        self.assertFalse(any("benchmark.py" in command for command, _ in self.calls))

    def test_tuning_checks_each_candidate_and_preserves_raw_evidence(self):
        with patch.object(support.subprocess, "run", side_effect=self.fake_command):
            self.assertEqual(self.invoke(auto_tune), 0)
        output = next(self.output.iterdir())
        for value in ("0", "1"):
            checks = [i for i, (command, val) in enumerate(self.calls) if command == ["make", "check"] and val == value]
            benchmarks = [i for i, (command, val) in enumerate(self.calls) if "benchmark.py" in command and val == value]
            self.assertEqual(len(checks), 1)
            self.assertEqual(len(benchmarks), 1)
            self.assertLess(checks[0], benchmarks[0])
            for name in ("tests.log", "benchmark-run.log", "benchmark.log", "benchmark.json"):
                self.assertTrue((output / f"bulk-{value}" / name).is_file())
        data = json.loads((output / "memory_io_tuning.json").read_text(encoding="utf-8"))
        self.assertEqual(data["recommended"], "1")
        self.assertFalse((self.root / ".ludp_tuning.env").exists())

    def test_tuning_failure_never_replaces_applied_configuration(self):
        config = self.root / ".ludp_tuning.env"
        config.write_text("export LUDP_BULK_IO=0\n", encoding="utf-8")
        def fail_check(command, **kwargs):
            result = self.fake_command(command, **kwargs)
            if command == ["make", "check"]:
                return subprocess.CompletedProcess(command, 1, "fixture candidate failed\n")
            return result
        with patch.object(support.subprocess, "run", side_effect=fail_check):
            self.assertEqual(self.invoke(auto_tune, ["--apply"]), 1)
        self.assertEqual(config.read_text(encoding="utf-8"), "export LUDP_BULK_IO=0\n")
        self.assertFalse(any("benchmark.py" in command for command, _ in self.calls))
        self.assertIn("failed", next(self.output.glob("*/bulk-1/tests.log")).read_text(encoding="utf-8"))

    def test_malformed_tuning_report_fails_without_traceback_or_apply(self):
        def corrupt_report(command, **kwargs):
            result = self.fake_command(command, **kwargs)
            if "benchmark.py" in command:
                directory = Path(command[command.index("--output") + 1])
                (directory / "benchmark.json").write_text("{invalid JSON", encoding="utf-8")
            return result
        with patch.object(support.subprocess, "run", side_effect=corrupt_report):
            self.assertEqual(self.invoke(auto_tune, ["--apply"]), 1)
        self.assertFalse((self.root / ".ludp_tuning.env").exists())
        self.assertTrue(next(self.output.glob("*/bulk-1/benchmark-run.log")).is_file())
        self.assertIn("调优失败", self.stderr.getvalue())


if __name__ == "__main__":
    print("Offline fixtures only; no C probe compilation or execution.", flush=True)
    unittest.main(verbosity=2)
