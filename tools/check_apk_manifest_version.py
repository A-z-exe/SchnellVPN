"""Verify an APK's compiled AndroidManifest.xml reports a given versionName.

Usage:
    python tools/check_apk_manifest_version.py <path-to-apk> <expected-version>

Exits 0 when the manifest's string pool contains <expected-version> and 1
otherwise. Pure standard library (zipfile + struct): the binary manifest is
deflated inside the APK and AAPT2 compiles versionName into its string pool,
so this catches an APK that was built from a mismatched version.

CI uses this on tag builds to guarantee every published APK reports the tag
version (see .github/workflows/build.yml, "Verify every APK reports the tag
version").
"""
from __future__ import annotations

import struct
import sys
import zipfile


def manifest_strings(data: bytes) -> list[str]:
    """Decode every entry of the AXML string pool of a binary manifest."""
    if data[0:2] != b"\x03\x00":
        raise ValueError("not an AXML binary manifest")
    # First chunk after the 8-byte XML file header is the string pool:
    # type(2) headerSize(2) size(4) stringCount(4) styleCount(4) flags(4)
    # stringsStart(4) stylesStart(4), then the string-offset array.
    off = 8
    ctype = struct.unpack_from("<H", data, off)[0]
    if ctype != 0x0001:
        raise ValueError(f"unexpected first chunk type {ctype:#x}")
    string_count = struct.unpack_from("<I", data, off + 8)[0]
    flags = struct.unpack_from("<I", data, off + 16)[0]
    strings_start = struct.unpack_from("<I", data, off + 20)[0]
    base = off + strings_start  # string offsets are relative to the string data
    off_arr = off + 28
    utf8 = bool(flags & 0x10000)
    out: list[str] = []
    for i in range(string_count):
        so = struct.unpack_from("<I", data, off_arr + i * 4)[0]
        p = base + so
        if utf8:
            n = data[p]
            p += 1
            if n & 0x80:
                n = ((n & 0x7F) << 8) | data[p]
                p += 1
            out.append(data[p : p + n].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            if n == 0xFFFF:
                n = struct.unpack_from("<I", data, p)[0]
                p += 4
            out.append(data[p : p + n * 2].decode("utf-16-le", "replace"))
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    path, expected = argv[1], argv[2]
    with zipfile.ZipFile(path) as zf:
        names = set(zf.namelist())
        # APK: AndroidManifest.xml at the root.
        # AAB: base/manifest/AndroidManifest.xml inside the bundle.
        if "AndroidManifest.xml" in names:
            manifest_name = "AndroidManifest.xml"
        elif "base/manifest/AndroidManifest.xml" in names:
            manifest_name = "base/manifest/AndroidManifest.xml"
        else:
            print(f"{path}: no AndroidManifest.xml found (not an APK/AAB?)")
            return 1
        manifest = zf.read(manifest_name)
    try:
        strings = manifest_strings(manifest)
    except ValueError:
        # AAB: bundletool stores the manifest in protobuf XML, where every
        # string is a length-delimited UTF-8 field (e.g. the versionName
        # attribute value), so a plain byte search is exact enough here.
        if expected.encode("utf-8") in manifest:
            print(f"{path}: protobuf manifest contains {expected!r} — OK")
            return 0
        print(f"{path}: protobuf manifest does NOT contain {expected!r} "
              "— version mismatch")
        return 1
    joined = " ".join(strings)
    if expected in joined:
        print(f"{path}: manifest string pool contains {expected!r} — OK")
        return 0
    print(f"{path}: manifest string pool does NOT contain {expected!r} "
          f"(parsed {len(strings)} strings) — version mismatch")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
