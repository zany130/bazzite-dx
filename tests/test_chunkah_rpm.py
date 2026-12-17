"""Chunkah's RPM v6 shim changes only the size fields of rpm-qa's query."""

import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SHIM = ROOT / ".github/scripts/chunkah-rpm"
QUERY = (
    r"@@PKG@@\t%{NAME}\t%{VERSION}\t%{RELEASE}\t%{EPOCH}\t%{ARCH}"
    r"\t%{LICENSE}\t%{SIZE}\t%{BUILDTIME}\t%{INSTALLTIME}"
    r"\t%{SOURCERPM}\t%{FILEDIGESTALGO}\n"
    r"[@@FILE@@\t%{FILENAMES}\t%{FILESIZES}\t%{FILEMODES}\t%{FILEMTIMES}"
    r"\t%{FILEDIGESTS}\t%{FILEFLAGS}"
    r"\t%{FILEUSERNAME}\t%{FILEGROUPNAME}\t%{FILELINKTOS}\n]"
    r"[@@CL@@\t%{CHANGELOGTIME}\n]"
)


class ChunkahRpmTest(unittest.TestCase):
    def run_shim(self, *args, status=0):
        # Intercept exec to test the exact argv without requiring a host RPM.
        result = subprocess.run(
            [
                "bash",
                "-c",
                f'exec() {{ printf "%s\\0" "$@"; return {status}; }}; '
                'source "$0" "$@"',
                str(SHIM),
                *args,
            ],
            capture_output=True,
            check=False,
        )
        return result.returncode, result.stdout.decode().split("\0")[:-1]

    def test_chunkah_query_uses_64_bit_size_extensions(self):
        args = (
            "--root", "/proc/self/fd/12", "--dbpath", "/usr/lib/sysimage/rpm",
            "-qa", "--queryformat", QUERY,
        )
        status, argv = self.run_shim(*args)
        self.assertEqual(status, 0)
        expected_query = QUERY.replace("%{SIZE}", "%{LONGSIZE}").replace(
            "%{FILESIZES}", "%{LONGFILESIZES}"
        )
        self.assertEqual(argv, ["/usr/bin/rpm", *args[:-1], expected_query])

    def test_other_rpm_queries_are_unchanged(self):
        args = ("-qa", "--queryformat", r"%{NAME}\t%{SIZE}\n")
        self.assertEqual(self.run_shim(*args), (0, ["/usr/bin/rpm", *args]))
        self.assertEqual(self.run_shim("--version"), (0, ["/usr/bin/rpm", "--version"]))

    def test_real_rpm_failure_propagates(self):
        status, _ = self.run_shim("-qa", "--queryformat", QUERY, status=7)
        self.assertEqual(status, 7)

    def test_shim_is_confined_to_pinned_chunkah_container(self):
        justfile = (ROOT / "Justfile").read_text()
        recipe = justfile.split("\nrechunk $target_image=", 1)[1].split("\n# ", 1)[0]
        self.assertIn(".github/scripts/chunkah-rpm:/usr/local/bin/rpm:ro,Z", recipe)
        self.assertIn("--env PATH=/usr/local/bin:", recipe)
        self.assertIn("quay.io/coreos/chunkah:v0.7.1", recipe)
        self.assertNotIn("rpm -e", recipe)


if __name__ == "__main__":
    unittest.main()
