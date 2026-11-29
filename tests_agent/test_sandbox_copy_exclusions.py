from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cobbs import docker_runner, m2_metadata, m2_resume, sandbox
from cobbs.heldout_files import ignore_protected_case_artifacts


def _make_fake_case(root: Path) -> Path:
    case = root / "case"
    (case / "visible_tests").mkdir(parents=True)
    (case / "hidden_tests").mkdir()
    (case / "labels").mkdir()
    (case / "labels_helper").mkdir()
    (case / "heldout_store").mkdir()
    (case / "heldout_logs").mkdir()
    (case / "app.py").write_text("value = 1\n", encoding="utf-8")
    (case / "requirements.txt").write_text("", encoding="utf-8")
    (case / "visible_tests" / "test_app.py").write_text(
        "assert True\n", encoding="utf-8",
    )
    (case / "hidden_tests" / "test_secret.py").write_text(
        "secret = True\n", encoding="utf-8",
    )
    (case / "labels" / "expected.json").write_text(
        '{"label": "secret"}\n', encoding="utf-8",
    )
    (case / "MANIFEST.json").write_text("{}\n", encoding="utf-8")
    (case / "manifest_utils.py").write_text("value = 1\n", encoding="utf-8")
    (case / "labels.py").write_text("value = 1\n", encoding="utf-8")
    (case / "my_labels.txt").write_text("synthetic\n", encoding="utf-8")
    (case / "labels_helper" / "__init__.py").write_text(
        "value = 1\n", encoding="utf-8",
    )
    (case / "expected.json").write_text('{"label": "secret"}\n', encoding="utf-8")
    (case / "case_labels.json").write_text('{"label": "secret"}\n', encoding="utf-8")
    (case / "archive_hidden_tests.zip").write_bytes(b"synthetic archive")
    (case / "checksums.sha256").write_text("synthetic hash\n", encoding="utf-8")
    (case / "heldout_store" / "secret.txt").write_text(
        "secret\n", encoding="utf-8",
    )
    (case / "heldout_logs" / "secret.txt").write_text(
        "secret\n", encoding="utf-8",
    )
    return case


class SandboxCopyExclusionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_make_sandbox_excludes_protected_artifacts(self) -> None:
        labels_parent = self.root / "my_labels_parent"
        labels_parent.mkdir()
        source = _make_fake_case(labels_parent)
        sandbox_root = self.root / "sandbox"
        sandbox_root.mkdir()

        def fake_run(command, cwd, timeout):
            bindir = "Scripts" if sys.platform == "win32" else "bin"
            executable = "python.exe" if sys.platform == "win32" else "python"
            python = sandbox_root / "venv" / bindir / executable
            python.parent.mkdir(parents=True)
            python.write_bytes(b"synthetic executable")
            return 0, "", ""

        with patch.object(sandbox.tempfile, "mkdtemp", return_value=str(sandbox_root)):
            _, work, _ = sandbox.make_sandbox(source, run_fn=fake_run)

        self.assertTrue((work / "app.py").is_file())
        self.assertTrue((work / "requirements.txt").is_file())
        self.assertTrue((work / "visible_tests" / "test_app.py").is_file())
        self.assertFalse((work / "hidden_tests").exists())
        self.assertFalse((work / "labels").exists())
        self.assertFalse((work / "manifest.json").exists())
        self.assertFalse((work / "MANIFEST.json").exists())
        self.assertFalse((work / "expected.json").exists())
        self.assertFalse((work / "checksums.sha256").exists())
        self.assertFalse((work / "heldout_store").exists())
        self.assertFalse((work / "heldout_logs").exists())
        self.assertTrue((work / "manifest_utils.py").is_file())
        self.assertTrue((work / "labels.py").is_file())
        self.assertTrue((work / "my_labels.txt").is_file())
        self.assertTrue((work / "labels_helper" / "__init__.py").is_file())

    def test_resume_copy_excludes_protected_artifacts(self) -> None:
        source = _make_fake_case(self.root)
        destination = self.root / "resume-copy"
        destination.mkdir()

        m2_resume._copy_repository(source, destination)

        self.assertTrue((destination / "app.py").is_file())
        self.assertTrue((destination / "visible_tests" / "test_app.py").is_file())
        self.assertFalse((destination / "hidden_tests").exists())
        self.assertFalse((destination / "labels").exists())
        self.assertFalse((destination / "manifest.json").exists())
        self.assertFalse((destination / "MANIFEST.json").exists())
        self.assertFalse((destination / "expected.json").exists())
        self.assertFalse((destination / "checksums.sha256").exists())
        self.assertFalse((destination / "heldout_store").exists())
        self.assertFalse((destination / "heldout_logs").exists())
        self.assertTrue((destination / "manifest_utils.py").is_file())
        self.assertTrue((destination / "labels.py").is_file())
        self.assertTrue((destination / "my_labels.txt").is_file())
        self.assertTrue((destination / "labels_helper" / "__init__.py").is_file())

    def test_shared_copy_filter_and_metadata_guard(self) -> None:
        source = _make_fake_case(self.root)
        ignored = ignore_protected_case_artifacts(
            str(source),
            [item.name for item in source.iterdir()],
        )
        self.assertTrue(
            {
                "hidden_tests", "labels", "MANIFEST.json",
                "expected.json", "checksums.sha256",
            } <= ignored
        )
        self.assertFalse(
            {
                "labels.py", "manifest_utils.py", "labels_helper",
            } & ignored
        )

        clean_sandbox = self.root / "clean"
        shutil.copytree(source, clean_sandbox, ignore=ignore_protected_case_artifacts)
        m2_metadata._assert_no_protected_case_artifacts(clean_sandbox)
        (clean_sandbox / "manifest.json").write_text("{}\n", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "Protected evaluation artifact"):
            m2_metadata._assert_no_protected_case_artifacts(clean_sandbox)

    def test_scoring_guard_allows_separately_staged_hidden_test(self) -> None:
        hidden_work = self.root / "hidden-work"
        hidden_work.mkdir()
        (hidden_work / "app.py").write_text("value = 1\n", encoding="utf-8")
        staged_hidden_test = self.root / "cobbsagent_hidden_test" / "hidden_tests"
        staged_hidden_test.mkdir(parents=True)
        (staged_hidden_test / "test_case.py").write_text(
            "def test_case(): pass\n", encoding="utf-8",
        )

        m2_metadata._assert_no_protected_case_artifacts(hidden_work)

        (hidden_work / "labels").mkdir()
        with self.assertRaisesRegex(RuntimeError, "Protected evaluation artifact"):
            m2_metadata._assert_no_protected_case_artifacts(hidden_work)

    def test_docker_test_copy_command_filters_protected_artifacts(self) -> None:
        command = docker_runner.build_test_command(
            "cobbs-test-0123456789abcdef0123456789abcdef-test",
            "cobbs-test-0123456789abcdef0123456789abcdef-packages",
            self.root,
        )
        copy_program = command[-1]
        compile(copy_program, "<docker test command>", "exec")
        self.assertIn("ignore=lambda d,n", copy_program)
        for protected in (
            "hidden_tests", "labels", "manifest", "expected.json",
            "heldout_store", "heldout_logs",
        ):
            self.assertIn(protected, copy_program)
        self.assertIn("x.casefold().startswith('manifest.')", copy_program)
        self.assertNotIn("'manifest' in x.casefold()", copy_program)
        self.assertNotIn("'labels' in x.casefold()", copy_program)
        self.assertNotIn("'hidden_tests' in x.casefold()", copy_program)


if __name__ == "__main__":
    unittest.main()
