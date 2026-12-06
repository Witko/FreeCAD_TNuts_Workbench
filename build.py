#!/usr/bin/env python3
"""
Build and packaging script for FreeCAD T-Nuts & Parametric STL Back Grid Workbench.

This script:
1. Packages the workbench files into a clean distribution directory (`dist/FreeCADT_TNuts_Workbench/`).
2. Creates a zip archive suitable for FreeCAD Addon Manager or manual distribution (`dist/FreeCADT_TNuts_Workbench.zip`).
3. Optionally copies (or symlinks) the mod into the FreeCAD user `Mod/` directory.

Usage examples:
    python3 build.py
    python3 build.py --copy
    python3 build.py --copy --clean
    python3 build.py --copy --symlink
    python3 build.py --copy --freecad-mod-dir ~/.local/share/FreeCAD/v26-3/Mod
"""

import argparse
import os
import platform
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


# Default files and directories to include in the mod package
DEFAULT_INCLUDES = [
    "Init.py",
    "InitGui.py",
    "package.xml",
    "CommandStlBackGrid.py",
    "StlBackGridFeature.py",
    "StlBackGridTaskPanel.py",
    "resources",
    "README.md",
]

# Patterns / names to exclude from copying into the package
EXCLUDE_NAMES = {
    ".git",
    ".idea",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    "tests",
    "dist",
    "build",
    ".DS_Store",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".iml",
    ".swp",
}


def parse_package_metadata(root_dir: Path) -> dict:
    """Reads package.xml to extract mod name and version."""
    pkg_xml = root_dir / "package.xml"
    metadata = {
        "name": "FreeCADT_TNuts_Workbench",
        "version": "1.0.0",
    }
    if pkg_xml.is_file():
        try:
            tree = ET.parse(pkg_xml)
            root = tree.getroot()
            name_elem = root.find("name")
            ver_elem = root.find("version")
            if name_elem is not None and name_elem.text:
                metadata["name"] = name_elem.text.strip()
            if ver_elem is not None and ver_elem.text:
                metadata["version"] = ver_elem.text.strip()
        except Exception as e:
            print(f"[WARN] Failed to parse package.xml: {e}. Using default metadata.")
    return metadata


def should_exclude(path: Path) -> bool:
    """Returns True if the file or folder should be excluded."""
    for part in path.parts:
        if part in EXCLUDE_NAMES:
            return True
    if path.suffix in EXCLUDE_EXTENSIONS:
        return True
    return False


def copy_mod_files(src_root: Path, target_dir: Path, includes: list):
    """Copies all required mod files and subdirectories to target_dir."""
    target_dir.mkdir(parents=True, exist_ok=True)

    for item_name in includes:
        src_item = src_root / item_name
        dest_item = target_dir / item_name

        if not src_item.exists():
            print(f"[WARN] Item to include not found: {src_item}")
            continue

        if src_item.is_file():
            if not should_exclude(src_item):
                shutil.copy2(src_item, dest_item)
        elif src_item.is_dir():
            if dest_item.exists():
                shutil.rmtree(dest_item)
            
            def ignore_func(dir_path, contents):
                ignored = set()
                rel_base = Path(dir_path)
                for name in contents:
                    p = rel_base / name
                    if should_exclude(p):
                        ignored.add(name)
                return ignored

            shutil.copytree(src_item, dest_item, ignore=ignore_func)


