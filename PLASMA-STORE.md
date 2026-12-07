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

The app starts on Installed. Select Plasma Addons in its sidebar to browse.
Discover's application-focused Home page may be empty with only KNS enabled.

- `ujust setup-plasma-store update` updates packages in the dedicated container
  and refreshes the helper and launcher.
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
instead of updating host libraries. A host image upgrade may require a container
update, and Fedora-release migration is not automated.

Approved adoption commands and constrained KNS dependency resolution use
`distrobox-host-exec` with argument-preserving forwarding. Arbitrary external
installation/uninstallation commands and AppStream dependencies are rejected.
Adoption commands use the host's XDG configuration, while Discover remains isolated.
The host KNS helper's legacy aurorae-registry migration is guarded against
unexpected existing files; a missing registry alias is created without replacing data.
D-Bus network-status access is scoped to the launcher.
Another Discover instance blocks launch, and an active store blocks setup/update.

This is not a sandbox: shared home, desktop D-Bus, add-ons, and approved host
commands retain normal user access. Privileged/system themes, arbitrary script
installers, and compiled effects are not supported as a general install workflow.
Matching library versions and host category filters do not guarantee that every
widget is compatible with the host's Plasma minor version.

## Validation and outstanding checks

The prototype was exercised on Bazzite 45.20261205 with a Fedora 45 container,
Plasma 6.8.4, KNewStuff/KPackage 6.32.0, and Qt 6.11.2:

- Real catalog browsing loaded 1,331 Plasma add-ons.
- Actual KNS library probes passed HTTP archive install/update/remove, with
  byte comparisons and host Colors settings visibility.
- An inert KWin package passed native KNS/KPackage install/update/remove and
  host package visibility. It was never enabled.
- Container-to-host quoting, an already-installed dependency no-op, repeated
  setup, update, launcher removal/reinstallation, and the active-store guard passed.
- Automated GUI installation did not start an observable transaction; GUI
  install/update/remove remain unverified. New recursive dependencies, adoption
  actions, all add-on categories, reboot persistence, and fresh image deployment
  still require acceptance testing.

Two upstream-path limitations were observed: KNS local-file copying corrupted a
large fixture on both host and container (standalone archive extraction worked),
and an HTTP update using the same payload URL reused stale cached bytes. HTTP
installation and updates with versioned payload URLs passed. No global cache or
host library workaround is installed. A host-portal app-ID warning also remains
unresolved for portal-dependent actions.

Run the repository tests with `python3 -m unittest discover -s tests -p 'test_*.py'`.
The helper's tests cover forwarding restrictions, quoting, launcher metadata,
configuration isolation, ownership, locking, and image recipe placement.
