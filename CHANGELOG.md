# Changelog

User-facing changes to Foundation are recorded here. Version numbers follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html); during the `0.x`
series, minor releases may change configuration interfaces.

## [Unreleased]

- Validate pushes to `main` sooner by reusing successful fixture and Nix checks from the merge queue for the exact commit. The required gate rechecks the queue result before passing.

- Let maintainers publish just the Xinux GUI and patched yq closures to the signed CI cache with `FOUNDATION_CACHIX_SCOPE=pilot`.

- Update the FFmpeg libraries used by the default desktop and installer dialogs. This also updates Gear Lever, Impression and Bitwarden Desktop. Rebuild yq with the fix for GO-2026-6612.

- Refresh GNOME launchers after Home Manager switches so newly installed apps appear without logging out. Personal desktop entries take precedence.

- Install Firefox Nix when you select Firefox on Dakota. Match Ungoogled Chromium windows to their GNOME launcher so the dock shows the correct name and icon.

- Use XWayland when available for Ungoogled Chromium to work around failed pastes from 1Password. Other apps keep their existing display settings.

- Make matching maintenance backports available sooner by reusing full checks from `main`. Each branch still verifies its own release metadata and publishes a CI result for its exact commit.

- Connect Bitwarden Desktop to Ungoogled Chromium by default and offer system authentication setup during interactive switches.

- Show build and activation progress in Foundation Configure. Warn before editing a busy profile and keep choices available for a fresh review if another operation intervenes.

- Offer optional 1Password browser integration before activation. Approve the exact helper with sudo or keep the desktop app without its browser integration. The installer now comes from the Foundation flake.
- Follow the maintenance branch in Finite's delivery metadata, including `release-0.6`, for update checks and activation. Repair older generated `main` references on explicit update.

- Check AppArmor status during activation on GNOME OS-based Bluefin. Image builders can reuse Dakota's boot argument and first-boot loader setup and verify the expected vendor profiles.

- Include LazySSH in Developer and Support profiles and LazyGit in Developer profiles.

- Use nh 4.5.2 for staged Home Manager builds, Foundation input updates and switches. Interactive builds use nh’s built-in progress monitor.

- Include Nix Software Center in every base profile. Existing selections continue to work.
- Fill in missing GNOME launchers, names and icons for graphical Nix applications using the package and Software Center catalog. Preserve existing desktop IDs and user overrides.

