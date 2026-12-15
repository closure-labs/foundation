# Activation, updates and recovery

Run these commands as your desktop user. Foundation's staged commands build a candidate before replacing configuration files and activating it.

## Build, then activate

After editing your personal files:

```sh
foundation home check
foundation home apply
```

Foundation uses `nh home build` with the staged flake and the profile username. In a terminal, nh 4.5 or newer shows its built-in progress monitor. Apply uses `nh home switch` on the prepared store path so it activates that exact generation.

The check builds without installing. Apply runs any preparation required by the selected host profile, backs up the configuration and activates the built generation. Foundation keeps the candidate rooted in the Nix store through preparation, activation and any rollback. Preview role or capability changes with `--preview`. [Configuration](CONFIGURATION.md)

## Update Foundation

```sh
foundation home update --check
foundation home update
```

For a configuration that follows `main`, the first command checks the latest branch revision. The second stages, builds and activates an eligible revision while preserving personal modules and additional inputs. The staged updater requires successful canonical CI for that exact commit. Pending or failed CI is not permission to adopt a different, older candidate. Updates are identified by commit, so two commits with the same version number can still be distinct updates. A version downgrade or non-forward history requires manual review rather than automatic adoption.

Consumer flakes normally declare `github:closure-labs/foundation/main`. Their `flake.lock` retains `original.ref = "main"` but pins the selected `locked.rev` and `locked.narHash`, together with Foundation's own dependency graph. A build or activation does not silently follow later changes to `main`. The staged updater qualifies a resolved branch revision, then updates only the staged Foundation input. If the branch moves during resolution, it rejects the mismatch rather than building an unreviewed revision. It builds only the verified immutable lock. After building, and again after generation preparation, it requalifies the same commit and CI run/attempt before activation. A rerun or changed CI proof aborts without committing the staged configuration. Once the lock is verified, a later main advance does not substitute a new candidate; the frozen candidate must still retain its original successful CI proof. It does not replace Foundation-owned dependency pins with consumer `follows` overrides.

You can update a manually maintained flake directly with nh.

```sh
cd ~/.config/home-manager
nh home build . --update-input foundation
foundation home apply
```

Review the lock diff before applying. This direct nh command does not perform the staged updater's CI qualification, backups or personal-input preservation checks. Commit your reviewed `flake.nix` and `flake.lock` together. An exact commit remains valid for manual pinning. If you run the staged updater on a supported exact-commit pin, the next qualified `main` revision is also recorded as an exact commit.

### Select a published release

```sh
foundation home update --version vX.Y.Z --check
foundation home update --version vX.Y.Z
foundation home status
```

Replace `vX.Y.Z` with the published tag you want. Foundation checks that the release is immutable, that its tag resolves to the same version in the source, and that the original tag-push workflow qualified that exact commit. It preserves the version tag in `flake.nix` and the verified commit and content hash in `flake.lock`. Plain `foundation home update` holds a release pin until you select a version explicitly. Status reports the tag and locked commit. You can explicitly advance within a maintenance line or to another line when the selected version is equal or higher and contains the installed commit in its history. Foundation preserves personal inputs. Use a manual flake pin for releases published before release-aware home updates, including `v0.5.1`.

GitHub's `/releases/latest` URL points to the release maintainers designate as **Latest**. An older line can publish a patch while that URL stays on the current release. The updater uses the exact tag you supply. See [Releasing](RELEASING.md), [Nix flake references and lock files](https://nix.dev/manual/nix/2.22/command-ref/new-cli/nix3-flake) and [GitHub release links](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases).

