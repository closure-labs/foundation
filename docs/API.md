# Public API

Import Foundation from a pinned flake input. The [consumer template](../templates/default/flake.nix) is the complete starting point.

## Construct a home

```nix
inputs.foundation.lib.mkHomeConfiguration {
  profile = builtins.fromJSON (builtins.readFile ./profile.json);
  modules = [ ./customize.nix ./modules/local.nix ];
  extraInputs = builtins.removeAttrs inputs [ "self" "foundation" ];
}
```

`modules` defaults to `[]` and `extraInputs` to `{}`. The constructor normalizes the profile and returns a Home Manager configuration. It does not activate it. The supported system is `x86_64-linux`.

New consumer scaffolds set `home.stateVersion` in `modules/local.nix`. Keep that assignment when updating Foundation. If you are adopting Foundation in an existing home, set its established state version in a personal module. Consumers without an explicit value use Foundation's `26.05` compatibility default. [Home Manager upgrade guide](https://nix-community.github.io/home-manager/usage/upgrading.html)

`extraInputs` adds unrelated personal inputs; it cannot replace any input name
already owned by Foundation, including `self`, Nixpkgs channels and Home Manager.
Collisions fail before home construction and list the conflicting names. For
example, rename a consumer's separate `nixpkgs` input to `personal-nixpkgs`, then
reference `inputs.personal-nixpkgs` from a personal module. This retains its
independent pin without changing Foundation's package sets. Personal module
overrides remain supported; shared pin changes belong in Foundation's source,
and license selection belongs in `packagePolicy` below. Existing consumers that
passed colliding names must rename those inputs or stop forwarding them, even
when an old alias pointed to the same source.

### Configuration root

NH and Foundation default to `home-manager` under the XDG config home. NH uses
Home Manager's evaluated `config.xdg.configHome`; the CLI resolves its runtime
path in this order:

1. A nonempty `FINITE_HOME_FLAKE_PATH`.
2. A nonempty `XDG_CONFIG_HOME`, followed by `/home-manager`.
3. `$HOME/.config/home-manager`.

For a fixed shared location, set the Home Manager option in a personal module:

```nix
foundation.configRoot = "/var/home/alice/configuration";
```

It must be an absolute string (not a Nix path copied to the store). Foundation
uses it for NH's default `programs.nh.homeFlake` and exports
`FINITE_HOME_FLAKE_PATH` for its helpers. With `null` (the default), Foundation
does not export that override, so runtime XDG changes keep working. Explicit
`programs.nh.homeFlake` settings remain available for intentional NH-only use;
`NH_HOME_FLAKE` and `NH_FLAKE` retain NH's native semantics and are not interpreted
as writable paths by Foundation. No existing files are moved or migrated.
### Shared package policy

`mkHomeConfiguration` also accepts a typed `packagePolicy` before any package
sets are constructed. It applies to Foundation's stable, weekly and unstable
Nixpkgs imports. Unfree packages are **allowed by default**:

```nix
packagePolicy = {
  unfree = "allow"; # "allow", "deny", or "allowlist"
  allowedUnfreePackages = []; # only valid with "allowlist"
};
```

For a restrictive configuration, set `unfree = "deny"`, or use `"allowlist"`
with version-independent Nixpkgs names such as `allowedUnfreePackages = ["steam"]`.
Unfree dependencies must also be listed. A rejected selected package fails
evaluation with a policy-specific error; Foundation never silently drops its
application or service. Unknown options, invalid modes and non-string names fail
before package construction. In impure evaluation, restrictive modes reject
`NIXPKGS_ALLOW_UNFREE=1` with instructions to unset it, because Nixpkgs otherwise
bypasses license predicates. Do not set this policy in a Home Manager module:
that is too late to change the package sets passed to Home Manager.

Personal Home Manager modules receive `foundationPackageSets` with `nixpkgs`,
`nixpkgs-weekly`, `nixpkgs-unstable` and `nixpkgs-desktop` attributes.
The desktop snapshot supplies Zenity until the shared channels provide FFmpeg with both CVE-2026-135736 and CVE-2026-135743 fixed and the desktop closure check passes.
Use the shared channels for personal packages
that should follow the same policy. Explicitly importing a raw input or using
its `legacyPackages` bypasses Foundation's policy. Existing personal files are
preserved. The consumer template uses Nami for applications.
The policy checks Foundation's known unfree Nami applications at evaluation time.
For additional `softwarePackages`, a restrictive policy requires a matching
derivation in Foundation's stable Nixpkgs. The Nami catalog is versioned
independently. Nix cannot enforce this policy on its transitive dependencies,
personal Nami files, Homebrew, Flathub or independently supplied inputs.

### Appearance presets

