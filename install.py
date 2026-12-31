#!/usr/bin/env python3
"""install.py — установщик oom-db (чтение StarRocks агентами по токену Google).

    python install.py [--skip-login] [--skip-config] [--version X.Y.Z]

Шаги: wheel из GitHub Releases (с проверкой sha256) → venv в фиксированном каталоге →
команда `oom-db` в PATH → skill для Claude Code → конфиг с Shared Drive (через gdrive) →
login → auth-check.

oom-db не работает без gdrive: адрес сервера не лежит в публичном релизе, конфиг приходит с
Shared Drive через него. Если gdrive не установлен, установщик сначала запускает установщик
gdrive из репозитория mr-gdrive-dist (со своим входом в Google).
Повторный запуск безопасен: обновляет пакет, skill и конфиг.

Не требует git, SSH-ключей и прав администратора. Только стандартная библиотека.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.request
import venv
from pathlib import Path

DIST_REPO = "nbspgit/mr_oom-db_dist"
RELEASES_API = f"https://api.github.com/repos/{DIST_REPO}/releases"
GDRIVE_DIST = "https://github.com/nbspgit/mr-gdrive-dist"
GDRIVE_INSTALLER = "https://raw.githubusercontent.com/nbspgit/mr-gdrive-dist/main/install.py"

IS_WINDOWS = platform.system() == "Windows"
IS_LINUX = platform.system() == "Linux"


def has_browser() -> bool:
    """На Linux без графической сессии и $BROWSER открыть браузер нечем (сервер по SSH)."""
    if not IS_LINUX:
        return True
    return any(os.environ.get(v) for v in ("DISPLAY", "WAYLAND_DISPLAY", "BROWSER"))


def info(msg: str) -> None:
    print(f"  ✓ {msg}")


def warn(msg: str) -> None:
    print(f"  ⚠ {msg}")


def fail(msg: str) -> None:
    print(f"❌ {msg}", file=sys.stderr)
    sys.exit(1)


def _reconfigure_stdout() -> None:
    """Кириллица и ✓ в консолях cp1251/cp866 не должны ронять установщик."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


# ---------------------------------------------------------------------------
# Пути
# ---------------------------------------------------------------------------


def _local_app_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def install_root() -> Path:
    if IS_WINDOWS:
        return _local_app_data() / "oom-db"
    return Path.home() / ".local" / "share" / "oom-db"


def venv_dir() -> Path:
    return install_root() / "venv"


def venv_python() -> Path:
    return venv_dir() / ("Scripts/python.exe" if IS_WINDOWS else "bin/python")


def venv_oom_db() -> Path:
    return venv_dir() / ("Scripts/oom-db.exe" if IS_WINDOWS else "bin/oom-db")


def find_gdrive() -> Path | None:
    """gdrive в PATH или в каталоге его установщика (PATH в этой сессии мог не обновиться)."""
    found = shutil.which("gdrive")
    if found:
        return Path(found)
    if IS_WINDOWS:
        path = _local_app_data() / "gdrive" / "venv" / "Scripts" / "gdrive.exe"
    else:
        path = Path.home() / ".local" / "share" / "gdrive" / "venv" / "bin" / "gdrive"
    return path if path.is_file() else None


def install_gdrive(skip_login: bool) -> Path:
    """Поставить gdrive его же установщиком (тем же Python). Без gdrive oom-db не получит конфиг."""
    print()
    print("  gdrive не найден, а oom-db без него не работает: сначала ставим gdrive.")
    with tempfile.TemporaryDirectory() as tmp:
        script = Path(tmp) / "gdrive-install.py"
        try:
            script.write_bytes(_get(GDRIVE_INSTALLER))
        except Exception as e:
            fail(f"Не удалось скачать установщик gdrive ({GDRIVE_INSTALLER}): {e}\n"
                 f"   Установите gdrive вручную ({GDRIVE_DIST}) и запустите установщик снова.")
        args = [sys.executable, str(script)] + (["--skip-login"] if skip_login else [])
        rc = subprocess.run(args).returncode

    gdrive = find_gdrive()
    if gdrive is None:
        fail(f"gdrive не установился (см. сообщения выше, {GDRIVE_DIST}). Исправьте и запустите установщик снова.")
    print()
    if rc:  # пакет на месте, не прошёл вход или диски: config-update дальше покажет, чего не хватает
        warn(f"gdrive установлен с замечаниями (код {rc}, см. выше); продолжаем установку oom-db")
    info(f"gdrive: {gdrive}")
    return gdrive


