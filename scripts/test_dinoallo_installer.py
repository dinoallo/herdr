from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALLER = REPO_ROOT / "distribution" / "install-dinoallo.sh"
REQUIRED_COMMANDS = (
    "awk",
    "cat",
    "chmod",
    "cp",
    "grep",
    "mkdir",
    "mktemp",
    "mv",
    "rm",
)


@unittest.skipUnless(os.name == "posix", "dinoallo installer requires a POSIX host")
class DinoalloInstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory(prefix="dinoallo-installer-test-")
        self.root = Path(self.temp_dir.name)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.install_dir = self.root / "install"
        self.payload = self.root / "payload"
        self.payload.write_bytes(b"fake-herdr-binary\n")
        self.expected_sha256 = hashlib.sha256(self.payload.read_bytes()).hexdigest()

        for command in REQUIRED_COMMANDS:
            path = shutil.which(command)
            if path is None:
                self.fail(f"test host is missing required command: {command}")
            (self.bin_dir / command).symlink_to(path)

        self._write_executable(
            "uname",
            """#!/bin/sh
case "$1" in
  -s) echo "${FAKE_UNAME_S:-Linux}" ;;
  -m) echo "${FAKE_UNAME_M:-x86_64}" ;;
  -o) echo "${FAKE_UNAME_O:-GNU/Linux}" ;;
  *) exit 1 ;;
esac
""",
        )
        self._write_executable(
            "curl",
            """#!/bin/sh
: > "$FAKE_CURL_MARKER"
out=""
url=""
previous=""
for argument in "$@"; do
  if [ "$previous" = "-o" ]; then
    out="$argument"
  fi
  case "$argument" in
    http*) url="$argument" ;;
  esac
  previous="$argument"
done
printf '%s\\n' "$url" >> "$FAKE_CURL_LOG"
case "$url" in
  */SHA256SUMS) cat "$FAKE_SHA256SUMS" > "$out" ;;
  */herdr-linux-*) cp "$FAKE_PAYLOAD" "$out" ;;
  *) exit 22 ;;
esac
""",
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _write_executable(self, name: str, content: str) -> None:
        path = self.bin_dir / name
        path.write_text(content, encoding="utf-8")
        path.chmod(0o755)

    def _select_checksum_tool(self, tool: str) -> None:
        if tool == "sha256sum":
            path = shutil.which("sha256sum")
            if path is None:
                self.fail("test host is missing sha256sum")
            (self.bin_dir / "sha256sum").symlink_to(path)
            return

        if tool == "shasum":
            sha256sum = shutil.which("sha256sum")
            if sha256sum is None:
                self.fail("test host is missing sha256sum for the shasum fixture")
            self._write_executable(
                "shasum",
                f"""#!/bin/sh
[ "$1" = "-a" ] && [ "$2" = "256" ] || exit 2
shift 2
exec {sha256sum} "$@"
""",
            )
            return

        if tool == "openssl":
            path = shutil.which("openssl")
            if path is None:
                self.fail("test host is missing openssl")
            (self.bin_dir / "openssl").symlink_to(path)
            return

        self.fail(f"unknown checksum tool fixture: {tool}")

    def _write_sha256sums(
        self, checksum: str | None, asset: str = "herdr-linux-x86_64"
    ) -> Path:
        path = self.root / "SHA256SUMS"
        if checksum is None:
            path.write_text("", encoding="utf-8")
        else:
            path.write_text(f"{checksum}  {asset}\n", encoding="utf-8")
        return path

    def _run_installer(
        self,
        checksum: str | None,
        tool: str = "sha256sum",
        asset: str = "herdr-linux-x86_64",
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        self._select_checksum_tool(tool)
        sha256sums = self._write_sha256sums(checksum, asset)
        env = {
            **os.environ,
            "PATH": str(self.bin_dir),
            "FAKE_PAYLOAD": str(self.payload),
            "FAKE_SHA256SUMS": str(sha256sums),
            "FAKE_CURL_MARKER": str(self.root / "curl-called"),
            "FAKE_CURL_LOG": str(self.root / "curl.log"),
            "HERDR_INSTALL_DIR": str(self.install_dir),
            **(extra_env or {}),
        }
        return subprocess.run(
            ["/bin/sh", str(INSTALLER)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_valid_download_uses_each_supported_checksum_tool(self) -> None:
        for tool in ("sha256sum", "shasum", "openssl"):
            with self.subTest(tool=tool):
                shutil.rmtree(self.install_dir, ignore_errors=True)
                for name in ("sha256sum", "shasum", "openssl"):
                    (self.bin_dir / name).unlink(missing_ok=True)

                result = self._run_installer(self.expected_sha256.upper(), tool)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    (self.install_dir / "herdr").read_bytes(), self.payload.read_bytes()
                )

    def test_latest_uses_latest_download_url(self) -> None:
        result = self._run_installer(self.expected_sha256)

        self.assertEqual(result.returncode, 0, result.stderr)
        log = (self.root / "curl.log").read_text(encoding="utf-8")
        self.assertIn(
            "https://github.com/dinoallo/herdr/releases/latest/download/SHA256SUMS", log
        )
        self.assertIn(
            "https://github.com/dinoallo/herdr/releases/latest/download/herdr-linux-x86_64",
            log,
        )

    def test_pinned_version_uses_tag_url(self) -> None:
        result = self._run_installer(
            self.expected_sha256, extra_env={"HERDR_VERSION": "dinoallo-v0.9.5.1"}
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        log = (self.root / "curl.log").read_text(encoding="utf-8")
        self.assertIn(
            "https://github.com/dinoallo/herdr/releases/download/dinoallo-v0.9.5.1/SHA256SUMS",
            log,
        )
        self.assertIn(
            "https://github.com/dinoallo/herdr/releases/download/dinoallo-v0.9.5.1/herdr-linux-x86_64",
            log,
        )

    def test_invalid_version_is_rejected_before_download(self) -> None:
        result = self._run_installer(
            self.expected_sha256, extra_env={"HERDR_VERSION": "v0.9.5"}
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HERDR_VERSION", result.stderr)
        self.assertFalse((self.root / "curl-called").exists())

    def test_checksum_mismatch_does_not_replace_existing_binary(self) -> None:
        self.install_dir.mkdir()
        installed = self.install_dir / "herdr"
        installed.write_bytes(b"existing-herdr\n")

        result = self._run_installer("0" * 64)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("checksum did not match", result.stderr)
        self.assertEqual(installed.read_bytes(), b"existing-herdr\n")

    def test_missing_checksum_fails_without_replacing_existing_binary(self) -> None:
        self.install_dir.mkdir()
        installed = self.install_dir / "herdr"
        installed.write_bytes(b"existing-herdr\n")

        result = self._run_installer(None)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("valid checksum", result.stderr)
        self.assertEqual(installed.read_bytes(), b"existing-herdr\n")

    def test_unsupported_os_is_rejected(self) -> None:
        result = self._run_installer(
            self.expected_sha256, extra_env={"FAKE_UNAME_S": "Darwin"}
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported OS", result.stderr)
        self.assertFalse((self.root / "curl-called").exists())

    def test_unsupported_arch_is_rejected(self) -> None:
        result = self._run_installer(
            self.expected_sha256, extra_env={"FAKE_UNAME_M": "armv7l"}
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported architecture", result.stderr)
        self.assertFalse((self.root / "curl-called").exists())

    def test_android_is_rejected_before_download(self) -> None:
        result = self._run_installer(
            self.expected_sha256, extra_env={"FAKE_UNAME_O": "Android"}
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Android/Termux", result.stderr)
        self.assertFalse((self.root / "curl-called").exists())

    def test_aarch64_asset_is_selected(self) -> None:
        result = self._run_installer(
            self.expected_sha256,
            asset="herdr-linux-aarch64",
            extra_env={"FAKE_UNAME_M": "aarch64"},
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        log = (self.root / "curl.log").read_text(encoding="utf-8")
        self.assertIn("herdr-linux-aarch64", log)


if __name__ == "__main__":
    unittest.main()
