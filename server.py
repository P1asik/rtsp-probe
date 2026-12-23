from __future__ import annotations

import argparse
import atexit
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from http import HTTPStatus
from http.client import HTTPConnection, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
PID_FILE = ROOT / ".rtsp_probe.pid"
HOST = "127.0.0.1"
PORT = int(os.environ.get("RTSP_PROBE_PORT", "8765"))
MAX_URLS = 80
HOST_PATTERN = re.compile(r"^[a-zA-Z0-9._:-]+$")
PORT_PRESETS = {
    "camera": [554, 8554, 80, 443],
    "panel": [80, 443, 554, 5060, 8080],
    "api": [80, 443, 8080, 8443],
    "rtsp": [554, 8554, 10554],
    "sip": [5060, 5061],
    "custom": [],
}
HTTP_PORTS = {80, 443, 8000, 8080, 8081, 8443, 8888}


def ffprobe_path() -> str | None:
    return media_binary_path("ffprobe")


def ffmpeg_path() -> str | None:
    return media_binary_path("ffmpeg")


def vlc_path() -> str | None:
    candidates: list[str | None] = [
        os.environ.get("VLC_PATH"),
        str(ROOT / "bin" / "vlc.exe"),
        str(
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "VideoLAN"
            / "VLC"
            / "vlc.exe"
        ),
        str(
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "VideoLAN"
            / "VLC"
            / "vlc.exe"
        ),
        *vlc_registry_candidates(),
        shutil.which("vlc"),
        shutil.which("vlc.exe"),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        normalized = str(candidate).strip().strip('"')
        if "," in normalized and normalized.lower().endswith((".exe,0", ".exe,1")):
            normalized = normalized.rsplit(",", 1)[0]
        path = Path(normalized)
        if path.is_dir():
            path = path / "vlc.exe"
        if str(path) and path.exists():
            return str(path)
    return None


def vlc_registry_candidates() -> list[str]:
    if os.name != "nt":
        return []
    try:
        import winreg
    except Exception:
        return []

    candidates: list[str] = []
    hives = [winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE]
    keys = [
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\vlc.exe",
        r"SOFTWARE\VideoLAN\VLC",
        r"SOFTWARE\WOW6432Node\VideoLAN\VLC",
        r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\VLC media player",
        r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\VLC media player",
    ]
    value_names = ["", "Path", "InstallDir", "InstallLocation", "DisplayIcon"]
    for hive in hives:
        for key_name in keys:
            try:
                with winreg.OpenKey(hive, key_name) as key:
                    for value_name in value_names:
                        try:
                            value, _ = winreg.QueryValueEx(key, value_name)
                        except OSError:
                            continue
                        if not value:
                            continue
                        text = str(value).strip().strip('"')
                        if text:
                            candidates.append(text)
            except OSError:
                continue
    return candidates


def media_binary_path(name: str) -> str | None:
    executable = f"{name}.exe" if os.name == "nt" else name
    candidates: list[str | None] = [
        os.environ.get(f"{name.upper()}_PATH"),
        str(ROOT / "bin" / executable),
        str(ROOT / "bin" / name),
        shutil.which(name),
        shutil.which(executable),
    ]

    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
        candidates.extend(
            [
                str(local / "Microsoft" / "WinGet" / "Links" / executable),
                str(program_files / "ffmpeg" / "bin" / executable),
                str(Path(r"C:\ffmpeg") / "bin" / executable),
            ]
        )
        packages = local / "Microsoft" / "WinGet" / "Packages"
        if packages.exists():
            candidates.extend(
                str(path) for path in packages.glob(f"Gyan.FFmpeg_*/*/bin/{executable}")
            )
            candidates.extend(
                str(path) for path in packages.glob(f"Gyan.FFmpeg_*/bin/{executable}")
            )

    for candidate in candidates:
        if not candidate:
            continue
        path = Path(str(candidate).strip().strip('"'))
        if path.is_file():
            return str(path)
    return None


def media_version(path: str | None, name: str) -> str:
    if not path:
        return f"{name} не найден"
    try:
        result = subprocess.run(
            [path, "-version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=4,
        )
    except Exception:
        return f"{name} найден, но версия недоступна"
    first_line = (result.stdout or result.stderr).splitlines()
    return first_line[0] if first_line else f"{name} найден"


def ffprobe_version(path: str | None) -> str:
    return media_version(path, "ffprobe")


def ffmpeg_version(path: str | None) -> str:
    return media_version(path, "ffmpeg")


def parse_urls(raw: object) -> list[str]:
    if isinstance(raw, list):
        lines = [str(item).strip() for item in raw]
    else:
        lines = str(raw or "").splitlines()

    urls: list[str] = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        found = re.findall(r"rtsp://[^\s]+", line, flags=re.IGNORECASE)
        if found:
            urls.extend(clean_url(item) for item in found)
    result: list[str] = []
    seen: set[str] = set()
    for url in urls:
        try:
            parts = urlsplit(url)
            if not parts.hostname or parts.port == 0 or any(c in url for c in "\\\r\n"):
                continue
        except ValueError:
            continue
        if not url or url in seen:
            continue
        seen.add(url)
        result.append(url)
        if len(result) >= MAX_URLS:
            break
    return result


def clean_url(url: str) -> str:
    return url.strip().rstrip("),.;")


def open_in_vlc(raw_url: object) -> dict:
    urls = parse_urls(raw_url)
    if not urls:
        return {"error": "Вставь RTSP-ссылку."}
    url = urls[0]
    player = vlc_path()
    if player:
        try:
            popen_kwargs = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if os.name == "nt":
                popen_kwargs["creationflags"] = (
                    subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
                )
            subprocess.Popen([player, url], **popen_kwargs)
            return {
                "status": "ok",
                "url": mask_url(url),
                "summary": "Открыл поток в VLC.",
            }
        except Exception:
            return {
                "error": "VLC найден, но не запустился.",
                "url": mask_url(url),
            }

    return {
        "error": (
            "VLC не найден. Установи VLC через INSTALL_WINDOWS.bat, "
            "или положи vlc.exe в папку bin, "
            "или укажи путь через переменную VLC_PATH. "
            "Ссылка rtsp:// не открывается через Windows по умолчанию, чтобы не вызывать системную ошибку."
        ),
        "url": mask_url(url),
    }


def open_cmd_for_target(
    raw_target: object, preset: object, custom_ports: object, timeout_sec: int
) -> dict:
    targets = parse_targets(raw_target)
    if not targets:
        return {"error": "Вставь IP, домен, URL, RTSP-ссылку."}
    if os.name != "nt":
        return {"error": "Открытие CMD доступно только на Windows."}

    target = targets[0]
    host = safe_host(target.get("host"))
    if not host:
        return {"error": "Не удалось выделить безопасный host для CMD."}

    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    cmd_path = system_root / "System32" / "cmd.exe"
    if not cmd_path.exists():
        fallback = shutil.which("cmd.exe")
        if not fallback:
            return {"error": "Не найден системный cmd.exe."}
        cmd_path = Path(fallback)

    ports = parse_ports(preset, custom_ports, [target.get("port")])[:16]
    timeout_ms = str(max(1, min(timeout_sec, 30)) * 1000)
    wait_ms = str(max(300, min(timeout_sec * 1000, 1500)))
    ports_ps = ", ".join(str(port) for port in ports) or "80"
    source = mask_url(str(target.get("source") or host))

    script = f"""@echo off
chcp 65001 >nul
title RTSP Probe - {host}
echo RTSP Probe
echo Target: {host}
echo.
echo [1/4] PING stage 1 from this PC
ping -n 3 -w {timeout_ms} {host}
echo.
echo [2/4] PING stage 2 control check
ping -n 3 -w {timeout_ms} {host}
echo.
echo [3/4] TRACERT route from this PC
tracert -d -h 15 -w {wait_ms} {host}
echo.
echo [4/4] TCP ports
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$hostName='{host}'; $ports=@({ports_ps}); foreach($port in $ports) {{ $sw=[Diagnostics.Stopwatch]::StartNew(); try {{ $client=New-Object Net.Sockets.TcpClient; $iar=$client.BeginConnect($hostName,$port,$null,$null); $ok=$iar.AsyncWaitHandle.WaitOne({timeout_ms}); if($ok -and $client.Connected) {{ $client.EndConnect($iar); Write-Host ('OPEN   ' + $port + '   ' + $sw.ElapsedMilliseconds + ' ms') }} else {{ Write-Host ('CLOSED ' + $port) }}; $client.Close() }} catch {{ Write-Host ('CLOSED ' + $port + '   ' + $_.Exception.Message) }} }}"
echo.
echo Done. This window stays open until you close it.
del "%~f0"
"""

    try:
        with tempfile.NamedTemporaryFile(
            "w", suffix=".cmd", prefix="rtsp_probe_", delete=False, encoding="utf-8", newline="\r\n"
        ) as temp:
            temp.write(script)
            script_path = Path(temp.name)
        command_line = f'"{cmd_path}" /D /K call "{script_path}"'
        process = subprocess.Popen(
            command_line,
            executable=str(cmd_path),
            cwd=str(script_path.parent),
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
            shell=False,
        )
    except Exception:
        return {"error": "Не удалось запустить CMD."}

    return {
        "status": "ok",
        "host": host,
        "source": source,
        "ports": ports,
        "pid": process.pid,
        "summary": "Открыл CMD с ping, tracert и проверкой TCP-портов.",
    }


def mask_url(url: str) -> str:
    """Keep only the endpoint in diagnostic output."""
    try:
        parts = urlsplit(url if "://" in url else "//" + url)
        host = parts.hostname or ""
        if not host:
            return "[hidden]"
        if ":" in host:
            host = f"[{host}]"
        if parts.port:
            host = f"{host}:{parts.port}"
        return f"{parts.scheme}://{host}" if parts.scheme else host
    except ValueError:
        return "[hidden]"


def run_ffprobe(url: str, timeout_sec: int, transport: str, index: int) -> dict:
    probe = ffprobe_path()
    started = time.perf_counter()
    if not probe:
        return {
            "index": index,
            "status": "fail",
            "url": mask_url(url),
            "elapsed_ms": 0,
            "error": "ffprobe не найден. Установи FFmpeg или положи ffprobe.exe в папку bin.",
            "summary": "Проверка не выполнена: нет ffprobe.",
            "recommendation": "Установить FFmpeg/ffprobe и повторить проверку.",
        }

    timeout_us = str(max(1, timeout_sec) * 1_000_000)
    command = [
        probe,
        "-hide_banner",
        "-v",
        "error",
        "-rtsp_transport",
        transport,
        "-timeout",
        timeout_us,
        "-rw_timeout",
        timeout_us,
        "-show_streams",
        "-show_format",
        "-of",
        "json",
        url,
    ]

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(3, timeout_sec + 2),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return failure(index, url, started, "timeout", "Поток не ответил за заданное время.")
    except Exception as error:
        return failure(index, url, started, "error", f"ffprobe не запустился: {error}")

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if completed.returncode != 0:
        return failure(
            index,
            url,
            started,
            classify_error(completed.stderr),
            completed.stderr.strip() or "ffprobe вернул ошибку.",
        )

    try:
        payload = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError:
        return failure(index, url, started, "invalid_json", "ffprobe вернул нечитаемый JSON.")

    return analyze_probe(index, url, payload, elapsed_ms)


def failure(index: int, url: str, started: float, code: str, error: str) -> dict:
    elapsed_ms = int((time.perf_counter() - started) * 1000)
    summary, recommendation = explain_error(code, error)
    return {
        "index": index,
        "status": "fail",
        "url": mask_url(url),
        "elapsed_ms": elapsed_ms,
        "error_code": code,
        "error": code,
        "summary": summary,
        "recommendation": recommendation,
    }


def compact_error(error: str) -> str:
    text = re.sub(r"\s+", " ", error or "").strip()
    text = re.sub(r"(?i)(?:https?|rtsps?)://\S+", "[URL]", text)
    return text[:700]


def classify_error(error: str) -> str:
    text = (error or "").lower()
    if "401 " in text or "unauthorized" in text:
        return "unauthorized"
    if "forbidden" in text or "403 " in text:
        return "forbidden"
    if "404 " in text or "not found" in text:
        return "not_found"
    if "connection refused" in text:
        return "refused"
    if "timed out" in text or "connection timeout" in text:
        return "timeout"
    if "no route" in text or "network is unreachable" in text:
        return "network"
    if "invalid data" in text:
        return "invalid_data"
    if "server returned" in text:
        return "server_error"
    return "error"


def explain_error(code: str, error: str) -> tuple[str, str]:
    if code == "unauthorized":
        return (
            "RTSP отвечает, но не пускает: ошибка авторизации.",
            "Проверить логин/пароль, права учётки и корректность RTSP-ссылки.",
        )
    if code == "forbidden":
        return (
            "RTSP-сервер запретил доступ.",
            "Проверить права, IP-фильтрацию и доступность потока для этой учётки.",
        )
    if code == "not_found":
        return (
            "RTSP-сервер доступен, но поток/путь не найден.",
            "Проверить путь канала, номер потока, main/sub stream и настройки камеры.",
        )
    if code == "timeout":
        return (
            "Поток не отвечает в пределах таймаута.",
            "Проверить сеть, порт, маршрутизацию, питание устройства.",
        )
    if code == "refused":
        return (
            "Соединение отклонено на стороне адреса/порта.",
            "Проверить порт RTSP, firewall, доступность устройства и включён ли RTSP.",
        )
    if code == "network":
        return (
            "До адреса нет сетевого маршрута.",
            "Проверить VPN/сеть, адрес устройства, маршрут и доступность из текущей сети.",
        )
    if code == "invalid_data":
        return (
            "Ответ получен, но это не похоже на корректный медиапоток.",
            "Проверить ссылку, протокол, поток и настройки RTSP на устройстве.",
        )
    return (
        "ffprobe не смог разобрать поток.",
        "Посмотреть текст ошибки, проверить ссылку, доступность устройства и параметры RTSP.",
    )


def analyze_probe(index: int, url: str, payload: dict, elapsed_ms: int) -> dict:
    streams = payload.get("streams") or []
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
    fmt = payload.get("format") or {}

    if not video_streams:
        return {
            "index": index,
            "status": "warn",
            "url": mask_url(url),
            "elapsed_ms": elapsed_ms,
            "summary": "RTSP доступен, но видеопоток не найден.",
            "recommendation": "Проверить, что ссылка ведёт именно на канал с видео.",
            "audio": describe_audio(audio_streams),
            "format_name": fmt.get("format_name", ""),
        }

    video = video_streams[0]
    codec = (video.get("codec_name") or "").lower()
    width = video.get("width")
    height = video.get("height")
    fps = parse_fps(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    bitrate = first_value(video.get("bit_rate"), fmt.get("bit_rate"))
    profile = video.get("profile") or ""
    pix_fmt = video.get("pix_fmt") or ""
    level = video.get("level")

    status = "ok"
    summary = "Поток доступен, видеокодек H.264."
    recommendation = "Проверь воспроизведение в целевом плеере."

    if codec in {"hevc", "h265"}:
        status = "warn"
        summary = "Поток доступен, но используется H.265/HEVC."
        recommendation = "Проверь, поддерживает ли плеер HEVC."
    elif codec and codec != "h264":
        status = "warn"
        summary = f"Поток доступен, но кодек не H.264: {codec}."
        recommendation = "Проверь поддержку кодека в плеере."

    notes: list[str] = []
    if width and height and int(width) >= 2560:
        notes.append("Высокое разрешение: стоит проверить нагрузку/битрейт и наличие substream.")
    if fps and fps > 30:
        notes.append("FPS выше 30: может быть лишняя нагрузка для сети/архива.")
    if not bitrate:
        notes.append("Bitrate не указан в выводе ffprobe.")

    return {
        "index": index,
        "status": status,
        "url": mask_url(url),
        "elapsed_ms": elapsed_ms,
        "codec": codec or "unknown",
        "codec_long_name": video.get("codec_long_name", ""),
        "profile": profile,
        "level": level,
        "pix_fmt": pix_fmt,
        "resolution": f"{width}x{height}" if width and height else "",
        "width": width,
        "height": height,
        "fps": fps,
        "bitrate": format_bitrate(bitrate),
        "audio": describe_audio(audio_streams),
        "format_name": fmt.get("format_name", ""),
        "summary": summary,
        "recommendation": recommendation,
        "notes": notes,
        "raw_video": {
            "codec_name": codec,
            "profile": profile,
            "level": level,
            "pix_fmt": pix_fmt,
            "avg_frame_rate": video.get("avg_frame_rate"),
            "r_frame_rate": video.get("r_frame_rate"),
        },
    }


def parse_fps(value: object) -> float | None:
    if not value:
        return None
    text = str(value)
    try:
        if "/" in text:
            num, den = text.split("/", 1)
            den_float = float(den)
            if den_float == 0:
                return None
            return round(float(num) / den_float, 2)
        return round(float(text), 2)
    except ValueError:
        return None


def first_value(*values: object) -> int | None:
    for value in values:
        if value in (None, "", "N/A"):
            continue
        try:
            return int(float(str(value)))
        except ValueError:
            continue
    return None


def format_bitrate(value: int | None) -> str:
    if not value:
        return ""
    if value >= 1_000_000:
        return f"{value / 1_000_000:.2f} Mbps"
    if value >= 1_000:
        return f"{value / 1_000:.0f} Kbps"
    return f"{value} bps"


def describe_audio(audio_streams: list[dict]) -> str:
    if not audio_streams:
        return "нет"
    codecs = sorted({(stream.get("codec_name") or "unknown").lower() for stream in audio_streams})
    return ", ".join(codecs)


def probe_many(urls: list[str], timeout_sec: int, transport: str, concurrency: int) -> dict:
    started = time.perf_counter()
    results: list[dict] = []
    max_workers = max(1, min(concurrency, 8, len(urls) or 1))
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(run_ffprobe, url, timeout_sec, transport, index + 1)
            for index, url in enumerate(urls)
        ]
        for future in as_completed(futures):
            results.append(future.result())

    results.sort(key=lambda item: item["index"])
    counters = {
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "warn": sum(1 for item in results if item["status"] == "warn"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
    }
    return {
        "results": results,
        "count": len(results),
        "counters": counters,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "ffprobe": ffprobe_version(ffprobe_path()) if ffprobe_path() else "ffprobe не найден",
    }


def snapshot_one(raw_url: object, timeout_sec: int, transport: str) -> dict:
    urls = parse_urls(raw_url)
    if not urls:
        return {"error": "Вставь RTSP-ссылку."}
    url = urls[0]
    ffmpeg = ffmpeg_path()
    if not ffmpeg:
        return {
            "status": "fail",
            "url": mask_url(url),
            "summary": "Снимок не сделан: ffmpeg не найден.",
            "recommendation": "Установить FFmpeg или положить ffmpeg.exe в папку bin рядом с server.py.",
        }

    timeout_us = str(max(1, timeout_sec) * 1_000_000)
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-rtsp_transport",
        transport,
        "-timeout",
        timeout_us,
        "-i",
        url,
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "pipe:1",
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            timeout=max(5, timeout_sec + 4),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return {
            "status": "fail",
            "url": mask_url(url),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": "Кадр не получен: поток не ответил за таймаут.",
            "recommendation": "Проверить доступность RTSP, порт, логин/пароль и сеть.",
        }
    except Exception:
        return {
            "status": "fail",
            "url": mask_url(url),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": "Кадр не получен.",
            "recommendation": "Проверить ffmpeg и RTSP-ссылку.",
        }

    elapsed_ms = int((time.perf_counter() - started) * 1000)
    if completed.returncode != 0 or not completed.stdout:
        return {
            "status": "fail",
            "url": mask_url(url),
            "elapsed_ms": elapsed_ms,
            "summary": "ffmpeg не смог получить кадр.",
            "recommendation": "Проверить, что поток содержит видео и доступен по этой ссылке.",
            "error": "Не удалось получить кадр.",
        }

    return {
        "status": "ok",
        "url": mask_url(url),
        "elapsed_ms": elapsed_ms,
        "mime": "image/jpeg",
        "image": f"data:image/jpeg;base64,{base64.b64encode(completed.stdout).decode('ascii')}",
        "summary": "Кадр получен.",
        "recommendation": "Если картинка корректная, поток отдаёт видео. Дальше смотри кодек и стабильность.",
    }


def stability_many(
    urls: list[str], timeout_sec: int, transport: str, samples: int, interval_sec: float
) -> dict:
    started = time.perf_counter()
    results = [
        stability_one(index + 1, url, timeout_sec, transport, samples, interval_sec)
        for index, url in enumerate(urls)
    ]
    counters = {
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "warn": sum(1 for item in results if item["status"] == "warn"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
    }
    return {
        "results": results,
        "count": len(results),
        "counters": counters,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "samples": samples,
        "interval_sec": interval_sec,
    }


def stability_one(
    index: int, url: str, timeout_sec: int, transport: str, samples: int, interval_sec: float
) -> dict:
    started = time.perf_counter()
    sample_results: list[dict] = []
    last_probe: dict | None = None
    samples = max(1, min(samples, 20))

    for sample_index in range(samples):
        probe = run_ffprobe(url, timeout_sec, transport, sample_index + 1)
        if probe["status"] in {"ok", "warn"}:
            last_probe = probe
        sample_results.append(
            {
                "index": sample_index + 1,
                "status": probe["status"],
                "elapsed_ms": probe.get("elapsed_ms", 0),
                "codec": probe.get("codec", ""),
                "summary": probe.get("summary", ""),
                "error": probe.get("error", ""),
            }
        )
        if sample_index < samples - 1 and interval_sec > 0:
            time.sleep(min(interval_sec, 10))

    ok_samples = sum(1 for sample in sample_results if sample["status"] == "ok")
    warn_samples = sum(1 for sample in sample_results if sample["status"] == "warn")
    fail_samples = sum(1 for sample in sample_results if sample["status"] == "fail")
    good_samples = ok_samples + warn_samples
    availability = round((good_samples / samples) * 100)

    if fail_samples == 0 and warn_samples == 0:
        status = "ok"
        summary = f"Стабильно: {samples}/{samples} проверок OK."
        recommendation = "Поток выглядит стабильным на выбранном интервале."
    elif good_samples > 0:
        status = "warn"
        summary = (
            f"Нестабильно: доступность {availability}%, успешных замеров {good_samples}/{samples}."
        )
        recommendation = (
            "Проверить сеть, нагрузку, питание устройства, bitrate и стабильность RTSP-сервиса."
        )
    else:
        status = "fail"
        summary = f"Поток не подтвердился: 0/{samples} успешных замеров."
        recommendation = "Проверить адрес, порт, логин/пароль, маршрут и доступность устройства."

    base = dict(
        last_probe or failure(index, url, started, "timeout", "Нет успешных замеров стабильности.")
    )
    base.update(
        {
            "index": index,
            "status": status,
            "url": mask_url(url),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": summary,
            "recommendation": recommendation,
            "stability": {
                "samples": samples,
                "ok": ok_samples,
                "warn": warn_samples,
                "fail": fail_samples,
                "availability": availability,
                "items": sample_results,
            },
        }
    )
    return base


def parse_targets(raw: object) -> list[dict]:
    lines = (
        str(raw or "").splitlines() if not isinstance(raw, list) else [str(item) for item in raw]
    )
    targets: list[dict] = []
    seen: set[str] = set()
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            host, port = extract_host_port(line)
        except ValueError:
            continue
        if not host:
            continue
        key = f"{host}|{port or ''}"
        if key in seen:
            continue
        seen.add(key)
        targets.append({"host": host, "port": port, "label": host, "source": mask_url(line)})
        if len(targets) >= MAX_URLS:
            break
    return targets


def extract_host_port(value: str) -> tuple[str, int | None]:
    text = value.strip()
    if "://" in text:
        parts = urlsplit(text)
        try:
            port = parts.port
        except ValueError:
            port = None
        return safe_host(parts.hostname), safe_port(port)
    if "/" in text:
        text = text.split("/", 1)[0]
    if ":" in text and text.count(":") == 1:
        host, raw_port = text.rsplit(":", 1)
        return safe_host(host), safe_port(raw_port)
    return safe_host(text), None


def safe_host(value: object) -> str:
    host = str(value or "").strip().strip("[]")
    if not host or host.startswith(("-", "/")) or len(host) > 255 or not HOST_PATTERN.match(host):
        return ""
    return host


def safe_port(value: object) -> int | None:
    if value in (None, ""):
        return None
    try:
        port = int(value)
    except Exception:
        return None
    return port if 1 <= port <= 65535 else None


def parse_ports(preset: object, custom_ports: object, target_ports: list[int | None]) -> list[int]:
    ports: list[int] = []
    preset_name = str(preset or "camera").lower()
    ports.extend(PORT_PRESETS.get(preset_name, PORT_PRESETS["camera"]))
    for raw in re.split(r"[\s,;]+", str(custom_ports or "")):
        port = safe_port(raw)
        if port:
            ports.append(port)
    ports.extend(port for port in target_ports if port)
    return sorted(set(ports))


def check_many_targets(
    raw_targets: object,
    preset: object,
    custom_ports: object,
    timeout_sec: int,
    concurrency: int,
    do_ping: bool,
    api_path: object,
) -> dict:
    started = time.perf_counter()
    targets = parse_targets(raw_targets)
    if not targets:
        return {"error": "Вставь IP, домен, URL, RTSP-ссылку."}
    ports = parse_ports(preset, custom_ports, [target.get("port") for target in targets])
    max_workers = max(1, min(concurrency, 8, len(targets)))
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                check_target, index + 1, target, ports, timeout_sec, do_ping, str(api_path or "/")
            )
            for index, target in enumerate(targets)
        ]
        for future in as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda item: item["index"])
    counters = {
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "warn": sum(1 for item in results if item["status"] == "warn"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
    }
    return {
        "results": results,
        "ports": ports,
        "count": len(results),
        "counters": counters,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }


def check_target(
    index: int, target: dict, ports: list[int], timeout_sec: int, do_ping: bool, api_path: str
) -> dict:
    started = time.perf_counter()
    host = target["host"]
    ping = (
        ping_host(host, timeout_sec)
        if do_ping
        else {
            "status": "skip",
            "summary": "Ping отключён.",
            "source": "Ping не запускался.",
            "stages": [],
            "attempts": [],
        }
    )
    with ThreadPoolExecutor(max_workers=max(1, min(len(ports), 12))) as executor:
        futures = [executor.submit(check_port, host, port, timeout_sec, api_path) for port in ports]
        port_results = [future.result() for future in as_completed(futures)]
    port_results.sort(key=lambda item: item["port"])
    open_ports = [item for item in port_results if item["status"] == "open"]
    warn_ports = [item for item in port_results if item["status"] == "warn"]
    closed_ports = [item for item in port_results if item["status"] == "closed"]

    if open_ports or warn_ports:
        status = "ok"
    elif ping.get("status") in {"ok", "warn"}:
        status = "warn"
    else:
        status = "fail"

    summary, recommendation = explain_target_status(
        host, ping, open_ports, warn_ports, closed_ports, ports
    )
    return {
        "index": index,
        "status": status,
        "host": host,
        "label": target.get("label") or host,
        "source": target.get("source") or host,
        "ping": ping,
        "ports": port_results,
        "open_ports": [item["port"] for item in open_ports],
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "summary": summary,
        "recommendation": recommendation,
    }


def ping_host(host: str, timeout_sec: int) -> dict:
    started = time.perf_counter()
    stages = [
        run_ping_stage(host, timeout_sec, 1, "Основной замер"),
        run_ping_stage(host, timeout_sec, 2, "Контрольный замер"),
    ]
    attempts = [attempt for stage in stages for attempt in stage["attempts"]]
    sent = sum(stage["sent"] for stage in stages)
    received = sum(stage["received"] for stage in stages)
    rtts = [attempt["rtt_ms"] for attempt in attempts if attempt.get("rtt_ms") is not None]
    loss_percent = round(((sent - received) / sent) * 100) if sent else 100

    stage_statuses = [stage["status"] for stage in stages]
    if stage_statuses == ["ok", "ok"]:
        status = "ok"
    elif received > 0:
        status = "warn"
    else:
        status = "fail"

    if status == "ok":
        summary = f"Ping устойчивый: {received}/{sent} ответов, потерь {loss_percent}%, среднее {round(sum(rtts) / len(rtts), 1) if rtts else '-'} мс."
        recommendation = "ICMP с текущего ПК до цели проходит стабильно. Если сервис не работает, смотри TCP-порты, RTSP/API и маршрут."
    elif status == "warn":
        summary = f"Ping нестабильный: {received}/{sent} ответов, потерь {loss_percent}%. Один замер мог исказиться VPN/маршрутом/потерями."
        recommendation = "Не делать вывод только по ICMP. Сравнить с TCP-портами, маршрут и DNS."
    else:
        summary = "Ping не проходит в двух замерах. ICMP может быть заблокирован или цель недоступна из текущей сети."
        recommendation = "Проверить VPN, локальную сеть, маршрут, firewall и TCP-порты. Если TCP открыт, ICMP может быть просто запрещён."

    return {
        "status": status,
        "source": "Системная команда ping запущена локально с этого ПК.",
        "local_ip": local_route_ip(host),
        "sent": sent,
        "received": received,
        "loss_percent": loss_percent,
        "min_ms": min(rtts) if rtts else None,
        "avg_ms": round(sum(rtts) / len(rtts), 1) if rtts else None,
        "max_ms": max(rtts) if rtts else None,
        "stages": stages,
        "attempts": attempts,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "summary": summary,
        "recommendation": recommendation,
    }


def run_ping_stage(host: str, timeout_sec: int, stage: int, name: str) -> dict:
    started = time.perf_counter()
    count = 3
    timeout_sec = max(1, min(timeout_sec, 30))
    timeout_ms = str(timeout_sec * 1000)
    if os.name == "nt":
        command = ["ping", "-n", str(count), "-w", timeout_ms, host]
        encoding = "cp866"
    else:
        command = ["ping", "-c", str(count), "-W", str(timeout_sec), host]
        encoding = "utf-8"

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding=encoding,
            errors="replace",
            timeout=max(6, count * (timeout_sec + 1) + 2),
            shell=False,
        )
        raw = result.stdout or result.stderr or ""
    except Exception as error:
        raw = str(error)
        result = None

    attempts = parse_ping_attempts(raw, count)
    received = sum(1 for item in attempts if item["status"] == "ok")
    loss_percent = round(((count - received) / count) * 100) if count else 100
    rtts = [item["rtt_ms"] for item in attempts if item.get("rtt_ms") is not None]
    if received == count:
        status = "ok"
    elif received > 0:
        status = "warn"
    else:
        status = "fail"
    return {
        "stage": stage,
        "name": name,
        "status": status,
        "command": " ".join(command),
        "sent": count,
        "received": received,
        "loss_percent": loss_percent,
        "min_ms": min(rtts) if rtts else None,
        "avg_ms": round(sum(rtts) / len(rtts), 1) if rtts else None,
        "max_ms": max(rtts) if rtts else None,
        "attempts": attempts,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "raw": compact_error(raw),
        "returncode": result.returncode if result else None,
    }


def parse_ping_attempts(raw: str, expected_count: int) -> list[dict]:
    attempts: list[dict] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text:
            continue
        lower = text.lower()
        is_reply = bool(re.search(r"(reply from|ответ от)", lower)) or (
            "ttl=" in lower and ("time" in lower or "время" in lower)
        )
        is_timeout = any(
            marker in lower
            for marker in [
                "request timed out",
                "превышен интервал",
                "timeout",
                "истек",
            ]
        )
        is_unreachable = any(
            marker in lower
            for marker in [
                "unreachable",
                "недоступ",
                "could not find host",
                "не удалось обнаружить узел",
                "сбой передачи",
            ]
        )
        if not (is_reply or is_timeout or is_unreachable):
            continue

        rtt_ms = parse_ping_rtt(text)
        ttl_match = re.search(r"ttl[=\s]*(\d+)", text, flags=re.IGNORECASE)
        address_match = re.search(r"(?:reply from|ответ от)\s+([^:]+):", text, flags=re.IGNORECASE)
        if is_reply and rtt_ms is not None:
            status = "ok"
            summary = f"Ответ {rtt_ms} мс"
        elif is_reply:
            status = "warn"
            summary = "Ответ без времени"
        elif is_unreachable:
            status = "fail"
            summary = "Узел/маршрут недоступен"
        else:
            status = "fail"
            summary = "Таймаут"

        attempts.append(
            {
                "index": len(attempts) + 1,
                "status": status,
                "rtt_ms": rtt_ms,
                "ttl": int(ttl_match.group(1)) if ttl_match else None,
                "address": address_match.group(1).strip() if address_match else "",
                "summary": summary,
                "raw": text[:220],
            }
        )
        if len(attempts) >= expected_count:
            break

    while len(attempts) < expected_count:
        attempts.append(
            {
                "index": len(attempts) + 1,
                "status": "fail",
                "rtt_ms": None,
                "ttl": None,
                "address": "",
                "summary": "Нет ответа",
                "raw": "",
            }
        )
    return attempts


def parse_ping_rtt(line: str) -> float | None:
    match = re.search(
        r"(?:time|время)\s*([=<])\s*(\d+(?:[.,]\d+)?)\s*(?:ms|мс)", line, flags=re.IGNORECASE
    )
    if not match:
        return None
    value = float(match.group(2).replace(",", "."))
    if match.group(1) == "<":
        return 0.5 if value <= 1 else value
    return value


def check_port(host: str, port: int, timeout_sec: int, api_path: str) -> dict:
    started = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_sec):
            elapsed_ms = int((time.perf_counter() - started) * 1000)
    except socket.timeout:
        return {
            "port": port,
            "status": "closed",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": "timeout",
        }
    except ConnectionRefusedError:
        return {
            "port": port,
            "status": "closed",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": "connection refused",
        }
    except OSError as error:
        return {
            "port": port,
            "status": "closed",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": compact_error(str(error)),
        }

    result = {
        "port": port,
        "status": "open",
        "elapsed_ms": elapsed_ms,
        "summary": "TCP-порт открыт.",
    }
    if port in HTTP_PORTS:
        result["http"] = check_http(host, port, timeout_sec, api_path)
        if result["http"]["status"] == "warn":
            result["summary"] = (
                "TCP-порт открыт. HTTP/API не ответил штатно, но сетевой доступ есть."
            )
    return result


