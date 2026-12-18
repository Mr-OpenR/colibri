# Colibri Portable bundle — first-run graphical setup

This portable packaging variant uses the existing Colibri v2.4.0 official
prebuilt inference binaries and CLI, with the hardware-aware setup GUI from
Mr-OpenR/colibri commit 605ed87. It is separate from the in-progress native
Tauri build. The graphical setup and chat open locally in your default browser.
There is no cloud AI API key requirement.

## Start
- Windows x64: extract all files and double-click **Colibri.exe**. An NVIDIA
  CUDA overlay is bundled alongside CPU/Vulkan support. The correct NVIDIA
  driver is still required. Windows on ARM is not tested.
- Mac (Apple Silicon, macOS 26 or newer): extract and open **Colibri.app**. Move the entire app
  to Applications if desired. It contains CPython, engines and libomp. macOS
  Gatekeeper may require a signed/notarized distribution; this is not one.
  Do not disable Gatekeeper. Metal is experimental upstream and is not
  automatically forced by this bundle.
- Linux x86-64 or ARM64: extract with a tool that preserves executable mode,
  then launch **Colibri** (or execute ./Colibri). Desktop environment and a
  default browser required. glibc 2.39-compatible runtime libraries and CPU
  instruction set (x86-64-v3/AVX2 for Linux x64) required by the upstream release.

The launcher opens setup, detects hardware and offers compatible models.
Choose the default or a model, review the model's license and download size,
tick the approval box, then select Install & open chat. Models are not
included because of their size and separate licenses. A first-run internet
connection and sufficient disk/memory are required. No system-wide Python,
compiler, administrator privilege, Homebrew or WebView is intended to be
required. Current OS drivers and any required system libraries remain
prerequisites.

Choose the same model and storage path after a paused download to resume.
After setup, subsequent launches reuse the configuration and files. The
control tab contains **Stop & quit Colibri**. Closing the browser does not
stop the service; use that button in the setup/control tab. Double-clicking
the executable again reopens the controller instead of running another copy.

Data/configuration/logs:
- Windows: %LOCALAPPDATA%\ColibriPortable
- macOS: ~/Library/Application Support/ColibriPortable
- Linux: ${XDG_DATA_HOME:-~/.local/share}/colibri-portable

Default model location: ~/colibri-models (change in setup). The bundle uses
its own configuration directory so it will not overwrite a normal Colibri
installation. Keep the runtime folder together with the executable. If you
move a configured bundle, rerun setup to repair saved runtime paths.

## Build provenance & limits
Official JustVugg/colibri v2.4.0 archives verified by published SHA-256;
portable CPython 3.12.16 Python Build Standalone (20261215);
Go 1.27.5 cross-compiled launchers; Windows CUDA release overlay;
macOS Homebrew libomp 23.1.8 arm64 bottle; Mozilla CA certificates via certifi.
Source and component notices are included. Colibri is Apache 2.0, not MIT;
the runtime, libraries and model licenses remain separate. The optional Windows CUDA runtime is
subject to NVIDIA’s applicable CUDA Toolkit redistribution terms
(https://docs.nvidia.com/cuda/eula/index.html).

Linux x64 launcher, bundled Python, CLI hardware/model catalog and controller
HTTP boundary were smoke-tested; Windows/macOS/Linux ARM64 binaries were
cross-packaged but not executed on those platforms. No model inference or
physical GPU benchmark was performed. The native fork Tauri build was not
substituted for the portable browser UI. Packages are unsigned; release
signing, notarization and physical platform validation remain outstanding.
For launch errors see colibri-launch-error.txt in your home directory and
the logs in the configuration folder. On Windows the bundled diagnostic
.cmd launcher can show startup output.

## Rebuild the bundles
See assets-manifest.tsv for upstream engine and Python download URLs and
SHA-256 hashes. Cross-build launcher.go with Go 1.27.5, CGO_ENABLED=0, using
GOOS windows/linux/darwin and GOARCH amd64/arm64, and copy the Go LICENSE
to the launcher folder as GO-LICENSE. Build the Windows launcher with
-ldflags="-s -w -H=windowsgui". Use package.py ASSETS LAUNCHERS OUTPUT with
Python 3.12+, certifi and zip. The script verifies the upstream artifact
hashes before extracting and packaging them.
