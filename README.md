# Foundation

**A reproducible Linux home, configured around the way you work.**

Foundation manages your applications, shell and desktop settings with Nix Home Manager. Combine roles and capabilities, add the tools you need, and keep your choices in a small configuration you own.

**Finite** is Foundation's reference x86_64 workstation. Foundation also provides presets for GNOME OS-based Bluefin, Bluefin Classic, Fedora Silverblue and Bazzite Desktop. It manages your home environment. The operating system owns drivers, firmware, host Nix and system services.

## What you get

- **Composable profiles.** Combine Developer, Office and mail, and Support. Shared applications install once.
- **Your own configuration.** Keep account details and selections in `profile.json`, with personal settings in `customize.nix` and `modules/local.nix`.
- **Pinned, reviewable changes.** Preview profile changes, build before activation and back up your configuration when adopting an update.

## Start here

Use a regular desktop account with host-visible Nix, flakes enabled, and a graphical session. Fedora-based Finite ships its Nix runtime and first-login setup. Check the host prerequisites before using Foundation on another image, including the stock Dakota pilot. [Host prerequisites](docs/GETTING-STARTED.md#1-check-your-host)

If you already have a Foundation configuration at `~/.config/home-manager`, open its selector:

```sh
foundation home configure
```

For a new home configuration, generate a profile, check the build, then activate it:

```sh
nix run github:closure-labs/foundation/main#home-profile -- \
  --foundation finite --roles productivity --capabilities playback --format json > "$HOME/foundation-profile.json"

nix run github:closure-labs/foundation/main#home-init -- \
  --profile "$HOME/foundation-profile.json" --check

nix run github:closure-labs/foundation/main#home-init -- \
  --profile "$HOME/foundation-profile.json"
```

Use `bluefin-gnomeos` for GNOME OS-based Bluefin, including a Finite image based
on it. Use `finite` for Fedora-based Finite, `bluefin` for Bluefin Classic,
`bluefin-dx` for Classic DX, `silverblue` for Fedora Silverblue, or `bazzite` for
Bazzite Desktop. Add `--roles developer` for Foundation's development tools.
On GNOME OS-based Bluefin, the role uses the image’s Ghostty and preserves its settings.
Initialization creates `~/.config/home-manager`, refuses to replace an existing
configuration, and runs image-specific preparation before activation when needed.

Follow [Getting started](docs/GETTING-STARTED.md) for prerequisites, hardware choices and checkout-based setup.

## Run the Foundation command

After activation, use `foundation home <action>`. `foundation home check` builds without activating; `foundation home apply` builds and activates.

From a reviewed source checkout, the native flake app exposes the same interface:

```sh
nix run path:. -- home --help
nix run path:.#foundation -- home check
```

Use `foundation home --help` to list actions. Native apps such as `#home-update` and `#home-profile` also remain available. See [Migration](docs/MIGRATION.md#adopt-the-foundation-command-interface) when updating older command integrations.

## Make it yours

When activating the 1Password desktop app, Foundation asks whether to
[connect browser extensions](docs/PASSWORD-MANAGERS.md). **Yes** uses sudo
to install the reviewed helper. **No** activates the app without it.

```sh
foundation home apply --roles developer --capabilities image-editing,recording --preview
foundation home check --roles developer --capabilities image-editing,recording
foundation home apply --roles developer --capabilities image-editing,recording
```

These commands replace the named selections; omitted selections stay unchanged. Use [Configuration](docs/CONFIGURATION.md) for personal Nix settings and [Profiles and hardware](docs/PROFILES.md) for available choices. For older configurations, start with [Migration](docs/MIGRATION.md).

## Keep it current

```sh
foundation home update --check
foundation home update
```

Standalone installations follow `main` by default. A Finite image can select a maintenance branch such as `release-0.6`. The first command checks that branch without changing your files. The second resolves the branch again and builds and activates a revision that passed CI. Your lock keeps builds reproducible between updates. Explicit version tags stay pinned.

See [Activation, updates and recovery](docs/ACTIVATION.md#update-foundation) for branch checks, older Finite installations and version selection.

## Camera troubleshooting

Foundation enables PipeWire camera capture for Nix Firefox, Google Chrome and Ungoogled Chromium when it detects an Intel IPU6 or IPU7. For an IPU7 camera that is missing from the desktop, run `foundation home camera`. [Camera setup and diagnosis](docs/CAMERA.md)

## Documentation

[All guides](docs/README.md) · [Module architecture](docs/MODULES.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Foundation began as Finite’s Home Manager template and now owns its modules and release cycle independently. Use `foundation home <action>` to manage your configuration; a Finite checkout is not required. See [Origin](ORIGIN.md) for source provenance. Licensed under [Apache-2.0](LICENSE); bundled Zsh assets retain their MIT license. See [NOTICE](NOTICE) and the [security policy](SECURITY.md).

### Updating Foundation's Tack pins

Foundation commits `.tack/pins.toml` and `.tack/pins.lock.json`. Stable,
weekly, and unstable are shared Nixpkgs channels, not per-app copies. The
`ai` group still tracks the separate upstream AI applications.

Tack's `[all_follow]` shares common inputs throughout the dependency graph.
Tack also locks shared `flake-utils` and `systems` from upstream lockfiles.
See `.tack/pins.toml` for channel overrides and inputs retained for upstream
binary caches or toolchain compatibility. Run `nix run path:.#tack -- dedup`
to audit remaining duplicates before adding follows.

In a writable Foundation checkout, try a newer Firefox without activating a
Home Manager generation or opening your regular browser profile:

```bash
nix run path:.#tack -- update nixpkgs-unstable
git diff -- .tack/pins.lock.json
nix run path:.#firefox-preview
```

This tries the Firefox version available in the updated Nixpkgs channel,
which may lag Mozilla's release. The preview launches stock Firefox with a
temporary profile, not Foundation's configured browser. Don't sign into
Firefox Sync if you want an isolated test. The update also changes the
checkout's other unstable packages, but installs none into your home.
Use a disposable checkout if you don't want to keep the lock change.
Don't run Tack updates in the Home Manager config or the Nix store.

Use `python3 scripts/update-locks.py` for a coordinated update that keeps
Den and gen paired. Pick optional 1Password, Zoom, or AI apps through the
profile's package selection. Firefox and Element use community Nixpkgs
unstable. Developer includes LazyGit and LazySSH. Support includes LazySSH.
You can also select either tool individually. Optional Ungoogled Chromium
uses a separate browser profile.

Consumer flakes continue to pin Foundation with their native `flake.lock`.
Foundation exposes its resolved dependencies through `foundation.lib.inputs`
and the `inputs` module argument. Personal native flake inputs need their own
pins or follows within the consumer's native input graph.
