{
  id = "hosts/gpu/nvidia-discrete";
  metadata = { };
  dependencies = [ ];
  schemaDependencies = { };
  configuration = _: { home.sessionVariables.FINITE_GPU_NVIDIA_DISCRETE = "1"; };
}