- Switch to profile schema 4. Developer, Office and mail (`productivity`) and Support replace the previous ten roles. See [Migration](docs/MIGRATION.md#moving-from-schema-3) before updating.
- Share default Nixpkgs imports across home configurations and include role applications and user services in the optional signed binary cache.

- Fix ChatGPT Desktop plugin installation and in-app browser startup on Nix by staging bundled plugins in a writable per-user cache and linking the packaged browser runtime.
- Give laptop desktop apps and terminal sessions a shared 82% RAM ceiling, start reclaim at 75%, and enable systemd pressure monitoring while inheriting the host's swap capacity.

- Replace the optional Chromium browser with Google Chrome. Existing `chromium` capability selections carry over.
- Enable PipeWire camera capture in Foundation's Nix Firefox, Google Chrome and Ungoogled Chromium on machines with an Intel IPU6 or IPU7. The launcher detects the controller and applies the setting to each browser profile.

- Fetch ChatGPT Desktop from OpenAI’s versioned package archive so the pinned download continues to build after a new release.

- Add an optional **Firefox Nix** launcher alongside Dakota’s system Firefox and preserve Dakota’s stock Ghostty configuration during activation.

- On GNOME OS-based Bluefin, use the system's Git, manual-page and MIME tools, stock desktop apps, and preinstalled Fzf. Software Center recognizes Dakota's providers and avoids installing duplicate Nix packages.

- Add the `bluefin-gnomeos` preset with the shared GNOME desktop integration and image-provided Ghostty. It uses the host's Nix runtime.
- Add `podman-compose` and `uv` to the GNOME OS Developer role. Use Dakota's `just` and Chairlift's Developer Mode for the Dev Container CLI and host access.

- Prefer native Wayland for nixGL-wrapped applications when a Wayland connection is available. Keep X11 fallback and explicit backend choices. ChatGPT's GNOME shortcut and Codex links use the same launcher.

- Run Espanso as a Wayland session service and provide `espanso-setup` for interactive first use.

## [0.6.0] - 2026-12-08

- Install Devenv for the Developer role from the shared Nixpkgs unstable pin so cold profiles can use the standard Nix binary cache.

- Find the active Home Manager generation across modern and legacy profile layouts so a failed switch can restore it. Plain `foundation home apply` validates the staged profile without evaluating the selection editor.

- Keep basic Zsh commands and history search usable when optional tools are missing. Initialize Fzf once through the selected provider and quote filenames inserted by the file picker.

- Support using the opt-in Stylix presets directly in a standalone Home Manager configuration.

- Reuse full Nix validation from the main merge queue for eligible pushes of the exact same commit. Focused launcher changes run the relevant `nixgl-wrapper` checks.

- Use Foundation's nixGL-wrapped ChatGPT launcher for the app menu and Codex links, and remove stale shortcuts registered by older ChatGPT packages.

- Route Ghostty's app menu entry and New Window action through Foundation's nixGL wrapper.

- Recover GNOME dconf activation from stale D-Bus addresses and verify the live GNOME screen-cast and appearance portals during workstation qualification.

- Include the GTK 4 Camera Controls app and launcher with the camera-controls capability.

- Restore selected user Flatpaks that have disappeared from the installation even when routine updates are disabled.

- Offer Foundation Slate, Catppuccin Mocha and Gruvbox Dark Hard as opt-in Stylix presets for GNOME.

- Add Vates Dark and Darcula presets with readable accents for native GTK applications.

- Add an opt-in storage diagnostic for home and the Nix store, including shared Btrfs subvolume detection and a JSON report.

- Start a `release-X.Y` maintenance line when a major or minor bump passes main CI. Prepare patches on that line and publish immutable `vX.Y.Z` tags for exact-version consumers.

- Offer Xinux Software Center as an optional GTK package browser. Store selections use Foundation's Home Manager generation and its locked Nixpkgs.

- Group the Home Manager application catalog and configuration picker by use, including a shared Base group. Existing profile choices and package providers are unchanged.

- Move Foundation inputs to Tack with independently updateable app groups and opt-in 1Password, Zoom, and AI packages.
- Set overridable Wayland defaults on Bluefin and Bluefin DX.

- Keep inherited `GDK_BACKEND` overrides out of Bluefin's GNOME portal service so file dialogs and screen sharing remain available. Applications retain their own environment settings.
- Reject consumer `extraInputs` that replace Foundation-owned pins; unrelated personal inputs and Home Manager module overrides remain supported. Rename colliding personal inputs or stop forwarding them.

- Own IPU7 WirePlumber policy system-wide through an explained privileged installer and standalone flake app. Skip sudo when the owned policy matches, and remove the old private-IPA repair mode.
- Record applied Dell GRUB policy in a root-owned, readable receipt so unchanged Home Manager updates skip sudo. Add explicit privileged verification for protected boot files.

- Keep Bluefin optional CLI bundles opt-in: its aspect now joins and verifies only the OS-owned default provisioning service, without installing optional packages or defining Homebrew tap trust.

- Stop adding duplicate Nix bbrew, ugrep and uutils-coreutils on Bluefin and Bluefin DX; their inherited stock CLI bundle owns these tools. Preserve explicit personal packages and existing shell/preparation integration. FINite adoption requires a separate Foundation pin update after merge.
- Enable a graphical GRUB console on EFI OSTree Dell XPS 13 9350 hosts during Home Manager activation, with an explained sudo request, backed-up configuration, an opt-out and an explicit uninstaller.

- Generate new consumers with the public policy-aware customization template, including packaged initializers. Preserve existing personal customization files and symlinks.
- Keep policy and configuration-root contract tests enabled for focused changes to their shared implementation owners, rather than relying only on default profile evaluations.
- Align NH’s Home Manager location with the XDG config home and add optional `foundation.configRoot` for a shared explicit path. Preserve runtime CLI overrides and leave existing configuration files in place.
- Add a typed constructor package policy shared across stable, weekly and unstable Nixpkgs. Unfree packages remain allowed by default; explicit deny and allowlist modes fail clearly without dropping selected services.
- Advance stable Home Manager and Nixpkgs through their owning modules, with source declarations, lockfile and generated artifacts kept together and restored on update failure. Repair the public generic-x86_64 hardware alias.

- Deliver explicit Foundation updates from `main` without waiting for a version release or maintaining a `latest-release` branch. Consumer locks retain immutable revision and content-hash provenance; staged updates qualify the exact commit, preserve personal inputs and retain build-before-activation recovery. Version tags remain optional milestones.

- Remove legacy home-profile schema-2 readers, catalogs, composition and conversion paths. Home profiles must use schema 3; unsupported persisted profiles fail with replacement guidance before build or activation. See [Migration](docs/MIGRATION.md) before updating an older consumer.


## [0.5.1] - 2026-10-27

- Repair the exported Home Manager consumer-template builder so the initialization helper can import its observation module from the packaged source tree.
- Build the actual consumer-template export in the full hosted check set, catching packaging failures before a Foundation release is adopted by Finite. Preserve complete release provenance and the existing helper-isolation checks.

## [0.5.0] - 2026-10-27

- Preserve Bluefin's inherited stock CLI/preinstall bundles, configuration and update mechanisms through a dedicated `hosts/os/bluefin` aspect for both Bluefin profile names and supported profile schemas.
- Realize one Home Manager generation, run its optional `foundation-prepare`, commit configuration and activate once. Build-only checks skip preparation and activation; personal modules, rollback and profile formats remain preserved.
- Keep Bluefin's Fzf and Starship binaries with explicit Finite configuration. Declare bbrew, ugrep and uutils-coreutils through pinned Nixpkgs inputs; retain existing catalog providers and unmanaged Flatpaks.
- Observe supported Nix build/substitution activity and overlap, separate client/shared-daemon resources, inherited Brewfile/cache state, and actual synchronous Flatpak/service work. Keep evaluation coverage unknown, existing resource budgets and activation readiness; no performance savings are claimed.
- Retain deprecated Brew helper compatibility paths without calling their copied policy during ordinary initialization. Workstation cleanup remains a separate reviewed, manual operation.

## [0.4.1] - 2026-10-27

- Refresh locked Den, Home Manager, Determinate Nix and Nixpkgs dependencies, and update the CI Nix installer action to v3.24.0.

- Shorten CI for verified same-major GitHub Action pin updates: retain workflow lint, fixtures and Nix smoke builds while skipping the full profile matrix. Runtime dependency and workflow logic changes retain full validation.

- Restore usable Intel IPU7 camera formats when a stale host IPA processing module prevents Firefox from finding the webcam. The new hardware-detected aspect verifies the matching host module before configuring a per-user repair during activation.
- Add `foundation home camera` and the native `#home-camera` app for diagnosis and explicit repair. Build-only checks report camera health; repairs preserve personal overrides and never restart live audio automatically.
- Add a focused camera guide covering diagnosis, repair, service restart, Firefox verification and undo steps.

## [0.4.0] - 2026-10-27

- Replace installed `finite-*` home helpers with `foundation home <action>`, including build-only `foundation home check`. Run the same interface through the native default flake app or `#foundation`; individual home apps remain available.

- Make Foundation easier to configure with focused setup, profile, activation and recovery guides, a shorter README, and a single documentation index.
- Keep application and role definitions together so contributors can add features without updating separate catalogs. Existing profiles, application providers and personal configuration files remain compatible.
- Select affected CI evaluations and build checks from declared feature dependencies, with full validation when the base result or dependency graph cannot be verified. Check generated configuration and architecture files for drift.

- Add opt-in `FOUNDATION_TIMINGS=1` observations for staged profile validation, Home Manager realization, Brew policy/bootstrap, activation and rollback, including failed stages. Preserve resource budgets, command order and one initialization; internal Nix fetch/build and Flatpak durations remain unresolved.

## [0.3.3] - 2026-10-23

- Install the Home Manager CLI alongside NH in the shared base configuration so new Finite homes can run `home-manager switch`.
- Reject release preparation when `foundation.json` is missing, invalid or disagrees with `VERSION`, catching metadata errors before publication and stable-channel advancement.

## [0.3.2] - 2026-10-23

- Keep wrapper, signal and usage exits terminal even when a transient download diagnostic precedes them. Retry only Nix's ordinary failure exit 1 with verified transport diagnostics, within the existing attempt and deadline limits.
- Include the interrupted-download recovery, realization memory budget and private module refactor prepared for 0.3.1. That tagged preparation remains unpublished because release review found the wrapper-exit regression before publication.

## [0.3.1] - 2026-10-23

- Retry interrupted Home Manager realization downloads within one 15-minute deadline, with at most three attempts and two/four-second backoff. Retry HTTP 416 only after interrupted-resume evidence for the same URL. Keep authorization, integrity, evaluation and build failures terminal; preserve existing configuration and retry neither initialization nor activation.

- Organize shared Home Manager settings into private browser, desktop, Homebrew, shell and legacy application modules while retaining the base aspect, application selection, providers and ordered startup behavior.

- Raise the default staged Home Manager build memory limit to 5 GiB after the full schema-3 workstation exceeded the prior 3 GiB limit. Preserve explicit budgets and existing CPU/job/core/swap limits; report killed builds with journal and budget guidance without retrying or activating a candidate.

## [0.3.0] - 2026-10-21

- Generate new schema-3 profiles in JSON or YAML with six Professional roles and four lightweight Personal roles: Family, Media, Creative and Gaming. Optional capabilities select larger applications without enabling an entire role.
- Default new templates and catalogs to schema 3. Existing schema-2 profiles retain their applications, providers and graphics backend; conversion remains explicit.
- Make newly copied personal profile and module files editable when generated from an immutable source, preserving existing personal files and permissions.
- Prefer graphical Nixpkgs applications wrapped with nixGL Mesa for schema 3, retaining verified Flathub exceptions where a matching Nix package is unavailable. Clean icon build files that otherwise collide in wrapped desktop packages.
- Compose laptop/desktop hosts independently from Intel/AMD CPU, integrated/discrete GPU and model aspects, with camera-aware controls and laptop-only preferences. Bluefin continues to own drivers, firmware, authentication and power/lid policy.
- Edit roles, packages and capabilities through the locked Foundation revision. Explicit schema-2-to-3 conversion previews application/provider changes, binds approval to the reviewed state, preserves unmanaged Flatpaks and data, and retains build-only checks, backup and activation recovery.
- Share pure Nix profile validation across composition, generation and staged writes. Reject duplicate/unknown selections, unsupported reader/writer combinations, silent format changes and conflicting legacy personal nixGL inputs; preserve symlink entries during failed operations.
- Expose format-specific catalogs, host choices and initializer/editor capabilities. Explicit schema-2 reader views identify their format independently of the source's preferred writer.
- Accept explicitly pinned local Git Foundation inputs for workstation editing, verify locked-source metadata, and report manual pin maintenance without replacing them with published releases.
- Update Den to the reviewed October revision and align gen with its tested CI pin, preserving unrelated package sources and current profile composition.
- Select Herdr from a separately locked `nixpkgs-unstable` input so terminal fixes can be updated without moving shared desktop dependencies.
- Export the managed Zsh executable to terminal multiplexers, including sessions whose account login shell is Bash.
- Keep desktop data search paths stable across user service manager reloads while retaining Flatpak exports.

## [0.2.2] - 2026-10-16

- Track published stable Foundation releases through the `latest-release` branch, keeping exact source and dependency pins in `flake.lock`.
- Advance the release branch only after publication, metadata validation and successful CI, with a manual recovery workflow.
- Support `nh home switch -u` in personal consumers and read the locked source when cached provenance is stale.
- Preserve release-channel declarations during staged updates and retain support for existing fixed-commit consumers.

## [0.2.1] - 2026-10-16

- Use `nix profile add` during Home Manager activation when supported, retaining compatibility with older Nix and legacy profiles.
- Preserve the flake-built package set and upstream activation ordering without changing dependency pins.
- Allow an explicit per-command build memory budget while retaining the 3 GiB default and job, core and swap limits.

## [0.2.0] - 2026-10-16

- Export a reusable Home Manager constructor, canonical catalog and offline consumer template.
- Keep personal profiles and modules separate from the Foundation source dependency.
- Add staged migration, bounded builds, release updates, backups and activation rollback.
- Supply profile, apply and release-notification commands from Foundation.
- Preserve workstation-specific Git snapshots in personal modules; no personal sources are defaults.

## [0.1.0] - 2026-10-16

### Added

- Home Manager flake extracted from Finite, intended as Finite's default Home
  Manager configuration while supporting standalone use, with pinned
  dependencies and source provenance in `ORIGIN.md`.
- Configurable Bluefin and Bluefin DX profiles for x86_64 Linux, six combinable
  roles, optional packages, and generic or Dell XPS 9350 Intel hardware modules.
- Desktop, Flatpak, Homebrew provider, shell and editor configuration, retaining
  the existing `finite-*` helper commands and profile schema.
- Staged Home Manager builds and a check-only apply mode before provisioning
  shared Homebrew tools and activating a generation.
- Fixture checks for Homebrew providers, Dell display policy and staged home
  application, plus Nix evaluation and activation-package build checks.
- GitHub CI with a required-check entry point, dependency update automation,
  and a validated draft release workflow with source archives and checksums.
- Apache-2.0 licensing, preserved third-party license notices, contributor and
  security guidance, and a release checklist.

### Compatibility

- Requires x86_64 Linux with Bluefin or Bluefin DX, Nix with flakes, and Homebrew
  at `/home/linuxbrew/.linuxbrew`; graphical helpers also need a desktop session.
- The example `finite` account in `profile.json` must be customized before use.
- Existing runtime names, profile schemas and `home.stateVersion` are preserved.
- Finite must adopt a reviewed release separately; this release does not change
  the consuming Finite repository.

[Unreleased]: https://github.com/closure-labs/foundation/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/closure-labs/foundation/compare/v0.5.1...v0.6.0
[0.4.1]: https://github.com/closure-labs/foundation/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/closure-labs/foundation/compare/v0.3.3...v0.4.0
[0.3.3]: https://github.com/closure-labs/foundation/compare/v0.3.2...v0.3.3
[0.3.2]: https://github.com/closure-labs/foundation/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/closure-labs/foundation/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/closure-labs/foundation/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/closure-labs/foundation/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/closure-labs/foundation/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/closure-labs/foundation/releases/tag/v0.2.0
[0.1.0]: https://github.com/closure-labs/foundation/releases/tag/v0.1.0