def check_http(host: str, port: int, timeout_sec: int, api_path: str) -> dict:
    scheme = "https" if port in {443, 8443} else "http"
    path = api_path if api_path.startswith("/") else f"/{api_path}"
    conn_class = HTTPSConnection if scheme == "https" else HTTPConnection
    started = time.perf_counter()
    try:
        conn = conn_class(host, port, timeout=timeout_sec)
        conn.request("GET", path, headers={"User-Agent": "RTSP-Probe/1.0"})
        response = conn.getresponse()
        response.read(256)
        conn.close()
        code = response.status
        return {
            "status": "ok",
            "code": code,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": explain_http_code(code),
        }
    except Exception as error:
        return {
            "status": "info",
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": compact_error(str(error)),
        }


def explain_http_code(code: int) -> str:
    if code in {200, 204, 301, 302, 307, 308}:
        return f"HTTP/API отвечает: {code}."
    if code in {401, 403}:
        return f"HTTP/API доступен, нужна авторизация: {code}."
    if code == 404:
        return "HTTP доступен, но путь API не найден: 404."
    if code >= 500:
        return f"HTTP/API отвечает серверной ошибкой: {code}."
    return f"HTTP/API ответил кодом {code}."


def explain_target_status(
    host: str,
    ping: dict,
    open_ports: list[dict],
    warn_ports: list[dict],
    closed_ports: list[dict],
    checked_ports: list[int],
) -> tuple[str, str]:
    if open_ports:
        open_text = ", ".join(str(item["port"]) for item in open_ports)
        if 554 in [item["port"] for item in open_ports]:
            return (
                f"{host}: доступен, RTSP-порт 554 открыт. Открытые порты: {open_text}.",
                "Проверь кодек и битрейт потока во вкладке RTSP.",
            )
        return (
            f"{host}: доступен. Открытые порты: {open_text}.",
            "Если видео всё равно не работает, проверь RTSP-ссылку, кодек, битрейт и журнал устройства.",
        )
    if warn_ports:
        warn_text = ", ".join(str(item["port"]) for item in warn_ports)
        return (
            f"{host}: TCP доступен частично, но есть предупреждения по портам: {warn_text}.",
            "Проверь, что выбран правильный путь API/HTTP и что устройство не требует авторизацию или другой протокол.",
        )
    if ping.get("status") in {"ok", "warn"}:
        ping_text = "ping проходит" if ping.get("status") == "ok" else "ping нестабильный"
        return (
            f"{host}: {ping_text}, но проверенные порты закрыты или не отвечают.",
            "Проверить нужный порт, firewall, проброс, настройки роутера, включён ли RTSP/API на устройстве. Сверить маршрут и DNS.",
        )
    return (
        f"{host}: ping не проходит и проверенные порты не отвечают.",
        "Проверить питание устройства, сеть, кабель, маршрут/VPN, firewall и доступность адреса из текущей сети.",
    )


