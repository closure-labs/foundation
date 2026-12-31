# Nami on a Foundation workstation

## Prepare the host

Use an x86_64 Linux host with systemd and an existing multi-user Nix installation.
If your image already provides the Nami daemon, a signed catalog and compatible
graphics drivers at `/run/opengl-driver`, skip the host switch. Home Manager
never installs a system service or runs the Nami installer.

On Finite, the signed host kit supplies the daemon and restores both
`nix-system-graphics` links at startup. The kit takes Nami from the qualified
Foundation revision. Let Finite update those files. Running the standalone
installer or `nami self-update` can overwrite the managed service and add a
conflicting graphics rule. Use `nami self-update --check` to compare versions.
For application updates, see [Update application versions](ACTIVATION.md#update-application-versions).

From a reviewed Foundation checkout, evaluate or build the host configuration
without changing the running system.

```sh
nix eval --raw path:.#systemConfigs.default.drvPath
nix build --no-link path:.#systemConfigs.default
```

On a new host, an administrator can activate the configuration with the
checkout's pinned [System Manager](https://github.com/numtide/system-manager).
If you already maintain a System Manager configuration, include
`foundation.systemModules.foundation` in its `modules` list instead. Switching
the standalone configuration replaces the current System Manager profile.

```sh
nix run path:.#system-manager -- switch --flake 'path:.#default' --sudo
systemctl is-active nami-daemon.service
readlink -f /run/opengl-driver
nix run path:.#nami -- info ripgrep
```

The [host module](../modules/providers/graphics/_system.nix) starts Nami with
access to `nix-store` and downloads the signed Nami catalog on first start.
It needs network access then. For startup errors, inspect
`journalctl -u nami-daemon.service -b`. Repeat the host switch when adopting
a new Foundation release that changes the Nami binary or graphics drivers.

[nix-system-graphics](https://github.com/soupglasses/nix-system-graphics)
supplies Mesa for OpenGL and Vulkan, including 32-bit applications. Proprietary
NVIDIA drivers require userspace packages matching the host kernel driver.
On NixOS use native `hardware.graphics` and a host-provided Nami service.
The standalone Nami installer writes its own rule for `/run/opengl-driver`.
Foundation checks for its `/etc/tmpfiles.d/nami.conf` before activation.
Use a single owner for that link and for the daemon.

## Preview a profile

In a checkout, build a standalone `user.nami` for the repository's
`profile.json`. The following commands use an isolated directory and leave
the active account alone. The cross-target plan needs the signed catalog.

```sh
preview="$(mktemp -d)"
cp "$(nix build --no-link --print-out-paths path:.#user-nami)" "$preview/user.nami"
nix run path:.#nami -- check "$preview/user.nami"
nix run path:.#nami -- apply --plan --for linux-x86 "$preview/user.nami"
```

See [profile composition](MODULES.md#from-a-profile-to-nami) for previews
that include personal Home Manager settings.

## Apply the account's packages

Run [Foundation setup](GETTING-STARTED.md) as your desktop user. On each switch
Foundation asks `nami config --user path` for your editable
[user.nami](https://namios.dev/docs/nami/user-nami). It adds
`./foundation.nami` to the package list once. The generated
[set](https://namios.dev/docs/nami/config-repos) sits beside the real file,
including when a symlink points into a checkout. Keep personal packages in
`user.nami`. Edit Foundation's selections with `foundation home configure`.

```sh
nami show --flat "$(nami config --user path)"
nami apply --user --plan
```

New accounts use `keep-settings false` to leave dotfiles to Home Manager.
If you already have a Nami account, review this setting before switching.
The built-in selection needs no Homebrew formulae. If you add one on Linux,
prepare a writable `/home/linuxbrew/.linuxbrew` prefix first. The activation
step cannot approve a privileged installation. Flathub selections require
Flatpak on the host.

Nami supports one included set per file. If your file already includes another
set, consolidate those personal entries in `user.nami` before switching.
For an older YAML file, review `nami convert` and use `nami convert --write`
to keep a backup and adopt the current format.

Foundation validates both files and restores its edits on a failed check or
apply. It refuses to overwrite a modified generated set. Nami maintains
`nami.lock` and keeps existing versions during ordinary switches. A package
upgrade refreshes the catalog and resolves the **whole account**, including
your personal entries. Check the command output for packages Nami skipped.

## Keep apps through Nix cleanup

Apply Foundation once before running `nh clean all`. Home Manager registers
the active Nami generation's store paths as Nix garbage collection roots,
even when `nami apply` reports no changes. This covers personal selections,
generated packages and their runtime dependencies. Flatpaks remain under
Flatpak's control.

At login and after a Nami install, upgrade or undo, the
`foundation-nami-gcroots` user service refreshes the roots under
`~/.local/state/foundation/nami-gcroots`. It registers the new set before
releasing the old one. Nami and other profiles can still retain older
versions. Keep the host Nami daemon connected to the same Nix store.

If cleanup on an older installation has already broken launchers, run
the following as your desktop user. The locked trial fetches missing
outputs without switching profiles or upgrading packages. This requires
the original versions to remain available.

```sh
nami apply --user --locked --try
systemctl --user restart foundation-nami-gcroots.service
```

Check `journalctl --user -u foundation-nami-gcroots.service -b` for errors
before running cleanup again. If the service is unavailable, apply the
updated Home Manager configuration first.
