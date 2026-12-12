{lib, ...}: {
  home.sessionVariables.FINITE_FORM_FACTOR = "laptop";

  # Desktop applications and terminal sessions share this slice. The host
  # supplies swap and manages the core desktop session separately.
  xdg.configFile."systemd/user/app.slice.d/60-memory-budget.conf".text = lib.mkDefault ''
    [Slice]
    MemoryHigh=75%
    MemoryMax=82%
    ManagedOOMMemoryPressure=kill
    ManagedOOMMemoryPressureLimit=40%
    ManagedOOMMemoryPressureDurationSec=15s
    ManagedOOMSwap=kill
  '';
}
