# Espanso

Enable the Support role or `support-tools` capability to select `espanso-wayland` from Nixpkgs through Nami. The Home Manager user service runs Espanso's foreground daemon for configured Wayland sessions and stops it at graphical logout.

## First-time setup

Espanso needs your desktop account to have host-managed read access to the required keyboard event devices under `/dev/input` and write access to `/dev/uinput`. These devices can expose keystrokes and inject input. Have the host administrator review the device access policy. The Foundation profile uses your existing device access and SELinux policy. [Espanso Linux requirements](https://espanso.org/docs/install/linux/)

In a Wayland desktop terminal, run `espanso-setup`. It adds a default config and a sample match when those files are missing, preserves existing files and starts the user service. Complete the Espanso welcome window if it appears. With the sample config, type `:espanso` in a text editor and confirm that it expands to `Hi there!`.

On subsequent logins the service starts if a Wayland display and an existing `config/default.yml` or `config/default.yaml` are available. Espanso may show its own welcome window the first time its expansion worker starts on a new machine.

## Service controls and diagnostics

```sh
systemctl --user status espanso.service
journalctl --user -u espanso.service -b
espanso status
espanso log
espanso path config
```

Use `systemctl --user start espanso.service`, `systemctl --user stop espanso.service` or `systemctl --user restart espanso.service` for service lifecycle operations. Home Manager owns the unit. Espanso 2.3.0's managed `start` and `restart` commands compare against the unwrapped binary path and can reject the Nixpkgs wrapper.

If the unit is skipped, run `espanso-setup --check` and check the login environment visible to the user manager:

```sh
systemctl --user show-environment | grep -E '^(WAYLAND_DISPLAY|XDG_SESSION_TYPE)='
```

If the worker reports input-device errors, review the journal and the permissions on the relevant `/dev/input/event*` devices and `/dev/uinput` with the host administrator. After resolving a repeated failure, run `systemctl --user reset-failed espanso.service` and then `systemctl --user start espanso.service`.

## Personal matches

Keep personal matches in your own repository.

### 1. Pin a snapshot

Fetch the repository as your desktop user to discover its commit and content hash:

```sh
nix eval --impure --json --expr 'builtins.fetchTree {
  type = "git";
  url = "ssh://git@example.com/your/espanso-config.git";
  ref = "main";
}'
```

Replace the example URL before running it. Private sources use your SSH credentials.

### 2. Declare the files

Add this to `~/.config/home-manager/modules/local.nix`, replacing the URL, commit and hash with real values:

```nix
{ ... }: let
  matches = builtins.fetchTree {
    type = "git";
    url = "ssh://git@example.com/your/espanso-config.git";
    ref = "main";
    rev = "FULL_COMMIT_HASH";
    narHash = "NAR_HASH";
  };
in {
  xdg.configFile."espanso/match/packages/personal.yml".source =
    "${matches.outPath}/personal.yml";
}
```

Declare other files individually under `espanso/config/`, `espanso/match/` or `espanso/scripts/`. Avoid defining the same target in two modules. Existing unmanaged files may need to be moved aside before Home Manager can manage them.

## 3. Build and apply

Follow [Build, then activate](ACTIVATION.md#build-then-activate) to apply the updated personal source.

Commit the pins in your personal configuration. To update matches, commit and push their source, discover the new hashes, update the pins, then build and apply again. Editing a working checkout alone does not change the active snapshot.

Fetched files enter the Nix store, so keep credentials outside matchfiles. See [Configuration](CONFIGURATION.md) for other personal settings.
