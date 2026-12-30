# Configuration

Your personal flake normally lives at `~/.config/home-manager`. Foundation provides shared defaults. You choose the profile and personal settings.

| File | What to change |
| --- | --- |
| `profile.json` | Account identity, foundation, roles, capabilities, optional packages and host declarations |
| `customize.nix` | Additional Nami selections, custom derivations and Home Manager settings |
| `modules/local.nix` | Home Manager state version and additional local settings or pinned personal sources |
| `flake.nix` | Foundation source and any additional inputs |
| `flake.lock` | Exact source revisions. Use [the Tack updater](ACTIVATION.md#update-foundation). |

Keep account identity consistent with your login and leave `home.stateVersion` unchanged during routine updates.

## Change roles and applications

To edit your profile, open the selector.

```sh
foundation home configure
```

1. Choose any roles you need. The **Includes** column shows what each adds on this machine. Leave the roles unchecked to choose individual tools.
2. Use **Additional tools** to select packages and capabilities in one grouped list. Base, hardware and role defaults are hidden unless you explicitly selected them before. Unchecking an explicit choice removes that preference. A role that needs the tool will still supply it.
3. Review the proposed changes and choose **Build and apply**. Cancelling before approval leaves the configuration unchanged.

On first sign-in, Finite can spend several minutes downloading and compiling the default desktop. Stay signed in. If Foundation reports that it is busy, use the picker that opens when setup finishes, or run `foundation home configure` again. Leave `.foundation.lock` in place. The file can remain after the operation finishes.

If another operation starts while you are choosing apps, leave the dialog open to keep your choices. Choose **Review again** when that operation finishes. The picker also offers another review if the build fails on a download before activation. Resolve the download issue first. Check the new summary before approving. **Discard choices** closes the picker without saving.

The picker shows progress while it builds and activates your profile. Closing a progress window does not cancel the operation. If you configured an immutable 1Password package for [browser integration](PASSWORD-MANAGERS.md), check for a separate helper prompt between those steps. If setup fails, inspect the launching terminal or the local user journal (`journalctl --user -b`). Avoid sharing the full journal.

To make the same choices in the terminal, preview, check and apply them in order.

```sh
foundation home apply --roles developer --packages jj --capabilities image-editing,recording --preview
foundation home check --roles developer --packages jj --capabilities image-editing,recording
foundation home apply --roles developer --packages jj --capabilities image-editing,recording
```

`--preview` shows the proposed change. `--check` builds without activation. The final command applies the selections. Supplied lists replace those selections. Omitted options preserve them. `--capabilities ''` clears explicit capabilities, but applications supplied by a role remain enabled.

See [Profiles and hardware](PROFILES.md) for the available choices and [Migration](MIGRATION.md) for older profiles.

## Manage applications with Nami

Foundation generates a package set named `foundation.nami` next to your
account’s editable `user.nami`. Activation includes that set once. Use
`nami config --user path` to find the active file. Keep your own imports
and settings in `user.nami`. Changes to the generated file block the next
switch to protect your edits.

To see the full package list produced by your Home Manager modules before
switching, evaluate the preview in your personal flake directory.

```sh
cd ~/.config/home-manager
nix eval --raw --no-update-lock-file "path:.#homeConfigurations.${USER}.config.foundation.nami.manifest.user"
```

This preview shows Foundation’s contribution. The live file can also contain
personal Nami selections. Keep a copy of `nami.lock` with your Nami configuration.

For a package you want to carry with your Foundation profile, find the
Nixpkgs attribute in Nami, then add it to `profile.json` through the CLI.

```sh
nami search ripgrep --all
foundation home software install ripgrep
foundation home software list
foundation home software inventory
```

`list` shows your explicit `softwarePackages` selections. `inventory` also
shows the providers declared by the profile and programs detected on the
host or through Nami. `foundation home software remove ripgrep` removes
the explicit selection. A role or your own Nami configuration can still
supply it. Existing `softwarePackages` selections carry forward from older
profiles.

Nami uses Nixpkgs for the usual packages. Foundation declares Homebrew
formulae for missing binaries and Flathub IDs for desktop apps that need
them. [Update application versions](ACTIVATION.md#update-application-versions)
separately from the Foundation source.

## Add personal Nix settings

You can extend the Nami package set and keep shell settings in `customize.nix`.
To [choose a login shell](ACTIVATION.md#choose-a-login-shell), set
`foundation.defaultShell = "fish";` or use another name from `/etc/shells`.
Leave it at `null` to keep your current account setting.

```nix
{
  foundation.nami.nixpkgs = [ "ripgrep" ];
  programs.zsh.shellAliases.ll = "ls -lah";
}
```

Then [build and activate](ACTIVATION.md#build-then-activate) the updated configuration.

Home Manager merges these modules with Foundation’s defaults. Use
`foundation.nami.formula` for a Homebrew-only binary and
`foundation.nami.flathub` for a Flathub ID. Keep a custom derivation in
`home.packages` when another module needs its exact store path. Review
`programs.<name>.enable` settings for modules that install the application
themselves. Where the module supports it, set `package = null;` to keep only
the program settings and let Nami supply the executable, as Foundation does
with Firefox.

Keep credentials outside Nix source files. Fetched sources and generated
configuration can enter the Nix store.

For pinned personal text-expansion files, see [Espanso](ESPANSO.md).

## Cursor theme and size

On GNOME, read the theme and size from a terminal in your desktop session.

```sh
gsettings get org.gnome.desktop.interface cursor-theme
gsettings get org.gnome.desktop.interface cursor-size
```

Foundation includes the account's XDG icon directory and `~/.icons` when it
sets up the shell's cursor search path. If an app falls back to a small
cursor, fully quit it and try `env -u XCURSOR_PATH chatgpt` or
`env -u XCURSOR_PATH element-desktop`. This lets the app use its standard
lookup. The comparison helps distinguish missing cursor assets from a
display scaling problem.

To declare a matching theme and size, add `home.pointerCursor` with
`gtk.enable = true` and `home.pointerCursor.gtk.enable = true` in
`customize.nix`. Set its `package`, `name` and `size` to the theme you want.
Home Manager installs the theme files and applies the same size to GTK and
GNOME settings. Foundation passes the declared cursor theme and size to apps
started by GNOME's user manager. Use `systemd.user.sessionVariables` in
`customize.nix` to override those values for manager-launched apps.

## Graphics and browser settings

Foundation uses the desktop entries from the packages. The
[host setup](NAMI.md#prepare-the-host) provides `nix-system-graphics` and the
Nami daemon. A Home Manager switch does not install system drivers or
rewrite application commands. After a switch, sign out and back in if the
desktop hasn't picked up the new launchers. Check that
`/run/opengl-driver` is available and that `nami list` shows the application.

On Bluefin Classic and Fedora-based Finite, a GNOME session supplies
`NIXOS_OZONE_WL` to programs that read it. To clear this hint, set
`home.sessionVariables.NIXOS_OZONE_WL = "";` in `customize.nix`.
On Intel IPU7 machines, Foundation enables [PipeWire camera capture](CAMERA.md#browser-capture)
in Firefox and Google Chrome. To manage the settings yourself, set
`foundation.ipu7.browsers.enable = false;` in `customize.nix`.

Dakota supplies Firefox as a system Flatpak. Other presets get the Nami
package when the host does not supply Firefox. The former `firefox-nix`
companion and browser launch options are covered in
[Migration](MIGRATION.md#move-a-schema-4-profile-to-nami).

Selecting 1Password through Nami supplies the app. Foundation's privileged
browser helper requires a specific immutable Nix GUI package. Use
`foundation.passwordManagers.onePassword.package` to select it, or supply
a single 1Password GUI derivation through `home.packages`. Avoid selecting
two copies. Read [Password managers](PASSWORD-MANAGERS.md) before enabling
the integration.

## Dark GNOME appearance

Choose one Stylix preset in `customize.nix`.

```nix
{ foundationThemes, ... }: {
  imports = [ foundationThemes.foundation-slate ];
}
```

Standalone Home Manager configurations can import the same preset through `foundation.lib.stylixProfiles.foundation-slate`. A standalone import uses the GNOME appearance settings by default. Foundation profiles use the desktop declared in `profile.json`.

| Preset | Palette | GNOME accent |
| --- | --- | --- |
| `foundation-slate` | Charcoal-blue surfaces with pale cyan highlights | Teal |
| `catppuccin-mocha` | Soft lavender and blue on a cool dark background | Purple |
| `gruvbox-dark-hard` | Warm earth tones on a dark background | Orange |
| `vates-dark` | Spatial Blue, Open Beige, and violet from the XCP-ng and Xen Orchestra visual identity | Purple |
| `darcula` | Charcoal-gray surfaces with soft purple, green, and amber | Orange |

Vates Dark combines Spatial Blue from XCP-ng 8.3’s `xsconsole` with the navy surfaces and violet accent shared by XO Lite and XO 6. [Vates brand colors](https://vates.tech/en/about-vates/marketing-assets-and-brand-guidelines/) · [XCP-ng 8.3 console colors](https://github.com/xcp-ng-rpms/xsconsole/blob/495a5b247d96f27f902b08e3e63a8780a79d2fc7/SOURCES/xsconsole-10.1.13-define-xcp-ng-colors.XCP-ng.patch) · [Shared XO dark tokens](https://github.com/vatesfr/xen-orchestra/blob/7c91201a13e370cfeea283b3ed73b0af0d22f4a1/%40xen-orchestra/web-core/lib/assets/css/_colors.pcss#L104)

Darcula uses the pinned Base16 scheme with lighter purple, green, and amber for desktop controls and a soft red for alerts. [Base16 Darcula](https://github.com/tinted-theming/schemes/blob/d70255b752ac8328ee3d549c72a1a55ce5fc794f/base16/darcula.yaml)

On GNOME, each preset sets the desktop dark preference and accent, and uses Stylix to generate native GTK 3 and GTK 4 colors. GNOME retains control of the Shell and wallpaper. Flatpaks that follow the desktop appearance setting can pick up dark mode through the portal. For stock GTK colors alongside the desktop preference, add `stylix.targets.gtk.enable = false;` to the same module.

Run `foundation home check` before `foundation home apply`. Remove the import to stop managing the preset. GNOME Settings can select another appearance if the desktop retains its last preference.

When applying from SSH or a TTY, Foundation uses the account's live desktop D-Bus session if available. The running GNOME session can then receive dconf changes such as a new accent color.

## Edit hardware

Edit the `host` object in `profile.json`, then run the build/apply commands above. The role selector preserves hardware declarations; it does not provide a hardware dialog. [Profiles and hardware](PROFILES.md#host-settings) lists supported fields and model constraints.

## Pin a source checkout

To pin a local checkout, set the Foundation input to an immutable Git commit.

```nix
inputs.foundation.url = "git+file:///absolute/path/to/foundation?rev=FULL_COMMIT";
```

Replace the path and commit with real values, then update the lock from your personal configuration.

```sh
cd ~/.config/home-manager
nix flake update foundation
```

Then [build and activate](ACTIVATION.md#build-then-activate). The URL and lock must select the same immutable commit. Local Git sources use manual pin maintenance; the staged updater does not replace them with a remote commit. The checkout and commit must be available when rebuilding elsewhere.
