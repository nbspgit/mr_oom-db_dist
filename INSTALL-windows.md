# oom-db: установка на RDP (Windows)

После установки Claude Code на RDP сможет читать БД OOM (StarRocks): вы спрашиваете обычными словами, Claude
смотрит таблицы и отвечает цифрами. Только чтение, пароля нет: вход рабочим аккаунтом Google.

Займёт около 10 минут. Права администратора не нужны.

## Что нужно заранее

- Вы работаете **на RDP-сервере**: Google Drive и база пускают только с разрешённых адресов.
- Установлен **gdrive** и выполнен вход. Если нет — поставьте по инструкции
  [mr-gdrive-dist](https://github.com/nbspgit/mr-gdrive-dist) и вернитесь сюда.
- В VS Code установлено расширение **Claude Code** (Anthropic).
- Администратор oom-db выдал вашему аккаунту два доступа: к базе и к файлу конфигурации на Shared Drive.
  Не знаете, выдан ли, — всё равно ставьте: проверка в конце покажет.

Все команды вводятся в **PowerShell**: «Пуск» → наберите `PowerShell` → Enter. Подойдёт и терминал в VS Code
(Terminal → New Terminal). Копируйте команды целиком; вставить — Ctrl+V или правая кнопка мыши.

Команды из этой инструкции запускаете вы сами: Claude вход, установку и обновление не выполняет.

## Шаг 1. Обновить gdrive

Адрес базы oom-db берёт с Shared Drive через gdrive, нужна версия 0.7.3 или новее.

```powershell
gdrive self-update
```

Обновление идёт в фоне. Подождите минуту и выполните ту же команду ещё раз: она напишет, что версия последняя,
и подключит недостающие диски.

## Шаг 2. Запустить установщик

```powershell
irm https://raw.githubusercontent.com/nbspgit/mr_oom-db_dist/main/install.py -OutFile $env:TEMP\oom-db-install.py
& "$env:LOCALAPPDATA\gdrive\venv\Scripts\python.exe" $env:TEMP\oom-db-install.py
```

Первая строка скачивает установщик, вторая запускает его через Python, который поставил gdrive. Первый раз
скачивается около 100 МБ, это несколько минут.

В конце откроется браузер: **выберите рабочий аккаунт Google** и подтвердите доступ. После входа вернитесь
в PowerShell: установщик сам проверит соединение с базой.

Удачная установка заканчивается строками:

```
auth-check: all checks passed
...
 ✓ Установка завершена
```

Если написано «Установка завершена с замечаниями», посмотрите строки со знаком ⚠ или ✗ выше и таблицу
«Если что-то не так».

## Шаг 3. Перезапустить VS Code

Закройте **VS Code целиком** и открытые окна PowerShell, затем откройте заново: новая команда и скилл видны
только в заново открытых программах. Новой вкладки терминала недостаточно.

## Шаг 4. Проверить

```powershell
oom-db doctor
oom-db auth-check
```

`doctor` проверяет установку на этой машине, `auth-check` — вход и соединение с базой.

## Как пользоваться

Попросите Claude в VS Code, например: «Посмотри в базе OOM, какие есть таблицы в mr_group».

## Обновление

```powershell
oom-db self-update
```

На Windows новая версия ставится в фоне после выхода команды. Через минуту проверьте `oom-db --version`.
Не изменилась — пришлите администратору файл `%TEMP%\oom-db-update.log`.

## Если что-то не так

| Что видите | Что сделать |
|---|---|
| `oom-db` «не распознано как имя командлета» | перезапустите VS Code целиком или откройте новое окно PowerShell (шаг 3) |
| `python.exe` не найден на шаге 2, «Не найден gdrive» | gdrive не установлен: [mr-gdrive-dist](https://github.com/nbspgit/mr-gdrive-dist) |
| «Нет входа в gdrive» | `gdrive login`, затем `oom-db config-update` и `oom-db auth-check` |
| `gdrive has no drive 'ai'` | `gdrive self-update` (подождать минуту), `gdrive drives-update`, `oom-db config-update` |
| «нет доступа к файлу конфига» | вы не на RDP или нет доступа к конфигурации — напишите администратору oom-db |
| «Вход не выполнен», `not logged in` | `oom-db login`, затем `oom-db auth-check` |
| `auth-check`: отказ в доступе, код 5 | вы не на RDP или нет доступа к базе — напишите администратору oom-db |
| `auth-check`: нет соединения, код 7 | повторите один раз; не помогло — пришлите вывод администратору oom-db |
| `TLS не прошёл`, `CERTIFICATE_VERIFY_FAILED` на соединении с базой | на новой машине Windows ещё не загрузила корневой сертификат. Выполните `iwr https://valid.x1.test-certs.letsencrypt.org/ -UseBasicParsing \| Out-Null`, затем снова `oom-db auth-check` |
| Claude не знает про oom-db | перезапустите VS Code. Нет файла `%USERPROFILE%\.claude\skills\oom-db\SKILL.md` — выполните `oom-db install-assets` |

Установщик можно запускать повторно: шаг 2 чинит и обновляет установку.

## Удаление

```powershell
oom-db logout
oom-db install-assets --uninstall
Remove-Item -Recurse -Force $env:LOCALAPPDATA\oom-db, $env:LOCALAPPDATA\oom-db-cache
$p = [Environment]::GetEnvironmentVariable("Path","User") -split ";" | Where-Object { $_ -and ($_ -notmatch "\\oom-db\\venv") }
[Environment]::SetEnvironmentVariable("Path", ($p -join ";"), "User")
```

Команды по порядку отзывают вход и удаляют скилл, программу с локальными выгрузками и запись в PATH.