# ---------------------------------------------------------------------------
# Релиз и wheel
# ---------------------------------------------------------------------------


def _ssl_context() -> ssl.SSLContext:
    """Системное хранилище + CA-бандл из окружения, без строгого X.509 (Python 3.13+).

    Корневой сертификат корпоративного прокси с TLS-инспекцией без Authority Key Identifier
    Python 3.13 отвергает, хотя он доверен в системе. Снимаем только этот флаг: проверка
    цепочки и имени хоста остаётся.
    """
    bundle = os.environ.get("REQUESTS_CA_BUNDLE") or os.environ.get("SSL_CERT_FILE")
    ctx = ssl.create_default_context(cafile=bundle or None)
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


def _get(url: str, accept: str | None = None) -> bytes:
    headers = {"User-Agent": "oom-db-installer"}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as resp:
        return resp.read()


def fetch_release(version: str | None) -> dict:
    url = f"{RELEASES_API}/tags/v{version}" if version else f"{RELEASES_API}/latest"
    try:
        return json.loads(_get(url, "application/vnd.github+json").decode())
    except Exception as e:
        fail(f"Не удалось получить информацию о релизе ({url}): {e}")
        raise  # недостижимо


def download_verified_wheel(release: dict, dest_dir: Path) -> Path:
    assets = {a["name"]: a["browser_download_url"] for a in release.get("assets", [])}
    wheel_name = next((n for n in assets if n.endswith(".whl")), None)
    if wheel_name is None:
        fail("В релизе нет wheel-файла")
    sha_url = assets.get(f"{wheel_name}.sha256")
    if sha_url is None:
        fail(f"В релизе нет {wheel_name}.sha256 — установка отклонена")

    expected = _get(sha_url).decode().split()[0].lower()
    data = _get(assets[wheel_name])
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        fail(f"sha256 не совпадает (ожидалось {expected}, получено {actual})")

    path = dest_dir / wheel_name
    path.write_bytes(data)
    info(f"Скачан и проверен: {wheel_name}")
    return path


# ---------------------------------------------------------------------------
# venv и PATH
# ---------------------------------------------------------------------------


