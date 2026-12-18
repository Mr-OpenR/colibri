"""Build portable archives from already verified official platform artifacts.

Usage: python package.py ASSETS LAUNCHERS OUTPUT
The assets directory contains the release archives and manifest.tsv with
published hashes, plus the macOS libomp bottle. This script checks them again.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tarfile
import zipfile
import importlib.metadata
from prepare_ui import make_ui

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
# Official standalone CPython filenames, matching release packager.
PY_TARGET = {
    "linux-x86_64":"x86_64-unknown-linux-gnu",
    "linux-aarch64":"aarch64-unknown-linux-gnu",
    "macos-arm64":"aarch64-apple-darwin",
    "windows-x86_64":"x86_64-pc-windows-msvc"
}
OMP_SHA="f0d34883385b7aeefce47d23b3cc61783a66ea8ef8a3dcc5ee278381d082e982"
OMP_NAME="libomp-arm64-sequoia.tar.gz"

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def extract(p, dest):
    dest.mkdir(parents=True,exist_ok=True)
    if p.suffix==".zip":
        with zipfile.ZipFile(p) as z:
            for info in z.infolist():
                path=Path(info.filename)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError("Unsafe ZIP member: "+info.filename)
            z.extractall(dest)
    else:
        with tarfile.open(p,"r:gz") as t:
            t.extractall(dest,filter="data")

def main(assets, launchers, output):
    manifest={}
    for line in (assets/"manifest.tsv").read_text().splitlines():
        name,digest,url=line.split("\t")
        manifest[name]={"sha256":digest,"url":url}
    manifest[OMP_NAME]={"sha256":OMP_SHA,"url":"https://ghcr.io/v2/homebrew/core/libomp/blobs/sha256:"+OMP_SHA}
    def asset(name):
        p=assets/name
        if sha(p)!=manifest[name]["sha256"]:
            raise ValueError("Hash mismatch: "+name)
        return p
    output.mkdir(parents=True,exist_ok=True)
    stages=output.parent/"stages"
    stages.mkdir(exist_ok=True)
    for platform,target in PY_TARGET.items():
        print("Packaging",platform,flush=True)
        folder=stages/("Colibri-Portable-"+platform)
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir()
        base=folder
        if platform=="macos-arm64":
            app=folder/"Colibri.app"/"Contents"
            base=app/"Resources"
            (app/"MacOS").mkdir(parents=True)
            base.mkdir()
            shutil.copy2(launchers/"Colibri-mac-arm64",app/"MacOS/Colibri")
            plist={"CFBundleName":"Colibri","CFBundleDisplayName":"Colibri Portable","CFBundleIdentifier":"org.colibri.portable","CFBundleVersion":"2.4.0","CFBundleShortVersionString":"2.4.0","CFBundleExecutable":"Colibri","CFBundlePackageType":"APPL","CFBundleIconFile":"icon.icns","LSMinimumSystemVersion":"26.0","LSUIElement":True,"NSHighResolutionCapable":True}
            (app/"Info.plist").write_bytes(plistlib.dumps(plist))
            shutil.copy2(REPO/"desktop/src-tauri/icons/icon.icns",base/"icon.icns")
        else:
            name="Colibri.exe" if platform=="windows-x86_64" else "Colibri"
            binary="Colibri.exe" if platform=="windows-x86_64" else ("Colibri-linux-arm64" if platform=="linux-aarch64" else "Colibri-linux-x86_64")
            shutil.copy2(launchers/binary,base/name)
        runtime=base/"runtime"
        ext="zip" if platform=="windows-x86_64" else "tar.gz"
        release=f"colibri-v2.4.0-{platform}.{ext}"
        extract(asset(release),runtime)
        components=[release]
        if platform=="windows-x86_64":
            cuda="colibri-v2.4.0-windows-x86_64-cuda.zip"
            extract(asset(cuda),runtime)
            components.append(cuda)
            # A visible diagnostic launcher in addition to the GUI executable.
            (base/"Start Colibri - diagnostic.cmd").write_text('@echo off\r\ncd /d "%~dp0"\r\n"runtime\\python-runtime\\python.exe" "manager.py"\r\npause\r\n')
        name=f"cpython-3.12.16+20261215-{target}-install_only.tar.gz"
        extract(asset(name),runtime)
        (runtime/"python").rename(runtime/"python-runtime")
        components.append(name)
        if platform=="macos-arm64":
            # Keep dylib bytes untouched, including its original signature.
            with tarfile.open(asset(OMP_NAME),"r:gz") as tar:
                ompbase="libomp/23.1.8/"
                for member,dest in [("lib/libomp.dylib",runtime/"lib/libomp.dylib"),("LICENSE.TXT",runtime/"lib/libomp-LICENSE.TXT"),("sbom.spdx.json",runtime/"lib/libomp-sbom.spdx.json")]:
                    dest.parent.mkdir(exist_ok=True)
                    dest.write_bytes(tar.extractfile(ompbase+member).read())
            components.append(OMP_NAME)
        if platform.startswith("linux"):
            launcher=base/"Start Colibri.sh"
            launcher.write_text('#!/bin/sh\ncd -- "$(dirname -- "$0")" || exit 1\nexec ./Colibri "$@"\n')
            launcher.chmod(0o755)
        for f in ["manager.py","bridge.js","launcher.go","prepare_ui.py","package.py"]:
            shutil.copy2(HERE/f,base/f)
        make_ui(REPO/"desktop/dist",base/"setup-ui",HERE/"bridge.js")
        shutil.copy2(HERE/"README.md",folder/"START HERE.txt")
        shutil.copy2(REPO/"NOTICE",base/"NOTICE")
        shutil.copy2(REPO/"LICENSE",base/"LICENSE")
        if (REPO/"THIRD_PARTY_NOTICES.md").exists():
            shutil.copy2(REPO/"THIRD_PARTY_NOTICES.md",base/"THIRD_PARTY_NOTICES.md")
        import certifi
        shutil.copy2(certifi.where(),base/"ca-bundle.pem")
        d=importlib.metadata.distribution("certifi")
        license=next(d.locate_file(x) for x in d.files if str(x).endswith("/licenses/LICENSE"))
        shutil.copy2(license,base/"certifi-LICENSE.txt")
        (base/"SOURCE-PROVENANCE.json").write_text(json.dumps({
            "upstream":"https://github.com/JustVugg/colibri/releases/tag/v2.4.0",
            "desktop_setup":"https://github.com/Mr-OpenR/colibri/commit/605ed87874813381a56061a60db59c92c5822aaf",
            "assets":{name:manifest[name] for name in components},
            "launcher_compiler":"Go 1.27.5",
            "certifi":d.version
        },indent=2))
        go_license=launchers/"GO-LICENSE"
        shutil.copy2(go_license,base/"GO-LICENSE.txt")
        # Retain upstream CPU/Vulkan/CUDA/Metal engine binaries and interfaces.
        assert (runtime/"coli").is_file() and (runtime/"ui/index.html").is_file()
        archive_ext = "zip" if platform in {"windows-x86_64", "macos-arm64"} else "tar.gz"
        out=output/("Colibri-Portable-v2.4.0-"+platform+"."+archive_ext)
        out.unlink(missing_ok=True)
        if archive_ext=="zip":
            subprocess.run(["zip","-q","-r","-y",str(out),folder.name],cwd=stages,check=True)
        else:
            with tarfile.open(out,"w:gz",compresslevel=5) as t:
                t.add(folder,arcname=folder.name)
        print(f"{out.name}: {out.stat().st_size/1e6:.1f} MB",flush=True)

if __name__=="__main__":
    main(*(Path(s).resolve() for s in sys.argv[1:]))
