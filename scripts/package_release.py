"""Build local repositories, source archives and the native MoviePilot V3 Release asset."""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from sync_v3 import sync

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ID = "WeComIPGuard"
RELEASES = ROOT / "release"


def manifest(target):
    return ROOT / f"package.{target}.json"


def plugin_dir(target):
    return ROOT / f"plugins.{target}" / PLUGIN_ID.lower()


def validate(target):
    plugin = plugin_dir(target)
    assets = plugin / "dist/assets"
    meta = json.loads(manifest(target).read_text())[PLUGIN_ID]
    version = meta["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version) or next(iter(meta["history"])) != f"v{version}":
        raise ValueError("Invalid version or missing history entry")
    cls = next(
        node
        for node in ast.parse((plugin / "__init__.py").read_text()).body
        if isinstance(node, ast.ClassDef) and node.name == PLUGIN_ID
    )
    attrs = {
        stmt.targets[0].id: ast.literal_eval(stmt.value)
        for stmt in cls.body
        if isinstance(stmt, ast.Assign)
    }
    if attrs["plugin_name"] != meta["name"] or attrs["plugin_version"] != version:
        raise ValueError("Marketplace and plugin metadata disagree")
    if target == "v3":
        sync(check=True)
        if not meta.get("release") or (plugin / "requirements.txt").exists():
            raise ValueError("Expected V3 release metadata and pyproject.toml only")
    elif json.loads((ROOT / "frontend/package.json").read_text())["version"] != version:
        raise ValueError("Frontend version mismatch")
    entry = (assets / "remoteEntry.js").read_text()
    for required in ("./Page", "./Config"):
        if required not in entry:
            raise ValueError("Missing federation component " + required)
    if not any(f'"{version}"' in chunk.read_text() for chunk in assets.glob("Console*.js")):
        raise ValueError(f"Rebuild the {target} UI before packaging")
    for chunk in assets.glob("*.js"):
        for name in re.findall(r"""['"](?:\./)?([\w.-]+\.(?:js|css))['"]""", chunk.read_text()):
            if not (assets / name).is_file():
                raise ValueError(f"Missing {name} imported from {chunk.name}")
    return version


def plugin_files(target):
    plugin = plugin_dir(target)
    return [
        *plugin.glob("*.py"),
        *(
            [plugin / "pyproject.toml", plugin / "README.md"]
            if target == "v3"
            else [plugin / "requirements.txt"]
        ),
        *[
            x
            for x in (plugin / "dist/assets").iterdir()
            if x.suffix in {".css", ".js"} and x.stat().st_size
        ],
    ]


def bundle(paths, target, base=ROOT):
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for src in sorted(set(paths)):
            if not src.is_file() or src.is_symlink():
                raise ValueError(f"Invalid file {src}")
            name = src.relative_to(base).as_posix()
            item = ZipInfo(name, (2026, 12, 13, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, src.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"Invalid zip {target.name}")
    return hashlib.sha256(target.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["v2", "v3"], default="v2")
    target = parser.parse_args().target
    version = validate(target)
    out = RELEASES / "v3" if target == "v3" else RELEASES
    out.mkdir(parents=True, exist_ok=True)
    plugin = plugin_files(target)
    paths = [
        manifest(target),
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        *sorted((ROOT / "docs").glob("*.md")),
        *plugin,
    ]
    # Both targets are needed to rebuild the common Vue sources and check the shared modules.
    other = "v2" if target == "v3" else "v3"
    sources = [
        *paths,
        manifest(other),
        *plugin_files(other),
        ROOT / "pyproject.toml",
        ROOT / "requirements-dev.txt",
        ROOT / ".gitignore",
        ROOT / ".gitattributes",
        *[
            ROOT / "frontend" / file
            for file in ("package.json", "package-lock.json", "tsconfig.json", "vite.config.ts")
        ],
        *[path for path in (ROOT / "frontend/src").rglob("*") if path.suffix in {".vue", ".css", ".ts"}],
        *sorted((ROOT / "tests").glob("*.py")),
        *sorted((ROOT / "scripts").glob("*.py")),
        *sorted((ROOT / "docs/images").glob("*.png")),
    ]
    archives = [
        (f"{PLUGIN_ID}-v{version}.zip", paths, ROOT),
        (f"{PLUGIN_ID}-v{version}-source.zip", sources, ROOT),
    ]
    if target == "v3":
        # MP installs this asset directly into app/plugins/wecomipguard/.
        archives.append((f"{PLUGIN_ID.lower()}_v{version}.zip", plugin, plugin_dir(target)))
    sums = []
    for name, files, base in archives:
        digest = bundle(files, out / name, base)
        sums.append(f"{digest}  {name}\n")
        print(name, len(files), "files", digest)
    (out / "SHA256SUMS").write_text("".join(sums))


if __name__ == "__main__":
    main()
