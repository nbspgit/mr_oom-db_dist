# oom-db: установка на RDP (Windows)

После установки Claude Code на RDP сможет читать БД OOM (StarRocks): вы спрашиваете обычными словами, Claude
смотрит таблицы и отвечает цифрами. Только чтение, пароля нет: вход рабочим аккаунтом Google.

Займёт около 10 минут, а если gdrive ещё не стоит — дольше: он ставится заодно и индексирует диски.
Права администратора не нужны.

## Что нужно заранее

- Вы работаете **на RDP-сервере**: Google Drive и база пускают только с разрешённых адресов.
- В VS Code установлено расширение **Claude Code** (Anthropic).
- Администратор oom-db выдал вашему аккаунту два доступа: к базе и к файлу конфигурации на Shared Drive.
  Не знаете, выдан ли, — всё равно ставьте: проверка в конце покажет.

Все команды вводятся в **PowerShell**: «Пуск» → наберите `PowerShell` → Enter. Подойдёт и терминал в VS Code
(Terminal → New Terminal). Копируйте команды целиком; вставить — Ctrl+V или правая кнопка мыши.

Команды из этой инструкции запускаете вы сами: Claude вход, установку и обновление не выполняет.

## Шаг 1. Обновить gdrive, если он уже стоит

oom-db не работает без gdrive (доступ к Google Drive): через него он получает адрес базы. Проверьте:

```powershell
gdrive --version
```

- «не распознано как имя командлета» — gdrive нет. Ничего не делайте, переходите к шагу 2: установщик
  поставит его сам.
- Показана версия — обновите (нужна 0.7.3 или новее):

```powershell
gdrive self-update
```

Обновление идёт в фоне. Подождите минуту и выполните ту же команду ещё раз: она напишет, что версия последняя,
и подключит недостающие диски.

## Шаг 2. Запустить установщик

```powershell
irm https://raw.githubusercontent.com/nbspgit/mr_oom-db_dist/main/install.py -OutFile $env:TEMP\oom-db-install.py
python $env:TEMP\oom-db-install.py
```

Первая строка скачивает установщик, вторая запускает его. Первый раз скачивается несколько сотен мегабайт,
это несколько минут.

Браузер откроется для входа в Google: **выбирайте рабочий аккаунт** и подтверждайте доступ.

- Если gdrive уже стоял — вход один, для oom-db.
- Если gdrive не было — входа два: сначала gdrive (после него он подключит диски, это несколько минут),
  потом oom-db. Это нормально.

После входа вернитесь в PowerShell: установщик сам проверит соединение с базой.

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
| на шаге 2 `python` «не распознано» или открывается Microsoft Store | вместо `python` напишите `& C:\Python314\python.exe`; такого файла нет — напишите администратору |
| «gdrive не установился», «Не удалось скачать установщик gdrive» | поставьте gdrive отдельно по инструкции [mr-gdrive-dist](https://github.com/nbspgit/mr-gdrive-dist) и повторите шаг 2 |
| `gdrive has no drives connected` | в gdrive не выполнен вход или не подключены диски: `gdrive login`, `gdrive drives-update`, `oom-db config-update` |
| «Нет входа в gdrive» | `gdrive login`, затем `oom-db config-update` и `oom-db auth-check` |
| `gdrive has no drive 'ai'` | `gdrive drives-update`, `oom-db config-update`. Не помогло — `gdrive self-update`, подождать минуту и повторить |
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