def installed_version() -> str | None:
    if not venv_python().exists():
        return None
    try:
        proc = subprocess.run(
            [str(venv_python()), "-c", "import importlib.metadata as m; print(m.version('oom-db'))"],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (proc.stdout.strip() or None) if proc.returncode == 0 else None


def venv_has_pip() -> bool:
    try:
        proc = subprocess.run(
            [str(venv_python()), "-m", "pip", "--version"], capture_output=True, timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return proc.returncode == 0


def require_ensurepip() -> None:
    """Debian/Ubuntu выносят ensurepip в отдельный пакет: без него venv получается без pip."""
    if importlib.util.find_spec("ensurepip") is None:
        ver = f"{sys.version_info.major}.{sys.version_info.minor}"
        fail(
            "В этом Python нет модуля ensurepip, создать venv нечем.\n"
            f"   Debian/Ubuntu: sudo apt install python{ver}-venv — и запустите установщик снова."
        )


def create_venv_and_install(wheel: Path) -> None:
    vdir = venv_dir()
    # вне Windows каталог без pip — след прерванного создания venv: пересоздаём
    if venv_python().exists() and (IS_WINDOWS or venv_has_pip()):
        info(f"Используется существующий venv: {vdir}")
    else:
        require_ensurepip()
        vdir.parent.mkdir(parents=True, exist_ok=True)
        venv.EnvBuilder(with_pip=True, clear=not IS_WINDOWS).create(vdir)
        info(f"Создан venv: {vdir}")

    wheel_version = wheel.name.split("-")[1]
    same_version = installed_version() == wheel_version

    # Вывод pip не перехватываем: на медленной сети установка без вывода выглядит зависшей.
    # --no-compile: .pyc создаст сам Python при первом импорте и только для нужных модулей.
    pip = [str(venv_python()), "-m", "pip", "install", "--disable-pip-version-check", "--no-compile"]
    print()
    print("  Установка зависимостей (первый раз ~100 МБ, может занять несколько минут)...")
    if subprocess.run([*pip, str(wheel)]).returncode != 0:
        fail("pip install не удался (см. вывод выше)")
    info("Зависимости установлены")

    if same_version:  # pip пропустил ту же версию: переустановить только oom-db (починка)
        print(f"  Переустановка oom-db {wheel_version}...")
        if subprocess.run([*pip, "--force-reinstall", "--no-deps", str(wheel)]).returncode != 0:
            fail("pip install oom-db не удался (см. вывод выше)")
    if not venv_oom_db().exists():
        fail(f"После установки не найден {venv_oom_db()}")
    info("Пакет oom-db установлен")


def _on_path(directory: Path) -> bool:
    norm = os.path.normcase(os.path.normpath(str(directory)))
    return any(
        os.path.normcase(os.path.normpath(p)) == norm
        for p in os.environ.get("PATH", "").split(os.pathsep) if p
    )


def add_windows_user_path(directory: Path) -> None:
    """Добавить каталог в ПОЛЬЗОВАТЕЛЬСКИЙ PATH через реестр (без setx и усечения)."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        entries = [e for e in current.split(";") if e]
        norm = os.path.normcase(os.path.normpath(str(directory)))
        already = any(os.path.normcase(os.path.normpath(e)) == norm for e in entries)
        if not already:
            entries.append(str(directory))
            winreg.SetValueEx(key, "Path", 0, kind, ";".join(entries))
    _broadcast_environment_change()  # иначе новые терминалы RDP-сеанса наследуют старый PATH
    info(f"PATH уже содержит {directory}" if already else f"Добавлено в пользовательский PATH: {directory} (откройте новый терминал)")


def _broadcast_environment_change() -> None:
    try:
        import ctypes

        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(  # type: ignore[attr-defined]
            0xFFFF, 0x001A, 0, "Environment", 0x0002, 5000, ctypes.byref(result),
        )
    except Exception as e:  # не критично: PATH уже в реестре
        warn(f"Не удалось разослать уведомление об изменении PATH: {e}")


def ensure_on_path() -> None:
    if IS_WINDOWS:
        scripts = venv_oom_db().parent
        if not _on_path(scripts):
            add_windows_user_path(scripts)
        return
    bin_dir = Path.home() / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    link = bin_dir / "oom-db"
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to(venv_oom_db())
    info(f"Ссылка: {link} → {venv_oom_db()}")
    if not _on_path(bin_dir):
        shell = Path(os.environ.get("SHELL", "")).name
        rc = {"zsh": "~/.zshrc", "bash": "~/.bashrc"}.get(shell, "~/.profile")
        warn(f'{bin_dir} не в PATH. Добавьте в {rc}:  export PATH="$HOME/.local/bin:$PATH"')
        if IS_LINUX:
            print("      (на Ubuntu достаточно открыть новый сеанс: каталог подхватится сам)")


# ---------------------------------------------------------------------------
# Шаги oom-db
# ---------------------------------------------------------------------------


def run_oom_db(*args: str) -> int:
    """Запуск oom-db по абсолютному пути (PATH в этой сессии ещё может не обновиться)."""
    try:
        return subprocess.run([str(venv_oom_db()), *args]).returncode
    except OSError as e:
        warn(f"Не удалось запустить oom-db {' '.join(args)}: {e}")
        return 70


def post_install(skip_login: bool, skip_config: bool) -> int:
    print()
    print("  Установка skill для Claude Code...")
    run_oom_db("install-assets")

    config_rc = 0
    if not skip_config:
        print()
        print("  Конфиг с Shared Drive (через gdrive)...")
        config_rc = run_oom_db("config-update")
        if config_rc == 4:
            warn("Нет входа в gdrive. Выполните: gdrive login, затем oom-db config-update")
        elif config_rc == 5:
            warn("Нет доступа к файлу конфига на Shared Drive или IP вне периметра: gdrive auth-check")
        elif config_rc:
            warn("Конфиг не получен (см. сообщения выше); повторите: oom-db config-update")

    if skip_login:
        warn("Вход пропущен (--skip-login). Выполните вручную:  oom-db login  и  oom-db auth-check")
        return config_rc

    print()
    if has_browser():
        print("  Сейчас откроется браузер для входа в Google. Выберите рабочий аккаунт.")
    else:
        print("  Браузера здесь нет: будет показана ссылка. Откройте её на своём компьютере,")
        print("  войдите рабочим аккаунтом и вставьте сюда адрес из адресной строки.")
    if run_oom_db("login") != 0:
        warn("Вход не выполнен. Повторите: oom-db login")
        return 4
    if config_rc:
        warn("Проверка соединения пропущена: нет конфига. После oom-db config-update выполните oom-db auth-check")
        return config_rc

    print()
    print("  Проверка: вход → токен Google → соединение со StarRocks...")
    rc = run_oom_db("auth-check")
    if rc == 5:
        warn("Отказ в доступе: аккаунт не в группе доступа к БД или IP вне периметра — к администратору oom-db")
    elif rc == 7:
        if IS_LINUX:
            warn("Нет соединения со StarRocks: внешний IP этой машины должен быть в белом списке "
                 "администратора StarRocks. Потом повторите oom-db auth-check")
        else:
            warn("Нет соединения со StarRocks: подключитесь из сети команды (RDP или рабочий VPN) и повторите oom-db auth-check")
    return rc


def main() -> None:
    _reconfigure_stdout()
    ap = argparse.ArgumentParser(description="Установка oom-db")
    ap.add_argument("--skip-login", action="store_true", help="только установить, без входа")
    ap.add_argument("--skip-config", action="store_true", help="не брать конфиг с Shared Drive (нужен gdrive)")
    ap.add_argument("--version", help="конкретная версия (по умолчанию — последняя)")
    args = ap.parse_args()

    print()
    print("========================================")
    print(" Установка oom-db")
    print("========================================")
    print()

    if sys.version_info < (3, 10):
        fail(f"Python {platform.python_version()} слишком старый. Нужен 3.10+")
    info(f"Python {platform.python_version()} ({platform.system()})")

    if not args.skip_config:
        gdrive = find_gdrive()
        if gdrive is None:
            install_gdrive(args.skip_login)
        else:
            info(f"gdrive: {gdrive}")

    release = fetch_release(args.version)
    with tempfile.TemporaryDirectory() as tmp:
        wheel = download_verified_wheel(release, Path(tmp))
        create_venv_and_install(wheel)

    ensure_on_path()
    rc = post_install(args.skip_login, args.skip_config)

    print()
    print("========================================")
    print(" ✓ Установка завершена" if rc == 0 else " ⚠ Установка завершена с замечаниями")
    print("========================================")
    print()
    print(" Дальше:  oom-db schema   |   oom-db doctor   |   oom-db self-update")
    print()
    sys.exit(0 if rc == 0 else rc)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n❌ Установка прервана. Запустите python install.py ещё раз.", file=sys.stderr)
        sys.exit(130)