def network_many(raw_targets: object, timeout_sec: int, max_hops: int) -> dict:
    started = time.perf_counter()
    targets = parse_targets(raw_targets)
    if not targets:
        return {"error": "Вставь IP, домен, URL, RTSP-ссылку."}
    results = [
        network_one(index + 1, target, timeout_sec, max_hops)
        for index, target in enumerate(targets)
    ]
    counters = {
        "ok": sum(1 for item in results if item["status"] == "ok"),
        "warn": sum(1 for item in results if item["status"] == "warn"),
        "fail": sum(1 for item in results if item["status"] == "fail"),
    }
    return {
        "results": results,
        "count": len(results),
        "counters": counters,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }


def network_one(index: int, target: dict, timeout_sec: int, max_hops: int) -> dict:
    started = time.perf_counter()
    host = target["host"]
    dns = dns_lookup(host)
    local_ip = local_route_ip(host)
    trace = run_traceroute(host, timeout_sec, max_hops)
    dns_addresses = dns.get("addresses", [])
    reached = (
        any(hop.get("address") in dns_addresses for hop in trace.get("hops", []))
        if dns_addresses
        else False
    )

    if trace.get("hops") and (reached or not dns_addresses):
        status = "ok"
        summary = f"{host}: маршрут построен, хопов: {len(trace['hops'])}."
        recommendation = "Если сервис не работает, дальше смотри открытые порты и RTSP/HTTP-ответ."
    elif trace.get("hops"):
        status = "warn"
        summary = f"{host}: маршрут виден частично, последний хоп не совпал с DNS-адресом."
        recommendation = "Возможна фильтрация ICMP/traceroute. Для вывода важнее ping и TCP-порты."
    else:
        status = "fail"
        summary = f"{host}: маршрут не построен."
        recommendation = "Проверить VPN/маршрут, DNS, доступность сети и firewall."

    return {
        "index": index,
        "status": status,
        "host": host,
        "label": target.get("label") or host,
        "source": target.get("source") or host,
        "dns": dns,
        "local_ip": local_ip,
        "trace": trace,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "summary": summary,
        "recommendation": recommendation,
    }


