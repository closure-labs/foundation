# Btrfs and the Nix store

Silverblue, Bluefin, Bazzite and Finite can have different layouts after installation, rebases or migrations. Check the running filesystem before making a decision about snapshots or store maintenance. Bazzite documents Btrfs as its default. [Bazzite storage](https://docs.bazzite.gg/Gaming/Hardware_compatibility_for_gaming/)

```sh
findmnt -T "$HOME" -o TARGET,SOURCE,FSTYPE,OPTIONS
findmnt -T /nix/store -o TARGET,SOURCE,FSTYPE,OPTIONS
df -h /nix/store
```

Compare the underlying device and `subvolid` for home and the store. On a shared subvolume, snapshots can keep old store extents after Nix garbage collection removes the corresponding paths from the live view. A separate store subvolume can make home snapshot retention more useful when the installer and recovery procedure support it. Btrfs snapshots skip nested subvolumes, so inventory the effective paths and validate restores against the actual layout. Keep the Nix store database and store files consistent if a host backup includes `/nix`. Preserve Home Manager generations through their Nix roots and back up the personal flake, `flake.lock`, `profile.json` and `customize.nix` as configuration. [Btrfs subvolumes and snapshots](https://btrfs.readthedocs.io/en/stable/Subvolumes.html) · [Foundation recovery](ACTIVATION.md#recover-from-a-failure)

Start with Nix storage maintenance. Use `nix store gc --dry-run` to inspect reclaimable paths and review old generations before choosing a retention window. A multi-user Nix administrator can set `min-free` and `max-free` for automatic collection during builds, and benchmark the hard-link deduplication from `nix store optimise` before enabling `auto-optimise-store`. Measure available space and the **realization** time from `FOUNDATION_TIMINGS=1 foundation home check`, comparing warm runs separately from downloads. [Nix garbage collection](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-store-gc.html) · [Nix configuration](https://nix.dev/manual/nix/stable/command-ref/conf-file.html) · [Nix store optimization](https://nix.dev/manual/nix/stable/command-ref/new-cli/nix3-store-optimise.html) · [Foundation timings](ACTIVATION.md#optional-stage-timings)

Btrfs compression is worth measuring at the host layer if newly written data dominate disk use. Most Btrfs mount options apply across the filesystem, including sibling subvolumes. Keep copy-on-write and checksums for `/nix`. Scrub scheduling, snapshot retention, mounts and subvolume migration belong with the OS image or its storage administrator. A Foundation storage aspect would be useful as an opt-in diagnostic if several workstations need the same mount and space report. [Btrfs mount options](https://btrfs.readthedocs.io/en/stable/btrfs-man5.html) · [Btrfs scrub](https://btrfs.readthedocs.io/en/stable/btrfs-scrub.html)
