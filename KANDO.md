# Optional Kando native KWin integration

The image installs a versioned, SHA-256-verified release of the independent
[zany130/kando-kwin-manager](https://github.com/zany130/kando-kwin-manager) at
`/usr/bin/kando-kwin-manager`, with its MIT license. It installs no native KWin effect,
adds no compiler dependencies or container build stages, and enables no Kando services.
Users who do not run setup incur no additional runtime activity.

## Opt in

Run `ujust setup-kando` as your normal desktop user. It delegates to the manager to:

- Install `menu.kando.Kando` from Flathub in user scope only if no installation exists.
- Read exact installed/staged Fedora RPM versions and prepare matching native plugins.
- Add a separate owned Qt environment file that preserves earlier plugin paths.
- Enable the Kando effect and an offline systemd user selector ordered before KWin.
- Add an owned Topgrade drop-in that prepares updates during normal Topgrade runs.

Log out/in so KWin inherits the search path, then restart Kando. Setup does not restart
the compositor. Existing unmanaged plugins/configuration are refused rather than
replaced. Back up a manually installed plugin outside Qt search paths before opting in.
Repeated setup is safe. All binaries, logs and caches are in user-writable storage.

## Daily use and rollback

`ujust update-kando-integration` checks upstream releases and prepares current and
verified staged targets. It reuses valid cached binaries, prefers exact official
assets with verified digest/IID/Qt compatibility, and otherwise builds in rootless
Podman with exact packages, using signed Koji RPMs when Fedora repos have moved on.
Compilation stays pinned to a reviewed upstream source release; newer unsupported
plugin releases are reported and require a manager update.

Nothing builds or downloads during login. The optional selector uses a nonblocking
lock and has a 15-second deadline. KWin wants the unit but does not require success.
A missing compatible entry removes only the managed symlink so Kando can use its
built-in, reduced-feature fallback. Cached older targets remain available on rollback.
Cleanup is explicit, and automatic updates do not overwrite previous artifacts.

Staged detection requires verified rpm-ostree metadata plus a readable deployment RPM
database. It does not infer package versions from mutable image tags. If unavailable,
preparation reports partial failure and the standalone `update --booted-only` or
`update --target-root /trusted/mounted/deployment` commands provide explicit fallbacks.
No root or bootc privilege escalation is attempted.

## Status and removal

`ujust kando-status` reports installed Kando/KWin versions, selected artifact version
and compatibility, loaded-effect and native D-Bus state, cache versions, and automation
configuration. The selected file describes the next compositor start; it cannot prove
which version an already running compositor has mapped into memory.

`ujust remove-kando-integration` disables the effect and unedited owned activation
service, removes owned configuration, and offers to remove plugin caches and owned
build containers/temporary directories. It preserves Kando, menus, Flatpak remotes,
shared Podman images, unrelated settings and edited configuration. Edited files are
reported for manual review. Removal never prunes arbitrary Podman storage.

## Image maintenance

Pins live in `build_files/build.sh`; the existing third-party stage uses the existing
`download_verified` helper. Renovate's attachment datasource updates the adjacent
version and digest together from the release's `.sha256` sidecar. Automatic merge is
disabled for this dependency. The four ujust recipes are single-command wrappers in
the already imported DX recipe file. No upstream Bazzite files or Containerfile stages
are changed.

This replaces the design proposed by PR #319, not that PR's history or status. #319
was already closed without merge when this work began; no action was taken on it.

## Validation and review scope

The standalone manager passed 44 tests and CI on Python 3.11/3.13/3.14 and real Fedora 45 builds for booted
KWin 6.8.3 and staged 6.8.4. New setup/removal behavior is tested with mocked desktop
commands and temporary user directories. The generated systemd unit was statically
verified and the real environment generator preserved an existing Qt plugin path.

All 114 repository tests pass, including image installation into a temporary filesystem, checksum
failure, thin recipe delegation and the version/digest Renovate rule. Shell syntax,
ShellCheck and just formatting pass. Actual Renovate extraction, checksum-sidecar
mapping and version/digest replacement pass for both Kando and existing rEFInd rules. A full Bazzite-DX image build, live Flatpak
setup/removal, session restart, reboot and rollback remain separate live validation
steps; none were performed on the personal desktop for this PR.

Review priorities: no additional dependency layer or runtime daemon before opt-in;
checksum verification before extraction; no rootful plugin builds; owned-file-only
removal; nonblocking offline activation; exact target detection and retained rollback
artifacts. Upstream release assets and the Fedora signing infrastructure remain trust
boundaries. See the manager's SECURITY.md and VALIDATION.md for detailed limitations.
