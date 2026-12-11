"""Validate build-stage ownership, ordering, and repository scoping."""

import json
import re
import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = ROOT / "build_files"
BUILD = BUILD_DIR / "build.sh"
CONTAINERFILE = ROOT / "Containerfile"
UPSTREAM_SYNC = ROOT / ".github" / "upstream-sync.json"
UPSTREAM_SYNC_WORKFLOW = ROOT / ".github" / "workflows" / "upstream-sync.yml"

SOURCE_ORDER = [
    "lib/common.sh",
    "lib/repositories.sh",
    "lib/copr.sh",
    "stages/01-repositories.sh",
    "stages/02-fedora-packages.sh",
    "stages/03-dx-packages.sh",
    "stages/04-third-party-packages.sh",
    "stages/05-copr-packages.sh",
    "stages/06-cockpit.sh",
    "stages/07-refind-gui.sh",
    "stages/08-services.sh",
]

BASE_PACKAGES = [
    "beep",
    "btfs",
    "bsdtar",
    "google-authenticator",
    "kvantum",
    "rEFInd",
    "rEFInd-tools",
]


def read(relative):
    return (BUILD_DIR / relative).read_text()


def bash_array(text, name):
    match = re.search(rf"^{name}=\((.*?)\)", text, re.M | re.S)
    if match is None:
        raise AssertionError(f"{name} is missing")
    return re.findall(r"[A-Za-z0-9_.+-]+", match.group(1))