`foundation.lib.stylixProfiles` exports the standalone Home Manager modules for Foundation Slate, Catppuccin Mocha, Gruvbox Dark Hard, Vates Dark and Darcula. The same modules are available through `foundationThemes` in personal Foundation modules. [Choose a dark preset](CONFIGURATION.md#dark-gnome-appearance)

## Catalogs and profiles

| Entry point | Purpose |
| --- | --- |
| `lib.catalog` | Domain catalog |
| `lib.homeCatalog` | Current schema-4 home catalog |
| `lib.homeCatalogForSchema 4` | Schema-4 catalog (other profile schemas are rejected) |
| `lib.mkHomeCatalog { domainCatalog = …; schema = 4; }` | Project a supplied domain catalog |
| `lib.normalizeProfile profile` | Validate and canonicalize a schema-4 profile |
| `lib.resolveProfile profile` | Resolve schema-4 applications, providers and capabilities |
| `lib.namiFor profile` | Render the pure profile as `user`, `setup` and sorted `sources` |
| `lib.hosts` | Host choices and pure normalization |
| `lib.profileCapabilities` | Supported initialization, normalization, editing and writing schemas |
| `lib.profileChanges.preview { profile = …; }` | Versioned, non-activating change preview |
| `lib.profileDrafts` | Schema-4 composition resolver; see [Migration](MIGRATION.md#integration-api) |

For a home with custom modules, read `home.config.foundation.nami.manifest`
to include their contributions. The `nixpkgs`, `formula`, `flathub` and `nami`
lists under `foundation.nami` merge across Den aspects. See [Nami](NAMI.md)
for the host module, activation and account file ownership.

Schema 4 lists roles, packages and hardware once at the top level. These choices apply across foundations. Each role lists its capabilities. Combine them with `hostRoleCapabilities` for the selected foundation or use `lib.resolveProfile` to inspect the effective choices. The repeated compatibility lists and role classifications have been removed.

The catalog envelope version and profile schema are distinct. Read `profileSchema` and `profileCapabilities` when selecting a writer or editor; do not infer support from the envelope version. Only schema-4 home profiles are supported; older consumers must replace their profile before updating (see [Migration](MIGRATION.md)).

The current catalog adds `packageGroups`, keyed by IDs such as `base`,
`office` and `media`. Each group includes its label, display order,
common-profile flag, application IDs, selectable capability and package IDs,
and the graphical, binary, service and font subsets. Package and
capability records reference their category with `group`. These fields are
additive and do not add a profile schema field or change activation.
The `base.desktopApplications` map identifies the Base entries brought in by
each desktop. `resolveProfile` reports the provider for the declared platform,
including `host` for apps supplied by the image.

Change previews accept optional `roles`, `packages` and `capabilities` arguments. They describe changes; the controller owns approval, building and activation. The CLI's approval token binds the preview to its exact configuration and locked source.

The pure entry points under [lib/](../lib/) remain compatible façades over feature-owned implementations. Profile generation evaluates bundled normalization without evaluating the full flake or fetching Nixpkgs.

## Packaging and modules

`lib.mkApplications { pkgs = …; }` packages the Foundation helpers. `lib.mkConsumerTemplate { pkgs = …; }` creates the consumer scaffold. Both accept an optional `releaseInfo` and default to `lib.sourceInfo`, which records `schema`, `compatibility`, `version`, immutable `rev`, `narHash` and `lastModified`. The installed `foundation home init` command and the exported `home-init` app use this same source metadata to initialize a fresh consumer. An immutable revision and content hash are required. Staged main adoption also records `upstreamCI` with the workflow, run ID, attempt and URL, then revalidates it before activation.

Hosts that selected a published release can pass `releaseInfo` with `releaseTag = "vX.Y.Z"` matching `version`. Foundation sources advertising `releasePins = 1` declare that tag in the scaffold and lock the supplied revision and content hash. A staged release update also records `upstreamRelease` with the GitHub release ID and URL and revalidates it with `upstreamCI` before activation.

Main-tracking consumer declarations use `github:closure-labs/foundation/main`; their lock node retains `original.ref = "main"` alongside immutable `locked.rev` and `locked.narHash`. Foundation owns its nested dependency graph. Do not override its Nixpkgs or Home Manager pins with consumer-level follows; unrelated personal inputs remain separately owned. See [updates](ACTIVATION.md#update-foundation) for explicit adoption and qualification.

`flakeModules.aspects` retains the exported aspect module and existing `features.*` aliases. `lib.ciPlans` exposes full and automation check selections. `lib.ciGraph` exposes the versioned dependency manifest, while `lib.discoveredFeatures` lists registered features. Registration alone does not activate them.

### Dakota AppArmor

`den.aspects.foundation."home/apparmor"` is a dependency of
`hosts/os/bluefin-gnomeos`. Image builds can read the same policy from
`foundation.lib.dakotaAppArmor` without constructing a home. It exports
`kernelArgument`, `service`, `requiredProfiles`, `includeDirectory` and
`tmpfilesRule`.

```sh
nix eval --json path:.#lib.dakotaAppArmor
nix build path:.#dakota-apparmor
nix build --no-link path:.#checks.x86_64-linux.apparmor-aspect
```

For a Dakota bootc image, overlay the package's `usr/` on the build root
before sealing. It contains a kernel argument fragment and a drop-in for the
vendor's enabled `apparmor.service`. The drop-in runs the vendor tmpfiles
rule for the snap-confine include directory before profile loading on a
fresh disk. Dakota supplies the parser, profiles and tmpfiles rule.

Use exactly one `security=apparmor` argument. Replace equivalent local
fragments when adopting this package, including any existing selector
in a combined bootc fragment. This selects the same security module as the
[GNOME OS signed add-on](https://gitlab.gnome.org/GNOME/gnome-build-meta/-/blob/ec1fa27342c4f5ae018fe2f06b20d6756ff98a13/elements/gnomeos/signed-boot.bst#L57-62).
Verify the sealed command line and signature in the image pipeline.

On the booted UKI, run the trusted
`packages.x86_64-linux.dakota-apparmor-verify` executable
`bin/foundation-dakota-apparmor-verify --verify` from a context with access to
the kernel's policy state. It requires the selector, live module, enabled
and active service, kernel enforce mode and exact enforcing entries for
`ping` and `/usr/lib/snapd/snap-confine`. Missing evidence fails the check.
It reads live state only and cannot attest the signature or prove that all
profiles are enforcing. [Desktop activation](ACTIVATION.md#apparmor-on-dakota)
uses a separate unprivileged mode.

See [module ownership](MODULES.md) for implementation conventions and [CI](CI.md) for graph validation.
