"""Verify that the Kando builder rejects incompatible runtime packages."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "build_files" / "build-kando.sh"


class KandoBuildTest(unittest.TestCase):
    def run_builder(self, installed, missing):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            rpm = path / "rpm"
            rpm.write_text(
                "#!/bin/bash\n"
                'if [[ "$1" == "-qa" ]]; then printf "%s\\n" "$INSTALLED"; '
                'elif [[ "$1" == "-q" && "$2" != "$MISSING" ]]; then exit 0; '
                "else exit 1; fi\n"
            )
            dnf = path / "dnf5"
            dnf.write_text(
                "#!/bin/bash\n"
                'printf "%s\\n" "$@" > "$TMPDIR/dnf-args"\n'
                "exit 0\n"
            )
            curl = path / "curl"
            curl.write_text("#!/bin/bash\necho 'unexpected download' >&2\nexit 1\n")
            for command in (rpm, dnf, curl):
                command.chmod(0o755)
            result = subprocess.run(
                ["bash", str(SCRIPT)],
                env={
                    **os.environ,
                    "PATH": f"{path}:{os.environ['PATH']}",
                    "TMPDIR": directory,
                    "INSTALLED": installed,
                    "MISSING": missing,
                },
                text=True,
                capture_output=True,
                check=False,
            )
            args_file = path / "dnf-args"
            args = args_file.read_text().splitlines() if args_file.exists() else []
            return result, args

    def test_rejects_changed_kwin_or_qt_package(self):
        kwin = "kwin-6.6.4-1.fc44.x86_64"
        qt = "qt6-qtbase-6.9.0-1.fc44.x86_64"
        for missing in (kwin, qt):
            with self.subTest(missing=missing):
                result, _ = self.run_builder(f"{kwin}\n{qt}", missing)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"Runtime package {missing} changed", result.stderr)
                self.assertNotIn("unexpected download", result.stderr)

    def test_rejects_image_without_kwin(self):
        result, _ = self.run_builder("qt6-qtbase-6.9.0-1.fc44.x86_64", "")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("unexpected download", result.stderr)

    def test_build_dependencies_use_glvnd_not_mesa_dri(self):
        result, args = self.run_builder("kwin-6.6.4-1.fc44.x86_64", "")
        self.assertIn("libglvnd-devel", args)
        self.assertNotIn("mesa-libGL-devel", args)
        self.assertIn("unexpected download", result.stderr)


if __name__ == "__main__":
    unittest.main()