def dns_lookup(host: str) -> dict:
    started = time.perf_counter()
    try:
        records = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        addresses = sorted({item[4][0] for item in records})
        return {
            "status": "ok" if addresses else "fail",
            "addresses": addresses,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": ", ".join(addresses) if addresses else "DNS не вернул адреса.",
        }
    except Exception as error:
        return {
            "status": "fail",
            "addresses": [],
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": compact_error(str(error)),
        }


def local_route_ip(host: str) -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1)
            sock.connect((host, 80))
            return sock.getsockname()[0]
    except Exception:
        return ""


def run_traceroute(host: str, timeout_sec: int, max_hops: int) -> dict:
    started = time.perf_counter()
    max_hops = max(3, min(max_hops, 30))
    wait_ms = str(max(300, min(timeout_sec * 1000, 1500)))
    if os.name == "nt":
        command = ["tracert", "-d", "-h", str(max_hops), "-w", wait_ms, host]
        encoding = "cp866"
    else:
        traceroute = shutil.which("traceroute") or shutil.which("tracepath")
        if not traceroute:
            return {
                "status": "fail",
                "hops": [],
                "elapsed_ms": 0,
                "summary": "traceroute/tracepath не найден.",
            }
        if Path(traceroute).name == "tracepath":
            command = [traceroute, "-n", "-m", str(max_hops), host]
        else:
            command = [traceroute, "-n", "-m", str(max_hops), "-w", str(max(1, timeout_sec)), host]
        encoding = "utf-8"
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding=encoding,
            errors="replace",
            timeout=max(8, max_hops * 2),
            shell=False,
        )
    except Exception as error:
        return {
            "status": "fail",
            "hops": [],
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            "summary": compact_error(str(error)),
        }
    raw = result.stdout or result.stderr or ""
    hops = parse_traceroute_hops(raw)
    return {
        "status": "ok" if hops else "fail",
        "hops": hops,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "summary": f"Хопов найдено: {len(hops)}." if hops else "Хопы не найдены.",
        "raw": compact_error(raw),
    }


