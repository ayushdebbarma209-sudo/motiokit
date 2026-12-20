"""Build the local plugin marketplace, standalone Agent Skill, Python CLI and npm archive."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile

from distribution import VERSION

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DIST = PROJECT / "dist"
ENGINE = ["motion.py", "scene.py", "portable.py", "distribution.py", "native/main.swift",
          "requirements.lock"]
MANIFESTS = ["plugin.json", "mcp.json", ".codex-plugin/plugin.json",
             "codex-mcp.json", ".claude-plugin/plugin.json"]
SKILL = "skills/motiokit/SKILL.md"


def copy_files(destination, names):
    for name in names:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def compress(folder, output):
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(folder).as_posix())


def build_cli(output):
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name in ENGINE:
            archive.write(ROOT / name, name)
        archive.writestr("__main__.py", "from motion import main\nmain()\n")


def plugin_tree(folder):
    folder.mkdir()
    copy_files(folder, [*ENGINE, *MANIFESTS, "package.json",
                        "bin/motiokit.cjs", "bin/motiokit-mcp.cjs"])
    if (ROOT / SKILL).is_file():
        copy_files(folder, [SKILL])
    else:
        manifest = folder / ".codex-plugin/plugin.json"
        metadata = json.loads(manifest.read_text(encoding="utf-8"))
        metadata.pop("skills", None)
        write_json(manifest, metadata)
    (folder / "bin/motiokit.cjs").chmod(0o755)
    (folder / "bin/motiokit-mcp.cjs").chmod(0o755)


def build_marketplace(plugin, folder):
    item = {"name": "motiokit", "source": {"source": "local", "path": "./plugins/motiokit"},
            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
            "category": "Design"}
    write_json(folder / ".agents/plugins/marketplace.json", {
        "name": "motiokit-tools", "interface": {"displayName": "Motiokit Tools"}, "plugins": [item]
    })
    write_json(folder / ".claude-plugin/marketplace.json", {
        "name": "motiokit-tools", "owner": {"name": "Motiokit"},
        "plugins": [{"name": "motiokit", "source": "./plugins/motiokit", "version": VERSION}]
    })
    shutil.copytree(plugin, folder / "plugins/motiokit")


def build_skill(plugin, folder):
    skill = folder / "motiokit"
    copy_files(skill / "scripts", ENGINE)
    (skill / "SKILL.md").write_bytes((plugin / SKILL).read_bytes())

def build_npm(plugin, stage):
    copy_files(plugin, ["package.json", "bin/motiokit.cjs", "bin/motiokit-mcp.cjs"])
    for path in (plugin / "bin").iterdir():
        path.chmod(0o755)
    subprocess.run(["npm", "pack", "--offline", "--ignore-scripts", "--silent",
                    "--pack-destination", str(stage), "--cache", str(stage / "npm-cache")],
                   check=True, cwd=plugin)


def sign_release(stage, key):
    with tempfile.TemporaryDirectory() as private:
        if key is None:
            key = Path(private) / "release"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C",
                            f"motiokit-{VERSION}", "-f", str(key)], check=True)
        public = subprocess.check_output(["ssh-keygen", "-y", "-f", str(key)], text=True)
        public_key = stage / "release.pub"
        public_key.write_text(" ".join(public.split()[:2]) + "\n", encoding="ascii")
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n",
                        "motiokit-release", str(stage / "SHA256SUMS")], check=True)
        subprocess.run(["ssh-keygen", "-lf", str(public_key)], check=True)


def publish(stage, files):
    backup = stage / "previous"
    backup.mkdir()
    installed = []
    try:
        for item in files:
            target = DIST / item.name
            if target.exists():
                target.replace(backup / item.name)
            item.replace(target)
            installed.append(target)
    except OSError:
        for target in installed:
            target.unlink(missing_ok=True)
        for old in backup.iterdir():
            old.replace(DIST / old.name)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    signing = parser.add_mutually_exclusive_group(required=True)
    signing.add_argument("--signing-key", type=Path, help="Private SSH signing key outside the repository")
    signing.add_argument("--one-time-key", action="store_true", help="Use a temporary Ed25519 key for a local release")
    options = parser.parse_args()
    if options.signing_key and options.signing_key.resolve().is_relative_to(PROJECT):
        parser.error("Keep the signing key outside the project")
    DIST.mkdir(exist_ok=True)
    for name in ("plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/plugin.json", "package.json"):
        if json.loads((ROOT / name).read_text(encoding="utf-8"))["version"] != VERSION:
            raise ValueError(f"Update {name} to match runtime version {VERSION}")
    with tempfile.TemporaryDirectory(dir=DIST) as folder:
        stage = Path(folder)
        plugin = stage / "plugin"
        plugin_tree(plugin)
        build_marketplace(plugin, stage / "marketplace")
        compress(stage / "marketplace", stage / "motiokit-plugin.zip")
        if (plugin / SKILL).is_file():
            build_skill(plugin, stage / "skill")
            compress(stage / "skill", stage / "motiokit-skill.zip")
        else:
            print(f"Skipping optional agent skill because {SKILL} is missing")
        build_cli(stage / "motiokit.pyz")
        build_npm(plugin, stage)
        artifacts = sorted(path for path in stage.glob("motiokit*") if path.is_file())
        checksums = []
        for artifact in artifacts:
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
            checksums.append(f"{digest}  {artifact.name}\n")
        manifest = stage / "SHA256SUMS"
        manifest.write_bytes("".join(checksums).encode("ascii"))
        sign_release(stage, options.signing_key)
        publish(stage, [*artifacts, manifest, stage / "release.pub", stage / "SHA256SUMS.sig"])
        print("Packages written to", DIST)


if __name__ == "__main__":
    main()
