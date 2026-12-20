"""Shared launch paths for a checkout, a plugin and a standalone Python archive."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
import zipimport

VERSION = "0.3.0"
ARCHIVE = Path(__loader__.archive).resolve() if isinstance(__loader__, zipimport.zipimporter) else None
ENTRY = ARCHIVE or Path(__file__).resolve().with_name("motion.py")
INSTALL_ROOT = ENTRY.parent
PYTHON_TAG = f"{sys.platform}-{platform.machine()}-{sys.implementation.cache_tag}"
DATA = Path(os.environ.get("MOTIOKIT_DATA", Path.home() / ".motiokit"))
if not DATA.is_absolute():
    raise ValueError("MOTIOKIT_DATA must be an absolute directory outside projects")
LIBRARIES = DATA / VERSION / PYTHON_TAG


def bundled_file(name):
    if not ARCHIVE:
        return (INSTALL_ROOT / name).read_bytes()
    with zipfile.ZipFile(ARCHIVE) as archive:
        return archive.read(name)


def enable_libraries(workspace):
    if DATA.resolve().is_relative_to(workspace) or LIBRARIES.resolve().is_relative_to(workspace):
        raise ValueError("Keep MOTIOKIT_DATA outside the project workspace")
    if LIBRARIES.is_dir():
        check_installation()
        sys.path.insert(0, str(LIBRARIES))


def lock_digest():
    return hashlib.sha256(bundled_file("requirements.lock")).hexdigest()


def check_installation():
    marker = LIBRARIES / ".lock-sha256"
    if not marker.is_file() or marker.read_text().strip() != lock_digest():
        raise ValueError("Dependency lock mismatch. Choose a clean MOTIOKIT_DATA and rerun setup.")


def renderer_name():
    choice = os.environ.get("MOTIOKIT_RENDERER", "auto")
    native = sys.platform == "darwin" and Path("/usr/bin/swiftc").is_file()
    if choice not in ("auto", "swift", "portable"):
        raise ValueError("MOTIOKIT_RENDERER must be auto, swift, or portable")
    if choice == "auto":
        return "swift" if native else "portable"
    return choice


def portable_available():
    return installed_module("resvg_py")


def installed_module(name):
    spec = importlib.util.find_spec(name)
    return bool(spec and spec.origin and Path(spec.origin).resolve().is_relative_to(LIBRARIES.resolve()))


def ffmpeg_path(workspace):
    configured = os.environ.get("MOTIOKIT_FFMPEG")
    if configured:
        if not Path(configured).is_absolute() or not Path(configured).is_file():
            raise ValueError("MOTIOKIT_FFMPEG must point to an existing absolute executable")
        if Path(configured).is_relative_to(workspace) or Path(configured).resolve().is_relative_to(workspace):
            raise ValueError("Use an FFmpeg installation outside this workspace")
        return str(Path(configured).resolve())
    executable = shutil.which("ffmpeg")
    if executable and not Path(executable).resolve().is_relative_to(workspace):
        return str(Path(executable).resolve())
    if installed_module("imageio_ffmpeg"):
        import imageio_ffmpeg
        try:
            bundled = Path(imageio_ffmpeg.get_ffmpeg_exe())
            if bundled.is_absolute() and not bundled.resolve().is_relative_to(workspace):
                return str(bundled)
        except RuntimeError:
            return None
    return None


def setup():
    """Provision optional wheels in a versioned directory shared by installed clients."""
    if sys.version_info < (3, 10) and renderer_name() == "portable":
        raise ValueError("The portable renderer requires Python 3.10 or newer")
    if not LIBRARIES.exists():
        LIBRARIES.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=LIBRARIES.parent) as temp:
            staged = Path(temp) / "packages"
            lock = Path(temp) / "requirements.lock"
            lock.write_bytes(bundled_file("requirements.lock"))
            subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "install",
                            "--require-hashes", "--only-binary=:all:", "--no-deps",
                            "--target", str(staged), "-r", str(lock)],
                           cwd=temp, stdout=sys.stderr, check=True)
            (staged / ".lock-sha256").write_text(lock_digest() + "\n")
            try:
                staged.rename(LIBRARIES)
            except OSError:
                if not LIBRARIES.is_dir():
                    raise
    check_installation()
    print(f"Portable dependencies installed in {LIBRARIES}")


def config(client, workspace):
    """Print client setup without editing any existing client configuration."""
    arguments = ["-B", str(ENTRY), "--workspace", str(workspace), "serve"]
    server = {"command": sys.executable, "args": arguments}
    if client == "codex":
        print("[mcp_servers.motiokit]")
        print("command = " + json.dumps(sys.executable, ensure_ascii=False))
        print("args = " + json.dumps(arguments, ensure_ascii=False))
        print("tool_timeout_sec = 1800")
    elif client == "vscode":
        print(json.dumps({"servers": {"motiokit": {"type": "stdio", **server}}}, indent=2))
    elif client in ("mcp", "claude", "cursor", "antigravity"):
        print(json.dumps({"mcpServers": {"motiokit": server}}, indent=2))
    else:
        raise ValueError("Choose mcp, claude, cursor, antigravity, vscode or codex")