def parse_traceroute_hops(raw: str) -> list[dict]:
    hops: list[dict] = []
    for line in raw.splitlines():
        match = re.match(r"^\s*(\d+)\s+(.+)$", line)
        if not match:
            continue
        hop_number = int(match.group(1))
        tail = match.group(2).strip()
        address_match = re.search(
            r"(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){2,})", tail
        )
        rtts = [
            0.5 if value.startswith("<") else float(value)
            for value in re.findall(r"(<\d+|\d+)\s*(?:ms|мс)", tail, flags=re.IGNORECASE)
        ]
        hops.append(
            {
                "hop": hop_number,
                "address": address_match.group(1) if address_match else "",
                "rtt_ms": round(min(rtts), 2) if rtts else None,
                "timeout": "*" in tail and not address_match,
                "raw": tail,
            }
        )
    return hops


def tool_status() -> dict[str, bool]:
    """Return availability only. Installation paths can include local usernames."""
    probe = bool(ffprobe_path())
    return {
        "ok": probe,
        "ffprobe_available": probe,
        "ffmpeg_available": bool(ffmpeg_path()),
        "vlc_available": bool(vlc_path()),
    }


class Handler(BaseHTTPRequestHandler):
    def local_request(self) -> bool:
        hosts = {f"{HOST}:{PORT}", f"localhost:{PORT}"}
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        if host not in hosts or (origin and origin != f"http://{host}"):
            self.send_error(HTTPStatus.FORBIDDEN)
            return False
        return True

    def do_GET(self) -> None:
        if not self.local_request():
            return
        if self.path in {"/", "/index.html"}:
            self.send_file(STATIC / "index.html", "text/html; charset=utf-8")
            return
        if self.path == "/api/health":
            self.send_json(tool_status())
            return
        clean_path = self.path.split("?", 1)[0].lstrip("/")
        target = (STATIC / clean_path).resolve()
        if not target.is_relative_to(STATIC.resolve()) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        content_type = "text/plain; charset=utf-8"
        if target.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif target.suffix == ".svg":
            content_type = "image/svg+xml"
        elif target.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        self.send_file(target, content_type)

    def do_POST(self) -> None:
        if not self.local_request():
            return
        if self.headers.get_content_type() != "application/json":
            self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        if self.path not in {
            "/api/probe",
            "/api/access",
            "/api/stability",
            "/api/snapshot",
            "/api/network",
            "/api/open-vlc",
            "/api/open-cmd",
        }:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1048576:
                raise ValueError
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except Exception:
            self.send_json({"error": "Некорректный JSON."}, HTTPStatus.BAD_REQUEST)
            return

        timeout_sec = clamp_int(payload.get("timeout", 7), 2, 30)
        concurrency = clamp_int(payload.get("concurrency", 4), 1, 8)
        transport = str(payload.get("transport", "tcp")).lower()
        if transport not in {"tcp", "udp"}:
            transport = "tcp"
        if self.path == "/api/open-vlc":
            result = open_in_vlc(payload.get("url", payload.get("urls", "")))
            if "error" in result:
                self.send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self.send_json(result)
            return
        if self.path == "/api/open-cmd":
            result = open_cmd_for_target(
                payload.get("target", payload.get("targets", "")),
                payload.get("preset", "camera"),
                payload.get("ports", ""),
                timeout_sec,
            )
            if "error" in result:
                self.send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self.send_json(result)
            return
        if self.path == "/api/access":
            result = check_many_targets(
                payload.get("targets", ""),
                payload.get("preset", "camera"),
                payload.get("ports", ""),
                timeout_sec,
                concurrency,
                bool(payload.get("ping", True)),
                payload.get("api_path", "/"),
            )
            if "error" in result:
                self.send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self.send_json(result)
            return
        if self.path == "/api/network":
            result = network_many(
                payload.get("targets", ""),
                timeout_sec,
                clamp_int(payload.get("max_hops", 15), 3, 30),
            )
            if "error" in result:
                self.send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self.send_json(result)
            return
        if self.path == "/api/snapshot":
            result = snapshot_one(
                payload.get("url", payload.get("urls", "")), timeout_sec, transport
            )
            if "error" in result and "status" not in result:
                self.send_json(result, HTTPStatus.BAD_REQUEST)
                return
            self.send_json(result)
            return

        urls = parse_urls(payload.get("urls", ""))
        if not urls:
            self.send_json({"error": "Вставь хотя бы одну RTSP-ссылку."}, HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/api/stability":
            self.send_json(
                stability_many(
                    urls,
                    timeout_sec,
                    transport,
                    clamp_int(payload.get("samples", 3), 1, 20),
                    clamp_float(payload.get("interval", 2), 0, 10),
                )
            )
            return
        self.send_json(probe_many(urls, timeout_sec, transport, concurrency))

    def send_file(self, path: Path, content_type: str) -> None:
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def clamp_int(value: object, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = minimum
    return max(minimum, min(maximum, number))


def clamp_float(value: object, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except Exception:
        number = minimum
    return max(minimum, min(maximum, number))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="RTSP Probe local browser app")
    parser.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        default=True,
        help="open browser after start",
    )
    parser.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="start server without opening browser",
    )
    return parser.parse_args()


