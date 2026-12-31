# mr_oom-db_dist

Публичный репозиторий для распространения `oom-db`: CLI, через который Claude Code читает
StarRocks (БД OOM) по токену Google — только чтение, без паролей на машине.
Проверенный агент: официальное расширение Claude Code (`anthropic.claude-code`).

## Условия

- Python 3.10+.
- `gdrive` ([mr-gdrive-dist](https://github.com/nbspgit/mr-gdrive-dist)) версии 0.7.3 или новее с
  выполненным `gdrive login` — без него oom-db не работает: конфиг (адрес сервера) приходит с Shared
  Drive через него, с диска `ai` (в gdrive 0.7.3 он называется `config`). Если gdrive нет, `install.py`
  поставит его сам. Уже установленный старый gdrive обновите: `gdrive self-update`.
- Аккаунт Google в двух группах доступа (выдаёт администратор oom-db): к БД и к конфигу на диске `ai`.
- Сеть команды: RDP-сервер или рабочий VPN. С других адресов StarRocks недоступен.
- Linux-сервер: его внешний IP должен быть и в периметре VPC-SC, и в белом списке StarRocks.

## Установка

**На RDP (Windows) — пошагово: [INSTALL-windows.md](INSTALL-windows.md).**

```bash
python install.py
```

Windows без клона репозитория (PowerShell):

```powershell
irm https://raw.githubusercontent.com/nbspgit/mr_oom-db_dist/main/install.py -OutFile $env:TEMP\oom-db-install.py
python $env:TEMP\oom-db-install.py
```

macOS без клона репозитория:

```bash
curl -fsSL https://raw.githubusercontent.com/nbspgit/mr_oom-db_dist/main/install.py -o /tmp/oom-db-install.py
python3 /tmp/oom-db-install.py
```

Linux-сервер (по SSH):

```bash
curl -fsSL https://raw.githubusercontent.com/nbspgit/mr_oom-db_dist/main/install.py -o ~/oom-db-install.py
python3 ~/oom-db-install.py
```

- Скрипт сначала скачивается в файл: через `curl … | python3` вход не сработает (stdin занят).
- Debian/Ubuntu: нужен пакет `python3-venv` (`sudo apt install python3-venv`).
- Вход без браузера (и для gdrive, и для oom-db): откройте показанную ссылку на своём компьютере
  и войдите. Браузер перейдёт на `http://127.0.0.1:…`, страница не откроется — так и должно быть.
  Скопируйте адрес из адресной строки целиком, вставьте в терминал сервера и нажмите Enter.
- Токен входа хранится в `~/oom-db-cache/.secrets` (права 0600): администратор сервера (root)
  может его прочитать. Каждый входит под своей учёткой ОС.

Скрипт (только стандартная библиотека):
- если нет `gdrive`, ставит его установщиком из `mr-gdrive-dist` (вход в Google и подключение дисков);
- скачивает последний релиз и проверяет sha256;
- создаёт venv (`%LOCALAPPDATA%\oom-db\venv` на Windows, `~/.local/share/oom-db/venv` на macOS и Linux);
- добавляет команду `oom-db` в PATH;
- ставит skill и правила для Claude Code (`oom-db install-assets`);
- берёт конфиг с Shared Drive (`oom-db config-update`);
- выполняет `oom-db login` (браузер) и `oom-db auth-check`.

Опции: `--skip-login`, `--skip-config`, `--version X.Y.Z`. Повторный запуск безопасен.

## Обновление

```bash
oom-db self-update
```

После установки нового пакета `self-update` обновляет skill и конфиг.

## Проверка

```bash
oom-db doctor       # локально: версия, конфиг, вход, skill, кэш
oom-db auth-check   # вход → токен Google → соединение со StarRocks
```

## Релизы

Каждый релиз содержит `oom_db-<версия>-py3-none-any.whl` и `oom_db-<версия>-py3-none-any.whl.sha256`.
Релиз без `.sha256` установщик и `self-update` отклоняют.

## Безопасность

Репозиторий содержит только установщик и wheel-файлы. Исходный код — в приватном репозитории
`mr_oom-db`. Адресов серверов и паролей в релизах нет: адрес приходит с Shared Drive, вместо
пароля — токен Google, который живёт около часа.
