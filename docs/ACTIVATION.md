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

## Choose a login shell

Run `cat /etc/shells` to see the login shells approved by your host. In
`~/.config/home-manager/customize.nix`, set the name of an installed shell
inside the module. For example, if the list includes `/usr/bin/fish`, use

```nix
foundation.defaultShell = "fish";
```

Use `"bash"`, `"zsh"` or another listed name in the same way. Run
`foundation home apply` from a terminal as your desktop user. The host's
`chsh` command may ask for your account password. Sign out and back in,
then check the last field of `getent passwd "$(id -un)"`. Foundation's
Developer and Support profiles respect the selection. A custom terminal
startup command can still override it.

If a shell is missing, ask an administrator to install it system-wide
using the host's package manager. The administrator can then register
its stable executable path with the distribution's `add-shell` utility
or add it on its own line in `/etc/shells` if the distribution supports
that. On NixOS declare it in `environment.shells`. Keep user-writable
profile paths and temporary Nix store paths out of this file.

The default `null` leaves the account alone. To undo a switch, apply
the previous shell name first. Setting it back to `null` or rolling
back to an unmanaged generation stops managing the shell and preserves
the current account setting.

## Update application versions

An ordinary switch asks Nami to check and apply your `user.nami`, including
the package set generated from the Foundation profile. Nami keeps existing
versions in `nami.lock` and resolves new selections. Review the account
configuration and available changes before requesting an upgrade.

```sh
nami config --user path
nami list
FOUNDATION_NAMI_UPGRADE=1 foundation home apply
```

The last command refreshes Nami’s catalog and runs `nami apply --user --upgrade`
during activation. **This can upgrade personal packages too.** Leave the
variable unset for a normal switch. A build or preview alone never runs
the Nami activation step. See [package selection](CONFIGURATION.md#manage-applications-with-nami)
to add or remove a package.

## Update Foundation

```sh
foundation home update --check
foundation home update
```

Foundation installs Tack by default. The status and update commands run
`tack update foundation` in a temporary project for just the requested
branch or tag. They leave your own `.tack` directory alone. To update
Foundation’s internal dependencies, maintainers work in a
[Foundation checkout](MODULES.md#change-an-input).

Standalone configurations follow `main` by default. Finite can select a maintenance branch such as `release-0.6` in the image's Foundation metadata. The generated `flake.nix` and `flake.lock` record that branch. `foundation home status`, desktop notifications and both update commands check the same branch. Exact [release tags](#select-a-published-release) and [local Git pins](CONFIGURATION.md#pin-a-source-checkout) have separate update policies.

`--check` reports the candidate without building or writing your configuration. The second command resolves the branch again, then stages, builds and activates an eligible revision while preserving personal modules and additional inputs. Two commits can share a version number. Branch updates require a forward commit and a successful CI run for that exact push on that branch. A failed or pending run stops the update. The updater rejects version downgrades and changes outside the selected maintenance line.

The consumer’s `flake.lock` records the branch in `original.ref` and Tack’s
verified commit and content hash in `locked.rev` and `locked.narHash`.
Foundation reads its own dependency pins from that commit. The Home Manager
build uses the staged lock without refreshing inputs. The staged updater checks the resolved input against the reviewed revision and its dependency graph before building. It rejects a changed revision or consumer `follows` overrides of Foundation-owned inputs. After the build and again after generation preparation, it verifies the same CI run and attempt. A changed CI result aborts the update and leaves your configuration intact.

### Repair an older Finite declaration

Some older Finite configurations record `"upstreamBranch": "release-0.6"` in `~/.config/home-manager/foundation.json` but declare `main` in both `flake.nix` and `flake.lock`. When the receipt matches the locked source, the updated helper uses the recorded branch and repairs the declaration during an explicit update. The repair can appear as an update even when the commit is unchanged.

If the installed helper still checks `main`, first verify that the [release-0.6 branch](https://github.com/closure-labs/foundation/tree/release-0.6) includes the branch-aware helper and its exact commit has [passed CI](https://github.com/closure-labs/foundation/actions/workflows/check.yml?query=branch%3Arelease-0.6+event%3Apush). For a home with that matching receipt, preview the repair as your desktop user.

```sh
nix run github:closure-labs/foundation/release-0.6#home-update -- --check
```

Confirm the preview names `release-0.6`. Repeat without the trailing `--check` to apply it. Verify that both the Foundation URL and the lock's `original.ref` now select `release-0.6`. If your image still supplies the older command, continue using the updated helper until the image provides it.

### Update a manually maintained flake

Run `foundation home update --check` from your desktop account. If the
preview matches the intended channel, run `foundation home update`. A
supported exact-commit pin stays an exact pin at the new qualified revision.
Commit the reviewed `flake.nix`, `flake.lock` and source receipts together.
For a local checkout, follow [pinning a checkout](CONFIGURATION.md#pin-a-source-checkout).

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

On Intel IPU7 machines, activation sets [PipeWire camera defaults](CAMERA.md#browser-capture)
in Firefox and Google Chrome. If either browser is running, quit it completely
and reopen it so the settings take effect.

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
- **Nami failure.** Check the reported file and line with `nami check "$(nami config --user path)"`. Keep personal changes in `user.nami`. If you edited the generated `foundation.nami`, save those changes elsewhere before reapplying the profile. Use `nami history` to inspect previous changes.

Keep application-specific backups when changing providers. A Home Manager
rollback cannot restore app data or guarantee reversal of side effects from
other package managers.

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