def local_server_ready() -> bool:
    try:
        with urlopen(f"http://{HOST}:{PORT}/api/health", timeout=0.8) as response:
            return response.status == 200
    except Exception:
        return False


def open_browser_later(url: str, delay: float = 0.7) -> None:
    def _open() -> None:
        try:
            webbrowser.open(url)
        except Exception:
            return

    timer = threading.Timer(delay, _open)
    timer.daemon = True
    timer.start()


def write_pid_file() -> None:
    try:
        PID_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        return


def remove_pid_file() -> None:
    try:
        if PID_FILE.exists() and PID_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_FILE.unlink()
    except Exception:
        return


def main() -> None:
    args = parse_args()
    url = f"http://{HOST}:{PORT}/"

    if local_server_ready():
        print(f"RTSP Probe already running: {url}")
        if args.open_browser:
            webbrowser.open(url)
        return

    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as error:
        print(f"Cannot start RTSP Probe on {url}: {error}")
        if args.open_browser:
            webbrowser.open(url)
        raise SystemExit(1) from error

    write_pid_file()
    atexit.register(remove_pid_file)
    if args.open_browser:
        open_browser_later(url)

    print(f"RTSP Probe: {url}")
    print(ffprobe_version(ffprobe_path()) if ffprobe_path() else "ffprobe не найден")
    print("Close this window or run stop_rtsp_probe.bat to stop the local app.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        remove_pid_file()


if __name__ == "__main__":
    main()
