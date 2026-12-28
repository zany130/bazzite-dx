# Plasma Add-on Store (Discover)

This optional, experimental storefront runs Discover with only its KNewStuff
backend in a dedicated rootless Fedora Distrobox named `plasma-store`. The image
ships the setup helper and recipe, not Discover or additional host KDE libraries.
The shared `fedora` development container is not modified.

## Setup and use

Run `ujust setup-plasma-store`, then open **Plasma Add-on Store (Discover)**.
The launcher includes Discover, Plasma, KDE, Add-ons, Addons, Widgets, Themes,
and KNS search keywords. It does not register MIME handlers or replace the
system software store.

The launcher opens Discover in the **Plasma Addons** category. Its search field is
scoped to that category, so a search covers the exposed add-on types together.
Discover's application-focused Home page may be empty with only KNS enabled.

- `ujust sync-plasma-store` synchronizes the dedicated container to the running
  host's exact RPM builds for the compatibility-checked libraries, refreshes the
  helper and launcher, and downloads a matching Installed-page plugin when published.
  `ujust setup-plasma-store update` is a backward-compatible alias. Initial setup
  uses the same synchronization logic.
- `ujust setup-plasma-store uninstall` removes the launcher only. It retains the
  container, helper/configuration files, KNS registries, and all installed add-ons.
- Running setup again restores the launcher. Removing the container or add-ons
  is a separate, explicit operation; setup never resets an existing container.

Setup and update must run as the normal user on the host. Package management
runs as root **inside the dedicated container**, not on the host. An existing
container with the same name is accepted only if its recorded identity matches.
The local prototype's existing identity record is compatible with this helper.
A container created independently must be inspected before explicit enrollment;
it is not silently adopted.

## Integration and limits

User files live under `${XDG_DATA_HOME:-$HOME/.local/share}/plasma-store/`, with
one exported desktop file in the neighboring `applications/` directory. A private
per-launch configuration view uses approved host `.knsrc` definitions while
keeping Qt/KDE libraries and native package structures inside the container.
Native installation writes to the shared user's add-on directories. Matching
KDE package versions are checked before launch; a mismatch stops the launcher
instead of updating host libraries. After a host update or rollback, boot the
intended deployment and run `ujust sync-plasma-store`. Synchronization installs
`fedora-repos-archive` and enables `updates-archive` for its DNF5 transaction,
requests the host's exact epoch/version/release/architecture for each checked
package together, and locks their EVRs in the container's DNF5 versionlock file.
It can therefore upgrade or downgrade these packages. No host packages are
modified, and no package is skipped if an exact build is unavailable. Non-Fedora
host builds or incompatible dependencies may make synchronization fail. The
previous lock file is restored on failure; this does not roll back an RPM
transaction that has already completed. Existing unmanaged versionlock entries
are not overwritten; review them before retrying.

Normal DNF/Topgrade upgrades respect these locks and can update unrelated
packages, subject to dependency constraints. The managed libraries receive
updates only when their host counterparts change and synchronization succeeds;
this may delay security fixes. Until the first successful sync, exclude this
container from general upgrades. Close the store before any external package
transaction; the launch lock only coordinates this helper's actions. Fedora-release
migration is not automated. Live upgrade/downgrade and Topgrade acceptance testing
are still required.

Approved adoption commands and constrained KNS dependency resolution use
`distrobox-host-exec` with argument-preserving forwarding. Arbitrary external
installation/uninstallation commands and AppStream dependencies are rejected.
Discover and its adoption commands use the host's XDG configuration, including a custom
`XDG_CONFIG_HOME`. The container installs Plasma's Qt integration and Kvantum so that
configuration can select the host theme. The host KNS helper's legacy
aurorae-registry migration is guarded against unexpected existing files; a
missing `aurorae.knsregistry` alias is created as a relative symlink to
`window-decorations.knsregistry` and an existing registry is not replaced.
Discover 6.8 looks up `--category` by the category's untranslated name. KNS
backends leave that name empty, so the launcher writes one Discover category
file per exposed `.knsrc` under the private data directory. Those files give
the shared top-level category the untranslated name `Plasma Addons` and keep
each type's existing KNS filter. They do not add install commands.
D-Bus network-status access is scoped to the launcher.
Another Discover instance blocks launch, and an active store blocks setup/update.

This is not a sandbox: shared home, desktop D-Bus, add-ons, and approved host
commands retain normal user access. Privileged/system themes, arbitrary script
installers, and compiled effects are not supported as a general install workflow.
Matching library versions and host category filters do not guarantee that every
widget is compatible with the host's Plasma minor version.

## Validation

Versions used for the checks below: Bazzite with a Fedora 45 `plasma-store`
container, Discover 6.8.4, KNewStuff/KPackage 6.32.0, and Qt 6.11.2.

### Manual Discover GUI

These flows were exercised in the Discover window inside the Distrobox, not
only through KNS or KPackage library calls:

- Launching Discover inside the container.
- Browsing Plasma add-ons.
- Searching across add-on types with the Plasma Addons category selected.
- Recognizing previously installed host plasmoids, including their Remove action.
- Installing and uninstalling icon themes.
- Installing plasmoids.
- Installing a simple global theme (Expose Air Dark).
- Installing a global theme with dependencies (Reactionary 98), including its
  supported components and excluding its SDDM theme.
