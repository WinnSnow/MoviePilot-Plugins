"""Build a reproducible MoviePilot local repository and a matching source archive."""

import ast
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins.v2/wecomipguard"
ASSETS = PLUGIN / "dist/assets"
RELEASES = ROOT / "release"


def validate():
    meta = json.loads((ROOT / "package.v2.json").read_text())["WeComIPGuard"]
    version = meta["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Invalid version")
    cls = next(
        node
        for node in ast.parse((PLUGIN / "__init__.py").read_text()).body
        if isinstance(node, ast.ClassDef) and node.name == "WeComIPGuard"
    )
    attrs = {
        stmt.targets[0].id: ast.literal_eval(stmt.value)
        for stmt in cls.body
        if isinstance(stmt, ast.Assign)
    }
    if attrs["plugin_name"] != meta["name"] or attrs["plugin_version"] != version:
        raise ValueError("Marketplace and plugin metadata disagree")
    if json.loads((ROOT / "frontend/package.json").read_text())["version"] != version:
        raise ValueError("Frontend version mismatch")
    entry = (ASSETS / "remoteEntry.js").read_text()
    for required in ("./Page", "./Config"):
        if required not in entry:
            raise ValueError("Missing federation component " + required)
    for chunk in ASSETS.glob("*.js"):
        for name in re.findall(r"""['"](?:\./)?([\w.-]+\.(?:js|css))['"]""", chunk.read_text()):
            if not (ASSETS / name).is_file():
                raise ValueError(f"Missing {name} imported from {chunk.name}")
    return version


def bundle(paths, target):
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for src in sorted(set(paths)):
            if not src.is_file() or src.is_symlink():
                raise ValueError(f"Invalid file {src}")
            name = src.relative_to(ROOT).as_posix()
            item = ZipInfo(name, (2026, 12, 13, 0, 0, 0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            archive.writestr(item, src.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise ValueError(f"Invalid zip {target.name}")
    return hashlib.sha256(target.read_bytes()).hexdigest()


def main():
    version = validate()
    paths = [
        ROOT / "package.v2.json",
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        *sorted((ROOT / "docs").glob("*.md")),
        *PLUGIN.glob("*.py"),
        PLUGIN / "requirements.txt",
        *[x for x in ASSETS.iterdir() if x.suffix in {".css", ".js"} and x.stat().st_size],
    ]
    sources = [
        *paths,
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
        Path(__file__).resolve(),
        *sorted((ROOT / "docs/images").glob("*.png")),
    ]
    RELEASES.mkdir(exist_ok=True)
    sums = []
    for suffix, files in (("", paths), ("-source", sources)):
        name = f"WeComIPGuard-v{version}{suffix}.zip"
        digest = bundle(files, RELEASES / name)
        sums.append(f"{digest}  {name}\n")
        print(name, len(files), "files", digest)
    (RELEASES / "SHA256SUMS").write_text("".join(sums))


if __name__ == "__main__":
    main()
