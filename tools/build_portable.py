"""Build the offline Windows x64 portable edition from verified local AI assets.

Run from a Windows Python environment with requirements-dev.lock and
requirements-build.lock installed. AI source asset downloads are documented in AI_BUNDLE.md.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

MODEL = "Qwen3.5-2B-Q4_K_M.gguf"
MODEL_SHA = "aaf42c8b7c3cab2bf3d69c355048d4a0ee9973d48f16c731c0520ee914699223"
RUNTIME_SHA = "19e10fed024c3c173e67141dcaf8fd595264d6e626d7b11f959a79df96a1fe03"


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dependency-path", type=Path)
    options = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = (options.output or root.parent / "MusicAcademyOS-1.13.0").resolve()
    # PyInstaller can replace a prior build; keep it in this project's outputs parent.
    if not output.is_relative_to(root.parent.resolve()) or output == root.parent.resolve():
        raise ValueError("Build output must be inside the project output directory")
    assets = options.assets.resolve()
    if digest(assets / MODEL) != MODEL_SHA or digest(assets / "runtime.zip") != RUNTIME_SHA:
        raise ValueError("Official AI asset checksum mismatch")
    stage = root.parent.parent / "work" / "portable-build-final"
    stage.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--exclude-module",
        "numpy",
        "--exclude-module",
        "lxml",
        "--exclude-module",
        "pandas",
        "--name",
        "MusicAcademyOS",
        "--distpath",
        str(output),
        "--workpath",
        str(stage / "build"),
        "--specpath",
        str(stage),
        "--paths",
        str(root / "src"),
        "--icon",
        str(root / "src/academy_os/assets/app.ico"),
    ]
    if options.dependency_path:
        command.extend(["--paths", str(options.dependency_path.resolve())])
    for package in ("academy_os", "pycountry", "babel", "tzdata"):
        command.extend(["--collect-data", package])
    command.append(str(root / "run_app.py"))
    environment = dict(os.environ)
    # Qt 6.11 uses Windows ICU. Other desktop toolchains can put an incompatible
    # ICU DLL on PATH; never collect those libraries into the customer package.
    environment["PATH"] = os.pathsep.join(
        entry
        for entry in environment.get("PATH", "").split(os.pathsep)
        if "poppler" not in entry.casefold()
    )
    subprocess.run(command, check=True, env=environment)
    app = output / "MusicAcademyOS"
    for relative in (
        "Qt6VirtualKeyboard.dll",
        "PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll",
    ):
        optional = app / "_internal" / relative
        if optional.exists():
            optional.unlink()  # Unused GPL-only virtual keyboard is not part of this QWidget app.
    if (app / "_internal/icuuc.dll").exists():
        raise ValueError("Unexpected bundled ICU: Qt must use the Windows system ICU")
    ai = app / "ai"
    runtime = ai / "runtime"
    runtime.mkdir(parents=True, exist_ok=True)
    shutil.copy2(assets / MODEL, ai / MODEL)
    for file in (assets / "runtime").iterdir():
        if file.is_file() and (
            file.suffix.lower() == ".dll"
            or file.name == "llama-server.exe"
            or file.name.startswith("LICENSE")
        ):
            shutil.copy2(file, runtime / file.name)
    for name in ("MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll"):
        source = app / "_internal" / name
        if not source.exists():
            raise ValueError("Missing app-local Windows runtime: " + name)
        shutil.copy2(source, runtime / name)
    for name in ("QWEN-LICENSE.txt", "LLAMA-LICENSE.txt"):
        shutil.copy2(assets / name, ai / name)
    manifest = json.loads((assets / "manifest.json").read_text(encoding="utf-8"))
    manifest["files"] = {
        str(p.relative_to(ai)).replace("\\", "/"): dict(sha256=digest(p), bytes=p.stat().st_size)
        for p in ai.rglob("*")
        if p.is_file()
    }
    (ai / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for name in (
        "AI_BUNDLE.md",
        "THIRD_PARTY_NOTICES.md",
        "VALIDATION.md",
        "START_HERE.txt",
        "RELEASE_NOTES.md",
        "USER_GUIDE_FA.md",
        "LICENSING.md",
        "RELEASE_MANIFEST.json",
        "release-gift-validation.json",
        "FINANCE_EXCHANGE.md",
        "UPDATE_GUIDE_FA.md",
        "release-validation-v12.json",
        "FUTURE_GUIDE_FA.md",
        "EXPERIENCE_GUIDE_FA.md",
        "release-validation-v13.json",
        "release-validation-v14.json",
        "DAY_GUIDE_FA.md",
        "CLOSURES_DESIGN_GUIDE_FA.md",
        "release-validation-v15.json",
        "release-validation-v16.json",
        "COMMAND_DECK_GUIDE_FA.md",
        "FOLLOWUP_GUIDE_FA.md",
        "release-validation-v17.json",
        "release-validation-v18.json",
        "release-validation-v19.json",
        "ANALYTICS_GUIDE_FA.md",
        "FOCUS_GUIDE_FA.md",
        "CLASS_RECOVERY_GUIDE_FA.md",
        "release-validation-v20.json",
        "MANAGER_GUIDE_FA.md",
        "MANAGER_GUIDE_EN.md",
        "release-validation-v21.json",
        "CONDUCTOR_GUIDE_FA.md",
        "CONDUCTOR_GUIDE_EN.md",
        "release-validation-v22.json",
        "COPILOT_GUIDE_FA.md",
        "COPILOT_GUIDE_EN.md",
        "release-validation-v23.json",
    ):
        if (root / name).exists():
            shutil.copy2(root / name, app / name)
    if (root / "licenses").exists():
        shutil.copytree(root / "licenses", app / "licenses", dirs_exist_ok=True)
    (app / "Open demo.cmd").write_text(
        '@echo off\nstart "" "%~dp0MusicAcademyOS.exe" --demo\n', encoding="ascii"
    )
    print("Portable build complete:", app)


if __name__ == "__main__":
    main()
