"""No live user settings or agent processes are needed for these tests."""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "source/bin"))
import ai_privacy as privacy  # noqa: E402


class PrivacyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.source = self.home / privacy.LIST
        self.codex = self.home / ".codex/config.toml"
        self.claude = self.home / ".claude/settings.json"
        self.folder = self.home / "Synthetic Folder"
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        self.env.pop("CODEX_HOME", None)
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        self.cli("init")
        self.source.write_text(str(self.folder) + "\n", encoding="utf-8")

    def cli(self, *args, status=0):
        proc = subprocess.run(
            [sys.executable, "-I", privacy.__file__, *args],
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )
        output = proc.stdout + proc.stderr
        self.assertNotIn("Synthetic", output)
        self.assertNotIn(str(self.home), output)
        self.assertNotIn("Traceback", output)
        self.assertEqual(proc.returncode, status, output)
        return output

    def test_init_check_apply_repeat(self):
        self.cli("init")
        self.assertEqual(self.source.read_text().strip(), str(self.folder))
        self.cli("check", status=1)
        self.assertFalse(self.codex.parent.exists())
        self.assertFalse(self.claude.parent.exists())
        self.cli("apply")
        files = (self.source, self.codex, self.claude)
        before = [p.read_bytes() for p in files]
        if os.name != "nt":
            for path in files:
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.cli("apply")
        self.cli("check")
        self.assertEqual([p.read_bytes() for p in files], before)
        self.assertFalse(self.folder.exists())
        self.assertEqual(len(list(self.claude.parent.iterdir())), 1)

    def test_preserve_settings_and_add_only(self):
        self.codex.parent.mkdir()
        self.claude.parent.mkdir()
        original = "# keep this comment\n[features]\nfoo = true\n"
        self.codex.write_text(original)
        self.claude.write_text('{"theme":"dark","permissions":{"deny":["Read(./x)"]}}')
        self.cli("apply")
        self.source.write_text(str(self.home / "Other") + "\n")
        self.cli("check", status=1)
        self.cli("apply")
        text = self.codex.read_text()
        self.assertTrue(text.endswith(original))
        config = tomllib.loads(text)
        self.assertEqual(config["default_permissions"], privacy.PROFILE)
        fs = config["permissions"][privacy.PROFILE]["filesystem"]
        self.assertEqual(fs[":root"], "deny")
        self.assertEqual(fs[":minimal"], "read")
        settings = json.loads(self.claude.read_text())
        self.assertEqual(settings["theme"], "dark")
        rules = settings["permissions"]["deny"]
        self.assertIn("Read(./x)", rules)
        self.assertEqual(len(rules), len(set(rules)))
        for folder in (self.folder, self.home / "Other", self.source.parent):
            self.assertEqual(fs[str(folder)], "deny")
            pattern = "~/" + folder.name
            self.assertIn(f"Read({pattern}/**)", rules)
            self.assertIn(f"Edit({pattern})", rules)
        self.assertNotIn(str(self.home), str(rules))

    def test_native_and_posix_rules(self):
        self.assertEqual(
            privacy.folder(r"D:\Example Files", True), (r"D:\Example Files", "//d/Example Files")
        )
        self.assertEqual(privacy.folder("/opt/示例", False), ("/opt/示例", "//opt/示例"))
        windows = r"D:\Example Files"
        parsed = tomllib.loads(privacy.codex("", [windows]))
        self.assertEqual(parsed["permissions"][privacy.PROFILE]["filesystem"][windows], "deny")
        for raw, win in [
            ("relative", False),
            ("/", False),
            ("/x/../y", False),
            ("//host/share/a", False),
            ("/a/**", False),
            ("/a/line\nbreak", False),
            ("/a/(pattern)", False),
            ("D:/", True),
            ("D:relative", True),
            (r"\\host\share\folder", True),
            ("D:/end.", True),
            ("X:/a:b", True),
            ("C:/a/[b]", True),
        ]:
            with self.subTest(path=raw), self.assertRaises(privacy.Refused):
                privacy.folder(raw, win)

    def test_bad_list_is_silent_and_writes_nothing(self):
        for entry in ("# empty\n", "Synthetic*", str(self.home / "Synthetic[0]")):
            self.source.write_text(entry)
            self.cli("apply", status=2)
            self.assertFalse(self.codex.exists())
            self.assertFalse(self.claude.exists())

    def test_preflight_rejects_conflicts_before_writing(self):
        self.claude.parent.mkdir()
        for bad in ('{"Synthetic":', '{"a":1,"a":2}', '{"permissions":{"deny":false}}'):
            self.claude.write_text(bad)
            self.cli("apply", status=2)
            self.assertFalse(self.codex.exists())
            self.assertEqual(self.claude.read_text(), bad)
        self.claude.unlink()
        self.codex.parent.mkdir()
        for bad in (
            'sandbox_mode = "read-only"',
            '[profiles.old]\nsandbox_mode = "workspace-write"',
            '[windows]\nsandbox = "unelevated"',
            'default_permissions = ":read-only"',
            'model = "Synthetic',
        ):
            self.codex.write_text(bad)
            self.cli("apply", status=2)
            self.assertFalse(self.claude.exists())
            self.assertEqual(self.codex.read_text(), bad)

    def test_custom_location_and_single_tool(self):
        self.env["CODEX_HOME"] = str(self.folder)
        self.cli("apply", status=2)
        self.cli("apply", "--tool", "claude")
        self.assertTrue(self.claude.exists())
        self.assertFalse(self.codex.exists())
        self.assertFalse(self.folder.exists())

    def test_git_and_hardlinks(self):
        self.codex.parent.mkdir()
        (self.codex.parent / ".git").mkdir()
        self.cli("apply", status=2)
        (self.codex.parent / ".git").rmdir()
        os.link(self.source, self.codex)
        self.cli("apply", status=2)
        self.assertFalse(self.claude.exists())

    def test_stow_link(self):
        self.folder.mkdir()
        try:
            self.claude.parent.symlink_to(self.folder, target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        self.cli("apply", status=2)
        self.assertFalse(self.codex.exists())
        self.assertFalse(list(self.folder.iterdir()))

    def test_changed_target_is_preserved(self):
        with self.assertRaises(privacy.Refused):
            privacy.install(self.source, b"old", b"replacement")
        self.assertEqual(self.source.read_text().strip(), str(self.folder))

    def test_stale_or_overridden_profile_is_rejected(self):
        for bad in (
            '[profiles.custom]\ndefault_permissions = ":read-only"',
            '[profiles.custom.windows]\nsandbox = "unelevated"',
            'permissions.mycelio-private.extends = ":workspace"\n'
            'permissions.mycelio-private.filesystem."/example" = "read"',
        ):
            with self.subTest(config=bad), self.assertRaises(privacy.Refused):
                privacy.codex(bad, ["/example"])

    def test_linked_list_cannot_be_initialized(self):
        self.source.unlink()
        try:
            self.source.symlink_to(self.folder)
        except OSError:
            self.skipTest("Symlinks unavailable")
        self.cli("init", status=2)
        self.assertFalse(self.folder.exists())

    def test_sandbox_only_maps_approved_input(self):
        root = ElementTree.parse(ROOT / "source/windows/sandbox/ai-workspace.wsb")
        folders = root.findall(".//MappedFolder")
        self.assertEqual(len(folders), 1)
        self.assertEqual(folders[0].findtext("HostFolder"), r"%USERPROFILE%\AI-Workspace")
        self.assertEqual(folders[0].findtext("ReadOnly"), "true")
        self.assertIsNone(root.find("LogonCommand"))
        for tag in ("ClipboardRedirection", "AudioInput", "VideoInput", "PrinterRedirection"):
            self.assertEqual(root.findtext(tag), "Disable")


if __name__ == "__main__":
    unittest.main()