class BuildLayoutTest(unittest.TestCase):
    def test_deferred_boot_services(self):
        services = read("stages/08-services.sh")
        self.assertLess(
            services.index("systemctl disable docker.service\n"),
            services.index("systemctl enable docker.socket docker-delayed.timer\n"),
        )
        self.assertNotIn("systemctl mask docker.service", services)
        units = ROOT / "system_files/usr/lib/systemd/system"
        for timer, unit in (
            ("docker-delayed.timer", "docker.service"),
            ("beacon-healthchecks-lifecycle.timer", "beacon-healthchecks-lifecycle.service"),
        ):
            config = (units / timer).read_text()
            self.assertIn("OnBootSec=30s\n", config)
            self.assertIn("AccuracySec=1s\n", config)
            self.assertIn(f"Unit={unit}\n", config)
            self.assertIn("WantedBy=timers.target\n", config)
        self.assertNotIn("enable beacon-healthchecks-lifecycle.timer", services)

    def test_build_sh_runs_stages_in_order(self):
        operations = re.findall(
            r'^(?:source|bash) "\$\{BUILD_ROOT\}/([^"]+)"',
            BUILD.read_text(),
            re.M,
        )
        self.assertEqual(operations, SOURCE_ORDER)
        executable = "\n".join(
            line
            for line in BUILD.read_text().splitlines()
            if line.strip() and not line.strip().startswith("#")
        )
        self.assertNotIn("/ctx/stages", executable)
        self.assertIn('bash "${BUILD_ROOT}/stages/03-dx-packages.sh"', executable)
        self.assertEqual(len(re.findall(r"^bash ", executable, re.M)), 1)
        self.assertIn("/ctx/build.sh", CONTAINERFILE.read_text())
        self.assertNotIn("/ctx/stages", CONTAINERFILE.read_text())

    def test_dx_package_stage_is_in_upstream_sync(self):
        config = json.loads(UPSTREAM_SYNC.read_text())
        entries = [
            entry
            for entry in config["files"]
            if entry["local"] == "build_files/stages/03-dx-packages.sh"
        ]
        self.assertEqual(len(entries), 1)
        self.assertEqual(
            entries[0]["upstream"],
            "build_files/bazzite-dx/01-install-packages.sh",
        )
        self.assertRegex(entries[0]["base_sha"], r"^[a-f0-9]{40}$")
        self.assertIn(
            "git add -A .github/upstream-sync.json system_files "
            "build_files/stages/03-dx-packages.sh",
            UPSTREAM_SYNC_WORKFLOW.read_text(),
        )

    def test_renovate_pins_stay_adjacent_in_build_sh(self):
        text = BUILD.read_text()
        self.assertRegex(
            text,
            r"# renovate: datasource=github-release-attachments depName=jlobue10/rEFInd_GUI\n"
            r'REFIND_GUI_VERSION="v[0-9]+\.[0-9]+\.[0-9]+"\n'
            r'REFIND_GUI_SHA256="[a-f0-9]{64}"',
        )
        self.assertRegex(
            text,
            r"# Updated on Renovate PRs by refind-checksums.yml before dispatching the image build.\n"
            r'REFIND_GUI_SOURCE_SHA256="[a-f0-9]{64}"',
        )
        for dep, version in [
            ("zany130/cockpit-probe", "COCKPIT_HARDWARE_PROBE_VERSION"),
            ("zany130/cockpit-diagnostics", "COCKPIT_DIAGNOSTICS_VERSION"),
            ("NGxID18/Cockpit-BtrfsManager", "COCKPIT_BTRFS_MANAGER_VERSION"),
            ("realmcuser/cockpit-nspawn", "COCKPIT_NSPAWN_VERSION"),
        ]:
            self.assertRegex(
                text,
                rf"# renovate: datasource=github-releases depName={re.escape(dep)}[^\n]*\n"
                rf'{version}="[^"]+"',
            )
        for name in [
            "REFIND_GUI_VERSION",
            "REFIND_GUI_SHA256",
            "REFIND_GUI_SOURCE_SHA256",
            "COCKPIT_HARDWARE_PROBE_VERSION",
            "COCKPIT_NSPAWN_VERSION",
        ]:
            self.assertEqual(len(re.findall(rf"^{name}=", text, re.M)), 1)

    def test_package_groups_and_transaction_scopes(self):
        self.assertEqual(bash_array(read("stages/02-fedora-packages.sh"), "fedora_packages"), BASE_PACKAGES)
        dx = read("stages/03-dx-packages.sh")
        dx_package_lines = {
            line.strip().rstrip("\\").strip() for line in dx.splitlines()
        }
        for package in (
            "android-tools",
            "bcc",
            "bpftop",
            "bpftrace",
            "ccache",
            "flatpak-builder",
            "git-subtree",
            "google-noto-sans-fonts",
            "nicstat",
            "numactl",
            "podman-machine",
            "podman-tui",
            "python3-ramalama",
            "restic",
            "rclone",
            "sysprof",
            "tiptop",
            "usbmuxd",
            "waypipe",
            "zsh",
            "qemu",
            "libvirt",
            "qemu-kvm",
            "virt-manager",
            "edk2-ovmf",
            "guestfs-tools",
            "containerd.io",
            "docker-buildx-plugin",
            "docker-ce",
            "docker-ce-cli",
            "docker-compose-plugin",
        ):
            self.assertIn(package, dx_package_lines)
        self.assertIn("dnf5 remove -y mesa-libOpenCL", dx)
        self.assertIn("dnf5 --setopt=install_weak_deps=False install -y", dx)
        self.assertIn(
            'dnf5 install --enable-repo="copr:copr.fedorainfracloud.org:ublue-os:packages" -y',
            dx,
        )
        self.assertNotIn('dnf5 install --enable-repo="vscode-yum" -y code', dx)
        self.assertIn('dnf5 install --enable-repo="docker-ce-stable" -y', dx)
        self.assertNotIn("dnf5 config-manager addrepo --from-repofile=\"https://download.docker.com/", dx)
        self.assertLess(dx.index("dnf5 install -y"), dx.index("dnf5 remove -y"))
        self.assertLess(dx.index("dnf5 remove -y"), dx.index("install_weak_deps=False"))
        self.assertNotIn("cockpit-machines", dx)
        third = read("stages/04-third-party-packages.sh")
        self.assertNotIn("docker-ce", third)
        self.assertIn(
            'dnf5 --refresh "${rpmfusion_repo_args[@]}" install -y \\\n'
            "    dolphin-megasync \\\n"
            "    megasync",
            third,
        )
        cockpit = read("stages/06-cockpit.sh")
        self.assertIn("dnf5 install -y cockpit-machines cockpit-ostree\n", cockpit)
        self.assertLess(
            cockpit.index("dnf5 install -y cockpit-machines cockpit-ostree"),
            cockpit.index('dnf5 --refresh --enable-repo="${fortyfive_repo_id}"'),
        )
        self.assertIn(
            'dnf5 --refresh --enable-repo="${fortyfive_repo_id}" \\\n'
            '    --setopt="${fortyfive_repo_id}.includepkgs=cockpit-file-sharing,cockpit-benchmark" install -y \\\n'
            "    cockpit-file-sharing \\\n"
            "    cockpit-benchmark",
            cockpit,
        )
        services = read("stages/08-services.sh")
        self.assertIn("systemctl disable cockpit.service\n", services)
        self.assertIn("systemctl unmask cockpit.socket\n", services)
        self.assertIn("systemctl enable cockpit.socket\n", services)
        machines = cockpit.split("dnf5 install -y cockpit-machines cockpit-ostree", 1)[0]
        self.assertNotIn("--enable-repo", machines)
        services = read("stages/08-services.sh")
        self.assertIn(
            "dnf5 remove -y \\\n    kate \\\n    kwrite \\\n    kfind\n",
            services,
        )
        self.assertIn("systemctl enable beep-startup.service\n", services)
        self.assertIn("ublue-os/bazzite-multilib", read("lib/copr.sh"))

    def test_repository_safeguards_stay_in_order(self):
        repos = read("stages/01-repositories.sh")
        self.assertLess(
            repos.index("dnf5 versionlock add 'qt6-*' 'plasma-*'"),
            repos.index("configure_terra_repository"),
        )
        self.assertIn('"${terra_repo_id}.enabled=0"', read("lib/repositories.sh"))
        self.assertIn("enabled=0\n", repos)
        self.assertIn("gpgcheck=1\n", repos)
        docker_repo = "enabled=0\ngpgcheck=1\ngpgkey=https://download.docker.com/linux/fedora/gpg\n"
        self.assertIn(docker_repo, repos)
        self.assertLess(
            repos.index('dnf5 config-manager setopt "${fortyfive_repo_id}.enabled=0"'),
            repos.index("dnf5 --refresh makecache"),
        )
        self.assertLess(repos.index(docker_repo), repos.index("dnf5 --refresh makecache"))
        copr = read("stages/05-copr-packages.sh")
        self.assertIn("copr_install_isolated rok/cdemu", copr)

    def test_stage_03_is_optional_for_later_custom_stages(self):
        names = {path.name for path in (BUILD_DIR / "stages").iterdir()}
        self.assertEqual(
            names,
            {
                "01-repositories.sh",
                "02-fedora-packages.sh",
                "03-dx-packages.sh",
                "04-third-party-packages.sh",
                "05-copr-packages.sh",
                "06-cockpit.sh",
                "07-refind-gui.sh",
                "08-services.sh",
            },
        )
        dx = read("stages/03-dx-packages.sh")
        self.assertIsNone(re.search(r"^[A-Za-z_][A-Za-z0-9_]*\(\)", dx, re.M))
        self.assertIn('bash "${BUILD_ROOT}/stages/03-dx-packages.sh"', BUILD.read_text())
        later = "\n".join(
            read(name)
            for name in SOURCE_ORDER
            if name.startswith("stages/") and name.split("/")[1] > "03-dx-packages.sh"
        )
        self.assertNotIn("${docker_packages[@]}", later)
        self.assertNotIn("${dx_", later)
        services = read("stages/08-services.sh")
        self.assertIn("docker.socket          requires docker-ce from Stage 03", services)
        self.assertIn("virt*.socket           requires libvirt from Stage 03", services)
        cockpit = read("stages/06-cockpit.sh")
        self.assertNotIn("${dx_", cockpit)

    def test_scripts_pass_bash_and_shellcheck(self):
        scripts = sorted(BUILD_DIR.rglob("*.sh"))
        self.assertGreaterEqual(len(scripts), len(SOURCE_ORDER) + 1)
        from shutil import which

        for script in scripts:
            syntax = subprocess.run(
                ["bash", "-n", str(script)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(syntax.returncode, 0, syntax.stderr)
        if which("shellcheck") is None:
            return
        for script in scripts:
            checked = subprocess.run(
                ["shellcheck", str(script)],
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        followed = subprocess.run(
            ["shellcheck", "-x", str(BUILD)],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(followed.returncode, 0, followed.stdout + followed.stderr)


if __name__ == "__main__":
    unittest.main()