Explicit local Git pins remain manually maintained. See [pinning a checkout](CONFIGURATION.md#pin-a-source-checkout).

For older configurations and profile formats, follow [Migration](MIGRATION.md).

## Use Home Manager directly

For an existing personal flake:

```sh
cd ~/.config/home-manager
nh home build
nh home switch
```

These use the direct build and activation path. Foundation's staged commands also run host preparation and back up consumer files.

On GNOME, activation checks the inherited D-Bus address before applying dconf settings. If the address is missing or stale, it tries the account's live user bus. When neither is reachable, Home Manager can use its private bus. This lets a desktop user reapply settings from SSH while GNOME is running.

For Intel IPU7 cameras, see [Camera diagnosis and repair](CAMERA.md).

## AppArmor on Dakota

The `bluefin-gnomeos` preset includes the `home/apparmor` Den aspect. After
linking the generation and before reloading user services, it checks whether
the running kernel has selected AppArmor and the system loader is enabled
and active. Stock Dakota can leave AppArmor off. The check stays quiet in
that case. It warns if a boot requesting AppArmor did not activate it or if
the loader status cannot be confirmed. Dry runs skip the check.

A desktop account can usually read module status but cannot inspect the
enforcement mode or list loaded profiles. An active loader alone cannot
establish which programs are confined. Dakota supplies profiles for programs
such as `ping` and `snap-confine`. It has no dedicated Nix daemon profile.
Keep Nix service isolation and sandboxing in place for both providers.

Set `foundation.apparmor.enable = false;` in `customize.nix` on this preset
to skip the advisory. Neither setting changes the host's boot arguments,
services or policy. Activation never calls `sudo` or `updatectl`. The
[independent image check](API.md#dakota-apparmor) requires the live enforcing
profiles. The SELinux advisory remains available on hosts using SELinux.

## SELinux hosts

Foundation's `home/selinux` Den aspect checks the running kernel's SELinux mode
during Home Manager activation. It is active for both enforcing and permissive
hosts and is silent when SELinux is disabled or no SELinux interface is visible.
The mode comes from `selinuxfs`, with the host's `getenforce` as a fallback.

After linking the generation and before Home Manager reloads user services,
Foundation runs the host's `restorecon` in dry-run mode for the home directory
and existing XDG configuration, data, user-service and launcher directories
inside the home. The check handles OSTree's home symlink, flags `default_t`
and `unlabeled_t` contexts on those directories, and compares them with the
installed policy without a recursive scan. Reported differences and tool
errors are advisory. Finite's system policy and persistent Nix store labels
are managed by the OS. Guest qualification also needs to exercise the programs
and services under enforcing SELinux.

Set `foundation.selinux.enable = false;` in `customize.nix` to disable this
activation check. `nix build path:.#checks.x86_64-linux.selinux-aspect` exercises
the Den wiring and simulates the runtime modes and host tools.

## Recover from a failure

- **Build failure:** the candidate is not activated. Read the error, correct the configuration or retry after a network outage, then run `--check` again.
- Foundation requests a user scope with 5 GiB of memory, 512 MiB of swap and one CPU's worth of time for the Nix client. The host needs to delegate the corresponding cgroup controllers to enforce those limits. Foundation also requests one Nix job and one build core. On multi-user Nix, the Nix daemon runs store builds outside the client's scope. If the user journal confirms that the client ran out of memory, retry with `FOUNDATION_BUILD_MEMORY_MAX=6G foundation home check`. [Nix multi-user mode](https://nix.dev/manual/nix/2.34/installation/multi-user)
- **Interrupted download:** Home Manager realization has one 60-minute deadline, including up to three attempts for eligible transport failures. Authorization, integrity, evaluation, builder and signal failures end realization. Activation runs only after realization succeeds.
- **No space left on device.** Run `foundation home storage` to check available space and see whether home and the Nix store share a Btrfs filesystem before reclaiming space. [Storage diagnostics and maintenance](STORAGE.md)
- **Activation failure:** Foundation restores configuration entries and attempts to reactivate the previous generation. Inspect the error and retained `home-manager.previous.*` backups next to your configuration before another attempt.
- **Managed Flatpak reconciliation incomplete:** The Home Manager switch can complete while the managed user apps are missing. Check `journalctl --user -u flatpak-managed-install.service`. After addressing the cause, retry with `systemctl --user start flatpak-managed-install.service` or reapply the profile.

Homebrew and Flatpak side effects are not transactional. Restoring a source lock or Home Manager generation does not restore application data; retain application-specific backups when changing providers.

## Optional stage timings

Set `FOUNDATION_TIMINGS=1` on an existing staged command to emit versioned timing
records on stderr. For example, `FOUNDATION_TIMINGS=1 foundation home check`
measures a check without activation. Instrumentation is disabled by default and
does not add a second initialization, evaluation or build invocation.

Each `FOUNDATION_TIMING ` line contains JSON with schema, kind, a fixed stage
name, UTC start time, elapsed seconds, outcome and subprocess status when known.
It excludes paths, usernames, commands, output and environment values, and grants
no publication authority. Failed and interrupted stages retain partial elapsed
time. Diagnostic write failures preserve the underlying operation's outcome.

Stages distinguish profile validation, Home Manager realization, Brew policy
evaluation, Brew bootstrap, activation and rollback activation. Initialization,
Brew provisioning and commit/activation totals contain nested stages: do not add
them together as independent cost. Realization includes Nix's internal
evaluation, fetch, build and retry waits; this first instrumentation does not
claim a separate duration for each. Flatpak work remains inside activation.
Unknown internal breakdowns must remain unknown until separately instrumented.
Resource limits, command arguments, personal configuration and activation order
are unchanged. CI consumers must bind any collected records to their native
guest/job evidence and selected Foundation release before using them in reports.
