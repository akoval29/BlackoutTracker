# Local update workflow

The user wants application changes installed into their local running copy automatically.
After implementing and verifying changes, run `tools/build_portable.ps1`, which rebuilds
the portable app, stops only the instance in this project's `dist/BlackoutTracker`,
preserves its `data` folder, installs the build, and restarts it if it was running.
Verify the replacement process is running. No additional confirmation is needed for
this local update and restart. If the running copy is elsewhere, identify its exact
path before updating it and preserve its settings and data. This does not authorize
publishing releases or pushing changes remotely.
