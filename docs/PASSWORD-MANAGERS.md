# Password-manager integration

Set `foundation.passwordManagers.enable = false;` in `customize.nix` to disable
Foundation's integration for both providers. Selecting only a CLI does not
activate its desktop features.

## Bitwarden Desktop

On Linux, Foundation detects `bitwarden-desktop` in the final home packages,
including when Essentials selects it. The [desktop app](https://github.com/bitwarden/clients/blob/desktop-v2026.11.0/apps/desktop/src/main.ts)
starts native messaging and manages its Firefox, Chrome and Chromium manifests.
Foundation adds the separate Ungoogled Chromium host with the packaged proxy
and Bitwarden's extension allowlist. No sudo is needed for that host.

When the host lacks `com.bitwarden.Bitwarden.unlock`, an interactive Home
Manager switch offers to install the reviewed vendor policy with sudo in
`/usr/local/share/polkit-1/actions`. This works on Dakota with a read-only
`/usr`. Foundation reloads polkit if necessary. Existing files are never
overwritten. A declined or failed setup leaves browser integration available.
Builds, dry runs and unattended switches do not request elevation.

1. Open Bitwarden Desktop and enable **Unlock with system authentication**
   in the account's security settings. Confirm the prompt for each account.
   This requires an active Secret Service, a polkit agent and a configured
   system authentication method.
2. Install the official browser extension, restart the browser, and enable
   biometric unlock in the extension. Approve the connection in the desktop
   app. Follow [Bitwarden's instructions](https://bitwarden.com/help/biometrics/)
   for your browser. Foundation does not edit vault data or install extensions.
3. Check registration with `pkaction --action-id com.bitwarden.Bitwarden.unlock --verbose`.
   The active session should require `auth_self`. Other sessions get no access.
   If the policy is present but unregistered, check the host's policy directories
   and reload polkit. Hosts without a writable local policy directory need
   administrator provisioning.

Disable either Foundation feature independently in `customize.nix` as needed.
Disabling the prompt does not remove an approved system policy.

```nix
foundation.passwordManagers.bitwarden.biometrics = false;
foundation.passwordManagers.bitwarden.browserIntegration = false;
```

## 1Password Desktop

The `home/password-managers` aspect detects a Nix 1Password GUI package in the
final Home Manager package list, including nixGL wrapping. It does not install
1Password. The CLI alone does not enable browser integration. Multiple distinct
GUI outputs require an explicit `foundation.passwordManagers.onePassword.package`.
Set `foundation.passwordManagers.onePassword.enable = false` to skip only 1Password.

The aspect declares Firefox and Google Chrome native-messaging manifests with the
vendor extension allowlists. The Chrome manifest also goes into the separate
user data directory used by Foundation's Ungoogled Chromium launcher. Each
Home Manager generation can retain its versioned helper. Verify the connection
in the browser with the vendor's trust checks enabled.

### Choose 1Password browser integration

Select the desktop app in `foundation home configure` and choose **Build and
apply**, or run `foundation home apply` for an existing selection. After the
build, Foundation asks whether to install the browser helper when the exact
version is missing. It shows the command, package and both SHA-256 hashes.
Review these against the package and Foundation source you trust.

- **Yes** lets supported browser extensions use the desktop app to unlock
  and fill passwords. This requires sudo. Foundation runs the displayed
  command, checks the installed wrapper and continues the same activation.
  In the Wayland configurator, a terminal opens for sudo. Enter your
  administrator password only at the sudo prompt. Foundation never reads it.
- **No** or pressing Enter selects a Home Manager specialisation with the
  same apps and no Foundation 1Password browser manifests. It makes no
  privileged changes. This decision applies to this activation. To skip
  future prompts, set `foundation.passwordManagers.onePassword.enable = false;` in
  `customize.nix`. Remove that line to opt back in.

If authentication or verification fails, Foundation stops before switching
the home generation. Retry in a terminal. Reselect any unsaved choices made
in Configure. A later failure in Home Manager does not uninstall an already
approved system helper. Activating again reuses a matching installation.

A CLI-only selection, a disabled integration and an already verified helper
need no prompt. Previews and build checks never install a helper. Unattended
activation cannot request sudo. If it needs a missing helper, run an
interactive apply first or disable the integration explicitly.

On GNOME OS, use a supported native browser with its normal trust checks.
For Firefox Nix, see [browser configuration](CONFIGURATION.md). Restart the
app and browser after activation and confirm the extension can connect.

### Administrator checks and rollback

The Foundation command includes its own installer in the immutable Nix
store. Use the packaged command from a trusted Foundation revision. A
writable checkout cannot supply the privileged script. The home generation
provides only the data in `foundation-password-managers.json`. Foundation
checks this requirement before prompting, then sudo runs the installer with
isolated Python imports and the exact package, helper hash and wrapper hash.
Each new version requires fresh approval. There is no automatic upgrade
of a privileged executable.

The installer places the native wrapper at the versioned `hostPath` below
`/var/lib/finite/password-managers/1password`. The file is owned by root
with group `onepassword` and mode `2755`. The group must have a GID greater
than 1000 and no users. Keep the Nix store permissions intact. On Dakota,
the destination must support execution and setgid. The installer uses the
installed daemon client and preserves the host's SELinux labeling requirements.

For a manual check, use the exact immutable installer and requirement paths
from the reviewed command. Replace `install` and the approval arguments
with `status --requirement FILE`. Status requires no sudo. Keep older
helpers and their garbage collection roots for rollback. When Home Manager
is idle, an administrator can retire an unused version with the same installer,
`remove --requirement FILE --approve-wrapper-sha256 HASH`. Removal refuses
to invalidate retained generations or external roots.

### Adopting existing browser manifests

Back up the exact existing 1Password native-messaging files before adopting
declarative ownership. Move only the reviewed conflicting files out of the way;
do not delete browser profiles, other native hosts, extension settings or vault
data. Obsolete files for unused browsers can be retired after the active Firefox
and Chrome manifests pass a real desktop-to-extension connection check.

After installation and activation, restart the desktop app and affected browsers
when convenient. Verify connection after login, an application update and
rollback. Do not bypass browser trust checks to make the test pass.
