# Migration

Use this guide when moving to Nami, adopting Foundation in an older home configuration or replacing an unsupported profile. For routine updates, see [Activation](ACTIVATION.md#update-foundation).

Before starting, back up your personal files and application data. Run commands as your desktop user. Build checks do not activate changes.

## Move a schema-4 profile to Nami

Keep `profile.json`, `customize.nix`, `modules/local.nix` and your existing
`home.stateVersion`. Shared selections still come from the same roles,
capabilities and packages. The **Additional tools** checklist now groups
equivalent choices and hides tools supplied by your roles and machine.

1. Review the [host requirements](NAMI.md#prepare-the-host). The Nami daemon and
   shared graphics configuration need to be ready before the first switch.
   A standalone Nami installation that already owns the graphics links must
   be reconciled with the host module before it can take over.
2. If you already use Nami, back up `user.nami` and its adjacent `nami.lock`.
   Find the active file with `nami config --user path`. Keep your own entries.
   Foundation adds `./foundation.nami` to the package list. If you already
   have a personal file by that name, rename it and adjust any references
   before the first switch. See [account setup](NAMI.md#apply-the-accounts-packages)
   for an older YAML configuration or a file that already includes a set.
3. Review the personal module changes below. Then use
   [the staged updater](ACTIVATION.md#update-foundation) on the appropriate
   release line. A consumer that already imports Foundation does not need
   `home migrate`. Tack resolves the selected Foundation source in isolation.
   Your personal flake still records the exact revision in `flake.lock`.
4. Check `foundation home software inventory` and `nami list`. Restart your
   desktop session if applications or terminal commands are missing. Review
   application data and default handlers before manually removing old copies.
   [Nami version upgrades](ACTIVATION.md#update-application-versions) are
   separate from Foundation updates.

### Review personal modules

| Previous setting or selection | What to change |
| --- | --- |
| Xinux Software Center | The obsolete `xinux-software-center` ID in `packages` is accepted and removed during normalization. Keep `softwarePackages`. Nami now installs those Nixpkgs attributes except when supplied by the host or Foundation itself. |
| `home.packages` for ordinary applications | Move the Nixpkgs attributes to `foundation.nami.nixpkgs` or your personal `user.nami`. Keep custom derivations in `home.packages` when you need a store path. |
| Home Manager `programs.*` modules | Keep personal settings. For programs supplied by Nami, disable a duplicate package install where the module supports that option. Firefox uses `programs.firefox.package = null;`. |
| `services.flatpak.packages` | A list of IDs is forwarded to `foundation.nami.flathub`. Convert structured entries to IDs and review other `nix-flatpak` options manually. |
| `config.lib.nixGL.wrap`, `wrapOffload` and custom Foundation launchers | Remove references to retired wrappers. Use the package’s desktop entry and the host’s shared graphics libraries. |
| `foundation.firefox.enableNativeCompanion` and `firefox-nix` | Remove the option and update shortcuts. Dakota keeps its system Firefox Flatpak. A native browser profile and a Flatpak profile have separate data directories. |
| `foundation.ungoogledChromium.useXWayland` and Intel IPU browser launch flags | Remove the old option and custom launch flags. On IPU7 machines, Foundation sets [PipeWire camera defaults](CAMERA.md#browser-capture) in Firefox and Google Chrome while preserving explicit choices. |
| 1Password browser helper | A Nami selection alone cannot supply the immutable package needed by the privileged helper. Review [browser integration](CONFIGURATION.md#graphics-and-browser-settings) before switching. |

## Replace an unsupported profile

Foundation accepts only schema-4 home profiles. Older profiles are rejected before building or activating; they are not silently reinterpreted. The former `--migrate-profile` conversion option is no longer available.

Before updating an older consumer, back up `profile.json`, personal modules and application data. Generate a fresh schema-4 profile with `foundation home profile`, then deliberately reselect roles, packages, capabilities and host settings. Preserve custom fields only after reviewing their meaning in the new format. Do not merely change the schema number: application providers and defaults differ.

### Moving from schema 3

Use the schema 4 generator from the new Foundation revision. Keep your backup separate from the new profile. Update the consumer's Foundation pin and profile together before checking the result.

| Old role | Schema 4 selection |
| --- | --- |
| `developer`, `support` | Keep the same role |
| `family`, `sales` | Select `productivity` once |
| `it` | Add the `remote-desktop` capability |
| `media` | Add `playback` |
| `creative` | Add `image-editing` |
| `gaming` | Add `casual-games` |
| `trainer` | For the same tools, add `office`, `presentations` and `image-editing` |
| `executive` | For office and mail, select `productivity` |

Remove `trainer-links` and `executive-links`. The Grist and Vates Notes launchers are retired. Personal modules that inspect role flags should use `FINITE_ROLE_PRODUCTIVITY` for office and mail. Catalog consumers can read the flat `roles` map and drop the old Personal and Professional classifications.

Review the resulting configuration with `foundation home check` before applying it. Existing unmanaged Flatpaks and their data are retained; application data is not copied to native packages automatically. Verify exports, account sync and desktop defaults before removing an old provider yourself.

## Adopt Foundation in a legacy configuration

This is separate from changing the profile schema:

```sh
foundation home migrate --check
foundation home migrate
```

Use the helper bundled with Finite to inherit the image's selected maintenance branch or release tag. For a standalone migration without an installed helper, run `nix run github:closure-labs/foundation/main#home-migrate -- --check` first, then repeat without `--check` to migrate to `main`.

Migration adopts Foundation's dependency pins while preserving your profile, personal modules and unrelated additional inputs. Modified upstream modules, custom output functions, Git checkouts, symlink roots and conflicting personal `nixGL` inputs may require manual migration. Other retained input names that collide with Foundation's inputs (for example `flake-parts` or `import-tree`) also require the rename described below; migration does not rewrite personal module references.
Personal native inputs that follow a Foundation dependency need an explicit
personal pin or a follow within their own consumer flake before migration.
Foundation exposes its Tack dependencies to Home Manager modules as `inputs`.

Foundation reads its own Tack files from the pinned Foundation source.
The consumer flake does not need a local `.tack/`; a personal Tack directory,
if present, is left alone. Run Home Manager as the workstation account, not
with `sudo`. If the updater reports a permission error, check the reported
path and any symlink target before changing permissions. Do not change
ownership or permissions in `/nix/store`.

## Move an older consumer onto main

Standalone consumers default to `github:closure-labs/foundation/main`. If your Finite configuration already imports Foundation and its `foundation.json` specifies `upstreamBranch`, follow [Repair an older Finite declaration](ACTIVATION.md#repair-an-older-finite-declaration) to stay on that maintenance branch. You do not need to run `home migrate`.

The former `latest-release` branch is no longer advanced by this repository's publishing workflow. Existing lock files still identify immutable sources. The staged updater migrates a supported standalone `latest-release` declaration to `main` when you explicitly apply an eligible update. Older installed helpers may still use the old release-only discovery, so use the manual route below to adopt this behavior.

To deliberately opt an existing tag or fixed-commit consumer into main tracking, change its Foundation URL in `flake.nix` to:

```nix
inputs.foundation.url = "github:closure-labs/foundation/main";
```

Then update the input, review the lock diff, build and apply:

```sh
cd ~/.config/home-manager
nix flake update foundation
foundation home check
foundation home apply
```

This manual path resolves current `main` without the staged updater's CI qualification. Review its exact commit and successful CI before applying. Retain your previous lock and personal files for recovery. Existing local Git pins remain manually maintained and are never silently migrated to GitHub.

## Integration API

`lib.profileDrafts` resolves schema-4 selections. `lib.profileChanges.preview` accepts optional `roles`, `packages` and `capabilities` for a schema-4 source. Previewing does not write or activate a profile; the controller owns approval, building and activation. The catalog envelope version is separate from the profile schema. See [Public API](API.md).

### Keep personal inputs separate from Foundation-owned pins

`mkHomeConfiguration.extraInputs` now rejects names already owned by Foundation,
instead of silently replacing those inputs. Consumers that only forward unrelated
inputs need no change. If your consumer forwards `nixpkgs`, `home-manager`,
`flake-parts` or another owned name, stop forwarding it when it was only an alias. For an
independent personal dependency, rename it (for example `personal-nixpkgs`) and
update personal modules to reference that name. This applies even when the old
alias pointed to the same source. Keep shared pin changes in Foundation's source;
use the constructor's `packagePolicy` for license selection. See the
[constructor API](API.md#construct-a-home) for the supported arguments.

## Adopt the Foundation command interface

The installed `finite-*` helpers are replaced by `foundation home <action>`. Update shell aliases, scripts and external launchers before removing the old generation. For example, `finite-home-update` becomes `foundation home update`, `finite-home-apply --check` becomes `foundation home check`, and `finite-configure` becomes `foundation home configure`.

Before the new command is installed, run a reviewed Foundation checkout directly: `nix run path:.#foundation -- home check`. Activate that source through your normal pinned-input update process. Existing environment variables and consumer metadata retain their compatibility names.
