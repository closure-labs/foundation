# Foundation documentation

Start with a profile, add your own settings, then build and activate your home.

| I want to… | Read |
| --- | --- |
| Set up a new home or use a checkout | [Getting started](GETTING-STARTED.md) |
| Prepare host graphics, inspect packages or use an existing `user.nami` | [Nami on a workstation](NAMI.md) |
| Keep Nami apps through `nh clean all` or restore missing launchers | [Nami and Nix cleanup](NAMI.md#keep-apps-through-nix-cleanup) |
| Edit my profile and personal Nix settings | [Configuration](CONFIGURATION.md) |
| Choose roles, extra applications, hardware and laptop memory settings | [Profiles and hardware](PROFILES.md) |
| Build, activate, update or recover | [Activation, updates and recovery](ACTIVATION.md) |
| Check AppArmor on Dakota | [Activation status](ACTIVATION.md#apparmor-on-dakota) and [image integration](API.md#dakota-apparmor) |
| Connect Bitwarden or 1Password to a browser | [Password managers](PASSWORD-MANAGERS.md) |
| Inspect Btrfs layout and Nix store usage | [Btrfs and the Nix store](STORAGE.md) |
| Restore missing file dialogs or screen sharing | [Desktop portals](DESKTOP-PORTALS.md) |
| Use an Intel IPU6 or IPU7 webcam in Firefox or Google Chrome | [Browser capture and IPU7 diagnosis](CAMERA.md) |
| Adopt an older configuration or replace an unsupported profile | [Migration](MIGRATION.md) |
| Keep personal Espanso files in Git | [Espanso](ESPANSO.md) |
| Add or change a Foundation feature | [Module architecture](MODULES.md) |
| Integrate Foundation into another flake | [Public API](API.md) |
| Understand validation and affected checks | [CI](CI.md) |
| Verify a main push that reused queue validation | [Merge-queue checks](CI.md#reuse-merge-queue-checks-on-main) |
| Configure and measure signed CI cache reuse | [Binary cache](CI.md#binary-cache) |
| Check whether a backport can reuse main CI | [Maintenance backports](CI.md#reuse-full-checks-for-maintenance-backports) |
| Cut, validate, and publish a versioned release branch | [Releasing](RELEASING.md) |

The [generated dependency diagram](ARCHITECTURE.md) describes how catalogs, home composition and CI share feature declarations. See the [changelog](../CHANGELOG.md) for release history and [contributing guide](../CONTRIBUTING.md) for local checks.
