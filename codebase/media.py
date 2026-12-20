"""Local media validation, explicit HTTPS import and FFmpeg streams."""

import http.client
import ipaddress
import socket
import ssl
import subprocess
import urllib.parse
from pathlib import Path
from timeline import number

FORMATS = {
    "image": (".png", ".jpg", ".jpeg"),
    "video": (".mp4", ".mov", ".webm"),
    "audio": (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".mp4", ".mov"),
}


def media_path(base, src, kind):
    if (
        not isinstance(src, str)
        or Path(src).is_absolute()
        or Path(src).suffix.lower() not in FORMATS[kind]
    ):
        raise ValueError(f"expected project-relative {kind} file {FORMATS[kind]}")
    root = Path(base).resolve()
    path = root
    for part in Path(src).parts:
        path = path / part
        if part.startswith(".") or path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("use a visible file inside the project")
    if not path.is_file() or not 0 < path.stat().st_size <= (32 if kind == "image" else 512) * 1024**2:
        raise ValueError("missing, empty or oversized media")
    with path.open("rb") as stream:
        h = stream.read(16)
    if kind == "image" and not h.startswith((b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")):
        raise ValueError("expected a PNG or JPEG")
    return str(path)


def audio_tracks(tracks, base):
    if not isinstance(tracks, list) or len(tracks) > 16:
        raise ValueError("expected up to 16 audio tracks")
    out = []
    for i, track in enumerate(tracks):
        if not isinstance(track, dict) or set(track) - {
            "source",
            "start",
            "trim",
            "volume",
            "duration",
        }:
            raise ValueError(f"track {i}: expected source, start, trim, duration and volume")
        item = dict(start=0, trim=0, volume=1, duration=600)
        item.update(track)
        for key in ("start", "trim", "volume", "duration"):
            if not number(item[key], 0, 8 if key == "volume" else 86400) or (
                key == "duration" and not item[key]
            ):
                raise ValueError(f"track {i}.{key}: invalid value")
        item["source"] = media_path(base, item.get("source"), "audio")
        out.append(item)
    return out


def fetch(url, target):
    """Pin the checked address, verify TLS by hostname, and never follow redirects."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username is not None or u.port not in (None, 443):
        raise ValueError("use a direct public HTTPS URL on port 443")
    addresses = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
    if not ips or any(
        not ip.is_global or ip.is_multicast or getattr(ip, "ipv4_mapped", None) for ip in ips
    ):
        raise ValueError("only public addresses are supported")
    conn = http.client.HTTPSConnection(u.hostname, timeout=12)
    try:
        with socket.create_connection((str(ips[0]), 443), timeout=12) as sock:
            conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
            conn.request("GET", urllib.parse.urlunsplit(("", "", u.path or "/", u.query, "")))
            r = conn.getresponse()
            if r.status != 200:
                raise ValueError(f"HTTP {r.status}: use the final direct asset URL")
            data = r.read(8 * 1024**2 + 1)
            if len(data) > 8 * 1024**2:
                raise ValueError("asset exceeds 8 MiB")
            target.write_bytes(data)
    except http.client.HTTPException as e:
        raise ValueError("invalid HTTPS response") from e
    finally:
        conn.close()


def file_input(path):
    return [
        "-protocol_whitelist",
        "file",
        "-format_whitelist",
        "mov,matroska,webm,mp3,wav,flac,ogg,aac",
        "-i",
        path,
    ]


def video_frame(ffmpeg, path, t, width, height):
    cmd = [
        ffmpeg,
        "-nostdin",
        "-loglevel",
        "error",
        "-ss",
        str(t),
        *file_input(path),
        "-frames:v",
        "1",
        "-vf",
        f"scale={min(4096, max(1, int(width)))}:{min(4096, max(1, int(height)))}",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    run = subprocess.run(cmd, capture_output=True, timeout=30)
    if run.returncode:
        raise ValueError("Video decode failed: " + run.stderr.decode(errors="replace")[-400:])
    return run.stdout


def mix(tracks, duration, webm):
    if not tracks:
        return ["-an"]
    inputs, filters, labels = [], [], []
    for i, a in enumerate(tracks, 1):
        inputs.extend(file_input(a["source"]))
        delay = round(a["start"] * 1000)
        filters.append(
            f"[{i}:a:0]atrim=start={a['trim']}:duration={a['duration']},"
            f"asetpts=PTS-STARTPTS,volume={a['volume']},adelay={delay}:all=1[a{i}]"
        )
        labels.append(f"[a{i}]")
    filters.append(
        "".join(labels) + f"amix=inputs={len(tracks)}:normalize=0,apad,atrim=duration={duration}[mix]"
    )
    return inputs + [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "0:v",
        "-map",
        "[mix]",
        "-c:a",
        "libopus" if webm else "aac",
    ]