- Detecting that add-on updates are available.

No installation failure in that pass was traced to the Distrobox integration.
A later GUI update transaction, applying a theme with an adoption command, and
a dependency install on a brand-new home directory were not repeated against
the live desktop in the follow-up. Adoption forwarding and the fresh-profile
aurorae alias are covered by the helper's unit tests. Running either against
the live desktop would change the user's configuration.

### This follow-up

- Cold start without category metadata left the window on Home (`Home — Discover`).
  Discover 6.8.4 accepts `--category`, but it matches the untranslated category
  name, which the KNS backends do not set.
- Cold start with the generated category files and `--category "Plasma Addons"`
  opened that category. KWin reported the caption `Plasma Addons - 1,344 items — Discover`,
  and the search field was scoped to Plasma Addons. A screenshot taken while
  the results view was still showing Discover's loading indicator did not show
  the individual cards; the caption is the application's own count.
- `SearchRequest` with `Filter::Installed` and page `-1` (the request Discover
  6.8.4 sends) returned 0 entries. The same request with page `0` returned the
  copied registry contents: 30 plasmoids and 11 global themes. The user's
  registry files were not modified. See the Installed-page limitation below.
- Repository tests: `python3 -m unittest discover -s tests -p 'test_*.py'`
  (133 tests).

Earlier library checks, separate from the GUI pass, loaded a catalog of about
1,300 add-ons and passed KNS/KPackage install, update, and remove probes. They
also saw two upstream cache/copy limitations: local-file copying corrupted a
large fixture on both host and container, and an HTTP update that reused the
same payload URL reused stale cached bytes. Versioned payload URLs passed.
No global cache or host library workaround is installed. A host-portal app-ID
warning remains for portal-dependent actions.

The helper tests cover forwarding restrictions, host XDG restoration, the
aurorae alias, quoting, launcher arguments, category metadata, ownership,
locking, image recipe placement, and the temporary Installed-page workaround.

## Known limitations

### Installed page

The Installed page can show "Nothing found" while an add-on's own page still
shows Remove. Discover 6.8.4 asks for installed entries on page `-1`.
KNewStuff returns that complete set only on page `0`; every other page,
including `-1`, is empty so `fetchMore` can stop. Update detection uses a
different request and is unaffected. This is
[KDE bug 524210](https://bugs.kde.org/show_bug.cgi?id=524210). The report also
describes the list changing between sessions, which this page value does not
by itself explain.

Until Fedora's Discover packages contain the upstream fix, setup and update
download a precompiled KNS backend for the installed `plasma-discover` NEVRA
from the `kns-backend-524210` GitHub release. The image does not contain that
plugin, and the container does not compile it.

- The packaged `/usr/lib64/qt6/plugins/discover/kns-backend.so` is never
  replaced. Launch bind-mounts the cached plugin for that process when its
  SHA-256 and Discover factory id match the installed package.
- Opening the store does not download or build anything. A container update
  changes the NEVRA, so the previous plugin is ignored until the next setup
  or update finds a matching asset.
- A Discover version with no published asset, including one that already
  contains the upstream fix, uses Fedora's original backend.
- A failed download or an ABI mismatch does the same. The next setup or
  update tries again.
- Another package version can be built with the `Discover KNS backend 524210`
  workflow and added to that same release. User machines pick it up from the
  release manifest; it does not require a new image.

The cache is `discover-installed-page.json` and `discover-page0/kns-backend.so`
under the Plasma Add-on Store data directory. Uninstall leaves both files in
place with the container and add-ons. Discover is not version-checked against
the host because it is not installed there.

### NT Legacy

[NT Legacy](https://store.kde.org/p/2368172) publishes 51 archives, all with
version `0.2.14`. KNewStuff's shared installer keeps the first archive when
every file has the same version and does not ask which file to use. That
archive is `nt-legacy-color-schemes-0.2.14.tar.xz`, a set of `.colors` files,
not a Plasma Look and Feel package. Installing it with the same
`kpackagetool6 --type Plasma/LookAndFeel` path the global-theme definition uses
reports success and creates `plasma/look-and-feel/colors/`, which System
Settings does not list as a global theme. A global-theme archive from the same
entry installs as `com.github.huppiflupp.nt-legacy-desert`. The check used a
temporary data directory. The live `lookandfeel.knsregistry` has no NT Legacy
entry, and the live look-and-feel directory has no leftover `colors` package.

This is the same installer used by Discover and by `knewstuff-dialog6` when
either one calls `Transaction::installLatest`. Discover still has no archive
picker ([KDE bug 450950](https://bugs.kde.org/show_bug.cgi?id=450950)). The
native dialog can list the files before install; that dialog was not run
against the live profile. Nothing in the Distrobox launcher selects the
archive. No download picker and no extra install-script permission is added
for this theme.

### Other compatibility

Privileged and SDDM themes, arbitrary installation scripts, and compiled
effects stay unsupported. Matching library versions do not prove that every
widget matches the host Plasma minor version. Reboot persistence and a freshly
deployed image still need their own checks.
