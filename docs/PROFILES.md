# Profiles and hardware

Roles provide useful defaults. Capabilities add specific tools. Hardware settings describe the machine independently of either choice.

New profiles use schema 4. Every schema-4 home includes browser, credential and editor essentials plus desktop utilities. Shared applications are installed once even when several selections need them. For older profiles, see [Migration](MIGRATION.md).

Use `bluefin-gnomeos` on GNOME OS-based Bluefin or Finite built on it. Use
`finite` on Fedora-based Finite, `bluefin` or `bluefin-dx` on the matching
Bluefin Classic image, `silverblue` on Fedora Silverblue, and `bazzite` on
Bazzite Desktop. Existing Fedora-based Finite profiles using their matching
Bluefin lineage remain valid. The Developer role is available on every preset.

On `bluefin-gnomeos`, Dakota supplies Ghostty, `just`, Git, manual pages,
the MIME database tools and its default system Flatpaks. For example, selecting
Firefox or Extension Manager uses the system Flatpak. The DevOps shell uses
Fzf from Dakota's preinstalled Homebrew tools. Home Manager writes personal settings. Nami installs the remaining
applications and command-line tools.
Use `foundation home software inventory` to see the detected providers.

## Choose roles

| Role ID | Includes |
| --- | --- |
| `developer` | Development operations, development tools, VSCodium, LazyGit and LazySSH |
| `productivity` | LibreOffice and Thunderbird |
| `support` | Development operations, Espanso, RustConn and LazySSH |

Combine roles with comma-separated IDs such as `developer,support`. For a single task, select a capability such as `image-editing`, `remote-desktop`, `playback` or `casual-games`. Roles do not connect accounts, choose sync folders, download games or configure servers. The Support role uses host-managed keyboard access for Espanso. [Set up and diagnose Espanso](ESPANSO.md)

The Developer role gets Devenv from the Nami Nixpkgs catalog. Developer
and Support share the DevOps tools, terminal settings and LazySSH. Selecting
both roles adds each shared tool once.

