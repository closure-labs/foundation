# Intel IPU cameras

## Browser capture

When Linux has bound a driver to an Intel IPU7 controller, Foundation enables
PipeWire camera capture by default in Firefox and Google Chrome. This lets the
browsers use the single **Built-in Front Camera** source published by WirePlumber.
Foundation uses each browser’s own settings and preserves explicit choices.
It leaves launchers and camera permissions unchanged.

Activation and login check native and Flatpak profiles separately. For a new
installation, Foundation prepares the first profile before you open the browser.
If you create more Firefox profiles later, apply your configuration again or
sign out and back in to set their defaults.

If a browser is open during activation, quit it completely. A systemd user
service applies pending defaults when the profile unlocks. Reopen the browser
and check its setting if you still see raw devices.

- In Firefox, look for `media.webrtc.camera.allow-pipewire` set to `true` in `about:config`.
- In Google Chrome, check that `chrome://flags/#enable-webrtc-pipewire-camera` is **Enabled**.

Open a video preview on a trusted site with the browser in focus. Allow the
camera when prompted and select **Built-in Front Camera**.

To stop applying browser defaults, add `foundation.ipu7.browsers.enable = false;`
to `customize.nix` and apply again. Existing settings stay in place. You can
change them in the browsers.

## System-wide IPU7 camera policy

The OS owns the kernel drivers, libcamera and its matching IPA binaries.
The shared WirePlumber policy hides raw IPU7 capture nodes and the unusable
HM1092 infrared stream from desktop applications. If your OS already provides
this policy, you can leave Foundation’s system installer disabled.

`host.camera = true` selects the Camera Controls application. Run the installer
explicitly if the host requires the shared policy. To opt into recurring
installation during Home Manager activation, add
`foundation.ipu7.system.enable = true;` to the personal configuration. The
installer checks for a bound IPU7 controller and explains why sudo is needed
before installing:

```text
/etc/wireplumber/wireplumber.conf.d/50-foundation-ipu7.conf
/etc/wireplumber/wireplumber.conf.d/50-foundation-ipu7.sha256
```

These root-owned, readable files are the policy and its ownership record. If
both match the current package, subsequent activations skip sudo. Changed
policies update only if the installed content still matches the previous owned
hash; external edits and unsafe paths are preserved. A failed install clears its
success record and restores the previous policy, or removes the new file.
Building and dry runs never request sudo or write system configuration.
Services are never restarted automatically during activation.

The same installer is available without activating Home Manager:

```sh
nix run .#ipu7-system -- install --dry-run
nix run .#ipu7-system -- install
nix run .#ipu7-system -- uninstall
```

If you enabled activation-time installation, set
`foundation.ipu7.system.enable = false;` before uninstalling. Removing the aspect
or rolling back a Home Manager generation leaves root-owned system files in place.

## Camera check

```sh
foundation home camera
foundation home camera --json
```

The diagnostic uses the OS `/usr/bin/cam` with host-default IPA selection. It
reports format availability without capturing video or changing any files. It
has no legacy repair mode and activation does not run the old repair diagnostic.
A successful format check does not establish image quality or browser capture.

After intentionally changing the policy, restart WirePlumber when audio and
calls can be interrupted, then reload the Firefox camera page:

```sh
systemctl --user daemon-reload
systemctl --user restart wireplumber
```

The system policy applies to each user's WirePlumber process on its next start.

## One-time cleanup of the current Finite workstation

This cleanup is operator-run, not a compatibility path in Foundation. On the
reviewed workstation, `/etc/libcamera/configuration.yaml` contains only the old
private IPA selection, and the private IPA directory contains its stale shared
object. After building the new installer, archive these active paths:

```sh
sudo mkdir -p /var/lib/foundation/retired-ipu7
sudo mv -n /etc/libcamera/configuration.yaml /var/lib/foundation/retired-ipu7/configuration.yaml
sudo mv -n /var/lib/finite/libcamera/ipa /var/lib/foundation/retired-ipu7/ipa
```

Check that neither original path remains. Do not replace any existing backup.
The root archive retains rollback copies without being selected by libcamera.
Remove the old generated per-user environment override and activate the new
Foundation generation, which also removes the former Home Manager camera policy:

```sh
rm ~/.config/systemd/user/wireplumber.service.d/70-foundation-ipu7.conf
```

Then restart WirePlumber as above and run `foundation home camera`. Confirm
**Built-in Front Camera** video in Firefox. No reboot is required.
