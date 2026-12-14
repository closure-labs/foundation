{
  id = "hosts/gpu/nvidia-discrete";
  metadata = { };
  dependencies = [ ];
  configuration = _: { home.sessionVariables.FINITE_GPU_NVIDIA_DISCRETE = "1"; };
}
