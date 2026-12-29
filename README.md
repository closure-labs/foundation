# Foundation

**A reproducible Linux home, configured around the way you work.**

Foundation uses Den to combine roles and extra tools into one package set for [Nami](docs/NAMI.md). Home Manager configures your shell, desktop and user services. Tack pins Foundation and manages its updates.

**Finite** is Foundation's reference x86_64 workstation. Presets also cover GNOME OS-based Bluefin, Bluefin Classic, Fedora Silverblue and Bazzite Desktop. Each preset tells Foundation which applications the image already supplies.

## What you get

- **Composable profiles.** Combine Developer, Office and mail, and Support. Shared applications install once.
- **Your own configuration.** Keep account details and selections in `profile.json`, with personal settings in `customize.nix` and `modules/local.nix`.
- **Pinned, reviewable changes.** Preview profile changes, build before activation and back up your configuration when adopting an update.

## Start here

Start with a regular desktop account, host-visible Nix with flakes enabled and a graphical session. [Check your host](docs/GETTING-STARTED.md#1-check-your-host) and [prepare the Nami daemon and graphics](docs/NAMI.md) before the first switch. You can build and inspect profiles without activating the host.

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

Pick roles first, then use the grouped extras list for individual tools or bundles. Keep personal packages in `user.nami`. Foundation manages its own included file. See [password managers](docs/PASSWORD-MANAGERS.md) for browser integration.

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

Tack resolves the Foundation branch. The first command checks for an update. The second builds and activates a revision that passed CI. Standalone installations follow `main` by default. A Finite image can select a maintenance branch such as `release-0.6`. Explicit version tags stay pinned.

Nami keeps existing package versions locked during normal switches. To refresh the catalog and upgrade **all** packages in the account, including personal selections, run `FOUNDATION_NAMI_UPGRADE=1 foundation home apply`.

See [Activation, updates and recovery](docs/ACTIVATION.md#update-foundation) for branch checks, older Finite installations and version selection.

## Camera troubleshooting

For an IPU7 camera missing from the desktop, run `foundation home camera`. See [camera setup and diagnosis](docs/CAMERA.md) for PipeWire and browser settings.

## Documentation

[All guides](docs/README.md) · [Module architecture](docs/MODULES.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

Foundation began as Finite’s Home Manager template and now owns its modules and release cycle independently. Use `foundation home <action>` to manage your configuration; a Finite checkout is not required. See [Origin](ORIGIN.md) for source provenance. Licensed under [Apache-2.0](LICENSE); bundled Zsh assets retain their MIT license. See [NOTICE](NOTICE) and the [security policy](SECURITY.md).

### Inspect a checkout

Preview the default account's complete package declaration and review a targeted change to Foundation's host dependencies.

```sh
nix eval --raw path:.#homeConfigurations.finite.config.foundation.nami.manifest.user
nix run path:.#tack -- update nix-system-graphics
jj diff .tack/pins.lock.json
```

Tack owns Foundation's source pins in `.tack/`. The consumer's native `flake.lock` records the resulting Foundation revision and any personal inputs. See [changing an input](docs/MODULES.md#change-an-input) for coordinated updates to Den and Gen.
