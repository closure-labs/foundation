# Module architecture

Foundation keeps each feature's metadata, configuration and assets together. The same ordered dependencies drive Den home composition, pure catalog projections and CI selection.

| Directory | Owns |
| --- | --- |
| [flake](../modules/flake/) | Framework inputs, discovery, exports and templates |
| [home](../modules/home/) | Construction, startup, commands and activation |
| [profiles](../modules/profiles/) | Schemas, catalogs, generation and editing |
| [apps](../modules/apps/) | Individual applications, settings and recipes |
| [roles](../modules/roles/) | Bundles of capabilities shared across tasks |
| [capabilities](../modules/capabilities/) | Optional groups and their application dependencies |
| [hosts](../modules/hosts/) | Machine, CPU, GPU and model aspects |
| [providers](../modules/providers/) | Package sources, Homebrew, Flatpak and graphics |
| [ci](../modules/ci/) | Profile cases, build checks and dependency graph |

See the [generated diagram](ARCHITECTURE.md) for the data flow.

## Auditing composition and pins

- [Tack declarations](../.tack/pins.toml) and the generated lock supply the inputs to [flake-parts](../flake.nix). Tack pins Gen explicitly. The `check-tack-pins` flake check compares its revision with Den’s CI lock. Keep that dependency chain together when updating Den. Run `python3 tests/check-tack-pins.py flake.lock .tack/pins.toml .tack/pins.lock.json` after a pin update.
- [Feature discovery](../modules/flake/features/_loader.nix) validates IDs and cycles. [Selection](../modules/profiles/composition/_selection-normalized.nix) combines host, role and explicit roots. The resolver reads the resulting closure for previews and inventory. [Den aspects](../modules/home/construction/_aspects.nix) include those same dependencies. The home assertion compares actual membership with the closure.
- The [constructor](../modules/flake/exports/_api.nix) shares default package sets by system. Use `foundationPackageSets` in Home Manager apps and services so custom license policies still apply. Hardware tools receive `pkgs` from flake-parts through `perSystem`.
- [Public exports](../modules/flake/exports/default.nix) use `perSystem` for packages, apps and the CI shell. Add a command to `commands` once to expose it through both `nix build` and `nix run`. Keep the library, templates, aspect module and named home configurations at flake scope.

## Add a feature

1. Create a directory such as `modules/apps/example/`.
2. For an ordinary Nix package, use the [application helper](../modules/profiles/composition/_nix-application-feature.nix) in `_feature.nix`. Set `name` and `input`. Only specify `attribute` when the package name differs, as in [Jujutsu](../modules/apps/jj/_feature.nix). Set `graphical = true` for graphical apps such as [Blender](../modules/apps/blender/_feature.nix). The helper derives the ID, provider declaration, ordered dependencies and Home Manager module.
   For custom features such as [Firefox](../modules/apps/firefox/_feature.nix), keep the recipe explicit. Use a path-derived ID, pure metadata, ordered dependencies and a lazy `configuration` function.
3. Put private Home Manager modules and functions under `_` names, and supporting files under `_assets/`. Import-tree discovers public `.nix` files as flake-parts modules for exports such as packages and apps.
4. Declare dependencies in the feature that selects the new feature. The `_feature.nix` file makes it available through `lib.discoveredFeatures`. Profile roots determine activation.
5. Regenerate the graph and validate the change.

```sh
nix run path:.#write-ci-graph
nix develop --no-update-lock-file path:.#ci --command bash tests/ci.sh
bash tests/nix-check.sh
```

The pure [loader](../modules/flake/features/_loader.nix) rejects invalid IDs, missing dependencies and cycles. [Profile selection](../modules/profiles/composition/_selection.nix) provides roots for each schema. Home evaluation checks actual Den membership against that declared closure. Preserve explicit package ordering, shell initialization order and activation DAG edges when moving configuration.

## GNOME launchers

The [shared helper](../modules/profiles/composition/_application.nix) registers the final graphical Nix package with Home Manager. Use `graphical = true` and keep a working upstream desktop file. If the app lacks a readable name, the optional `label` defaults to the package picker label. Set `meta.mainProgram` on packages with multiple executables when a launcher needs to be generated.

During the profile build, [the launcher check](../modules/providers/graphics/_launchers.nix) preserves existing desktop IDs, user overrides and separate suite applications. It repairs missing fields or generates a missing launcher using the installed package and Xinux's pinned AppStream catalog. The last resort is GNOME's generic application icon. Software Center selections need a desktop entry or a matching desktop component. Host and Flatpak applications supply their own entries.

After linking the generation, Foundation links the merged profile’s desktop entries into `$XDG_DATA_HOME/applications`. GNOME watches this directory even when a Nix profile switch leaves its old directory monitor behind. The links use a Home Manager-owned profile alias under `foundation/gnome-profile`. Activation removes obsolete Foundation links, including on a switch away from GNOME. Personal launchers with the same desktop ID take precedence.

For a custom launcher, derive the desktop filename and toolkit-specific window identity from one ID. For example, Ungoogled Chromium uses that ID for both `--class` and `StartupWMClass`. Keep upstream IDs for other toolkits. An X11 class can legitimately differ from a Wayland ID.

Check the actual Wayland ID in a graphical session after changing a wrapper or updating a package. Start a fresh instance with its desktop command and close it after the main window appears. For example, from the repository root run

```sh
WAYLAND_DEBUG=client ungoogled-chromium --user-data-dir="$(mktemp -d)" about:blank 2>&1 |
  python3 tests/check-wayland-id.py ~/.nix-profile/share/applications/ungoogled-chromium.desktop
```

The check compares every reported ID with the filename and fails if none appear. Inspect multiple IDs individually for suites or helper windows. An existing process, D-Bus activation or XWayland can bypass the trace. The profile build cannot observe window IDs.

## Change an input

Declare source pins in `.tack/pins.toml`. Run
`nix run path:.#tack -- update <pin-or-group>` for a targeted update in a writable
checkout. For Den or the full core group, use
`python3 scripts/update-locks.py` instead: it keeps gen aligned with Den's tested
revision. Commit declarations and `.tack/pins.lock.json` together. The update
workflow validates those files before it proposes them.

The root `flake.lock` has no dependencies; it is not a second source of pins.
A consumer's lock still pins the Foundation checkout itself and any unrelated
personal dependencies. Foundation owns its nested pins, including when a
consumer selects its source through Tack. Keep that boundary for reproducible
updates and rollback. Do not regenerate or edit pins in the Nix store.

Tack groups are update units for source repositories. Profile package groups
are browsing categories, derived from existing capability membership where
possible. Add new capability IDs or standalone applications to the
[package group catalog](../modules/profiles/catalog/_package-groups.nix).
Do not make per-category Nixpkgs pins just to organize packages. Base derives
from the common capabilities already selected by every profile.

Consumer files remain `profile.json`, `customize.nix` and `modules/local.nix`. Keep the [public API](API.md) compatible and record user-facing changes in the [changelog](../CHANGELOG.md).

### Upgrade Tack

In a writable Foundation checkout, substitute a full reviewed upstream commit
SHA and run:

```sh
python3 scripts/update-locks.py --pin tack-tool --revision FULL_COMMIT_SHA
nix build --no-update-lock-file path:.#checks.x86_64-linux.check-tack-pins
```

The currently pinned tool prepares the new lock in a temporary directory. The
command reads the resolver and license from the exact hash-pinned source before
writing changes. Review the declaration, lock and vendored resolver together
in a dependency PR.
