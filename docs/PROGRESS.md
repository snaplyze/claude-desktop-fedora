# Progress

Last updated: 2026-12-05

## Baseline (verified on this machine)

- Host: Fedora Linux 45 (classic, not Atomic; `dnf5 5.4.8.0`, `rpm-ostree` absent)
- Desktop session: `XDG_CURRENT_DESKTOP=umbriel`, `XDG_SESSION_TYPE=wayland`, `WAYLAND_DISPLAY=wayland-0`
- System Python: `Python 3.15.2`
- Local tools: `uv`, `podman`, `docker`, `gpg`, `ruff`, `shellcheck`, `notify-send 0.8.9`, `gdbus`
- User namespaces: `user.max_user_namespaces = 115113`
- DBus services: `org.freedesktop.Notifications` active, `org.freedesktop.secrets` active
- Existing Claude Desktop install: none found before Phase 3
- `make check` baseline: `102 tests in 36.806s`, `OK`

## Done

- **Phase 0 — Preparation** (`bf154b5`):
  - Read repo docs, CLI, and tests; recorded baseline; committed `AGENTS.md` and `docs/PROGRESS.md`.
- **Phase 1 — Measure real upstream** (`195e082`, `9e00061`):
  - Measured `downloads.claude.ai` (`key.asc`, `Release` + `Release.gpg`, `Packages`, `.deb`) in isolated temp `HOME`; recorded commands and outputs in `docs/UPSTREAM-NOTES.md`.
  - Fixed HTTP 404 fallback from `InRelease` to detached `Release` + `Release.gpg` with identical `GOODSIG` + pinned-primary `VALIDSIG` + `Valid-Until` checks; proved security tests bite via mutation.
  - Verified real `verify-upstream --download` passes (`claude-desktop 18.35363.2`, 186.7 MiB, `package layout ok`).
- **Phase 2 — Real install plan**: approved by owner.
- **Phase 3 — Real acceptance on this Fedora 45**:
  - Real `install.sh` succeeded (`claude-desktop 18.35363.2`); `chrome-sandbox` unpacked `0755` (no SUID); `desktop-file-validate` exited `0`; `xdg-mime query default x-scheme-handler/claude` -> `com.anthropic.Claude.desktop`.
  - Terminal launch (`claude-desktop`) and `.desktop` launch (`gio launch`): **verified** (main process stayed alive, `claude-update status` listed 12 running PIDs).
  - Electron sandbox without SUID: **verified** (`--enable-sandbox`, isolated `userns`/`pidns`, `NoNewPrivs=1`, `Seccomp=2` on renderers, no `--no-sandbox`).
  - Wayland: **verified** (native `--ozone-platform=wayland` on GPU and renderer processes; `main.log` confirmed Wayland session).
  - `claude://` URI (`xdg-open 'claude://claude.ai/new?surface=chat'`): **verified** (`main.log` logged `second-instance: the main window is made; it is shown now`, process stayed alive).
  - Tray icon: **verified on DBus** (`org.kde.StatusNotifierWatcher` registered 4th SNI item while running and removed it on exit; `main.log` ran `plan-usage-tray-open` cleanup).
  - Dark theme (launcher): **verified** (`gsettings get org.gnome.desktop.interface color-scheme` returns `'prefer-dark'`, launcher condition exports `GTK_THEME=Adwaita:dark`).
  - Search provider files: **verified** (installed `.ini` and `.service` with rewritten `~/.local/share/claude-desktop-fedora/current/...` path).
  - `status` / `check` / `doctor`: **verified** (`check` exited `0` when current and `100` on `18.0.0 -> 18.35363.2`; `doctor` accurately reported `warn not in the kvm group`).
  - Live upgrade while running: **verified** (`18.0.0` running -> `claude-update update` -> `18.35363.2` activated, running PID stayed alive, both `18.0.0` and `18.35363.2` kept). Found and fixed bug where subsequent `install --force` on same version overwrote `previous_dir` and pruned running `18.0.0`; added regression tests for `previous_dir` and `running_version_dirs`.
  - Systemd timer & notification: **verified** (`claude-update.timer` active in `list-timers`, manual `systemctl --user start claude-update.service` exited `0/SUCCESS`, wrote `~/.local/state/claude-update/notified` = `18.35363.2`).
  - Uninstall: **verified** (refused while running with exit `1`; `--dry-run` changed nothing; `uninstall -y --self` removed all 10 manifest files, `app_root`, `config_dir`, `state_dir`, CLI, and systemd units with 0 leftovers, while preserving `~/.config/Claude`).