On `bluefin-gnomeos`, the Developer role adds `podman-compose` and `uv`.
Dakota provides Podman and `just`. Enable Developer Mode in Bluefin Control
Center or open it with `chairlift --dx-mode`. That grants host developer access
and installs the Dev Container CLI when Homebrew is available. The group changes
take effect at your next login. Enabling Developer Mode also attempts virtualization
setup. System Docker has a separate switch.
[Bluefin Control Center](https://docs.projectbluefin.io/control-center/#features)

After activation, run `podman info` in your session to check the host's Podman
engine. In a trusted project with a `.devcontainer/devcontainer.json`, start
the development environment with Podman and select `podman-compose` for this run:

```sh
PODMAN_COMPOSE_PROVIDER="$(command -v podman-compose)" \
  devcontainer up --workspace-folder . --docker-path /usr/bin/podman --docker-compose-path podman-compose
```

The Development group also lets you select **Container development** or
**Project tools** separately. On other presets these capabilities supply
`devcontainer` and `podman-compose`, or `just` and `uv`, respectively.

## Add capabilities and packages

These capabilities can be selected independently of any role.

| Capability | Adds |
| --- | --- |
| `file-sync`, `notes`, `team-chat` | Nextcloud client, Joplin, Element |
| `painting`, `video-editing`, `modeling` | Krita, Kdenlive, Blender |
| `recording` | OBS Studio |
| `jellyfin`, `audio-player` | Jellyfin client, GNOME Audio Player |
| `steam`, `heroic`, `lutris` | Individual game launchers |
| `google-chrome`, `camera-controls` | Google Chrome, camera controls |

Existing `chromium` capability selections now install Google Chrome. Chrome uses its own browser profile and requires permission to install unfree software under your package policy. Ungoogled Chromium remains a separate package.

### Browse package groups

`foundation home configure` lists packages and capabilities together in
**Additional tools**. For example, **Office** includes the Mail capability (Thunderbird)
and Presentations (Marp). **Media** includes VLC, OBS and Kdenlive.
**Development** includes command-line choices such as Jujutsu and uv, and
capabilities for containers and project tooling.
The catalog’s **Base** group lists shared applications such as Firefox, Neovim and Bitwarden. It
also identifies desktop-specific defaults. The GNOME desktop adds Extension
Manager and Refine. The picker hides tools already included for this machine
and the roles you just chose. Explicit preferences stay visible and checked
so you can remove them. Equivalent choices such as Element and Team chat
share a checkbox.

Groups organize the list. Select individual capabilities, packages or roles. The catalog distinguishes
graphical applications, binaries, services and fonts.

```sh
nix eval path:.#lib.homeCatalog.packageGroups --json
```

Every preset includes the Nami desktop app. Use
[the software commands](CONFIGURATION.md#manage-applications-with-nami)
for additional Nixpkgs attributes in `softwarePackages`. Use
[the Tack updater](ACTIVATION.md#update-foundation) to change the Foundation
source.

Den combines the base, platform, hardware, roles, capabilities and explicit
packages. Each app contributes one source and any Home Manager settings it
needs. For example, the `productivity` role already brings in the `office`
capability. Adding `office` explicitly still produces a single LibreOffice
entry in the generated set. Keeping that explicit choice lets you drop
the role later and keep LibreOffice.

This inventory covers Foundation's application catalog, not every executable
in Home Manager's dependency closure or tools installed by the host OS.

Use the [configuration selector](CONFIGURATION.md#change-roles-and-applications) to browse the catalog for your locked Foundation release. Contributors can inspect the complete [capability declarations](../modules/capabilities/) and [application declarations](../modules/apps/). Removing an explicit capability does not remove an application still required by a role.

## Minimal profile

Only the schema, foundation and identity are required. Omitted selection lists default to empty. The foundation sets the desktop default and the host defaults to generic x86-64 hardware. For example, this profile adds office applications and video playback.

```json
{
  "schema": 4,
  "foundation": "finite",
  "identity": { "username": "alex", "homeDirectory": "/var/home/alex" },
  "roles": ["productivity"],
  "capabilities": ["playback"]
}
```

## Generate a profile

```sh
nix run github:closure-labs/foundation/main#home-profile -- \
  --foundation finite --roles developer \
  --packages jj --capabilities image-editing,recording \
  --form-factor laptop --cpu intel --gpus intel-integrated --format json
```

The generator supplies your account identity and prints JSON or YAML without activating changes. `--foundation` is required. Selections must be known and unique. Role, package and capability lists can be empty. Follow [Getting started](GETTING-STARTED.md) to initialize the generated profile.

## Host settings

| Field | Values |
| --- | --- |
| `system` | `x86_64-linux` |
| `desktop` | `gnome` or `kde`. Bazzite defaults to KDE. The other presets default to GNOME. |
| `formFactor` | `generic`, `laptop`, `desktop` |
| `cpu` | `generic`, `intel`, `amd` |
| `gpus` | Any unique combination of `intel-integrated`, `intel-discrete`, `amd-integrated`, `amd-discrete`, `nvidia-discrete` |
| `model` | `generic`, `dell-xps-9350` |
| `camera`, `fingerprint` | `true` or `false` |

Omitted hardware fields use generic, empty or false defaults. GNOME laptops enable an overridable battery-percentage preference. Camera-equipped profiles add camera controls. Fingerprint presence is recorded without configuring authentication.

The Dell model requires a laptop, Intel CPU and Intel integrated graphics. It adds GNOME panel policy. The generator's `--hardware dell-xps-9350-intel` adapter supplies those host defaults. Use `--camera` and `--fingerprint` to declare devices explicitly.

The shared `nix-system-graphics` host module supplies graphics libraries. Nami installs Nixpkgs desktop applications and the verified Flathub exceptions. The Bazzite preset uses the host image's Steam and Lutris when selected. The operating system owns drivers, firmware, authentication and system power policy. GPU declarations describe hardware. Qualify real camera, graphics and suspend behavior on the target machine.

## IPU7 camera health

Foundation checks exposed IPU7 controllers at runtime. Follow the [camera guide](CAMERA.md) for commands, restart instructions and limitations.

The Dell model exposes the [GRUB graphical-console installer](DELL-GRUB.md)
on supported EFI OSTree hosts. GRUB and shared IPU7 policy changes require an
explicit administrator action or a deliberate activation opt-in.

## Laptop memory policy

On laptop profiles, desktop applications and terminal sessions in the systemd user
`app.slice` share a RAM budget. Reclaim starts at 75% of physical RAM, with an 82%
hard ceiling for sudden allocation spikes. Applications can use swap provided by
the host. On systems running `systemd-oomd`, the slice also opts into swap
monitoring and memory pressure monitoring. At 40% memory stall pressure sustained
for 15 seconds, the daemon can terminate an eligible application or terminal group.

Use `systemctl --user show app.slice -p MemoryHigh -p MemoryMax -p MemorySwapMax`
to inspect the effective settings and `oomctl dump` to see monitored groups.
