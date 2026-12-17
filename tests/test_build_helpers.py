"""Test build helpers for verified downloads, RPM metadata, and versions."""

import hashlib
import os
import stat
import subprocess
import textwrap
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "build_files" / "lib" / "common.sh"


class BuildHelpersTest(unittest.TestCase):
    def test_prepare_rpm_database_for_chunkah_marks_files_before_erasing_entry(self):
        with tempfile_dir() as root:
            bindir = root / "bin"
            bindir.mkdir()
            package_file = root / "package-file"
            package_file.write_text("package content")
            package_dir = root / "package-dir"
            package_dir.mkdir()
            package_link = root / "package-link"
            package_link.symlink_to(package_file)
            log_path = root / "commands.log"

            rpm = bindir / "rpm"
            rpm.write_text(
                textwrap.dedent(
                    """\
                    #!/bin/bash
                    set -euo pipefail
                    case "$1" in
                        -qa) printf '%s\\n' "${RPM_MOCK_PACKAGES:?}" ;;
                        -ql)
                            case "$2" in
                                cockpit-btrfs-manager-1.0.1-1.x86_64)
                                    printf '%s\\n' "${RPM_MOCK_FILES:?}"
                                    ;;
                                cockpit-btrfs-manager-1.0.1-1.i686)
                                    printf '%s\\n' "${RPM_MOCK_FILE_I686:?}"
                                    ;;
                                *) exit 2 ;;
                            esac
                            ;;
                        -e) printf 'rpm %s\\n' "$*" >> "${COMMAND_LOG:?}" ;;
                        *) exit 2 ;;
                    esac
                    """
                )
            )
            setfattr = bindir / "setfattr"
            setfattr.write_text(
                "#!/bin/bash\nprintf 'setfattr %s\\n' \"$*\" >> \"${COMMAND_LOG:?}\"\n"
            )
            for command in (rpm, setfattr):
                command.chmod(command.stat().st_mode | stat.S_IEXEC)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
                    "COMMAND_LOG": str(log_path),
                    "RPM_MOCK_PACKAGES": (
                        "cockpit-btrfs-manager-1.0.1-1.x86_64\t6\t(none)\n"
                        "cockpit-btrfs-manager-1.0.1-1.i686\t6\t(none)\n"
                        "fedora-package-1-1.x86_64\t6\t1024\n"
                        "legacy-package-1-1.x86_64\t4\t(none)"
                    ),
                    "RPM_MOCK_FILES": "\n".join(
                        (str(package_file), str(package_dir), str(package_link))
                    ),
                    "RPM_MOCK_FILE_I686": str(root / "package-file-i686"),
                }
            )
            package_file_i686 = root / "package-file-i686"
            package_file_i686.write_text("i686 package content")
            script = (
                f'set -euo pipefail\nsource "{COMMON}"\n'
                "prepare_rpm_database_for_chunkah\n"
            )
            result = subprocess.run(
                ["bash", "-c", script],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(
                "Preparing RPM v6 package cockpit-btrfs-manager-1.0.1-1.x86_64",
                result.stdout,
            )
            self.assertEqual(
                log_path.read_text().splitlines(),
                [
                    "setfattr -n user.component -v "
                    f"rpm/cockpit-btrfs-manager-1.0.1-1.x86_64 {package_file}",
                    "rpm -e --justdb --nodeps cockpit-btrfs-manager-1.0.1-1.x86_64",
                    "setfattr -n user.component -v "
                    f"rpm/cockpit-btrfs-manager-1.0.1-1.i686 {package_file_i686}",
                    "rpm -e --justdb --nodeps cockpit-btrfs-manager-1.0.1-1.i686",
                ],
            )

    def test_prepare_rpm_database_for_chunkah_fails_if_marking_files_fails(self):
        with tempfile_dir() as root:
            bindir = root / "bin"
            bindir.mkdir()
            package_file = root / "package-file"
            package_file.write_text("package content")
            log_path = root / "commands.log"
            rpm = bindir / "rpm"
            rpm.write_text(
                textwrap.dedent(
                    """\
                    #!/bin/bash
                    case "$1" in
                        -qa) printf 'cockpit-btrfs-manager-1.0.1-1.x86_64\\t6\\t(none)\\n' ;;
                        -ql) printf '%s\\n' "${RPM_MOCK_FILE:?}" ;;
                        -e) printf 'rpm %s\\n' "$*" >> "${COMMAND_LOG:?}" ;;
                        *) exit 2 ;;
                    esac
                    """
                )
            )
            setfattr = bindir / "setfattr"
            setfattr.write_text("#!/bin/bash\nexit 1\n")
            for command in (rpm, setfattr):
                command.chmod(command.stat().st_mode | stat.S_IEXEC)
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
                    "COMMAND_LOG": str(log_path),
                    "RPM_MOCK_FILE": str(package_file),
                }
            )
            script = (
                f'set -euo pipefail\nsource "{COMMON}"\n'
                "prepare_rpm_database_for_chunkah\n"
            )

            result = subprocess.run(
                ["bash", "-c", script],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(log_path.exists())

    def test_prepare_rpm_database_for_chunkah_rescans_after_installing_attr(self):
        with tempfile_dir() as root:
            bindir = root / "bin"
            bindir.mkdir()
            package_file = root / "package-file"
            package_file.write_text("package content")
            attr_file = root / "attr-file"
            attr_file.write_text("attr content")
            log_path = root / "commands.log"

            rpm = bindir / "rpm"
            rpm.write_text(
                textwrap.dedent(
                    """\
                    #!/bin/bash
                    set -euo pipefail
                    case "$1" in
                        -qa)
                            if command -v setfattr >/dev/null 2>&1; then
                                printf 'cockpit-btrfs-manager-1.0.1-1.x86_64\\t6\\t(none)\\nattr-2.5.2-5.fc45.x86_64\\t6\\t(none)\\n'
                            else
                                printf 'cockpit-btrfs-manager-1.0.1-1.x86_64\\t6\\t(none)\\n'
                            fi
                            ;;
                        -ql)
                            case "$2" in
                                cockpit-btrfs-manager-1.0.1-1.x86_64)
                                    printf '%s\\n' "${PACKAGE_FILE:?}"
                                    ;;
                                attr-2.5.2-5.fc45.x86_64)
                                    printf '%s\\n' "${ATTR_FILE:?}"
                                    ;;
                                *) exit 2 ;;
                            esac
                            ;;
                        -e) printf 'rpm %s\\n' "$*" >> "${COMMAND_LOG:?}" ;;
                        *) exit 2 ;;
                    esac
                    """
                )
            )
            dnf5 = bindir / "dnf5"
            dnf5.write_text(
                textwrap.dedent(
                    """\
                    #!/bin/bash
                    set -euo pipefail
                    printf 'dnf5 %s\\n' "$*" >> "${COMMAND_LOG:?}"
                    printf '%s\\n' \
                        '#!/bin/bash' \
                        'printf "setfattr %s\\\\n" "$*" >> "${COMMAND_LOG:?}"' \
                        > "${BIN_DIR:?}/setfattr"
                    chmod +x "${BIN_DIR}/setfattr"
                    """
                )
            )
            for command in (rpm, dnf5):
                command.chmod(command.stat().st_mode | stat.S_IEXEC)

            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
                    "BIN_DIR": str(bindir),
                    "COMMAND_LOG": str(log_path),
                    "PACKAGE_FILE": str(package_file),
                    "ATTR_FILE": str(attr_file),
                }
            )
            script = (
                f'set -euo pipefail\nsource "{COMMON}"\n'
                "prepare_rpm_database_for_chunkah\n"
            )
            result = subprocess.run(
                ["bash", "-c", script],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                log_path.read_text().splitlines(),
                [
                    "dnf5 install -y attr",
                    "setfattr -n user.component -v "
                    f"rpm/cockpit-btrfs-manager-1.0.1-1.x86_64 {package_file}",
                    "rpm -e --justdb --nodeps cockpit-btrfs-manager-1.0.1-1.x86_64",
                    "setfattr -n user.component -v "
                    f"rpm/attr-2.5.2-5.fc45.x86_64 {attr_file}",
                    "rpm -e --justdb --nodeps attr-2.5.2-5.fc45.x86_64",
                ],
            )

    def test_loose_rpm_version_pads_two_component_tags(self):
        script = f'source "{COMMON}"\nloose_rpm_version "$1"\n'
        for version, expected in {
            "v1.0": "1.0.0",
            "V1.0": "1.0.0",
            "1.2": "1.2.0",
            "v1.2.3": "1.2.3",
            "v1.0.0-78": "1.0.0-78",
        }.items():
            result = subprocess.run(
                ["bash", "-c", script, "bash", version],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, expected + "\n", version)

    def test_download_verified_retries_and_checks_two_space_sha256(self):
        payload = b"pinned-bytes"
        digest = hashlib.sha256(payload).hexdigest()
        with tempfile_dir() as root:
            bindir = root / "bin"
            bindir.mkdir()
            log_path = root / "curl.log"
            mock = bindir / "curl"
            mock.write_text(
                textwrap.dedent(
                    """\
                    #!/bin/bash
                    set -euo pipefail
                    printf '%s\\n' "$*" >> "${CURL_MOCK_LOG:?}"
                    [[ "$1" == "--fail-with-body" && "$2" == "--retry" && "$3" == "3" && "$4" == "-Lo" ]]
                    printf 'pinned-bytes' > "$5"
                    """
                )
            )
            mock.chmod(mock.stat().st_mode | stat.S_IEXEC)
            dest = root / "payload"
            env = os.environ.copy()
            env.update(
                {
                    "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
                    "CURL_MOCK_LOG": str(log_path),
                }
            )
            script = f'set -euo pipefail\nsource "{COMMON}"\ndownload_verified "$1" "$2" "$3"\n'
            result = subprocess.run(
                ["bash", "-c", script, "bash", "https://example.test/file", str(dest), digest],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(": OK", result.stdout)
            self.assertEqual(
                log_path.read_text().strip(),
                f"--fail-with-body --retry 3 -Lo {dest} https://example.test/file",
            )
            self.assertEqual(dest.read_bytes(), payload)

    def test_install_pinned_rpm_verifies_before_install_and_removes_the_file(self):
        payload = b"rpm-bytes"
        digest = hashlib.sha256(payload).hexdigest()
        rpm_name = "bazzite-dx-pinned-test.rpm"
        destination = Path("/tmp") / rpm_name
        destination.unlink(missing_ok=True)
        try:
            with tempfile_dir() as root:
                bindir = root / "bin"
                bindir.mkdir()
                log_path = root / "commands.log"
                curl = bindir / "curl"
                curl.write_text(
                    textwrap.dedent(
                        """\
                        #!/bin/bash
                        set -euo pipefail
                        printf 'curl %s\\n' "$*" >> "${COMMAND_LOG:?}"
                        printf 'rpm-bytes' > "$5"
                        """
                    )
                )
                dnf = bindir / "dnf5"
                dnf.write_text(
                    textwrap.dedent(
                        """\
                        #!/bin/bash
                        set -euo pipefail
                        printf 'dnf5 %s\\n' "$*" >> "${COMMAND_LOG:?}"
                        """
                    )
                )
                for command in (curl, dnf):
                    command.chmod(command.stat().st_mode | stat.S_IEXEC)
                env = os.environ.copy()
                env.update(
                    {
                        "PATH": f"{bindir}{os.pathsep}{env.get('PATH', '')}",
                        "COMMAND_LOG": str(log_path),
                    }
                )
                script = (
                    f'set -euo pipefail\nsource "{COMMON}"\n'
                    'install_pinned_rpm "$1" "$2" "$3"\n'
                )
                result = subprocess.run(
                    [
                        "bash",
                        "-c",
                        script,
                        "bash",
                        digest,
                        rpm_name,
                        "https://example.test/pinned.rpm",
                    ],
                    env=env,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                log = log_path.read_text().splitlines()
                self.assertEqual(
                    log,
                    [
                        f"curl --fail-with-body --retry 3 -Lo {destination} https://example.test/pinned.rpm",
                        f"dnf5 install -y {destination}",
                    ],
                )
                self.assertFalse(destination.exists())
        finally:
            destination.unlink(missing_ok=True)

    def test_download_verified_rejects_a_different_checksum(self):
        with tempfile_dir() as root:
            bindir = root / "bin"
            bindir.mkdir()
            mock = bindir / "curl"
            mock.write_text("#!/bin/bash\nprintf 'other' > \"$5\"\n")
            mock.chmod(mock.stat().st_mode | stat.S_IEXEC)
            dest = root / "payload"
            env = os.environ.copy()
            env["PATH"] = f"{bindir}{os.pathsep}{env.get('PATH', '')}"
            script = f'set -euo pipefail\nsource "{COMMON}"\ndownload_verified "$1" "$2" "$3"\n'
            result = subprocess.run(
                ["bash", "-c", script, "bash", "https://example.test/file", str(dest), "0" * 64],
                env=env,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("FAILED", result.stdout + result.stderr)


class tempfile_dir:
    def __enter__(self):
        import tempfile

        self._temporary = tempfile.TemporaryDirectory()
        return Path(self._temporary.name)

    def __exit__(self, exc_type, exc, traceback):
        self._temporary.cleanup()


if __name__ == "__main__":
    unittest.main()