def create_zip_archive(mod_dir: Path, zip_path: Path):
    """Creates a zip archive containing the mod directory."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if zip_path.exists():
        zip_path.unlink()

    parent_dir = mod_dir.parent
    mod_folder_name = mod_dir.name

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(mod_dir):
            for file in files:
                file_path = Path(root) / file
                rel_path = file_path.relative_to(parent_dir)
                zf.write(file_path, arcname=str(rel_path))


def find_freecad_mod_dirs() -> list:
    """
    Attempts to discover FreeCAD user Mod directories on the current system.
    Returns a list of candidate Paths, sorted by priority.
    """
    candidates = []

    # 1. Try querying FreeCAD directly if available in python
    try:
        import FreeCAD  # type: ignore
        try:
            user_app_data = FreeCAD.getUserAppDataDir()
            if user_app_data:
                mod_path = Path(user_app_data) / "Mod"
                if mod_path not in candidates:
                    candidates.append(mod_path)
        except Exception:
            pass

        try:
            config_app_data = FreeCAD.ConfigGet("UserAppData")
            if config_app_data:
                mod_path = Path(config_app_data) / "Mod"
                if mod_path not in candidates:
                    candidates.append(mod_path)
        except Exception:
            pass
    except ImportError:
        pass

    # 2. Check standard OS locations
    home = Path.home()
    system = platform.system()

    if system == "Linux":
        fc_base = home / ".local" / "share" / "FreeCAD"
        if fc_base.is_dir():
            # Check version-specific folders like v26-3, v1-2, v1-1
            version_dirs = [d for d in fc_base.iterdir() if d.is_dir() and d.name.startswith("v")]
            # Sort descending by version folder name so newest comes first
            version_dirs.sort(key=lambda d: d.name, reverse=True)
            for vd in version_dirs:
                mod_p = vd / "Mod"
                if mod_p not in candidates:
                    candidates.append(mod_p)
            
            # Common Mod folder
            common_mod = fc_base / "Mod"
            if common_mod not in candidates:
                candidates.append(common_mod)

    elif system == "Darwin":
        mac_mod = home / "Library" / "Application Support" / "FreeCAD" / "Mod"
        if mac_mod not in candidates:
            candidates.append(mac_mod)

    elif system == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            win_mod = Path(appdata) / "FreeCAD" / "Mod"
            if win_mod not in candidates:
                candidates.append(win_mod)

    return candidates


def copy_to_freecad(mod_source_dir: Path, mod_name: str, target_mod_dir: Path, use_symlink: bool = False, clean: bool = False):
    """
    Copies or symlinks the packaged mod to FreeCAD's Mod directory.
    """
    target_mod_dir.mkdir(parents=True, exist_ok=True)
    destination = target_mod_dir / mod_name

    if destination.exists() or destination.is_symlink():
        if clean:
            print(f"[INFO] Removing existing destination: {destination}")
            if destination.is_symlink() or destination.is_file():
                destination.unlink()
            else:
                shutil.rmtree(destination)
        elif destination.is_symlink():
            destination.unlink()

    if use_symlink:
        print(f"[INFO] Symlinking {mod_source_dir} -> {destination}")
        try:
            destination.symlink_to(mod_source_dir.resolve(), target_is_directory=True)
            print(f"[SUCCESS] Symlinked workbench to {destination}")
        except Exception as e:
            print(f"[ERROR] Failed to symlink: {e}. Falling back to copy...")
            copy_to_freecad(mod_source_dir, mod_name, target_mod_dir, use_symlink=False, clean=clean)
    else:
        print(f"[INFO] Copying {mod_source_dir} -> {destination}")
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(mod_source_dir, destination)
        print(f"[SUCCESS] Copied workbench to {destination}")


def build_mod(
    root_dir: Path,
    out_dir: Path = None,
    create_zip: bool = True,
    copy_freecad: bool = False,
    freecad_mod_dir: str = None,
    all_versions: bool = False,
    use_symlink: bool = False,
    clean: bool = False,
):
    """Main build function."""
    root_dir = root_dir.resolve()
    metadata = parse_package_metadata(root_dir)
    mod_name = metadata["name"]
    mod_version = metadata["version"]

    print(f"=== Building FreeCAD Mod: {mod_name} (v{mod_version}) ===")

    dist_dir = (out_dir or (root_dir / "dist")).resolve()
    packaged_mod_dir = dist_dir / mod_name

    if clean and dist_dir.exists():
        print(f"[INFO] Cleaning dist directory: {dist_dir}")
        shutil.rmtree(dist_dir)

    print(f"[INFO] Packaging files into: {packaged_mod_dir}")
    copy_mod_files(root_dir, packaged_mod_dir, DEFAULT_INCLUDES)

    if create_zip:
        zip_filename = f"{mod_name}.zip"
        versioned_zip = f"{mod_name}-v{mod_version}.zip"
        
        main_zip_path = dist_dir / zip_filename
        versioned_zip_path = dist_dir / versioned_zip

        print(f"[INFO] Creating zip package: {main_zip_path}")
        create_zip_archive(packaged_mod_dir, main_zip_path)
        shutil.copy2(main_zip_path, versioned_zip_path)
        print(f"[SUCCESS] Created {main_zip_path.name} and {versioned_zip_path.name}")

    print(f"[SUCCESS] Mod packaging completed at: {packaged_mod_dir}")

    if copy_freecad:
        target_dirs = []
        if freecad_mod_dir:
            target_dirs.append(Path(os.path.expanduser(freecad_mod_dir)).resolve())
        else:
            found = find_freecad_mod_dirs()
            if not found:
                print("[ERROR] Could not automatically detect FreeCAD Mod directory. Please specify with --freecad-mod-dir.")
                return 1
            if all_versions:
                target_dirs = found
            else:
                # Use primary/first detected location
                target_dirs = [found[0]]

        for tdir in target_dirs:
            print(f"[INFO] Target FreeCAD Mod directory: {tdir}")
            copy_to_freecad(
                mod_source_dir=packaged_mod_dir,
                mod_name=mod_name,
                target_mod_dir=tdir,
                use_symlink=use_symlink,
                clean=clean,
            )

    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Build and package FreeCAD T-Nuts & Parametric STL Back Grid Workbench mod."
    )
    parser.add_argument(
        "--out-dir",
        "-o",
        type=str,
        default=None,
        help="Custom output directory for the built mod (default: ./dist)",
    )
    parser.add_argument(
        "--no-zip",
        action="store_true",
        help="Do not create a zip archive",
    )
    parser.add_argument(
        "--copy",
        "-c",
        action="store_true",
        help="Copy the built mod into FreeCAD user Mod directory",
    )
    parser.add_argument(
        "--install",
        "-i",
        action="store_true",
        dest="copy",
        help="Alias for --copy: install the mod into FreeCAD Mod directory",
    )
    parser.add_argument(
        "--freecad-mod-dir",
        type=str,
        default=None,
        help="Path to specific FreeCAD Mod directory to copy/install to (e.g. ~/.local/share/FreeCAD/v26-3/Mod)",
    )
    parser.add_argument(
        "--all-versions",
        action="store_true",
        help="When copying to FreeCAD, copy to all detected FreeCAD version Mod directories",
    )
    parser.add_argument(
        "--symlink",
        "-s",
        action="store_true",
        help="Create a symbolic link in FreeCAD Mod directory pointing to the built mod instead of copying",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Clean dist directory and existing destination mod directory before copying",
    )

    args = parser.parse_args()

    root_dir = Path(__file__).parent.resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else None

    exit_code = build_mod(
        root_dir=root_dir,
        out_dir=out_dir,
        create_zip=not args.no_zip,
        copy_freecad=args.copy,
        freecad_mod_dir=args.freecad_mod_dir,
        all_versions=args.all_versions,
        use_symlink=args.symlink,
        clean=args.clean,
    )
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
