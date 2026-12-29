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
- The [constructor](../modules/flake/exports/_api.nix) shares the package sets needed by Home Manager and bootstrap tools. Declare application names in the Den features. Nami resolves the application packages.
- [Public exports](../modules/flake/exports/default.nix) use `perSystem` for packages, apps and the CI shell. Add a command to `commands` once to expose it through both `nix build` and `nix run`. Keep the library, templates, aspect module and named home configurations at flake scope.

## Add a feature

1. Create a directory such as `modules/apps/example/`.
2. Import the [application helper](../modules/profiles/composition/_application.nix) from `_feature.nix`. Set `name`, specify `attribute` when the Nixpkgs attribute differs as in [Jujutsu](../modules/apps/jj/_feature.nix), and set `graphical = true` for desktop apps. Use `settings` for an optional Home Manager module as in [Firefox](../modules/apps/firefox/_feature.nix). Supply `package` metadata for a separately selectable tool.
3. Put private Home Manager modules and functions under `_` names, and supporting files under `_assets/`. Import-tree discovers public `.nix` files as flake-parts modules for exports such as packages and apps.
4. Declare dependencies in the feature that selects the new feature. The `_feature.nix` file makes it available through `lib.discoveredFeatures`. Profile roots determine activation.
5. Regenerate the graph and validate the change.

```sh
nix run path:.#write-ci-graph
nix develop --no-update-lock-file path:.#ci --command bash tests/ci.sh
bash tests/nix-check.sh
```

The pure [loader](../modules/flake/features/_loader.nix) rejects invalid IDs, missing dependencies and cycles. [Profile selection](../modules/profiles/composition/_selection.nix) provides roots for each schema. Home evaluation checks actual Den membership against that declared closure. Preserve explicit package ordering, shell initialization order and activation DAG edges when moving configuration.

## From a profile to Nami

Den follows each aspect's `includes`. The base supplies common capabilities,
the selected preset supplies its OS aspect, roles include capabilities, and
capabilities include applications. A user may also select an application
directly. Package groups order the picker and never add dependencies.
The `den.aspects.features` namespace exposes `foundations`, `roles`,
`capabilities` and `apps` by their catalog names. These aliases refer to the
same discovered aspects as the profile constructor.

Each selected application contributes its attribute to
`foundation.nami.nixpkgs` unless the image supplies it. Verify the identity
of the package in the signed catalog. For missing binaries use
`source = "formula"` and for missing desktop apps use `source = "flathub"`
with the Flatpak ID. Use `source = "nami"` for Nami's own recipes.
Fallbacks are explicit so a temporary download error cannot change providers.

The [renderer](../modules/providers/nami/_render.nix) deduplicates and sorts
each source and rejects cross-source name collisions. For a profile alone,
`foundation.lib.namiFor profile` previews the result without Home Manager.
The evaluated home includes personal module additions. Inspect it from a checkout
with the following commands.

```sh
nix eval --raw path:.#homeConfigurations.finite.config.foundation.nami.manifest.user
nix eval --json path:.#homeConfigurations.finite.config.foundation.nami.manifest.sources
```

The [activation step](../modules/providers/nami/_activate.py) adds the generated
set to the editable account. Nami supplies executables and desktop files.
[Host setup](NAMI.md) supplies a common graphics driver path for every app.

## Change an input

Declare source pins in `.tack/pins.toml`. Run
`nix run path:.#tack -- update <pin-or-group>` for a targeted update in a writable
checkout. For Den or the full core group, use
`python3 scripts/update-locks.py` to keep Gen aligned with Den's tested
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
