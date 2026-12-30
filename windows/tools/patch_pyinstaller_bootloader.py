"""Patch PyInstaller's bootloader source so a replacement exe ignores a stale
onefile environment inherited from the build it replaces.

An in-app update starts a helper from the old frozen app and that helper
launches the downloaded exe with the old app's environment. The old app's
PyInstaller variables (``_PYI_ARCHIVE_FILE`` / ``_PYI_APPLICATION_HOME_DIR`` /
``_PYI_PARENT_PROCESS_LEVEL`` in 6.x, ``_MEIPASS2`` in 5.x) stay set. Because
the replacement exe lives at the same path as the old one, the stock bootloader
concludes it is a child of the old archive, reuses the already-deleted ``_MEI``
directory, skips extraction and dies before opening its window - so every
in-app update rolled back.

For PyInstaller 6.x the patch also requires the inherited environment to come
from a live ancestor process running the same executable (checked with the
bootloader's own parent-PID / parent-executable validation). The old build's
``_MEI`` directory often survives an unclean exit or a failed update, so the
directory merely existing is not proof that this exe is its child; inheriting
it would run the old build's extracted Python code instead of the new one.
Otherwise the bootloader resets the environment like a fresh launch.

PyInstaller 5.x on Windows unsets ``_MEIPASS2`` before Python starts, so helper
relaunches do not see it; there the patch only drops a missing directory.

Usage: python patch_pyinstaller_bootloader.py <pyinstaller-sdist-dir>
"""

from __future__ import annotations

import sys
from pathlib import Path


V6_OLD = """            if (strcmp(pyi_ctx->archive_filename, env_var_value) == 0) {
                PYI_DEBUG("LOADER: using same archive file as parent environment!\\n");
                reset_environment = false;
            } else {
                PYI_DEBUG("LOADER: using different archive file than parent environment!\\n");
            }
"""

V6_NEW = """            if (strcmp(pyi_ctx->archive_filename, env_var_value) == 0) {
                /* SchnellVPN patch: only inherit the parent's onefile environment
                 * when it belongs to a live ancestor process that is running the
                 * same executable, and its extracted _MEI directory exists. During
                 * an in-app update the old build's _MEI directory can survive
                 * while the process that created it is gone; inheriting it would
                 * run the old build's extracted Python code instead of this new
                 * exe and never write the new build's start marker. The bootloader
                 * encodes the originating parent's PID in the _MEI directory name,
                 * so verify that PID is our immediate parent and that the parent
                 * still runs this executable. Otherwise reset the environment like
                 * a fresh launch. */
                char *parent_home_dir = pyi_getenv("_PYI_APPLICATION_HOME_DIR");
                bool inherited_env_ok = false;
                if (parent_home_dir && parent_home_dir[0] && pyi_path_exists(parent_home_dir) == 1) {
                    const char *home_basename = parent_home_dir;
                    const char *sep = strrchr(parent_home_dir, '\\\\');
                    const char *fsep = strrchr(parent_home_dir, '/');
                    unsigned int parent_pid = 0;
                    if (fsep && (!sep || fsep > sep)) {
                        sep = fsep;
                    }
                    if (sep) {
                        home_basename = sep + 1;
                    }
                    if (sscanf(home_basename, "_MEI%08x", &parent_pid) == 1 && parent_pid > 4) {
                        if (pyi_security_verify_onefile_parent_pid(pyi_ctx, parent_pid, false) &&
                                pyi_security_verify_onefile_parent_executable(pyi_ctx, parent_pid)) {
                            inherited_env_ok = true;
                        }
                    }
                }
                if (inherited_env_ok) {
                    PYI_DEBUG("LOADER: using same archive file as parent environment!\\n");
                    reset_environment = false;
                } else {
                    PYI_DEBUG("LOADER: inherited onefile environment is stale; resetting environment!\\n");
                }
                free(parent_home_dir);
            } else {
                PYI_DEBUG("LOADER: using different archive file than parent environment!\\n");
            }
"""


V5_OLD = """    extractionpath = pyi_getenv("_MEIPASS2");

    /* NOTE: record the in-child status here, because extractionpath
"""

V5_NEW = """    extractionpath = pyi_getenv("_MEIPASS2");
    /* SchnellVPN patch: only treat this process as a child of another onefile
     * build when the extracted _MEI directory is still present. During an
     * in-app update the old build's directory is already gone by the time the
     * replacement exe starts; keeping its stale _MEIPASS2 makes the bootloader
     * skip extraction and die before booting. */
    if (extractionpath && pyi_path_exists(extractionpath) != 1) {
        free(extractionpath);
        extractionpath = NULL;
    }

    /* NOTE: record the in-child status here, because extractionpath
"""


def _replace(path: Path, old: str, new: str, label: str) -> None:
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"{label}: already patched")
        return
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected 1 match in {path}, found {count}")
    # write_bytes keeps the source's original line endings and works on the
    # Python 3.8 interpreter used by the Windows 7 build.
    path.write_bytes(text.replace(old, new, 1).encode("utf-8"))
    print(f"{label}: patched")


def patch(root: Path) -> None:
    main_c = root / "bootloader" / "src" / "pyi_main.c"
    if not main_c.is_file():
        raise SystemExit(f"bootloader source not found: {main_c}")
    text = main_c.read_text(encoding="utf-8")
    if "_PYI_ARCHIVE_FILE" in text:
        _replace(main_c, V6_OLD, V6_NEW, "PyInstaller 6.x env reset")
        return
    if "_MEIPASS2" in text:
        _replace(main_c, V5_OLD, V5_NEW, "PyInstaller 5.x env reset")
        return
    raise SystemExit(f"unrecognised PyInstaller bootloader source: {main_c}")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    patch(Path(argv[1]).resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
