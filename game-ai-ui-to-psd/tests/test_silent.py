"""Background guards without activating or launching Photoshop."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from assemble import render
import photoshop_verify
import photoshop_silent as silent


class SilentTests(unittest.TestCase):
    def test_png_error_cleans_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            png = Path(folder) / "组件.png"
            png.write_bytes(b"original")
            copies = []

            def fail(source, *, psd):
                self.assertFalse(psd)
                copy = Path(json.loads(source.split("})(")[-1][:-2]))
                copies.append(copy)
                self.assertNotEqual(png, copy)
                self.assertEqual(copy.read_bytes(), png.read_bytes())
                raise ValueError("busy")

            with patch.object(silent, "run_jsx", side_effect=fail), self.assertRaisesRegex(ValueError, "busy"):
                silent.inspect_png(png)
            self.assertFalse(copies[0].exists())
            self.assertEqual(png.read_bytes(), b"original")

    def test_foreground_reminder(self):
        blocked = subprocess.CompletedProcess([], 1, stderr="PHOTOSHOP_FOREGROUND")
        for platform in ("darwin",):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch.object(silent.subprocess, "run", return_value=blocked) as run:
                with self.assertRaisesRegex(ValueError, "正在前台.*保持 Photoshop 打开"):
                    silent.run_jsx("test", psd=False)
                self.assertIn("PHOTOSHOP_FOREGROUND", run.call_args.args[0][-1])
                run.assert_called_once()

    def test_windows_auto_resume(self):
        pause = subprocess.CompletedProcess([], 73, stdout="123:456", stderr="")
        done = subprocess.CompletedProcess([], 0, stdout="OK", stderr="")
        with patch.object(sys, "platform", "win32"), patch.object(
                silent.subprocess, "run", side_effect=[pause, done]) as run, patch.object(
                silent, "_wait_background") as wait, patch("builtins.print") as log:
            self.assertEqual(silent.run_jsx("test"), "OK")
            wait.assert_called_once_with(123)
            self.assertEqual(log.call_count, 2)
            self.assertIn("已暂停", log.call_args_list[0].args[0])
            self.assertIn("恢复", log.call_args_list[1].args[0])
            self.assertEqual(run.call_args.kwargs["env"]["GAMEAI_EXPECTED_PS"], "123:456")
            self.assertEqual(run.call_args_list[0].kwargs["input"], run.call_args.kwargs["input"])

    def test_stable_background(self):
        with patch.object(silent.time, "sleep"), patch.object(
                silent.time, "monotonic", side_effect=[0, 1000, 1000.9, 1001, 1002, 1003, 1004, 1005]):
            owners = iter([123, 456, 456, 123, 456, 0, 456, 456])
            silent._wait_stable(123, owners.__next__)
            self.assertEqual(list(owners), [])

    def test_windows_no_replay(self):
        for code in (1, 73):
            failure = subprocess.CompletedProcess([], code, stdout="invalid", stderr="JSX error")
            with patch.object(sys, "platform", "win32"), patch.object(
                    silent.subprocess, "run", return_value=failure) as run:
                with self.assertRaises(ValueError):
                    silent.run_jsx("test")
                run.assert_called_once()

    def test_no_fallback(self):
        with patch.object(photoshop_verify, "run_jsx", side_effect=ValueError("busy")) as run:
            with self.assertRaisesRegex(ValueError, "busy"):
                render("source", Path("unused.psd"))
            run.assert_called_once_with("source")

    @unittest.skipUnless(sys.platform == "darwin", "macOS only")
    def test_frontmost_guard(self):
        # Substitute the current foreground app and omit all editor commands.
        guard = silent.MAC.split("with timeout")[0].replace(
            "current application's NSRunningApplication's runningApplicationsWithBundleIdentifier:\"com.adobe.Photoshop\"",
            "current application's NSArray's arrayWithObject:(current application's NSWorkspace's sharedWorkspace()'s frontmostApplication())"
        )
        result = subprocess.run(["osascript", "-e", guard], input="test", text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("正在前台", result.stderr)
