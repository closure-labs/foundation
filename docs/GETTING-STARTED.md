# Getting started

Foundation creates a personal Home Manager flake at `~/.config/home-manager`. It installs user applications and settings without replacing the operating system.

## 1. Check your host

Before activating a home, [prepare Nami and system graphics](NAMI.md). The
optional System Manager configuration provisions the daemon and graphics
on an existing Nix host. A profile preview or build can run without them.

Use an x86_64 desktop account, a graphical session, and Nix with `nix-command` and `flakes` enabled. The desktop session and its systemd user manager need a persistent, host-visible `/nix/store`. An isolated Toolbox or rootless store can generate profiles, but native activation requires host-visible generation paths.

| Preset | Image and setup |
| --- | --- |
| `finite` | Fedora-based Finite and Finite Dev. The image owns the persistent Nix store and first-login setup. |
| `bluefin-gnomeos` | GNOME OS-based Bluefin and images built on it. Requires a persistent host-visible Nix store and daemon. The Developer role uses the image’s Ghostty and preserves its settings. |
| `bluefin` / `bluefin-dx` | Bluefin Classic and existing Classic DX images. Provision host-visible Nix and retain Bluefin's stock Brew setup at `/home/linuxbrew/.linuxbrew`. |
| `silverblue` | Fedora Silverblue GNOME. Provision host-visible Nix with SELinux enforcing. The profile has no Homebrew prerequisite. |
| `bazzite` | Bazzite KDE Desktop Mode. Provision host-visible Nix and retain the image's gaming runtime. Gaming Mode and physical GPU variants require separate validation. |