- **Phase 4A — Python 3.10–3.14 compatibility** (`11c32b3`):
  - Found and fixed bug in `test_no_leftovers_from_the_template` scanning `.venv` (which contains Python's built-in easter egg and tripped local venv runs).
  - Verified full 111-test suite + `py_compile` + `requirements-test.txt` on Python `3.10.22`, `3.11.17`, `3.12.15`, `3.13.16`, `3.14.8` (via `uv run --no-project`) and system `3.15.2` — all `OK`.
- **Phase 4B — Actionable update notification (`notify-send -A`)** (`164a972`):
  - Added compact `has_notification_daemon`, `notify_update` (transient `systemd-run --user` unit + non-blocking fallback), and `_notify-wait` (runs `claude-update update` on `"update"` click with follow-up success/failure notification; skips notification and marker when daemon or `notify-send` is missing).
  - Verified `has_notification_daemon() == True` and `notify-send -A "update=Update"` on live Fedora 45 / Umbriel daemon; added 7 new tests.
- **Phase 4C — Atomic, `cowork`, and `dnf5`** (`bf86cac`):
  - Verified `COWORK_PACKAGES` on Fedora 45 via `dnf5 repoquery` (`qemu-system-x86-core-2:11.1.3-1.fc45.x86_64`, `edk2-ovmf-20261117-3.fc45.noarch`, `virtiofsd-1.15.0-1.fc45.x86_64`), checked file paths (`/usr/bin/qemu-system-x86_64`, `/usr/share/OVMF/OVMF_CODE.fd`, `/usr/share/edk2/ovmf/OVMF_CODE.fd`, `/usr/libexec/virtiofsd`), and verified `dnf install -y` syntax on `dnf5 5.4.8.0`.
  - Simulated Atomic (`/run/ostree-booted`) in `registry.fedoraproject.org/fedora:45` `podman` container (`cowork`, `doctor`, `install --dry-run` against real Anthropic); fixed `cowork_steps()` falling back to `pwd.getpwuid(os.getuid()).pw_name` when `USER` is unset.
- **Phase 4D — `check --json` and `status --json`** (`b65f89c`):
  - Added `--json` flag to `check` (preserving exit code `100` on update available) and `status`; documented in `README.md` and `CHANGELOG.md`.
  - Verified with unit tests and live runs against real Anthropic in isolated temp `HOME`.
- **Phase 4E — `README.ru.md`** (`fd70c54`):
  - Created `README.ru.md` mirroring `README.md` and added cross-links between both READMEs.
- **Phase 4F — Release `0.1.0` dry-run preparation (no publish)**:
  - Finalized `CHANGELOG.md` for `0.1.0`.
  - Ran local dry-run of `.github/workflows/release.yml` (tag format, `VERSION` vs `CHANGELOG.md`, asset staging into `dist/`, `sha256sum -c --strict SHA256SUMS`, staged `install.sh --dry-run` against real Anthropic in temp `HOME`, cleaned `dist/`).
  - Re-verified full 121-test suite on Python `3.10.22` (via `uv`) and full `make check` on system Python `3.15.2`.
  - Confirmed no tags created, no `git push`, no GitHub release published.

## In progress

- None.

## Next

- Ready for owner review, optional re-install on this machine (`./install.sh`), and explicit instruction whenever ready to `git push` / tag `v0.1.0`.

## Open questions / Rulings

- Approved defaults: Phase 4B uses background `claude-update update` + follow-up notification; Phase 4C uses `dnf5 repoquery` + `podman` Atomic simulation + unit tests.

---

## Аудит 2026-12-05

- **Дата:** `2026-12-05`
- **Исходный коммит:** `4e12b46cab445966743509912906557c50d7c30f` (`main`)
- **Видимость репозитория и трекера:** `PUBLIC` (`snaplyze/claude-desktop-fedora`, GitHub Issues включены; строка «Трекер» в плане не задана — задачи аудита ведутся в плане без отдельных issues/вех). В силу публичности репозитория и трекера детали неустраненных уязвимостей (правило 14) в этот файл, трекер и PR не включены и переданы владельцу отдельно.
- **Охват (все 7 областей):** архитектура, безопасность, данные, производительность, тесты, сборка и доставка, документация. Назначение — локальный пользовательский установщик/обновлятор официального Claude Desktop от Anthropic для Fedora (вкл. Atomic) без root; базовые проверки — `make lint` (~0.15 с), один тест `python3 -m unittest discover -s tests -k <name> -v` (~0.09 с), `make check` (`121` тест, ~48.1 с); ключевые сценарии — все 13 подкоманд `claude-update`, bootstrap-скрипты `install.sh`/`uninstall.sh`, лаунчер `claude-desktop`, `shims/xdg-open`, 4 GitHub Actions workflow.

### Статус покрытия по областям

| Область | Статус | Примечание / охват |
| --- | --- | --- |
| Архитектура | проверено | Шаги 3 и 5 пройдены по всему `claude-update`, `install.sh`, `uninstall.sh`, `docs/ARCHITECTURE.md` |
| Безопасность | проверено | Шаги 3, 5, 7 пройдены по цепочке доверия, HTTP, распаковке, интеграции, `cowork`, shims и 4 CI-workflows (непубличные детали уязвимостей переданы владельцу отдельно по правилу 14) |
| Данные | проверено | Шаги 3 и 5 пройдены по парсерам, `manifest.json`, `config.json`, `notified`, `lock`, `current`/pruning, `/proc`, интеграционным файлам и `--json` |
| Производительность | проверено | Шаги 3 и 4 пройдены по продукту, runtime-проверкам и тест-сьюту/CI; ключевые пути замерены в неизменяемом снимке `git archive 4e12b46` (живой RTT к `downloads.claude.ai` для `keep-alive`/`Packages.gz` замеряется при реализации `AUD-009`) |
| Тесты | проверено | Шаг 6 пройден по `tests/support.py` и всем 121 тестам + покомпонентное профилирование в снимке `4e12b46` |
| Сборка и доставка | проверено | Шаг 7 пройден по `Makefile`, `pyproject.toml`, `requirements-*.txt`, 4 workflows, `dependabot.yml`, `CODEOWNERS`, шаблонам, `install.sh`/`uninstall.sh`, `docs/RELEASING.md`, живым настройкам GitHub API и логам CI/Release/Dependabot |
| Документация | проверено | Шаг 8 пройден по всем `.md`-файлам и шаблонам; подтверждённые неточности в `README.md`, `README.ru.md`, `docs/ARCHITECTURE.md`, `docs/RELEASING.md` исправлены в этом аудите (`описание исправлено`) |

### Базовые замеры в неизменяемом снимке (`git archive 4e12b46`)

- **Профиль 121 теста (`48.138s`):** `MockRepo.close()` = **40.845 s (84.9%)** (`86` вызовов × `474.9 ms`, причина — `poll_interval=0.5`); `cli.resolve_latest` = `2.744 s (5.7%)` (`100` вызовов, из них `gpgconf --kill`: `1.024 s`, `gpg --import`: `0.809 s`, `gpg --decrypt`: `0.263 s`, `gpg --list-keys`: `0.214 s` / `2.2 ms` avg); `GpgKey.__init__` + `GpgKey.close` = `2.716 s (5.6%)` (`88` генераций); `GpgKey.clearsign`/`detach_sign` = `0.576 s (1.2%)`; `support.build_deb` (`lzma preset=6`) = `0.135 s (0.3%)`.
- **Распаковка `.deb` (20 MiB несжимаемых случайных данных):** `.xz` (`deb=20.97 MB`) → `peak_ar=41.95 MB` (2.0×), `wchar=41.95 MB`, `30.2 ms`; `.zst` (`deb=20.97 MB`) → `peak_extract=62.93 MB` (3.0×), `after_data_unlink=41.95 MB`, `stage/data.tar` остаётся на диске (`data.tar_left=True`), `wchar=62.93 MB`, `37.5 ms`.
- **Продуктовые микро-замеры:** `_running_entries` по `/proc` (`512` PID) = `1.385 ms`; запуск лаунчера (50 прогонов) = `7.11 ms` с `gsettings|grep` vs `2.46 ms` с `CLAUDE_UPDATE_NO_DARK_FIX=1`; `refresh_desktop_caches` = `14.7 ms` (0 иконок) / `8.7 ms` (500 иконок); `claude-update --version` = `64.0 ms` (импорты `urllib.request` + `tarfile` + `lzma` суммарно ~`2.2 ms`).
- **GitHub Releases `releases/latest`:** `GET` = `145,922 B` за `0.989 s` vs `HEAD` (`curl -fsSLI`) = `0 B` за `0.250 s` (4× быстрее, тот же `url_effective`).

### Правки документации, внесённые в ходе аудита (`описание исправлено`)

- `README.md`, `README.ru.md` — исправлена цель `Exec=` в `.desktop` (`~/.local/bin/claude-desktop`, а не `current`), заменено вводящее в заблуждение `Signed self-updates` на `Checksum-verified self-updates`, уточнены состав `manifest.json` и перечень удаляемого `uninstall`, добавлен алиас `--purge`, упомянут `uninstall.sh` для `CLAUDE_UPDATE_RELEASE_*`, исправлен EN/RU паритет `--auto-update on|off`. Статус: **описание исправлено** (код проверен чтением; продукт не менялся).
- `docs/ARCHITECTURE.md` — разделён порядок поиска CLI в `install.sh` и `uninstall.sh`, уточнена роль `manifest.json`, добавлено сохранение запущенных версий при pruning. Статус: **описание исправлено**.
- `docs/RELEASING.md` — добавлены шаги `PR → squash-merge → pull --ff-only origin main` и аннотированный тег с предупреждением о `Immutable release tags` и проверке предка `origin/main`, уточнена формулировка про `self-update` и `uninstall.sh`. Статус: **описание исправлено**.

---

### Очередь исправлений (`Аудит 2026-12-05`)

#### AUD-001 — Ускорить офлайн тест-сьют `make test` (`MockRepo` `poll_interval`, шаринг `GpgKey`, разделение базового класса и `LauncherTests`)
- **Отметка:** `Аудит 2026-12-05` | **Тип:** производительность / тесты | **Приоритет:** `P1` (48.1 с × 5 нод CI; 84.9% времени тратится на ожидание `poll_interval=0.5`) | **Уверенность:** высокая
- **Результат:** `make test` выполняется за < 8 с без потери изоляции и покрытия.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `tests/support.py:169-171,248-250,294-301` (`MockRepo`, `GpgKey`, `CliTestCase`), `tests/test_launcher.py:17-22,89-108` (`LauncherTests.setUp`), `tests/test_install_flow.py:209,224,236,297,306,626-765`. Профиль в снимке: `MockRepo.close()` = `40.845 s` (84.9%, 86 вызовов), `GpgKey.__init__+close` = `2.716 s` (5.6%, 88 генераций), `LauncherTests` выполняет 10 полных `install`, 13 тестов `CliTestCase` не используют GPG/HTTP.
- **Влияние:** медленная обратная связь разработчика и 5× трата минут CI на ожидание `selector.select(0.5)`.
- **Решение:** (1) передать `kwargs={"poll_interval": 0.01}` в `serve_forever` (`tests/support.py:170`); (2) кэшировать пару неизменяемых ключей (`anthropic-mock`, `mallory`) на процесс с очисткой через `atexit.register` (каждый `resolve_latest` сохраняет свежий `GNUPGHOME`); (3) разделить `CliTestCase` на `CliBaseTestCase` (без GPG/HTTP) и `RepoTestCase(CliBaseTestCase)`, перенести `ArchiveFormatTests` в `test_core.py`, перевести `LauncherTests` на `install_launchers` в `setUpClass`. Трудоёмкость: `M`. Риски: следить за гарантированной остановкой `gpg-agent` в `atexit` и отсутствием мутации `key.home`.
- **Приёмка:** все 121+ тестов проходят изолированно и при одиночном `-k`-запуске; замер «до/после» на `4e12b46` vs фикс на одинаковой машине подтверждает снижение `make test` с ~48 с до < 8 с; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — базовый профиль `48.138s` снят; следующий шаг — реализовать в отдельной ветке; неудачных попыток нет.

#### AUD-002 — Канонизировать `app_root` и `versions_dir` при поиске запущенных процессов в `/proc`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект данных / совместимость Fedora Atomic | **Приоритет:** `P1` (ломает защиту от `uninstall` и `prune_versions` при симлинкованном `$HOME`/`XDG_DATA_HOME`, вкл. `/home -> /var/home`) | **Уверенность:** высокая
- **Результат:** `_running_entries` и `running_version_dirs` корректно определяют запущенные процессы и каталоги версий при симлинках в пути `$HOME` / `$XDG_DATA_HOME`.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:819-835` (`_running_entries`, строка 820: `root = str(paths.app_root) + os.sep`) и `claude-update:842-850` (`running_version_dirs`, строка 843: `prefix = str(paths.versions_dir) + os.sep`). Ядро Linux в `os.readlink("/proc/<pid>/exe")` всегда возвращает канонический путь.
- **Влияние:** при симлинкованном `$HOME` `running_pids()` возвращает `[]`, `uninstall` сносит работающее приложение, `prune_versions` удаляет исполняемую версию, `status` показывает `running: no`.
- **Решение:** вычислять `str(paths.app_root.resolve()) + os.sep` и `str(paths.versions_dir.resolve()) + os.sep` в `_running_entries` и `running_version_dirs`. Трудоёмкость: `S`. Риски: нулевые.
- **Приёмка:** новый юнит-тест с симлинком `home_link -> real_home` и замоканным `os.readlink` (возвращающим путь через `real_home`) падает до фикса и проходит после; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — поведение `/proc/self/exe` подтверждено; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-003 — Исправить откат `activate()`, переустановку запущенной версии при `--force` и удаление устаревших файлов интеграции
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект атомарности / целостности данных | **Приоритет:** `P1` (нарушает гарантию `docs/ARCHITECTURE.md` «a failure leaves the old install untouched» и приводит к утечке файлов интеграции) | **Уверенность:** высокая
- **Результат:** сбой на любом шаге `activate()` восстанавливает старую установку, `--force` не сносит запущенную версию, а обновление удаляет файлы интеграции, исчезнувшие в новой версии.
- **Зависимости:** `AUD-002`
- **Доказательство:** коммит `4e12b46`; `claude-update:1188-1205` (`cmd_install`), `1218-1239` (`activate`), `1242-1251` (`write_manifest`): (1) `os.rename(root / APP_SUBDIR, target)` на строке `1228` находится вне блока `try:` (строка `1229`); (2) при `--force` на запущенной версии строка `1238` безусловно делает `shutil.rmtree(backup)` (и возможна коллизия `.old-<pid>`); (3) `write_manifest` перезаписывает `manifest["files"]`, не удаляя `old_files - new_files`.
- **Влияние:** битая ссылка `current` при сбое `rename`, повреждение запущенного процесса при `--force`, накопление неудалимых иконок/MIME/D-Bus-сервисов после обновлений.
- **Решение:** (1) создавать уникальный `backup` в `versions_dir` и внести `os.rename(root / APP_SUBDIR, target)` в `try:` с откатом на `BaseException`; (2) при переустановке запущенной версии сохранять её каталог нетронутым до следующего `prune_versions` после перезапуска (или ставить в уникальный суффикс); (3) записывать `manifest.json` сразу после `swap_symlink` и удалять `old_files - new_files` через безопасный фильтр внутри `$HOME`. Трудоёмкость: `M`. Риски: средние — проверить совместимость со всеми `InstallTests`.
- **Приёмка:** тесты на сбой `os.rename`/внутри `activate()`, `--force` на запущенной версии и обновление V1→V2 с исчезнувшим файлом интеграции подтверждают откат и отсутствие сиротских файлов; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено чтением кода; следующий шаг — реализовать после `AUD-002`; неудачных попыток нет.

#### AUD-004 — Исправить блокировки, конкурентность и краевые сценарии `cmd_uninstall` и `cmd_verify_upstream --download`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект конкурентности / жизненного цикла | **Приоритет:** `P1` (параллельный `uninstall` или `verify-upstream --download` разрушает staging/блокировку активного `install`/`auto_update`; краш на `"files": null`; `--self` не работает после удаления `app_root`) | **Уверенность:** высокая
- **Результат:** `cmd_uninstall` работает под `locked(paths)`, не падает на невалидном `manifest["files"]`, останавливает `claude-update-notify.service` и поддерживает `--self` без `app_root`; `verify-upstream --download` не создаёт `app_root` и не конфликтует с `.staging-*`.
- **Зависимости:** `AUD-002`
- **Доказательство:** коммит `4e12b46`; `claude-update:1405-1439` (`cmd_uninstall` не использует `locked(paths)`, проверяет `running_pids` только до `confirm()`, падает `TypeError` на `"files": null` в строке `1415`, выходит на `1408-1410` до `remove_self`, не останавливает `NOTIFY_UNIT`), `claude-update:1068-1073` (`timer_disable`), `claude-update:1494-1507` (`cmd_verify_upstream` создаёт `paths.app_root` и `.staging-*` без лока, тогда как `cmd_install:1183-1184` сносит все `.staging-*`).
- **Влияние:** гонки между `uninstall`/`verify-upstream` и фоновым автообновлением; traceback на повреждённом манифесте; висящий до 1 ч `claude-update-notify.service`; пустой `app_root` после `verify-upstream --download`.
- **Решение:** (1) в `cmd_uninstall` валидировать `isinstance(raw_files, list)`, предупреждать о битом `manifest.json`, при `not app_root.exists()` обрабатывать `remove_self`, брать `locked(paths)` с повторной проверкой `running_pids` после `confirm()`, останавливать `claude-update-notify.service` и удалять `state_dir` в конце; (2) в `cmd_verify_upstream --download` использовать изолированный временный каталог вне `paths.app_root` (например, `XDG_CACHE_HOME` или `/var/tmp` с проверкой `check_free_space`) и не создавать `paths.app_root`. Трудоёмкость: `M`. Риски: учитывать размер `/tmp` tmpfs при выборе каталога для `verify-upstream --download`.
- **Приёмка:** тесты на отказ `uninstall` при удержанном `locked(paths)`, `manifest={"files": null}`, `uninstall -y` затем `uninstall -y --self`, вызов `systemctl --user stop claude-update-notify.service`, и `not paths.app_root.exists()` после `verify-upstream --download`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено чтением кода; следующий шаг — реализовать после `AUD-002`; неудачных попыток нет.

#### AUD-005 — Потоковая распаковка `.deb`/`.tar.zst` без лишних дисковых копий и устойчивость `ar`/`tar`-парсера
- **Отметка:** `Аудит 2026-12-05` | **Тип:** производительность / надёжность парсера | **Приоритет:** `P1` (2× лишняя запись/пик на `.xz` и 3× на `.zst` с пиком ~1.5 GiB > `MIN_FREE_BYTES=1 GiB`; бесконечный цикл на отрицательном `size` в `ar` и отсутствие потокового лимита `MAX_EXTRACT_BYTES` на `.zst`) | **Уверенность:** высокая
- **Результат:** `stage_package` читает `data.tar.*` потоково из `.deb` без копии 186.7 MiB и без несжатого `stage/data.tar`, контролирует `MAX_EXTRACT_BYTES`/`MAX_EXTRACT_FILES` и корректно оборачивает ошибки архивов в `UpdateError`.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:650-762` (`extract_ar_data_member`, `_plain_tar`, `extract_data_archive`), `774-796` (`stage_package`). Замер в снимке (20 MiB random): `.xz` → `peak_ar=41.95 MB` (2×), `wchar=41.95 MB`; `.zst` → `peak_extract=62.93 MB` (3×), `data.tar_left=True`, `wchar=62.93 MB`. Строка `659` допускает отрицательный `size` (`-60` → бесконечный `seek`, `-1` → `fh.read(-1)`); `_plain_tar` не ограничивает `MAX_EXTRACT_BYTES` и не ставит timeout на `zstd`; `extract_data_archive` не ловит `TarError`/`LZMAError`/`EOFError`/`FileExistsError` и не ограничивает число записей.
- **Влияние:** лишние сотни MiB записи на SSD при каждом обновлении, риск нехватки места при переходе upstream на `.tar.zst`, зависание/traceback на повреждённом `.deb`.
- **Решение:** (1) отклонять `size < 0` и не-ASCII цифры в `extract_ar_data_member`; (2) читать `data.tar.*` потоково через `_BoundedReader(fh, size)` в `tarfile.open(fileobj=...)` (для `.zst` — `zstd.open` на Python 3.14+ или `Popen(["zstd", "-d", "-q", "-c", ...])` с контролем `MAX_EXTRACT_BYTES` и таймаутом), удалив запись промежуточных `stage/data.tar.*` и `stage/data.tar`; (3) добавить `MAX_EXTRACT_FILES`, считать реально записанные байты и конвертировать ошибки tar/компрессоров/конфликта «файл vs каталог» в `UpdateError`. Трудоёмкость: `M`. Риски: сохранить/адаптировать сигнатуры, вызываемые тестами `test_core.py:249,255` и `test_install_flow.py:761`.
- **Приёмка:** замер «до/после» на 20 MiB `.xz`/`.zst` подтверждает снижение `wchar` и пика `stage/` до 1× (без `stage/data.tar`); юнит-тесты на `size=-60`/`-1`, `.zst` сверх `MAX_EXTRACT_BYTES`, `MAX_EXTRACT_FILES`, битый tar; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — замеры `.xz`/`.zst` в снимке подтверждены; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-006 — Устранить бесконечный цикл `exec` в `shims/xdg-open` и хвостовое `:` в `LAUNCHER_TEMPLATE`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект интеграции (локальный DoS) | **Приоритет:** `P1` (100% воспроизводимое зависание CPU 100% при открытии ссылки, если `$shim` не на 1-й позиции `$PATH`) | **Уверенность:** высокая
- **Результат:** `shims/xdg-open` удаляет все вхождения `$shim` из `$PATH` на любой позиции без глоббинга; `LAUNCHER_TEMPLATE` не создаёт пустой элемент `PATH` при незаданном `$PATH`.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:909` (`export PATH="$shim:$PATH"`) и `claude-update:923` (`PATH=${PATH#"$shim:"}`). Подтверждено запуском `sh -c`: при `PATH="/other:$shim:/usr/bin"` префикс не удаляется и `exec xdg-open "$@"` бесконечно переисполняет shim.
- **Влияние:** зависание процесса при открытии внешних ссылок из Claude Desktop в окружениях, добавляющих директории в начало `PATH`.
- **Решение:** в `SHIM_TEMPLATE` пересобирать `PATH` в цикле POSIX `sh` с `set -f` и `IFS=:`, отбрасывая все сегменты `= "$shim"`; в `LAUNCHER_TEMPLATE:909` использовать `export PATH="$shim${PATH:+:$PATH}"`. Трудоёмкость: `S`. Риски: минимальные (проверить `shellcheck` и пути с пробелами/спецсимволами).
- **Приёмка:** новые тесты в `tests/test_launcher.py` с `PATH="/other:{shim}:{fakebin}:/usr/bin"` и с дублированным `{shim}:{shim}` завершаются без рекурсии и вызывают системный `xdg-open` без `CHROME_DESKTOP`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено запуском `sh -c`; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-007 — Убрать двойной `fetch_latest()` в `cmd_background_check` (`auto_update=on`) и ложные уведомления при no-op
- **Отметка:** `Аудит 2026-12-05` | **Тип:** производительность / дублирование / дефект логики | **Приоритет:** `P1` (удвоенная сеть и GPG при каждом автообновлении + ложные уведомления «updated» после ручного обновления) | **Уверенность:** высокая
- **Результат:** `cmd_background_check` с `auto_update=True` вызывает `fetch_latest` ровно 1 раз; уведомление об обновлении отправляется только при фактической установке с реальной установленной версией.
- **Зависимости:** `AUD-004` (рекомендуется для единой работы с `locked(paths)`)
- **Доказательство:** коммит `4e12b46`; `claude-update:1347,1351` (`cmd_background_check`) + `1167` (`cmd_install`) выполняют `fetch_latest(ctx)` дважды подряд на неизменяемом `DebPackage`; `cmd_install` всегда возвращает `0` (`1171,1179,1215`), поэтому `if rc == 0:` на `1352` и `1396` (`cmd_notify_wait`) срабатывает даже при no-op, а `1354` печатает устаревший `pkg.version`; `state_dir/notified` (`1358-1365`) не защищён локом и не сбрасывается при установке.
- **Влияние:** лишние 5 TLS-рукопожатий + 4 процесса GPG на автообновление; вводящие в заблуждение уведомления; дубли уведомлений.
- **Решение:** выделить `_install(ctx, *, pkg: DebPackage | None = None, ...) -> str | None`, возвращающий установленную версию или `None` при no-op/`dry_run`; передавать верифицированный `pkg` из `cmd_background_check` (сохраняя проверку `current` и downgrade под `locked(paths)`), слать `notify` только при `installed is not None`, очищать `state_dir/notified` после успешной установки и удалить недостижимые `if rc == 0:`. Трудоёмкость: `S`. Риски: минимальные.
- **Приёмка:** тест `BackgroundCheckTests` подтверждает ровно 1 вызов `fetch_latest` при `auto_update=True` (замер «до/после»: 2 → 1) и отсутствие уведомления при no-op в `cmd_background_check` и `cmd_notify_wait`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено анализом кода; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-008 — Включить GitHub Immutable Releases и сделать `release.yml` (`publish`) идемпотентным с SemVer-выбором `--latest`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** сборка и доставка / цепочка поставок | **Приоритет:** `P1` (опубликованные ассеты релиза изменяемы после публикации, а при активном `Immutable release tags` сбой `publish` блокирует перезапуск; безусловный `--latest` может откатить пользователей на старую ветку) | **Уверенность:** высокая
- **Результат:** в репозитории включён `Immutable releases`, а джоба `publish` безопасно перезапускается поверх неполного draft-релиза и выставляет `--latest` по SemVer.
- **Зависимости:** нет (включение настройки репозитория требует отдельного подтверждения владельца по правилу 22)
- **Доказательство:** коммит `4e12b46`; GitHub API `GET /repos/snaplyze/claude-desktop-fedora/immutable-releases` → `{"enabled": false}`, `releases/tags/v0.1.0` → `"immutable": false`; ruleset `28813437` (`Immutable release tags`, `bypass_actors: []`); `.github/workflows/release.yml:101-103,124-147` (безусловный `gh release create --draft` и `--latest`).
- **Влияние:** отсутствие неизменяемости и автоматических аттестаций релизов; невозможность перезапустить упавший `publish` без ручной чистки черновика; риск отката `/releases/latest` на патч старой ветки.
- **Решение:** (1) в `release.yml` сделать `publish` идемпотентным (проверять наличие published/draft релиза для `$TAG`, переиспользовать/перезаливать `--clobber` для draft) и вычислять `--latest` сравнением SemVer; (2) по поручению владельца включить `Immutable releases` в настройках репозитория и отразить это в `docs/RELEASING.md`. Трудоёмкость: `M`. Риски: после публикации релиз станет неизменяемым, поэтому сначала нужно внедрить идемпотентный `publish`.
- **Приёмка:** тест с мок-`gh` подтверждает идемпотентность повторного `publish` и `--latest=false` для тега ниже максимального SemVer; `GET .../immutable-releases` возвращает `"enabled": true`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено (часть с настройкой GitHub ждёт поручения владельца); проверка — подтверждено по GitHub API; следующий шаг — подготовить PR по `release.yml`, затем включить настройку по команде владельца; неудачных попыток нет.

#### AUD-009 — Сетевые оптимизации `http_get` / `resolve_latest`: HTTP/TLS keep-alive, подписанный `Packages.gz` и ранний лимит `expected_size`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** производительность / данные | **Приоритет:** `P1` (5–6 отдельных TCP+TLS-рукопожатий на каждый запуск и скачивание несжатого 81.5 KiB `Packages` вместо 9.1 KiB `Packages.gz` при проигнорированном `size` из подписанного `Release`) | **Уверенность:** высокая
- **Результат:** `resolve_latest`/`cmd_install` переиспользуют одно HTTPS-соединение, предпочитают подписанный `Packages.gz` с потоковым лимитом `MAX_TEXT_BYTES` и передают `expected_size=hashes[rel][1]` в `http_get` с немедленным обрывом при `total > min(max_bytes, expected_size)`.
- **Зависимости:** `AUD-011` (объединить с рефакторингом `http_get` и TLSv1.2)
- **Доказательство:** коммит `4e12b46`; `claude-update:327-364` (`http_get` пересоздаёт `urllib.request.build_opener` на каждый запрос и проверяет `expected_size` только после загрузки на `361`), `624-636` (`resolve_latest` игнорирует `hashes[rel][1]` и не использует `Packages.gz`), `docs/UPSTREAM-NOTES.md:83-86` (`Packages` = `81,528 B`, `Packages.gz` = `9,121 B`, 8.94×).
- **Влияние:** лишние TLS-рукопожатия и трафик на каждой ежедневной проверке; возможность скачать до `MAX_DEB_BYTES` (2 GiB) при известном `expected_size`.
- **Решение:** ввести лёгкую stdlib-сессию поверх `http.client.HTTPSConnection` (с сохранением HTTPS-only на редиректах, лимита редиректов, `ssl.create_default_context()` с `TLSv1_2`, retry при закрытии keep-alive сокета), передавать `expected_size=hashes[rel][1]` и ограничивать чтение `min(max_bytes, expected_size)`, поддерживать `Packages.gz` с проверкой SHA-256/размера и потоковой распаковкой `gzip` под лимитом `MAX_TEXT_BYTES` (с fallback на `Packages`). Трудоёмкость: `M`. Риски: не ослабить HTTPS-only/redirect/security-инварианты и не сломать `MockRepo` (без `.gz`).
- **Приёмка:** замер «до/после» на локальном TLS-стенде с RTT и `verify-upstream` без `--download` подтверждает 1 TLS-соединение вместо 5 и ~9× снижение байт индекса; proven-biting security-тесты на non-HTTPS redirect, gzip-бомбу > `MAX_TEXT_BYTES`, битый SHA-256 `.gz` и обрыв по `expected_size`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — размеры подтверждены по `docs/UPSTREAM-NOTES.md`; следующий шаг — реализовать совместно с `AUD-011`; неудачных попыток нет.

#### AUD-010 — Исправить сломанные тесты в `BackgroundCheckTests` и закрыть пробелы в тестах trust chain / HTTP / regex `\Z`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** тесты / корректность | **Приоритет:** `P2` (`test_nothing_to_do_when_current` проверяет `latest < installed` вместо `==` и не ловит регрессию уведомлений; 4 охранных условия не роняют сьют при ослаблении; регэкспы с `$` принимают хвостовой `\n`) | **Уверенность:** высокая
- **Результат:** `BackgroundCheckTests`, `VerificationTests`, `ParseTests` и `HttpTests` честно ловят регрессии по всем веткам, а `FILENAME_RE`/`VERSION_RE`/`SHA256_RE` используют `\Z`.
- **Зависимости:** `AUD-001` (желательно для скорости прогона)
- **Доказательство:** коммит `4e12b46`; `tests/test_install_flow.py:544-555` (`test_nothing_to_do_when_current` делает апгрейд до `1.1.0`, откатывает индекс к `1.0.0`, не патчит `cli.have` и не проверяет `transient_notifies()`/`notified`); `claude-update:45-48` (`FILENAME_RE`/`VERSION_RE`/`SHA256_RE` с `$` — воспроизведено в снимке: `match("...\n") == True`, и ложноположительный кейс в `tests/test_core.py:107`), `claude-update:525` (`pinned & good` без теста на `EXPKEYSIG`/`REVKEYSIG`), `596-597` (нет теста на HTTP 500/403 на `InRelease` без fallback), `625-626` (нет теста на отсутствие `Packages` в `Release`), `tests/test_core.py:160-170` (нет тестов `http_get` на `file://`, `max_bytes`, реальный opener).
- **Влияние:** регрессии в `compare_versions <= 0`, `GOODSIG`, запрете fallback при 500/403 и `max_bytes` могут пройти CI незамеченными.
- **Решение:** заменить `$` на `\Z` в `claude-update:45-48`; починить `test_nothing_to_do_when_current` и `test_not_installed_is_quiet` (патчить `cli.have=True`, проверять `transient_notifies()` и отсутствие `notified`); добавить proven-biting тесты для `EXPKEYSIG`/`REVKEYSIG`, HTTP 500/403 на `InRelease`, отсутствующего `Packages` в `Release`, реального `http_get` (`file://`, redirect, `max_bytes` с и без `Content-Length`). Трудоёмкость: `M`. Риски: низкие.
- **Приёмка:** мутация каждого из 4 условий (`<= 0`, `pinned & good`, `exc.status != 404`, `max_bytes`) гарантированно валит новый тест; `FILENAME_RE.match("...x.deb\n")` возвращает `None`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — хвостовой `\n` воспроизведён в снимке; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-011 — Исправить классификацию ошибок и таймауты в `http_get` и `claude-update.service`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** архитектура / надёжность (hardening) | **Приоритет:** `P2` (нарушение HTTPS-редиректа и локальные `ENOSPC`/`EACCES` возвращают код `75`, который systemd считает `SuccessExitStatus=75`; отсутствие общего дедлайна и `TimeoutStartSec` допускает бесконечное удержание `lock` при slowloris) | **Уверенность:** высокая
- **Результат:** редирект на не-HTTPS и локальные ошибки диска возвращают `UpdateError` (код `1`), загрузка имеет общий дедлайн и `TLSv1_2`, а systemd-сервис — `TimeoutStartSec`.
- **Зависимости:** нет (удобно делать вместе с `AUD-009`)
- **Доказательство:** коммит `4e12b46`; `claude-update:320-321,340,345-360` (`_https_only_redirects` кидает `URLError`, который `http_get:359` оборачивает в `NetworkError` код `75`; `open(dest)/write` внутри того же `except OSError`; нет общего дедлайна и явного `TLSv1_2`), `claude-update:1037-1047` (`claude-update.service` с `Type=oneshot`, `SuccessExitStatus=75` без `TimeoutStartSec`).
- **Влияние:** скрытие ошибок политики HTTPS и переполнения диска в systemd; риск бесконечного зависания фонового юнита с удержанием `lock`.
- **Решение:** бросать `UpdateError` из `_https_only_redirects`, разделить сетевые и локальные файловые `OSError` в `http_get`, добавить общий дедлайн чтения (`time.monotonic()`), задать `minimum_version = ssl.TLSVersion.TLSv1_2` и `TimeoutStartSec=30m` в `claude-update.service`. Трудоёмкость: `S`. Риски: обновить ожидание `URLError` → `UpdateError` в `tests/test_core.py:167`.
- **Приёмка:** тесты подтверждают exit `1` при HTTPS→HTTP редиректе и при `OSError(ENOSPC)` записи; `claude-update.service` содержит `TimeoutStartSec=`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено чтением кода; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-012 — Устранить дефекты парсеров метаданных (`parse_release`, `parse_packages`, `select_latest`, `http_get`, `_split_version`)
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект данных / парсинга | **Приоритет:** `P2` (неперехваченный `ValueError` на Unicode-цифрах `.isdigit()`, принятие стэнзы без `Architecture`, нестрогости deb822 и naive `datetime`) | **Уверенность:** высокая
- **Результат:** парсеры безопасны к не-ASCII цифрам, требуют явного совпадения `Architecture`, регистронезависимы к ключам deb822 и отклоняют некорректные таймзоны в `Valid-Until`.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:347,414,450,491` (`.isdigit()` + `int()` — воспроизведено в снимке: `'²'` вызывает `ValueError`), `480` (`fields.get("Architecture", arch) != arch` принимает запись без `Architecture`), `443-447` (нет `\t`, регистрочувствительность), `455-459` (naive `datetime` молча трактуется как UTC), `465-471` (регистрочувствительные поля deb822).
- **Влияние:** raw Python traceback вместо `UpdateError` на нестандартных данных; принятие стэнзы без архитектуры.
- **Решение:** ввести `_is_ascii_digits(s)` и заменить все `.isdigit()` перед `int()`; в `select_latest:480` требовать `fields.get("Architecture") == arch`; нормализовать регистр ключей deb822 и поддерживать `\t` в продолжениях `parse_release`; отклонять naive `datetime` с нераспознанной таймзоной. Трудоёмкость: `S`. Риски: сохранить обратную совместимость контракта `parse_packages` для `tests/test_core.py`.
- **Приёмка:** юнит-тесты подтверждают отсутствие `ValueError` на `'²'` во всех 4 точках, отклонение стэнзы без `Architecture` и поддержку разного регистра полей; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — `ValueError` на `'²'` воспроизведён в снимке; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-013 — Исправить экранирование и валидацию файлов интеграции (`.desktop`, D-Bus `.service`, `_render`, `systemd_quote`, `notify`)
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект данных / интеграции (hardening) | **Приоритет:** `P2` (ломает GNOME Search Provider при пробелах в `$HOME` и `.desktop` при `%`/пробелах вокруг `=`) | **Уверенность:** высокая
- **Результат:** пути с пробелами и спецсимволами (`%`, `\`) корректно экранируются во всех файлах интеграции; `.service` валидирует `Name=com.anthropic.Claude.SearchProvider`; `_render` однопроходный; `notify` экранирует Pango-разметку.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:874-892` (`desktop_quote` не экранирует `% -> %%` и управляющие символы; `rewrite_desktop` теряет `%U` при `Exec= ...` и не переписывает `Exec = ...`, не экранирует `TryExec=`), `928-933` (`_render` делает последовательные `.replace`), `969-978` (`SearchProvider.service` подставляет `paths.current` без квотирования и не проверяет `Name=`), `1021-1025` (`systemd_quote` не отклоняет `\n`/`\r`), `1111-1118` (`notify` передаёт сырой текст в `notify-send`).
- **Влияние:** неработающий GNOME Search Provider при пробелах в `$HOME`, поломка `.desktop` при `%` или пробелах вокруг `=`, риск нежелательной разметки в уведомлениях.
- **Решение:** (1) вынести `rewrite_dbus_service` с проверкой `Name=com.anthropic.Claude.SearchProvider` и `shlex.split`/`shlex.join` для `Exec=`; (2) в `desktop_quote`/`rewrite_desktop` добавить `% -> %%`, запрет `\n`/`\r`, regex `^Exec\s*=\s*`/`^TryExec\s*=\s*` и экранирование `TryExec=`; (3) однопроходный `re.sub` в `_render`, запрет `\n`/`\r` в `systemd_quote`, `html.escape(..., quote=False)` в `notify`. Трудоёмкость: `M`. Риски: минимальные (обновить фикстуру `SearchProvider.service` в `tests/support.py:56` под реальный upstream из `docs/UPSTREAM-NOTES.md:158`).
- **Приёмка:** тесты на пробелы в `$HOME` для `.service`, чужой `Name=` в `.service`, `%` и `Exec = ...` в `.desktop`, `@SHIM@` в пути для `_render`, `\n` в `systemd_quote`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — `desktop_quote`/`rewrite_desktop` подтверждены запуском; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-014 — Устранить несогласованность состояния и схем (`manifest.json`, `config.json`, `status --json`, `--no-timer`, `--dry-run`)
- **Отметка:** `Аудит 2026-12-05` | **Тип:** дефект состояния / схем | **Приоритет:** `P2` (`--dry-run` создаёт `state_dir/lock` на диске вопреки обещанию CLI/README; `--no-timer` расходится с `config.json`; битый `config.json` молча затирается; `installed_version` принимает `""`) | **Уверенность:** высокая
- **Результат:** `--dry-run` ничего не создаёт на диске, `--no-timer` отражается в `config.json`, `config.json` сохраняет неизвестные ключи и предупреждает о битом JSON, `status --json` консистентен при битом манифесте.
- **Зависимости:** нет
- **Доказательство:** коммит `4e12b46`; `claude-update:812-816` (`installed_version` принимает `""`), `853-868` (`load_config`/`save_config` молча сбрасывают битый JSON и отбрасывают неизвестные ключи), `1162,1177` (`locked(paths)` выполняется до `if dry_run:` — создаёт `state_dir/lock`), `1209` (`install --no-timer` не пишет `timer: false` в `config.json`), `1282` (`running_pids` не вычисляется при `not current`), `1317-1339` (RMW в `cmd_timer`/`cmd_config` без лока).
- **Влияние:** артефакты на диске после `--dry-run`, противоречивый вывод `config`/`status --json`, тихая потеря настроек и отсутствие `running_pids` при битом манифесте.
- **Решение:** (1) в `cmd_install` использовать `contextlib.nullcontext()` при `dry_run=True`; (2) при свежей установке с `--no-timer` (и `not dry_run`) сохранять `timer: False`; (3) в `installed_version` проверять `VERSION_RE.match(v)`; (4) в `cmd_status` проверять `running_pids` при `paths.app_root.exists()`; (5) в `load_config`/`save_config` сохранять неизвестные ключи и предупреждать о битом JSON, обернуть RMW `cmd_timer`/`cmd_config` в `locked(paths)`. Трудоёмкость: `S`. Риски: сохранить прохождение `test_config_roundtrip_and_garbage`.
- **Приёмка:** тесты подтверждают `not paths.state_dir.exists()` после `install --dry-run`, `timer_configured: false` после `install --no-timer`, сохранение неизвестных ключей в `config.json` и `installed_version == None` на `""`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — создание `lock` подтверждено; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-015 — Доработка `install.sh`, `uninstall.sh`, `cmd_self_update` и публикация `uninstall.sh` / release notes из `CHANGELOG.md`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** сборка и доставка / производительность / тесты | **Приоритет:** `P2` (`CLAUDE_UPDATE_RELEASE_REPO` игнорируется в клоне; `curl` качает 146 KiB HTML вместо `HEAD`; `uninstall.sh` не публикуется в релизе и почти не тестируется; релиз `v0.1.0` вышел без текста `CHANGELOG.md`) | **Уверенность:** высокая
- **Результат:** bootstrap-скрипты уважают `CLAUDE_UPDATE_RELEASE_REPO`, используют `HEAD` для разрешения тега, не мутируют `~/.local/bin/claude-update` при ошибке/root и покрыты офлайн-тестами `SHA256SUMS`; `cmd_self_update` проверяет `SHA256SUMS` до скачивания скрипта; релиз публикует `uninstall.sh` (либо принято решение об удалении дубликата) и заметки из `CHANGELOG.md`.
- **Зависимости:** `AUD-008` (для согласованных правок `release.yml`)
- **Доказательство:** коммит `4e12b46`; `install.sh:44-55,108,131,184-196`, `uninstall.sh:39-50,99-107,130`, `claude-update:1446-1479` (`cmd_self_update` не валидирует `?`/`#`/пробелы в `BASE_URL`, не закрепляет тег `releases/latest`, качает скрипт до `SHA256SUMS`, декодирует через `read_text()`), `.github/workflows/release.yml:88-92,112-133` (`uninstall.sh` отсутствует в ассетах, `--generate-notes` вместо `CHANGELOG.md`), `tests/test_workflows_and_shims.py:114-186` (нет тестов загрузки/`SHA256SUMS`/редиректов и `uninstall.sh`). Замер в снимке: `GET /releases/latest` = `145,922 B` / `0.989 s` vs `HEAD` (`curl -fsSLI`) = `0 B` / `0.250 s`.
- **Влияние:** сломанный `CLAUDE_UPDATE_RELEASE_REPO` в клоне; лишняя загрузка HTML/скрипта; 404 на `releases/latest/download/uninstall.sh`; пустые release notes; отсутствие автотестов на shell-проверку `SHA256SUMS`.
- **Решение:** (1) учитывать `CLAUDE_UPDATE_RELEASE_REPO` при выборе локального CLI, перейти на `curl -fsSLI` для `releases/latest`, проверять `EUID == 0` и запускать CLI до перезаписи `TARGET_CLI` (или атомарно при успехе); (2) в `cmd_self_update` валидировать `BASE_URL`, закреплять тег `releases/latest`, сначала качать `SHA256SUMS` (ранний выход при совпадении с текущим `paths.cli`), писать проверенные сырые байты и брать `locked(paths)`; (3) добавить `uninstall.sh` в ассеты и `SHA256SUMS` в `release.yml` (или удалить `uninstall.sh`, если не нужен — решить с владельцем) и передавать в `gh release create` `--notes-file` из проверенной секции `CHANGELOG.md`; (4) покрыть `install.sh` и `uninstall.sh` офлайн-тестами с фейковым `curl` в `ShimTests`. Трудоёмкость: `M`. Риски: проверить совместимость `ShimTests.test_install_from_a_trusted_clone_installs_the_cli_and_passes_args`.
- **Приёмка:** `CLAUDE_UPDATE_RELEASE_REPO=fork/repo ./install.sh` идёт в загрузку; `size_download == 0` при разрешении тега; `ShimTests` покрывают валидный/битый/отсутствующий `SHA256SUMS`, редиректы и `uninstall.sh`; no-op `self-update` делает 1 запрос; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — `HEAD` vs `GET` и ассеты `v0.1.0` подтверждены; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-016 — Усилить проверку `VERSION` vs новейшая секция `CHANGELOG.md` и добавить Python 3.15 в CI/Release
- **Отметка:** `Аудит 2026-12-05` | **Тип:** сборка и доставка / тесты | **Приоритет:** `P2` (пропуск забытого bump `VERSION` начиная с `0.2.0`; системный Python Fedora 45 — `3.15` — не проверяется в CI/Release) | **Уверенность:** высокая
- **Результат:** `test_version_matches_changelog` и `release.yml` сверяют `VERSION` строго с первой (новейшей) датированной секцией `CHANGELOG.md`; CI и Release проверяют Python `3.10`–`3.15`.
- **Зависимости:** нет (добавление `Tests (Python 3.15)` в ruleset `Protect main` требует поручения владельца по правилу 20)
- **Доказательство:** коммит `4e12b46`; `tests/test_workflows_and_shims.py:107-111` и `.github/workflows/release.yml:73-78` ищут `VERSION` в *любом* месте `CHANGELOG.md`; `.github/workflows/ci.yml:26,61`, `release.yml:20`, `upstream-smoke-test.yml:37` ограничены `"3.14"`, тогда как `requirements-test.txt` уже содержит 18 wheel-хэшей `cp315`, а Fedora 45 поставляется с `Python 3.15.2`.
- **Влияние:** ложноположительный проход при забытом bump `VERSION`; риск пропустить несовместимость с системным Python 3.15 на Fedora 45.
- **Решение:** проверять первое совпадение `^## \[([0-9]+\.[0-9]+\.[0-9]+)\] - ([0-9]{4}-[0-9]{2}-[0-9]{2})$` в `test_version_matches_changelog` и `release.yml`; добавить `"3.15"` в матрицы `ci.yml` и `release.yml` (и обновить `README.md`/`README.ru.md` + по команде владельца `Protect main` и `AGENTS.md`). Трудоёмкость: `S`. Риски: минимальные (121/121 тестов уже зелёные на `3.15.2`).
- **Приёмка:** тест падает при добавлении более новой секции сверху `CHANGELOG.md` без bump `VERSION` или с невалидной датой; `Tests (Python 3.15)` и `Verify (Python 3.15)` зелёные в CI.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено по коду и PyPI-хэшам; следующий шаг — реализовать; неудачных попыток нет.

#### AUD-017 — Закрыть пробелы покрытия `claude-update` и устранить хрупкость/утечки хоста в тестах
- **Отметка:** `Аудит 2026-12-05` | **Тип:** тесты | **Приоритет:** `P2` (ломается при первом bump `VERSION`, падает при `python3 -m unittest tests.test_launcher`, утечки окружения хоста и отсутствие тестов на ключевые ветки) | **Уверенность:** высокая
- **Результат:** тесты полностью изолированы от хоста и `VERSION`, работают при пакетном запуске и покрывают все основные ветки и откаты CLI и лаунчера.
- **Зависимости:** `AUD-001` (для быстрого прогона новых тестов)
- **Доказательство:** коммит `4e12b46`; (1) `tests/test_launcher.py:92` (`from support import cli` ломает `unittest tests.test_launcher`), `30,53-54` (утечка `/usr/bin/gsettings`), `tests/support.py:26` + `test_launcher.py:41-43,99` (`$*` не ловит поломку `"$@"` в лаунчере); (2) `tests/test_install_flow.py:706` (хардкод `'VERSION = "0.1.0"'`), `736-750` (утечки хоста в `DoctorTests`), `656,669,688` (глобальный патч `Path.exists`), `tests/support.py:294-319` (зависимость от свободного места `/tmp`); (3) 0 тестов на `cmd_cowork` (confirm/non-TTY/sudo-шаги/no-kvm/`FileNotFoundError`), `locked()` contention, `activate()` rollback, `.zst`/`MAX_EXTRACT_BYTES`/`validate_layout`, `_running_entries`, `self-update` (сохранение существующего CLI/`same_content`/HTTPS), `cmd_doctor` (изолированно), `timer status`/сбой, `verify-upstream` без `--download`, `gdbus`-fallback, `deb_arch`, `run_command` (127/124), `uninstall` (TTY/битый манифест).
- **Влияние:** гарантированное падение при `0.1.0 → 0.1.1`, скрытые регрессии в `cowork`/блокировке/распаковке/лаунчере, зависимость тестов от окружения хоста.
- **Решение:** починить импорт, изоляцию `gsettings` и проверку границ argv (`printf '[%s]' "$@"`) в `test_launcher.py`; заменить хардкод версии на `cli.VERSION`, изолировать `DoctorTests`, `CoworkTests` и `check_free_space` в `CliBaseTestCase`; добавить целевые тесты на непокрытые ветки. Трудоёмкость: `L` (разбивать на небольшие тематические коммиты). Риски: минимальные.
- **Приёмка:** `python3 -m unittest tests.test_launcher` проходит; замена `"$@"` на `$@` в `LAUNCHER_TEMPLATE` валит тест; изменение `VERSION` не ломает `test_updates_installed_cli`; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено анализом всех 5 файлов `tests/`; следующий шаг — реализовать после `AUD-001`; неудачных попыток нет.

#### AUD-018 — Привести в порядок план (`docs/PROGRESS.md`), шаблон баг-репорта и зафиксированный дрейф `AGENTS.md`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** документация / процесс плана | **Приоритет:** `P2` (устаревшие записи `Phase 4F`/`Next` про неподписанный/несозданный тег `v0.1.0` и смешение фазового журнала с реестром; остаток шаблона в обязательном поле GitHub Issue; расхождения фактов в `AGENTS.md`) | **Уверенность:** высокая
- **Результат:** план очищен и структурирован (через промпт «Порядок в плане»), из формы баг-репорта удалён остаток шаблона, а факты в `AGENTS.md` синхронизированы с кодом.
- **Зависимости:** `AUD-016` (для пункта про `VERSION` vs `CHANGELOG.md`)
- **Доказательство:** коммит `4e12b46`; (1) `docs/PROGRESS.md:52-64` утверждает, что тег `v0.1.0` не создан и не запушен, хотя `v0.1.0` (`174e5ed`) опубликован и влиты PR #1/#3 (признаки устаревшего/раздутого журнального плана); (2) `.github/ISSUE_TEMPLATE/bug_report.yml:58` содержит `- Install mode: (app, ide, both)`, которых нет в проекте; (3) дрейф в `AGENTS.md` (не правился в этом аудите по границам): строка `44` не упоминает HTTP 404 fallback `Release` + `Release.gpg`, строка `49` не перечисляет удаляемые `uninstall` каталоги/юниты/`--self`, строки `8,61-62` описывают проверку новейшей секции `CHANGELOG.md`.
- **Влияние:** дезориентация последующих сессий агентов и пользователей, подающих баг-репорты.
- **Решение:** (1) провести уборку `docs/PROGRESS.md` промптом «Порядок в плане»; (2) убрать `- Install mode: (app, ide, both)` из `.github/ISSUE_TEMPLATE/bug_report.yml:58` (заменив на `Session: Wayland/X11` и подсказку `claude-update doctor`); (3) по согласованию с владельцем синхронизировать `AGENTS.md:44,49` с фактическим поведением. Трудоёмкость: `S`. Риски: нулевые.
- **Приёмка:** `docs/PROGRESS.md` не противоречит истории Git; `bug_report.yml` не содержит `app, ide, both`; `AGENTS.md` согласован с кодом; `make check` зелёный.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — подтверждено по `git log`, `bug_report.yml` и `AGENTS.md`; следующий шаг — выполнить уборку плана и точечные правки; неудачных попыток нет.

#### AUD-019 — Убрать подтверждённые избыточные runtime-проверки, мелкие повторы и мёртвый код
- **Отметка:** `Аудит 2026-12-05` | **Тип:** избыточная проверка / мёртвый код / микро-производительность | **Приоритет:** `P3` (низкое практическое влияние, чистота и единообразие кода) | **Уверенность:** высокая
- **Результат:** удалены подтверждённые дублирующиеся проверки, мёртвый код и мелкие лишние подпроцессы без ослабления инвариантов.
- **Зависимости:** `AUD-003`, `AUD-007`, `AUD-013` (пересекаются по тем же функциям)
- **Доказательство:** коммит `4e12b46`;
  - *Избыточные проверки (Step 5):* (a) двойной `has_notification_daemon()` в fallback `notify_update:1122` → `notify:1112` (инвариант уже проверен в `1122`, локальный процесс без задержки → выделить `_send_notify`); (b) дубли `returncode == 127` для `gpg` (`568-571` и `509-512` → ввести `_run_gpg`); (c) `state_dir.mkdir` (`1364`) перед `write_file_atomic` (`246` уже создаёт родителя); (d) двойной `installed_version` (`1588-1589`) и `exists()` перед `is_file()` (`1593-1597`) в `cmd_doctor`; (e) двойное чтение `manifest.json` (`1163,1193`) и двойной скан `/proc` (`1201,1211`, замер `1.385 ms`/скан) в `cmd_install`; (f) двойной `target.parent.resolve()` в `extract_data_archive:736`.
  - *Прочее:* прямой `subprocess.run(["id", "-nG"])` в `cmd_doctor:1643` в обход `run_command` (или `os.getgroups()`/`grp`); неперехваченный `FileNotFoundError` на `sudo` в `cmd_cowork:1566`; строковое `current == pkg.version` вместо `compare_versions == 0` в `cmd_install:1169`; уборка `.current.new` в `swap_symlink:260-265`; замена `gsettings | grep` на POSIX `case` в `LAUNCHER_TEMPLATE:905` (замер: `7.11 ms` vs `2.46 ms` без dark-fix); пропуск `refresh_desktop_caches` при неизменённых файлах на `update` (замер: `8.7–14.7 ms`).
  - *Мёртвый код (0 потребителей):* параметр `env` в `run_command:222`, недостижимые `human_size:273` и `main:1802`, неиспользуемые `step_uses` (`tests/test_workflows_and_shims.py:34-40`) и `CliTestCase.ctx` (`tests/support.py:329-330`), дубль проверки шаблона на `test_workflows_and_shims.py:77`, двойная запись при `tamper_deb` в `support.py:205`.
- **Влияние:** лишние вызовы/подпроцессы и замусоривание кода/тестов.
- **Решение:** применить перечисленные локальные чистки, удаляя вытесненные ветки и мёртвый код в том же PR. Трудоёмкость: `S`. Риски: низкие (при переработке `cmd_install` сохранить точки мокирования `running_version_dirs`/`running_pids` для тестов).
- **Приёмка:** `ruff check .` и `make check` зелёные; тест подтверждает 1 вызов `busctl` в fallback `notify_update`, 1 скан `/proc` в `cmd_install` и обработку `FileNotFoundError` в `cmd_cowork`.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — AST/grep и микро-замеры выполнены; следующий шаг — реализовать после P1/P2 задач в тех же функциях; неудачных попыток нет.

#### AUD-020 — Дедупликация `release.yml`, исполняемый бит `claude-update` и улучшение `upstream-smoke-test.yml`
- **Отметка:** `Аудит 2026-12-05` | **Тип:** сборка и доставка / CI | **Приоритет:** `P3` (лишняя 5× работа в `release.yml`, риск рассинхронизации staging, невозможность `./claude-update` в свежем клоне, пробелы изоляции и `arm64` в smoke-тесте) | **Уверенность:** высокая
- **Результат:** `release.yml` не дублирует lint/валидацию/staging, `claude-update` имеет права `100755` в git, а `upstream-smoke-test.yml` изолирует `XDG_*` и безопасно форматирует summary.
- **Зависимости:** `AUD-008`, `AUD-015`, `AUD-016`
- **Доказательство:** коммит `4e12b46`; `.github/workflows/release.yml:11-93` vs `110-116` (5× установка `ruff`, `fetch-depth: 0`, `make lint` и дубль staging); `git ls-files -s claude-update` → `100644` (при `#!/usr/bin/env python3`); `.github/workflows/upstream-smoke-test.yml:24,45-46,64-66` (только `x86_64`, не сбрасываются `XDG_*`, 4-тильдовый забор `~~~~` без экранирования вывода в `$GITHUB_STEP_SUMMARY`).
- **Влияние:** лишнее время релизных прогонов и риск рассинхронизации staging; `Permission denied` на `./claude-update`; слепое пятно по `arm64` в еженедельном мониторинге upstream.
- **Решение:** разделить `release.yml` на `validate` (tag/ancestry/`VERSION`/`CHANGELOG`, `make lint`, staging + SHA-закреплённый `upload-artifact`) + матрицу `test` + `publish` (`download-artifact` + `sha256sum -c --strict`); выполнить `git update-index --chmod=+x claude-update`; в `upstream-smoke-test.yml` добавить `unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_STATE_HOME`, безопасное экранирование summary и оценить проверку `arm64`. Трудоёмкость: `M`. Риски: добавление `actions/{upload,download}-artifact` потребует SHA-пина и обновления Dependabot.
- **Приёмка:** `git ls-files -s claude-update` показывает `100755`; `test_workflows_and_shims.py` и `make check` зелёные; `release.yml` имеет единственную точку staging.
- **Текущая запись:** статус `OPEN (учтено)`; решение намечено; проверка — `git ls-files -s` и анализ workflows выполнены; следующий шаг — реализовать после `AUD-008`/`AUD-015`; неудачных попыток нет.

---

### Гипотезы (`Аудит 2026-12-05`, не являются задачами плана до подтверждения)

- **HYP-001 (`Сборка и доставка`):** Работоспособность `.github/workflows/upstream-smoke-test.yml` на реальном раннере GitHub Actions (`ubuntu-latest`) не подтверждена (`gh run list` — 0 запусков). *Способ проверки:* запустить вручную через `workflow_dispatch` (`index_only: false`) при разрешении владельца и проверить зелёный прогон и Job Summary.
- **HYP-002 (`Сборка и доставка`):** Первый реальный Dependabot PR на обновление хэшированных `requirements-lint.txt` / `requirements-test.txt` ещё не наблюдался (`No update needed`); комментарий с версией в строке 1 может устареть. *Способ проверки:* проверить первый реальный PR от Dependabot на совместимость с `pip install --require-hashes`.
- **HYP-003 (`Данные`):** Частота проявления расхождения `HOME` vs `/var/home` «из коробки» в пользовательских systemd-юнитах на живой Fedora Atomic (сам механизм бага подтверждён в `AUD-002`) и необходимость `os.fsync` в `write_file_atomic` при внезапной потере питания на btrfs. *Способ проверки:* проверка `echo "$HOME"; readlink -f "$HOME"` на живой Silverblue/Kinoite и оценка durability-требований для `manifest.json`/`config.json`.
- **HYP-004 (`Безопасность`):** Поля `Suite: stable` / `Codename: stable` / `Origin: Anthropic` в `Release` (`docs/UPSTREAM-NOTES.md:72-81`) сейчас не проверяются в `parse_release`; если Anthropic использует тот же ключ для другого канала (`beta`/`nightly`), их проверка усилит защиту от подмены канала. *Способ проверки:* подтвердить стабильность этих полей через `upstream-smoke-test.yml` перед добавлением строгой проверки.
- **Опровергнутые гипотезы производительности (замеры в снимке `4e12b46`):**
  - *Оверхед `lzma(preset=6)` в `tests/support.py:build_deb`:* замерено `0.135 s` на 93 вызова (`0.3%` от `48.138 s`) — не значимое узкое место.
  - *Оверхед `gpg --list-keys` в `resolve_latest`:* замерено `2.2 ms`/вызов (`0.214 s` на 96 вызовов, `0.4%`) — не оправдывает ослабление/усложнение криптопроверки.
  - *Оверхед верхнеуровневых импортов `urllib.request`/`tarfile`/`lzma`:* замерено ~`2.2 ms` суммарно из `64.0 ms` запуска `claude-update --version` — ленивые импорты не нужны.
