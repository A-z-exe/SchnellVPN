import importlib.util
from pathlib import Path


_TOOL = Path(__file__).resolve().parents[1] / "windows" / "tools" / "patch_pyinstaller_bootloader.py"


def _load_tool():
    spec = importlib.util.spec_from_file_location("patch_pyinstaller_bootloader", _TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_tree(tmp_path, body):
    main_c = tmp_path / "bootloader" / "src" / "pyi_main.c"
    main_c.parent.mkdir(parents=True)
    main_c.write_text(body, encoding="utf-8")
    return main_c


def test_v6_patch_requires_live_same_executable_parent(tmp_path):
    tool = _load_tool()
    body = "/* _PYI_ARCHIVE_FILE */\n" + tool.V6_OLD
    main_c = _fake_tree(tmp_path, body)

    tool.patch(tmp_path)
    patched = main_c.read_text(encoding="utf-8")

    assert "inherited onefile environment is stale; resetting environment" in patched
    assert "pyi_security_verify_onefile_parent_pid(pyi_ctx, parent_pid, false)" in patched
    assert "pyi_security_verify_onefile_parent_executable(pyi_ctx, parent_pid)" in patched
    assert 'sscanf(home_basename, "_MEI%08x", &parent_pid)' in patched
    assert "reset_environment = false;" in patched

    # Running the patch again must be a no-op.
    before = main_c.read_bytes()
    tool.patch(tmp_path)
    assert main_c.read_bytes() == before


def test_v5_patch_still_drops_missing_extraction_dir(tmp_path):
    tool = _load_tool()
    body = "/* _MEIPASS2 */\n" + tool.V5_OLD
    main_c = _fake_tree(tmp_path, body)

    tool.patch(tmp_path)
    patched = main_c.read_text(encoding="utf-8")

    assert "pyi_path_exists(extractionpath) != 1" in patched
    assert "extractionpath = NULL;" in patched