The public Finite GNOME pilot installs stock Dakota. Its optional Nix kit
provides either Determinate or community Nix for shared command-line access
in a private mount namespace. Native Home Manager activation needs
`/nix/store` and the local Nix daemon to be reachable from the GNOME
session and its systemd user manager. Use the
`bluefin-gnomeos` preset once the image provides that host integration.
[Finite GNOME pilot setup](https://github.com/closure-labs/finite/blob/main/docs/dakota-physical-pilot.md#choose-nix-after-installation) · [AppArmor on Dakota](ACTIVATION.md#apparmor-on-dakota)

Run Foundation commands as your desktop user, not with `sudo`. If `~/.config/home-manager` already exists, use [Configuration](CONFIGURATION.md) or the [migration instructions](MIGRATION.md#adopt-foundation-in-a-legacy-configuration).

## 2. Generate a profile

For a household desktop:

```sh
nix run github:closure-labs/foundation/main#home-profile -- \
  --foundation finite --roles productivity --capabilities playback --form-factor desktop \
  --format json > "$HOME/foundation-profile.json"
```

For a work laptop:

```sh
nix run github:closure-labs/foundation/main#home-profile -- \
  --foundation silverblue --roles developer --packages jj \
  --form-factor laptop --cpu intel --gpus intel-integrated \
  --format json > "$HOME/foundation-profile.json"
```

Choose flags that match your machine. The generator fills in your current account identity. It reads a Finite image marker when available and reports a mismatch on recognized stock desktops without using detection to select the profile. JSON and the default YAML output are both accepted by the initializer.

Review [roles, capabilities and host values](PROFILES.md) before continuing. Keep the profile file outside the configuration directory that initialization will create.

## 3. Build without activating

```sh
nix run github:closure-labs/foundation/main#home-init -- \
  --profile "$HOME/foundation-profile.json" --check
```

This validates the profile and builds a staged home. It does not create the live configuration or activate it.

## 4. Initialize and activate

```sh
nix run github:closure-labs/foundation/main#home-init -- \
  --profile "$HOME/foundation-profile.json"
```

Initialization creates the personal flake, runs any image-specific generation preparation, and activates the built generation. The standalone commands above track `main`. If Finite already initialized your home, keep its existing configuration. The image can select a maintenance branch such as `release-0.6` in `flake.nix`. In both cases, `flake.lock` records the exact Foundation revision, content hash and dependency pins. Use [the staged updater](ACTIVATION.md#update-foundation) to adopt later commits.

After activation, open a new terminal and follow [Configuration](CONFIGURATION.md) to change selections and add personal settings.

## Qualify a workstation image

Run `foundation-session` in the desktop session to see whether it is using
Wayland or X11. An XWayland `DISPLAY` can coexist with a Wayland session. If the
session type is absent, the command checks the caller's advertised local
sockets. Text sessions report `tty` when declared, and inconclusive evidence
reports `unknown`.

Record the image digest or deployment commit and the Foundation revision. On a fresh, disposable installation, complete the prerequisite Nix setup and activate Foundation from the actual graphical desktop. Run `bash tests/atomic-desktop-smoke.sh` from a checkout of that revision, then run `foundation home apply` again and repeat the smoke check. Reboot into the same image and repeat it to verify the user service environment and store paths persist. Open a sandboxed application's file picker and start a screen-share session to exercise the selected portal backend.

On GNOME, run `bash tests/desktop-portal-smoke.sh --require-gnome` to require the
GNOME ScreenCast backend and read the desktop color scheme through the public
Settings portal. The FileChooser check accepts the host's chosen provider. Use
the file picker and screen-share interactions above to verify desktop behavior.

Before testing rollback, apply a second generation with a harmless change to personal configuration. From the same desktop account, activate the prior generation and pass its recorded store path to `bash tests/atomic-desktop-smoke.sh /nix/store/…-home-manager-generation`. Use two generations that both include `foundation.nami`. The smoke check compares the generated package set with the one in your Nami configuration and checks for pending package changes using `nami apply --user --plan --locked`. It also checks the shared graphics driver directory and application search paths. On Bazzite, check the desktop launcher lists one Steam and one Lutris, then launch them through the desktop. Use a physical machine for Gaming Mode, Vulkan, NVIDIA and hybrid graphics. The Finite image repository already exercises the fresh and image-upgrade paths in its qualification VMs.

### Bluefin LTS pilot

Bluefin LTS is a CentOS Stream 10 candidate for separate qualification. Use one disposable x86_64 GNOME VM, record the exact trusted image digest and Foundation commit, and keep SELinux enforcing. Provision host-visible Nix using the image's supported setup and check the following from the VM's graphical session.

The x86_64 manifest resolved from Bluefin's `lts` tag on December 6, 2026 is
`ghcr.io/ublue-os/bluefin@sha256:11de17c6716d5296869a95d26633df729a5de0b0558557f4b27cea2a49ac48dd`.
It is a candidate for the pilot. Verify it through the upstream image trust
policy before installing it.

```sh
bash tests/desktop-host-probe.sh --strict
nix run path:.#home-profile -- --foundation bluefin --format json > "$HOME/foundation-profile.json"
nix run path:.#home-init -- --profile "$HOME/foundation-profile.json" --check
nix run path:.#home-init -- --profile "$HOME/foundation-profile.json"
bash tests/atomic-desktop-smoke.sh --strict
```

Use `--strict` for the Finite Wayland and enforcing SELinux qualification too.
It requires agreement between `getenforce` and the kernel, a Wayland socket
for the desktop session, the requested CPU, memory and swap limits in a
transient user scope, and access to the same `/nix/store` directory and the
local Nix daemon from a transient service launched by the user manager.
Without `--strict`, the probe accepts X11 and reports scope or daemon
availability for diagnosis.

The image or its administrator provisions Nix, mounts the persistent store
before user services start, and owns SELinux policy and labels. For bootc
qualification, record the booted image and repeat the checks after reboot,
upgrade, and OS rollback. Test Home Manager generation rollback separately and
launch a managed app in the graphical session after each change. Exercise the
file picker and screen capture in that session.

The `bluefin` preset exercises the current Classic integration, including its
inherited Brew and Fzf requirements. Record any prerequisite failure against
that exact LTS image. The qualification evidence applies to the tested image
and account configuration. [Bluefin LTS upstream](https://docs.projectbluefin.io/lts/)

## Use a source checkout

From a Foundation checkout, replace the remote flake reference in the commands above with `path:.`, for example:

```sh
nix run path:.#home-profile -- --foundation bluefin --roles productivity --format json
```

To use the repository itself as your home configuration, set its `profile.json` identity to your desktop account, edit `customize.nix` or `modules/local.nix`, and run from the checkout root:

```sh
FINITE_HOME_FLAKE_PATH="$PWD" nix run path:.#foundation -- home check
FINITE_HOME_FLAKE_PATH="$PWD" nix run path:.#foundation -- home apply
```

The second command activates the checkout and runs preparation for its declared image. Maintain its source and dependency pins explicitly. Staged updates target importing personal flakes. See [Configuration](CONFIGURATION.md#pin-a-source-checkout) for an immutable local input.
