# Colibri Desktop

The existing Tauri v2 desktop shell opens Colibri's local chat interface and
now includes a graphical first-run setup. It uses Colibri's own CLI and
catalog, not a separate inference engine or configuration format.

## Quick start (portable release)

1. Extract the archive for your computer into a writable folder.
2. Open `colibri-desktop.exe` on Windows or run `colibri-desktop` on macOS
   and Linux. Keep the files beside the executable.
3. Review the detected hardware, compatible model recommendation, storage
   folder, projected download size, model license and backend.
4. Approve the model download and select **Install & open chat**. Setup selects
   a context size, resource plan and backend automatically unless overridden.
   Wait while Colibri downloads, verifies and configures the model.
5. Chat opens when the local server is ready. Subsequent launches reuse the
   saved configuration and model files.

The portable release build includes a pinned relocatable Python interpreter.
Source builds still accept a system Python 3.10+ or the `COLI_PYTHON` override.
There is no automatic installation of drivers or system packages.

| Platform | Release target | System requirements / caveats |
|---|---|---|
| Windows | x86-64 | WebView2; current GPU drivers for acceleration |
| macOS | Apple Silicon arm64 | macOS WebKit; existing engine/runtime requirements (including libomp where linked) |
| Linux | x86-64, aarch64 | WebKitGTK 4.1; standard distribution runtime libraries; compatible CPU and GPU drivers |

The first release milestone is a portable archive, not a signed MSI, DMG or
AppImage. Do not bypass OS security warnings. Native signed packages, Windows
ARM64, Intel macOS and broader Linux compatibility require separate validation.

## Automatic setup

- Reads hardware using `setup_hw.py --json` and compatible catalog candidates
  using `coli setup --list --json`.
- Offers fitting **text** models only, with the existing catalog recommendation
  selected and context set to automatic (or a user-selected size).
- Uses existing CLI backend detection: Auto, CPU, CUDA and Vulkan. Reported
  estimates are not measurements and do not guarantee fit or speed. Metal is
  present in selected upstream macOS engines, but the current setup planner does
  not automatically configure it; this wizard does not force an unverified
  Metal backend. Windows CUDA may require the existing separate CUDA artifact.
- Checks the model and storage selection before executing the install. It
  does not accept arbitrary shell commands, unlisted repositories or a
  checksum-bypass option.
- Requests explicit approval before the potentially large download. An
  internet connection and any model-specific access/license requirements still
  apply. Local setup binds the API to 127.0.0.1.
- Polls the real install state; progress is indeterminate without a known
  total. Cancel stops the setup child process and retains partial files for
  the CLI's resume path. Select the same model and storage folder to retry.
- Verifies that the saved setup reports ready before starting the API.
- Does not replace an already running Colibri setup/server. Existing
  configurations open normally; advanced model management remains in Colibri.

Closing the window stops its chat-page server and the inference server it
started. Servers already running are left running. Links outside Colibri open
in the system browser.

## Another server

```sh
colibri-desktop --backend http://127.0.0.1:8000
```

Or set `COLIBRI_BACKEND`. The window connects to that server without starting
or stopping it. An SSH tunnel to another machine works the same way.

## Diagnostics and building

The chat-page server writes to `colibri-desktop-ui.log` in the temporary
directory; the inference server uses the normal `coli logs` location.

```sh
cargo build --release --locked --manifest-path desktop/src-tauri/Cargo.toml
node --test desktop/tests/setup-ui.test.cjs
python3 -m unittest discover -s desktop/tests -v
cargo test --locked --manifest-path desktop/src-tauri/Cargo.toml
```

Run the source-built program from `desktop/src-tauri/target/release/` so that it
finds `c/coli` and `ui/server.py` in the checkout. Linux builds require
`libwebkit2gtk-4.1-dev`.

The release workflow packages CPython with `desktop/package_python.py` using a
platform-specific pinned SHA-256 from Python Build Standalone. It retains the
distribution's licenses and verifies execution after relocating the archive.
Update its version and hashes together when patching Python. The Python runtime
and bundled dependencies retain their own licenses; model licenses vary.

## Release acceptance tests

Before calling a release production-ready, run the release matrix, verify the
extracted archives on clean physical Windows/Linux/macOS systems, and test
first-run, download interruption/resume, limited disk/RAM, server startup and
shutdown, offline relaunch, GPU driver availability and actual response speed.
Test Apple Silicon and NVIDIA hardware specifically; a passing CI compilation
is not proof of Metal/CUDA acceleration or a working inference session.
