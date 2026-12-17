# Configuration

Your personal flake lives at `~/.config/home-manager`. Foundation provides shared defaults; you own the files that select and customize them.

| File | What to change |
| --- | --- |
| `profile.json` | Account identity, foundation, roles, capabilities, optional packages and host declarations |
| `customize.nix` | Personal packages and Home Manager settings |
| `modules/local.nix` | Home Manager state version and additional local settings or pinned personal sources |
| `flake.nix` | Foundation source and any additional inputs |
| `flake.lock` | Exact source revisions; update through the chosen update workflow |

Keep account identity consistent with your login and leave `home.stateVersion` unchanged during routine updates.

## Change roles and applications

Open the selector:

```sh
foundation home configure
```

Review the choices and preview, then choose **Build and apply**. Cancelling leaves the configuration unchanged. Schema 4 offers three roles and a separate list of optional capabilities.

On first sign-in, Finite can spend several minutes downloading and compiling the default desktop. Stay signed in. If Foundation reports that it is busy, use the picker that opens when setup finishes, or run `foundation home configure` again. Leave `.foundation.lock` in place. The file can remain after the operation finishes.

If another operation starts while you are choosing apps, leave the dialog open to keep your choices. Choose **Review again** when that operation finishes. The picker also offers another review if the build fails on a download before activation. Resolve the download issue first. Check the new summary before approving. **Discard choices** closes the picker without saving.

The picker shows progress while it builds and activates your profile. Closing a progress window does not cancel the operation. If you selected 1Password, check for a separate [browser helper prompt](PASSWORD-MANAGERS.md) between those steps. If setup fails, inspect the launching terminal or the local user journal (`journalctl --user -b`). Avoid sharing the full journal.

For the command line:

```sh
foundation home apply --roles developer --packages jj --capabilities image-editing,recording --preview
foundation home check --roles developer --packages jj --capabilities image-editing,recording
foundation home apply --roles developer --packages jj --capabilities image-editing,recording
```

`--preview` shows the proposed change. `--check` builds without activation. The final command applies the selections. Supplied lists replace those selections; omitted options preserve them. `--capabilities ''` clears explicit capabilities, but applications supplied by a role remain enabled.

See [Profiles and hardware](PROFILES.md) for the available choices and [Migration](MIGRATION.md) for older profiles.

## Browse Nixpkgs with Xinux Software Center

After activation, open **Nix Software Center** from your desktop menu. Every preset includes it automatically. If your profile already lists `xinux-software-center` in `packages`, Foundation drops the redundant selection during normalization and installs one copy. The GTK launcher prefers Wayland when available.

Install and remove applications from the software center to update `softwarePackages` in your personal `profile.json`. Foundation resolves those Nixpkgs attributes through its locked stable package set and uses the usual build-before-activation transaction. Keep hand-written package choices, graphics and package overrides, and other settings in `customize.nix`.

The Installed page identifies software from your Foundation profile, the host, known Flatpaks, and the software center. You can remove only entries managed through the software center. Use `foundation home software inventory` for provider details or `foundation home software list` for the managed selections.

The first launch after a Nixpkgs revision change indexes that revision and caches the result locally. If Foundation updates while the catalog is open, close and reopen the software center to refresh it before applying changes.

## Add personal Nix settings

Add settings to an existing module such as `customize.nix`. For example:

```nix
{ pkgs, ... }: {
  home.packages = [ pkgs.ripgrep ];
  programs.zsh.shellAliases.ll = "ls -lah";
}
```

Then [build and activate](ACTIVATION.md#build-then-activate) the updated configuration.

Home Manager merges these modules with Foundation's defaults. Review settings that override package providers or desktop launchers. Keep credentials outside Nix source files: fetched sources and generated configuration can enter the Nix store.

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

On Bluefin and Finite, GNOME's user manager also uses the Home Manager value of
`NIXOS_OZONE_WL` for Chromium and Electron wrappers that read it. Set
`home.sessionVariables.NIXOS_OZONE_WL = "";` to disable the hint for both shell
and manager launches, or set `systemd.user.sessionVariables.NIXOS_OZONE_WL`
to choose a separate manager value.

Foundation's nixGL launchers check for a Wayland socket at startup, including
for packages wrapped in `customize.nix` through `config.lib.nixGL.wrap` or
`wrapOffload`. On a Wayland session they prefer native GTK and Qt backends
with X11 fallback, and pass the Wayland session hint to Electron. Existing
backend environment variables and explicit X11 flags take precedence.
These settings apply to the app process. Flatpaks and OS packages use the
backends available to their own launchers.

The ChatGPT menu shortcut, `codex:` links, and the `chatgpt` command prefer
native Wayland when a Wayland socket is available. An explicit
`--ozone-platform=x11` selects X11 for a particular launch. An empty
`NIXOS_OZONE_WL` disables Foundation's Wayland preference for ChatGPT as well.

## Ungoogled Chromium and 1Password

Foundation uses XWayland for Ungoogled Chromium when `DISPLAY` is available.
This works around a [clipboard format mismatch](https://github.com/1Password/arboard/pull/261).
To try native Wayland again, set `foundation.ungoogledChromium.useXWayland = false;`
in `customize.nix`, apply the profile, then fully quit and reopen the browser.
Test paste with a harmless item title. An upstream library merge can precede
the 1Password desktop release that ships the fix.

## Firefox Nix alongside Dakota’s Firefox

On Dakota, select **Firefox** in Foundation Configure and apply the profile to
install **Firefox Nix** alongside the host browser. The base profile alone leaves
Firefox to Dakota. Selecting Firefox keeps the host's MIME associations intact.

To override the selection, set `foundation.firefox.enableNativeCompanion` in
`customize.nix` to `true` to always add the launcher or `false` to skip it.

Open **Firefox Nix** from GNOME or run `firefox-nix`. It uses the native Firefox
profile directories. The system Flatpak keeps its own launcher and profile.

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

A personal flake can import an immutable local Git commit:

```nix
inputs.foundation.url = "git+file:///absolute/path/to/foundation?rev=FULL_COMMIT";
```

Replace the path and commit with real values, then update the lock from your personal configuration:

```sh
cd ~/.config/home-manager
nix flake update foundation
```

Then [build and activate](ACTIVATION.md#build-then-activate). The URL and lock must select the same immutable commit. Local Git sources use manual pin maintenance; the staged updater does not replace them with a remote commit. The checkout and commit must be available when rebuilding elsewhere.
