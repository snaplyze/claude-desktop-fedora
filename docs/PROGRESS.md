# План проекта (`docs/PROGRESS.md`)

Трекер: https://github.com/snaplyze/claude-desktop-fedora/issues; сверено 2026-12-05T16:31:53Z
Обновлено: 2026-12-05 | База аудита: `4e12b46` | Видимость репозитория и трекера: `PUBLIC` (детали неустраненных уязвимостей по правилу 14 в публичный план, трекер и PR не включаются и переданы владельцу отдельно).

## Завершено и решения владельца

- **Релиз `v0.1.0` (`174e5ed`, фазы 0–4F — DONE):** измерен реальный upstream Anthropic (`docs/UPSTREAM-NOTES.md`, `claude-desktop 18.35363.2`), реализованы и проверены на Fedora 45 (`dnf5 5.4.8.0`, без `rpm-ostree`, Wayland/`umbriel`, `Python 3.15.2`, `user.max_user_namespaces=115113`, DBus `Notifications`/`secrets`, `uv`/`podman`/`docker`/`gpg`/`ruff`/`shellcheck`/`notify-send 0.8.9`/`gdbus`): detached `Release`+`Release.gpg` fallback, установка и живое обновление (`previous_dir` + `running_version_dirs`), Electron-песочница без SUID, Wayland, `claude://`, трей, тёмная тема, search provider, `systemd --user` таймер + кнопка `Update` (`notify-send -A`), `uninstall`, совместимость Python `3.10–3.15`, симуляция Fedora Atomic в `podman`, `check/status --json`, `README.ru.md`.
- **Послерелизные PR (DONE):** PR #1 (`35c7636`, редизайн README), PR #3 (`4e12b46`, `## Сведения о проекте` в `AGENTS.md`), PR #5 (`5c13c8a`, аудит `2026-12-05` + правки `README.md`, `README.ru.md`, `docs/ARCHITECTURE.md`, `docs/RELEASING.md` — статус: `описание исправлено`, продукт не менялся).
- **Решения и исключения владельца:**
  - Фаза 4B: клик по уведомлению запускает фоновый `claude-update update` с итоговым уведомлением.
  - Фаза 4C: проверка Cowork через `dnf5 repoquery` + симуляцию Atomic в `podman` + unit-тесты.
  - Внешние настройки GitHub (`Immutable releases` в `AUD-008`, `Tests (Python 3.15)` в `Protect main` в `AUD-016`), правка `AGENTS.md` (`AUD-018`) и удаление/сохранение `uninstall.sh` (`AUD-015`/`AUD-020`) требуют решения/поручения владельца.

## Аудит 2026-12-05: охват, этапы и общие условия

- **Охват (все 7 областей — `проверено` на `4e12b46`):** Архитектура, Безопасность (непубличные уязвимости — вне плана по правилу 14), Данные, Производительность (замеры в `git archive 4e12b46`; живой RTT к `downloads.claude.ai` — в `AUD-009`), Тесты (121 тест + профиль), Сборка и доставка (`Makefile`, `pyproject.toml`, `requirements-*.txt`, 4 workflows, `dependabot.yml`, `CODEOWNERS`, GitHub API/логи), Документация (все `.md` + шаблоны).
- **Общие условия реестра:** для всех задач `AUD-001`–`AUD-021` — метка `Аудит 2026-12-05`, база `4e12b46`, уверенность `высокая`, активных исполнителей нет, общая приёмка включает зелёный `make check`.

| № | Веха трекера | Состав | Результат этапа |
| --- | --- | --- | --- |
| 1 | [1. Аудит 2026-12-05 (P1): тесты, надёжность, производительность и релизы](https://github.com/snaplyze/claude-desktop-fedora/milestone/1) | `AUD-001`–`AUD-009` | Ускорен тест-сьют, закрыты баги Atomic/отката/блокировок/shim/распаковки/двойной проверки, настроена надёжная публикация релизов и сетевой транспорт |
| 2 | [2. Аудит 2026-12-05 (P2): парсинг, интеграция, доставка, покрытие и процесс](https://github.com/snaplyze/claude-desktop-fedora/milestone/2) | `AUD-010`–`AUD-018` | Усилены тесты, ошибки `http_get`, парсеры, файлы интеграции, схемы состояния, bootstrap-скрипты, проверка `VERSION`/Python 3.15 и форма баг-репорта |
| 3 | [3. Аудит 2026-12-05 (P3): чистка кода, микро-оптимизация и CI-дедупликация](https://github.com/snaplyze/claude-desktop-fedora/milestone/3) | `AUD-019`–`AUD-021` | Удалены дублирующие проверки и мёртвый код, дедуплицированы release/smoke workflows, выполнены микро-оптимизации лаунчера и кэшей |

---

## Этап 1 (P1): ближайшая исполнимая очередь

### AUD-001 — Ускорить офлайн тест-сьют `make test`
- **Трекер:** [#7](https://github.com/snaplyze/claude-desktop-fedora/issues/7) | **Тип:** производительность (тесты) | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** нет
- **Результат:** устранены паразитное ожидание остановки `MockRepo` и лишние генерации `GpgKey`/установки в `tests/`.
- **Границы:** только `tests/support.py`, `tests/test_launcher.py`, `tests/test_install_flow.py`, `tests/test_core.py`; продакшн-код и проверяемые инварианты не ослабляются.
- **Доказательство и влияние:** `tests/support.py:169-171,248-250,294-301` (`MockRepo`, `GpgKey`, `CliTestCase`), `tests/test_launcher.py:17-22,89-108`, `tests/test_install_flow.py:209,224,236,297,306,626-765`; 48.1 с × 5 нод CI замедляют цикл разработки и тратят runner-minutes.
- **Производительность (шаг 4):**
  - *Путь и нагрузка:* полный `make test` (121 тест, 83 `CliTestCase`, 88 `GpgKey`, 86 `MockRepo.close()`).
  - *Инварианты:* изоляция каждого теста (свежие `tmp`/`home`/`GNUPGHOME` внутри `claude-update`, одиночный `-k <name>` в любом порядке), реальный `gpg` в `VerificationTests`/`InstallTests`.
  - *Базовый замер:* `48.138 s` (`MockRepo.close()` = `40.845 s` / `84.9%`, 86 × `474.9 ms`; `cli.resolve_latest` = `2.744 s` / `5.7%`, 100 вызовов; `GpgKey.__init__+close` = `2.716 s` / `5.6%`; `clearsign`/`detach_sign` = `0.576 s` / `1.2%`).
  - *Целевой предел:* `≤ 5.0 s` (решение применено по полномочиям владельца; устранение `40.8 s` + `2.7 s` оверхеда).
  - *Способ сравнения:* медиана 3 прогонов `make test` «до/после» на одной машине без конкурирующей нагрузки.
  - *Что удаляется:* дефолтный `poll_interval=0.5` в `MockRepo`, 86 повторных генераций `GpgKey`, 9 повторных полных `install` в `LauncherTests` и запуск `MockRepo`/`GpgKey` в 13 не-репозиторных тестах.
- **Решение и риски:** `serve_forever(poll_interval=0.01)` в `tests/support.py:170`; ленивое кэширование 2 неизменяемых ключей (`anthropic-mock`, `mallory`) с `atexit`-очисткой; разделение `CliTestCase` на `CliBaseTestCase` и `RepoTestCase`; перенос `ArchiveFormatTests` в `test_core.py`; `install_launchers` в `LauncherTests.setUpClass`. Риски: гарантировать остановку `gpg-agent` в `atexit` и неизменяемость `key.home`.
- **Приёмка:** все 121+ тестов зелёные при полном и одиночном `-k` запуске; замер «до/после» подтверждает устранение оверхеда `MockRepo.close()` и `GpgKey`.
- **Текущая запись:** `DONE` | реализовано (`poll_interval=0.01`, `cached_gpg_key` + `atexit`, `CliBaseTestCase`/`RepoTestCase`, `LauncherTests.setUpClass`, `ArchiveFormatTests` → `test_core.py`) | проверка: `make check` (`121/121` за `4.819s`), медиана 3 прогонов `make test` = `4.965s` (unittest `4.801s`, было `48.138s`, ускорение `9.7×`), одиночные `-k` и `tests.test_launcher` зелёные, 0 остатков `/tmp/cu-*` | шаг: слияние PR | попыток: 0.

### AUD-002 — Канонизировать `app_root` и `versions_dir` при поиске запущенных процессов в `/proc`
- **Трекер:** [#8](https://github.com/snaplyze/claude-desktop-fedora/issues/8) | **Тип:** дефект данных / Fedora Atomic | **Приоритет:** `P1` | **Трудоёмкость:** `S` | **Зависимости:** нет
- **Результат:** `_running_entries` и `running_version_dirs` находят запущенный Claude Desktop при симлинках в `$HOME`/`XDG_DATA_HOME` (вкл. `/home -> /var/home`).
- **Границы:** `claude-update:819-850` и юнит-тесты; формат вывода `status`/`uninstall` не меняется.
- **Доказательство и влияние:** `claude-update:820` (`app_root`) и `843` (`versions_dir`) без `.resolve()`, тогда как `os.readlink("/proc/<pid>/exe")` возвращает канонический путь → `running_pids()` возвращает `[]`, `uninstall` сносит работающее приложение, `prune_versions` удаляет исполняемую версию.
- **Решение и риски:** использовать `paths.app_root.resolve()` и `paths.versions_dir.resolve()` в `_running_entries`/`running_version_dirs`. Риски: нулевые.
- **Приёмка:** тест с `home_link -> real_home` и замоканным `os.readlink` (канонический путь) падает до фикса и проходит после.
- **Текущая запись:** `DONE` | реализовано (`paths.app_root.resolve()` и `paths.versions_dir.resolve()` в `_running_entries`/`running_version_dirs`) | проверка: `test_running_detection_canonicalizes_symlinked_home` (RED→GREEN) и `make check` (`139/139`) | шаг: ревью и слияние PR | попыток: 0.

### AUD-003 — Исправить откат `activate()`, `--force` на запущенной версии и удаление устаревших файлов интеграции
- **Трекер:** [#9](https://github.com/snaplyze/claude-desktop-fedora/issues/9) | **Тип:** дефект атомарности / целостности данных | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** `AUD-002`
- **Результат:** сбой на любом шаге `activate()` откатывает установку (`docs/ARCHITECTURE.md`: «a failure leaves the old install untouched»), `--force` не удаляет запущенную версию, а обновление убирает исчезнувшие файлы интеграции.
- **Границы:** `claude-update:1188-1251` (`cmd_install`, `activate`, `write_manifest`) и `InstallTests`; формат `manifest.json` не меняется.
- **Доказательство и влияние:** `claude-update:1228` (`os.rename(root / APP_SUBDIR, target)` вне `try:` на `1229` → битый `current`), `1238` (безусловный `shutil.rmtree(backup)` при `--force` на запущенной версии + коллизия `.old-<pid>`), `1192-1200,1242-1251` (`write_manifest` не удаляет `old_files - new_files` → сиротские иконки/MIME/D-Bus).
- **Решение и риски:** уникальный `backup` в `versions_dir`, перенос `os.rename(root / APP_SUBDIR, target)` внутрь `try:` с откатом на `BaseException`; при `--force` на запущенной версии оставлять исполняемый каталог до следующего `prune_versions` (или уникальный суффикс); запись `manifest.json` сразу после `swap_symlink` и удаление `old_files - new_files` внутри `$HOME`. Риски: сохранить прохождение всех `InstallTests`.
- **Приёмка:** тесты на сбой `os.rename`/внутри `activate()`, `--force` на запущенной версии и обновление V1→V2 с исчезнувшим файлом интеграции.
- **Текущая запись:** `DONE` | реализовано (уникальный `.old-<ver>-<pid>-<hex>`, `os.rename` внутри `try:` с откатом, сохранение запущенного backup при `--force` до следующего prune, запись манифеста и удаление `old_files - new_files` внутри `$HOME`) | проверка: 3 новых теста в `InstallTests` (RED→GREEN) и `make check` (`139/139`) | шаг: ревью и слияние PR | попыток: 0.

### AUD-004 — Исправить блокировки, конкурентность и краевые сценарии `cmd_uninstall` и `cmd_verify_upstream --download`
- **Трекер:** [#10](https://github.com/snaplyze/claude-desktop-fedora/issues/10) | **Тип:** дефект конкурентности / жизненного цикла | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** `AUD-002`
- **Результат:** `cmd_uninstall` берёт `locked(paths)`, устойчив к битому `manifest.json`, останавливает `claude-update-notify.service` и поддерживает `--self` без `app_root`; `verify-upstream --download` не создаёт `app_root` и не конфликтует с `.staging-*`.
- **Границы:** `claude-update:1068-1073,1405-1439,1494-1507` и `UninstallTests`/`CheckAndStatusTests`.
- **Доказательство и влияние:** `cmd_uninstall` (`1405-1439`) не берёт `locked(paths)`, не перепроверяет `running_pids` после `confirm()`, падает `TypeError` на `"files": null` (`1415`), выходит на `1408-1410` до `remove_self`, не останавливает `NOTIFY_UNIT` (`1068-1073`); `cmd_verify_upstream` (`1494-1507`) создаёт `app_root`/`.staging-*` без лока вопреки `cmd_install:1183-1184` → гонка с `auto_update`, traceback, висящий до 1 ч notify-юнит, пустой `app_root`.
- **Решение и риски:** в `cmd_uninstall` проверять `isinstance(raw_files, list)` и предупреждать о битом манифесте, обрабатывать `remove_self` без `app_root`, брать `locked(paths)` с перепроверкой `running_pids` после `confirm()`, останавливать `claude-update-notify.service`, удалять `state_dir` в конце; в `cmd_verify_upstream` использовать изолированный каталог вне `app_root` (`XDG_CACHE_HOME` или `/var/tmp` + `check_free_space`). Риски: учитывать малый `/tmp` tmpfs.
- **Приёмка:** тесты на отказ `uninstall` под `locked(paths)`, `manifest={"files": null}`, `uninstall -y` затем `uninstall -y --self`, `systemctl --user stop claude-update-notify.service`, `not paths.app_root.exists()` после `verify-upstream --download`.
- **Текущая запись:** `DONE` | реализовано (`locked(paths)` + перепроверка `running_pids` после `confirm()`, валидация `manifest["files"]`, `--self` без `app_root`, `systemctl --user stop claude-update-notify.service`, удаление `state_dir` в конце; `verify-upstream --download` в `XDG_CACHE_HOME`/`~/.cache` с `check_free_space`) | проверка: новые тесты `UninstallTests`/`CheckAndStatusTests` (RED→GREEN) и `make check` (`139/139`) | шаг: ревью и слияние PR | попыток: 0.

### AUD-005 — Потоковая распаковка `.deb`/`.tar.zst` без лишних дисковых копий и устойчивость `ar`/`tar`-парсера
- **Трекер:** [#11](https://github.com/snaplyze/claude-desktop-fedora/issues/11) | **Тип:** производительность (продукт) / надёжность парсера | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** нет
- **Результат:** `stage_package` читает `data.tar.*` потоково без копий `stage/data.tar.*` и `stage/data.tar`, контролирует `MAX_EXTRACT_BYTES`/`MAX_EXTRACT_FILES` и оборачивает ошибки архивов в `UpdateError`.
- **Границы:** `claude-update:650-796` (`extract_ar_data_member`, `_plain_tar`, `extract_data_archive`, `stage_package`) и `ExtractTests`/`ArchiveFormatTests`; без новых runtime-зависимостей.
- **Доказательство и влияние:** `claude-update:650-796`; `659` допускает `size < 0` (`-60` → бесконечный `seek`, `-1` → `fh.read(-1)`); `_plain_tar` не ограничивает `MAX_EXTRACT_BYTES` и без timeout на `zstd` (на `.zst` пик ~1.5 GiB > `MIN_FREE_BYTES=1 GiB`); `extract_data_archive` не ловит `TarError`/`LZMAError`/`EOFError`/`FileExistsError` и не ограничивает число записей.
- **Производительность (шаг 4):**
  - *Путь и нагрузка:* `stage_package` на `.deb` (реальный пакет Anthropic `docs/UPSTREAM-NOTES.md:158`: `186.7 MiB` `.deb`, `669.4 MiB` дерево, ~144 файла; стенд: 5 и 20 MiB random `.xz`/`.zst`).
  - *Инварианты:* проверки `ar`-заголовка, `MAX_DEB_BYTES`, `MAX_EXTRACT_BYTES`, `EXTRACT_PREFIXES`, `O_NOFOLLOW`, сброс setuid/setgid, только stdlib + опциональный `zstd`.
  - *Базовый замер (20 MiB random):* `.xz` → `peak_ar=41.95 MB` (2×), `wchar=41.95 MB`, `30.2 ms`; `.zst` → `peak_extract=62.93 MB` (3×), `data.tar` остаётся на диске (`41.95 MB` после `data.unlink()`), `wchar=62.93 MB`, `37.5 ms`.
  - *Целевой предел:* дисковый пик `.zst` укладывается в `MIN_FREE_BYTES = 1 GiB` (исключить `stage/data.tar`), `wchar ≤ 1.1×` распакованного размера и без деградации wall-time (применено по полномочиям владельца).
  - *Способ сравнения:* замер `dir_bytes(stage)`, `/proc/self/io` `wchar` и медианы 5 прогонов wall-time на 20 MiB random `.xz`/`.zst` «до/после» без конкурирующей нагрузки.
  - *Что удаляется:* промежуточные файлы `stage/data.tar.*` (`extract_ar_data_member`) и несжатый `stage/data.tar` (`_plain_tar`).
- **Решение и риски:** отклонять `size < 0`/не-ASCII в `ar`; читать `data.tar.*` через `_BoundedReader(fh, size)` в `tarfile.open(fileobj=...)` (`.zst` через `zstd.open` на 3.14+ или `Popen` с лимитом `MAX_EXTRACT_BYTES` и timeout); добавить `MAX_EXTRACT_FILES`, подсчёт реально записанных байт и конвертацию ошибок архивов в `UpdateError`. Риски: адаптировать прямые вызовы `extract_ar_data_member` в `test_core.py:249,255` и `test_install_flow.py:761`.
- **Приёмка:** замер «до/после» на 20 MiB `.xz`/`.zst` подтверждает 1× `wchar`/пик и отсутствие `stage/data.tar`; тесты на `size=-60`/`-1`, `.zst` > `MAX_EXTRACT_BYTES`, `MAX_EXTRACT_FILES`, битый tar.
- **Текущая запись:** `DONE` | реализовано (`open_ar_data_member` + `_BoundedReader`/`_LimitedReader`, потоковые `extract_data_stream`/`extract_deb_data`/`_zstd_subprocess_stream` с дренажом хвоста и watchdog-таймаутом, `MAX_EXTRACT_FILES=20000`, `ZSTD_TIMEOUT=300`; удалены `extract_ar_data_member` и `_plain_tar`) | проверка: `make check` (`129/129`, `Py 3.10–3.15`), замер 20 MiB: `.xz` `wchar` `41.95→20.97 MB`, `29.4→19.6 ms`; `.zst` `peak` `62.93→41.95 MB`, `wchar` `62.93→20.97 MB`, `37.1→17.1 ms`, `stage_left=[]`; mutation-check + clean-context review (`APPROVE`) | шаг: слияние PR | попыток: 0.

### AUD-006 — Устранить бесконечный цикл `exec` в `shims/xdg-open` и хвостовое `:` в `LAUNCHER_TEMPLATE`
- **Трекер:** [#12](https://github.com/snaplyze/claude-desktop-fedora/issues/12) | **Тип:** дефект интеграции (локальный DoS) | **Приоритет:** `P1` | **Трудоёмкость:** `S` | **Зависимости:** нет
- **Результат:** `shims/xdg-open` удаляет все вхождения `$shim` из `$PATH` на любой позиции без глоббинга; `LAUNCHER_TEMPLATE` не добавляет `.` в пустой `$PATH`.
- **Границы:** `claude-update:909,918-925` и `tests/test_launcher.py`.
- **Доказательство и влияние:** `claude-update:923` (`PATH=${PATH#"$shim:"}` не удаляет `$shim` из середины `$PATH` → 100% CPU `exec`-цикл, подтверждено `sh -c`) и `909` (`export PATH="$shim:$PATH"` при пустом `PATH` даёт `"$shim:"`).
- **Решение и риски:** пересобирать `PATH` в `SHIM_TEMPLATE` POSIX-циклом с `set -f` и `IFS=:`; в `LAUNCHER_TEMPLATE:909` писать `export PATH="$shim${PATH:+:$PATH}"`. Риски: проверить пробелы и `*`/`?`.
- **Приёмка:** тесты в `test_launcher.py` с `PATH="/other:{shim}:{fakebin}:/usr/bin"` и `{shim}:{shim}` без рекурсии.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: воспроизведено в `sh -c` | шаг: реализация | попыток: 0.

### AUD-007 — Убрать двойной `fetch_latest()` в `cmd_background_check` (`auto_update=on`) и ложные уведомления при no-op
- **Трекер:** [#13](https://github.com/snaplyze/claude-desktop-fedora/issues/13) | **Тип:** производительность (проверки во время выполнения) / дефект логики | **Приоритет:** `P1` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-004`
- **Результат:** `cmd_background_check` при `auto_update=True` вызывает `fetch_latest` 1 раз; уведомление «updated» отправляется только при фактической установке с реальной версией.
- **Границы:** `claude-update:1151-1215,1342-1402` и `BackgroundCheckTests`; без ослабления проверок `current` и downgrade под `locked(paths)`.
- **Доказательство и влияние:** `claude-update:1347` + `1351 → 1167` дважды верифицируют неизменяемый `DebPackage`; `cmd_install` всегда возвращает `0` (`1171,1179,1215`), делая ветку `False` у `if rc == 0:` (`1352,1396`) мёртвой и вызывая ложные уведомления при no-op; `1354` шлёт устаревший `pkg.version`; `state_dir/notified` (`1358-1365`) не защищён локом и не очищается при установке.
- **Производительность (шаг 4):**
  - *Путь и нагрузка:* `cmd_background_check` (`auto_update=True`) при новой версии (10 HTTP/TLS-запросов + 8 процессов GPG вместо 5 и 4).
  - *Инварианты:* `DebPackage` иммутабелен (`frozen=True`); перепроверка `installed_version`, `update_only` и запрет даунгрейда остаются внутри `locked(paths)`.
  - *Базовый замер:* 2 вызова `fetch_latest` (= 2 × `27.4 ms` локально в снимке + 2× сетевой RTT).
  - *Целевой предел:* ровно `1` вызов `fetch_latest` до скачивания `.deb` и 0 ложных уведомлений при no-op (применено по полномочиям владельца).
  - *Способ сравнения:* счётчик вызовов `fetch_latest` и wall-time `cmd_background_check` в `MockRepo` (искусственный RTT 50 мс/запрос) «до/после».
  - *Что удаляется:* повторный `fetch_latest(ctx)` в `auto_update` и недостижимые `if rc == 0:` (`1352,1396`).
- **Решение и риски:** выделить `_install(ctx, *, pkg: DebPackage | None = None, ...) -> str | None`; передавать `pkg` из `cmd_background_check`, слать `notify` только при `installed is not None`, очищать `state_dir/notified` при установке. Риски: минимальные.
- **Приёмка:** `BackgroundCheckTests` подтверждает ровно 1 вызов `fetch_latest` при `auto_update=True` и отсутствие уведомления при no-op в `cmd_background_check`/`cmd_notify_wait`.
- **Текущая запись:** `DONE` | реализовано (`_install(..., pkg=...) -> str | None`, очистка `state_dir/notified`, блокировка `notified` в `cmd_background_check`, удалены мёртвые `if rc == 0:`) | проверка: замер в `MockRepo` с RTT 50 мс (`fetch_latest` `2→1`, `http_get` `7→4`, wall `446.5→257.2 ms`), `BackgroundCheckTests` (RED→GREEN), `make check` (`139/139`) | шаг: ревью и слияние PR | попыток: 0.

### AUD-008 — Включить GitHub Immutable Releases и сделать `release.yml` (`publish`) идемпотентным с SemVer-выбором `--latest`
- **Трекер:** [#14](https://github.com/snaplyze/claude-desktop-fedora/issues/14) | **Тип:** сборка и доставка / цепочка поставок | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** нет
- **Результат:** джоба `publish` идемпотентна для перезапуска поверх draft и выставляет `--latest` по SemVer; после поручения владельца включены `Immutable releases`.
- **Границы:** `.github/workflows/release.yml:101-147`, `docs/RELEASING.md`, тесты с мок-`gh`; настройки GitHub меняются только по прямому поручению владельца.
- **Доказательство и влияние:** `GET .../immutable-releases` → `{"enabled": false}`; `v0.1.0` → `"immutable": false`; ruleset `28813437` (`bypass_actors: []`); `release.yml:101-103,124-147` → ассеты изменяемы, при сбое `publish` перезапуск блокируется без ручной чистки, безусловный `--latest` может откатить `/releases/latest`.
- **Решение и риски:** в `publish` проверять существующий published/draft релиз `$TAG` (`upload --clobber` для draft) и вычислять `--latest` по SemVer; затем по поручению владельца включить `Immutable releases` и отразить в `docs/RELEASING.md`. Риски: сначала идемпотентный `publish`, потом неизменяемость.
- **Приёмка:** тест с мок-`gh` подтверждает повторный `publish` поверх draft и `--latest=false` для младшего SemVer; `GET .../immutable-releases` → `"enabled": true` (после решения владельца).
- **Текущая запись:** `OPEN (учтено)` (подшаг настройки GitHub — `BLOCKED`: требуется прямое поручение владельца) | решение намечено | проверка: подтверждено по GitHub API | шаг: PR по `release.yml` | попыток: 0.

### AUD-009 — Сетевые оптимизации `http_get` / `resolve_latest`: HTTP/TLS keep-alive, `Packages.gz` и ранний лимит `expected_size`
- **Трекер:** [#15](https://github.com/snaplyze/claude-desktop-fedora/issues/15) | **Тип:** производительность (продукт) / данные | **Приоритет:** `P1` | **Трудоёмкость:** `M` | **Зависимости:** нет *(исправлено: снята инвертированная зависимость от P2 `AUD-011`)*
- **Результат:** один HTTPS keep-alive канал на `resolve_latest`/`cmd_install`, предпочтение подписанного `Packages.gz` с потоковым лимитом `MAX_TEXT_BYTES` и передача `expected_size=hashes[rel][1]` с ранним обрывом по `min(max_bytes, expected_size)`.
- **Границы:** `claude-update:327-364,556-638` и `HttpTests`/`VerificationTests`; только stdlib (`http.client`, `gzip`), без ослабления HTTPS-only/redirect/TLS.
- **Доказательство и влияние:** `claude-update:327-364` (новый `build_opener` на каждый запрос; `expected_size` проверяется лишь на `361` → заливка до 2 GiB при известном размере), `624-636` (игнорирует `hashes[rel][1]` и `.gz`), `docs/UPSTREAM-NOTES.md:83-86` (`Packages` = `81,528 B` vs `Packages.gz` = `9,121 B`, 8.94×).
- **Производительность (шаг 4):**
  - *Путь и нагрузка:* каждый `check`/`background-check`/`install`/`update`/`verify-upstream` (5–6 запросов к `downloads.claude.ai`, индекс 75 станз = `81.5 KiB` и растёт).
  - *Инварианты:* HTTPS-only (вкл. все редиректы, лимит редиректов), системная проверка TLS (`ssl.create_default_context()`), таймауты, `max_bytes`, потоковый лимит `gzip` ≤ `MAX_TEXT_BYTES`, fallback на `Packages` без `.gz`.
  - *Базовый замер:* структурно 5–6 TLS-рукопожатий и `81,528 B` `Packages`; перед правкой снять медиану 5 прогонов `HOME=$(mktemp -d) python3 claude-update verify-upstream` (без `--download`) и локального TLS-стенда с RTT 50 мс.
  - *Целевой предел:* цель по времени не задана: нужно решение владельца (структурно: 1 TLS-соединение вместо 5–6 и ~9.1 KiB `Packages.gz` вместо 81.5 KiB).
  - *Способ сравнения:* медиана 5–10 прогонов «до/после» на локальном TLS-стенде с фиксированным RTT и `verify-upstream` (число TLS handshakes, байты индекса, wall-time).
  - *Что удаляется:* создание нового `urllib.request.build_opener` на каждый запрос внутри одной сессии `resolve_latest`/`cmd_install`.
- **Решение и риски:** stdlib-сессия поверх `http.client.HTTPSConnection` (с retry при закрытии keep-alive для GET); `expected_size=hashes[rel][1]` и обрыв по `min(max_bytes, expected_size)`; поддержка `Packages.gz` с SHA-256 и потоковым `gzip` ≤ `MAX_TEXT_BYTES`. Риски: сохранить проверки редиректов и совместимость с `MockRepo`.
- **Приёмка:** замер «до/после» подтверждает 1 TLS-соединение и ~9× снижение байт индекса; proven-biting тесты на non-HTTPS redirect, gzip-бомбу > `MAX_TEXT_BYTES`, битый SHA-256 `.gz` и обрыв по `expected_size`.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: размеры подтверждены по `docs/UPSTREAM-NOTES.md`, живой RTT снимается до правки | шаг: реализация | попыток: 0.

---

## Этап 2 (P2): дальнейшая очередь (компактно)

### AUD-010 — Исправить сломанные тесты `BackgroundCheckTests`, закрыть пробелы trust chain / HTTP и `\Z` в regex
- **Трекер:** [#16](https://github.com/snaplyze/claude-desktop-fedora/issues/16) | **Тип:** тесты / корректность | **Приоритет:** `P2` | **Трудоёмкость:** `M` | **Зависимости:** `AUD-001`
- **Результат и границы:** `BackgroundCheckTests`/`VerificationTests`/`ParseTests`/`HttpTests` честно ловят регрессии; `\Z` вместо `$` в `claude-update:45-48`. Границы: `claude-update:45-48`, `tests/test_install_flow.py:544-555`, `tests/test_core.py:107,160-170` и новые тесты.
- **Доказательство и решение:** `test_nothing_to_do_when_current` (`544-555`) и `test_not_installed_is_quiet` тестируют `latest < installed` без патча `cli.have` и проверки `transient_notifies()`/`notified`; `$` (`45-48`) пропускает `\n` (воспроизведено в снимке, `test_core.py:107` ложноположителен); нет тестов на `EXPKEYSIG`/`REVKEYSIG` (`525`), HTTP 500/403 на `InRelease` (`596-597`), отсутствие `Packages` (`625-626`), реальный `http_get` (`file://`, redirect, `max_bytes` с и без `Content-Length`, `test_core.py:160-170`). Заменить `$` → `\Z`, починить `BackgroundCheckTests`, добавить proven-biting тесты. Риски: низкие.
- **Приёмка:** мутация каждого из 4 условий (`compare_versions <= 0`, `pinned & good`, `exc.status != 404`, `max_bytes` с и без `Content-Length`) валит тест; `FILENAME_RE.match("...x.deb\n") is None`.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: `\n` воспроизведён в снимке | шаг: после `AUD-001` | попыток: 0.

### AUD-011 — Исправить классификацию ошибок и таймауты в `http_get` и `claude-update.service`
- **Трекер:** [#17](https://github.com/snaplyze/claude-desktop-fedora/issues/17) | **Тип:** архитектура / надёжность | **Приоритет:** `P2` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-009`
- **Результат и границы:** не-HTTPS редирект и локальные `OSError` (`ENOSPC`/`EACCES`) возвращают `UpdateError` (код `1`, не `SuccessExitStatus=75`); заданы общий дедлайн загрузки, `TLSv1_2` и `TimeoutStartSec=30m`. Границы: `claude-update:320-360,1037-1047` (поверх транспорта `AUD-009`) и `HttpTests`/`TimerAndConfigTests`.
- **Доказательство и решение:** `_https_only_redirects` (`320-321`) и `open`/`write` (`345-360`) попадают в `NetworkError` (`75`, `1045`); `Type=oneshot` без `TimeoutStartSec` (риск slowloris + вечного `lock`); `TLSv1_2` не задан явно. Перевести на `UpdateError`, добавить `time.monotonic()` дедлайн, `minimum_version=TLSv1_2`, `TimeoutStartSec=30m`. Риски: обновить `test_core.py:167`.
- **Приёмка:** тесты на exit `1` при HTTPS→HTTP редиректе и `ENOSPC`, наличие `TimeoutStartSec=` в юните.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: подтверждено по коду | шаг: после `AUD-009` | попыток: 0.

### AUD-012 — Устранить дефекты парсеров метаданных (`parse_release`, `parse_packages`, `select_latest`, `http_get`, `_split_version`)
- **Трекер:** [#18](https://github.com/snaplyze/claude-desktop-fedora/issues/18) | **Тип:** дефект данных / парсинга | **Приоритет:** `P2` | **Трудоёмкость:** `S` | **Зависимости:** нет
- **Результат и границы:** парсеры устойчивы к не-ASCII цифрам (`'²'`), требуют явного совпадения `Architecture`, регистронезависимы к deb822, поддерживают `\t` и отклоняют naive `datetime`. Границы: `claude-update:347,414,443-496` и `ParseTests`/`HttpTests`.
- **Доказательство и решение:** `.isdigit()`+`int()` на `347,414,450,491` (в снимке `'²'` дал `ValueError`); `480` (`fields.get("Architecture", arch) != arch`); `443-447,455-459,465-471`. Ввести `_is_ascii_digits`, `fields.get("Architecture") == arch`, регистронезависимый deb822 + `\t`, отказ на naive `datetime`. Риски: сохранить контракт `parse_packages` для `test_core.py`.
- **Приёмка:** тесты на `'²'` во всех 4 точках, отсутствие `Architecture` и разный регистр полей.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: `'²'` воспроизведён в снимке | шаг: реализация | попыток: 0.

### AUD-013 — Исправить экранирование и валидацию файлов интеграции (`.desktop`, D-Bus `.service`, `_render`, `systemd_quote`, `notify`)
- **Трекер:** [#19](https://github.com/snaplyze/claude-desktop-fedora/issues/19) | **Тип:** дефект данных / интеграции | **Приоритет:** `P2` | **Трудоёмкость:** `M` | **Зависимости:** нет
- **Результат и границы:** пробелы и `%`/`\` корректно экранированы; `SearchProvider.service` проверяет `Name=com.anthropic.Claude.SearchProvider`; `_render` однопроходный; `notify` экранирует Pango. Границы: `claude-update:874-892,928-933,969-978,1021-1025,1111-1118`, `tests/support.py:56` (фикстура `SearchProvider.service`) и `DesktopFileTests`/`SystemdQuoteTests`/`InstallTests`.
- **Доказательство и решение:** `desktop_quote`/`rewrite_desktop` (`874-892`: нет `%->%%`, теряется `%U` при `Exec= ...`, не экранирован `TryExec=`), `_render` (`928-933`), `SearchProvider.service` (`969-978`: неквотированный `Exec=` → ломает GNOME Search Provider при пробелах в `$HOME`, нет проверки `Name=`), `systemd_quote` (`1021-1025`, `\n`/`\r`), `notify` (`1111-1118`). Ввести `rewrite_dbus_service` (`Name=` + `shlex.split`/`join`), `%->%%`, запрет `\n`/`\r`, `^Exec\s*=\s*`/`^TryExec\s*=\s*`, `re.sub` в `_render`, `html.escape(..., quote=False)` в `notify`. Риски: минимальные (обновить фикстуру `SearchProvider.service` в `tests/support.py:56` под реальный upstream из `docs/UPSTREAM-NOTES.md:158`).
- **Приёмка:** тесты на пробелы/чужой `Name=` в `.service`, `%` и `Exec = ...` в `.desktop`, `@SHIM@` в `_render`, `\n` в `systemd_quote`.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: `desktop_quote`/`rewrite_desktop` подтверждены | шаг: реализация | попыток: 0.

### AUD-014 — Устранить несогласованность состояния и схем (`manifest.json`, `config.json`, `status --json`, `--no-timer`, `--dry-run`)
- **Трекер:** [#20](https://github.com/snaplyze/claude-desktop-fedora/issues/20) | **Тип:** дефект состояния / схем | **Приоритет:** `P2` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-004`
- **Результат и границы:** `--dry-run` не создаёт файлов на диске, `--no-timer` пишет `timer: false`, `config.json` сохраняет неизвестные ключи и предупреждает о битом JSON, `status --json` консистентен. Границы: `claude-update:812-816,853-868,1162,1177,1209,1282,1317-1339` и `InstallTests`/`TimerAndConfigTests`/`CheckAndStatusTests`.
- **Доказательство и решение:** `installed_version` (`812-816`) принимает `""`; `load_config`/`save_config` (`853-868`) молча затирают битый JSON и неизвестные ключи; `locked(paths)` (`1162`) создаёт `lock` до `dry_run` (`1177`); `install --no-timer` (`1209`) не пишет `timer: false`; `cmd_status:1282` скрывает `running_pids` при `not current`; RMW `cmd_timer`/`cmd_config` (`1317-1339`) без лока. Применить `nullcontext()` при `dry_run`, `timer: False`, `VERSION_RE`, `app_root.exists()` в `cmd_status`, сохранение неизвестных ключей и RMW под `locked(paths)`. Риски: сохранить `test_config_roundtrip_and_garbage`.
- **Приёмка:** тесты на `not state_dir.exists()` после `--dry-run`, `timer_configured: false` после `--no-timer`, сохранение неизвестных ключей `config.json` и `installed_version is None` на `""`.
- **Текущая запись:** `DONE` | реализовано (`nullcontext()` при `--dry-run`, `timer: False` при свежем `install --no-timer`, `VERSION_RE` в `installed_version`, `app_root.exists()` в `cmd_status`, сохранение неизвестных ключей и предупреждение о битом `config.json`, RMW под `locked(paths)`) | проверка: `InstallTests`/`CheckAndStatusTests`/`TimerAndConfigTests` (RED→GREEN), `make check` (`139/139`) | шаг: ревью и слияние PR | попыток: 0.

### AUD-015 — Доработка `install.sh`, `uninstall.sh`, `cmd_self_update` и офлайн-тесты `ShimTests`
- **Трекер:** [#21](https://github.com/snaplyze/claude-desktop-fedora/issues/21) | **Тип:** доставка / производительность (продукт) / тесты | **Приоритет:** `P2` | **Трудоёмкость:** `M` | **Зависимости:** `AUD-001`
- **Результат и границы:** `install.sh`/`uninstall.sh` уважают `CLAUDE_UPDATE_RELEASE_REPO`, используют `HEAD` (`-I`), не мутируют `TARGET_CLI` до проверки ошибок/root и покрыты офлайн-тестами `SHA256SUMS`; `cmd_self_update` валидирует `BASE_URL` (`?`/`#`/пробелы), закрепляет тег `releases/latest`, качает `SHA256SUMS` первым и пишет проверенные raw-байты под `locked(paths)`. Границы: `install.sh`, `uninstall.sh`, `claude-update:1442-1480`, `ShimTests`/`SelfUpdateTests` (правки `release.yml` вынесены в `AUD-020`).
- **Доказательство и решение:** `install.sh:44-55,108,131,184-196`, `uninstall.sh:39-50,99-107,130`, `claude-update:1446-1479` (`read_text()`), `tests/test_workflows_and_shims.py:114-186`. Исправить условие локального клона, перейти на `curl -fsSLI`, проверить `EUID==0`, обновить `cmd_self_update`, покрыть оба скрипта через фейковый `curl`. Риски: сохранить `test_install_from_a_trusted_clone_installs_the_cli_and_passes_args`; судьбу `uninstall.sh` (публиковать vs удалить дубликат) согласовать с владельцем до `AUD-020`.
- **Производительность (шаг 4):** путь — разрешение `/releases/latest` в shims и no-op `self-update`; инварианты — HTTPS-only, проверка `SHA256SUMS` и атомарная запись `TARGET_CLI`; базовый замер — `GET /releases/latest` = `145,922 B` / `0.989 s` vs `HEAD` (`curl -fsSLI`) = `0 B` / `0.250 s`, no-op `self-update` делает 2 запроса; цель — цель не задана: нужно решение владельца; сравнение — `curl` `size_download`/wall-time и число HTTP-запросов в `SelfUpdateTests`; удаляется — скачивание HTML-тела `/releases/latest` и лишняя загрузка скрипта `claude-update` при совпадении SHA-256.
- **Приёмка:** `CLAUDE_UPDATE_RELEASE_REPO=fork/repo ./install.sh` идёт в загрузку; `size_download == 0` на `/releases/latest`; `ShimTests` покрывают валидный/битый/отсутствующий `SHA256SUMS`, редиректы и `uninstall.sh`; no-op `self-update` делает 1 запрос.
- **Текущая запись:** `OPEN (учтено)` (вопрос сохранения/удаления `uninstall.sh` для публикации в `AUD-020` требует решения владельца) | решение намечено | проверка: `HEAD` vs `GET` замерен | шаг: после `AUD-001` | попыток: 0.

### AUD-016 — Проверка `VERSION` по новейшей секции `CHANGELOG.md` и добавление Python 3.15 в CI/Release
- **Трекер:** [#22](https://github.com/snaplyze/claude-desktop-fedora/issues/22) | **Тип:** сборка и доставка / тесты | **Приоритет:** `P2` | **Трудоёмкость:** `S` | **Зависимости:** нет
- **Результат и границы:** `test_version_matches_changelog` и `release.yml` сверяют `VERSION` строго с первой датированной секцией `CHANGELOG.md`; CI и Release включают Python `3.15`. Границы: `tests/test_workflows_and_shims.py:107-111`, `.github/workflows/{ci,release}.yml`, `README.md`, `README.ru.md`; изменение ruleset `Protect main` — только по поручению владельца.
- **Доказательство и решение:** `test_workflows_and_shims.py:107-111` и `release.yml:73-78` ищут `VERSION` в любом месте `CHANGELOG.md` (пропустит забытый bump с `0.2.0`); матрицы `ci.yml:26,61`, `release.yml:20`, `upstream-smoke-test.yml:37` до `3.14`, хотя `requirements-test.txt` уже имеет 18 хэшей `cp315`. Проверять первое совпадение `^## \[([0-9]+\.[0-9]+\.[0-9]+)\] - ([0-9]{4}-[0-9]{2}-[0-9]{2})$`, добавить `"3.15"` в `ci.yml`/`release.yml` и README, затем по поручению владельца добавить `Tests (Python 3.15)` в `Protect main`. Риски: минимальные (`121/121` зелёные на `3.15.2`).
- **Приёмка:** тест падает на новой секции сверху `CHANGELOG.md` без bump `VERSION`/с битой датой; `Tests (Python 3.15)` и `Verify (Python 3.15)` зелёные в CI.
- **Текущая запись:** `OPEN (учтено)` (подшаг `Protect main` — `BLOCKED`: требуется прямое поручение владельца) | решение намечено | проверка: подтверждено по коду и PyPI-хэшам | шаг: реализация | попыток: 0.

### AUD-017 — Закрыть пробелы покрытия `claude-update`, устранить хрупкости и убрать мёртвый код в `tests/`
- **Трекер:** [#23](https://github.com/snaplyze/claude-desktop-fedora/issues/23) | **Тип:** тесты | **Приоритет:** `P2` | **Трудоёмкость:** `L` (тематические PR) | **Зависимости:** `AUD-001`, `AUD-010`
- **Результат и границы:** тесты изолированы от хоста и `VERSION`, проходят при пакетном запуске, покрывают непокрытые ветки CLI и очищены от мёртвых хелперов. Границы: только `tests/*.py` (`support.py`, `test_core.py`, `test_install_flow.py`, `test_launcher.py`, `test_workflows_and_shims.py`).
- **Доказательство и решение:** хрупкости — `test_launcher.py:92` (битый `from support import cli`), `30,53-54` (утечка `/usr/bin/gsettings`), `support.py:26`+`test_launcher.py:41-43,99` (`$*` вместо границ `$@`), `test_install_flow.py:706` (хардкод `"0.1.0"` — сломается при `0.1.1`), `736-750` (утечки `DoctorTests`), `656,669,688` (глобальный патч `Path.exists`), `support.py:294-319` (зависимость от `/tmp` ≥ 1 GiB); пробелы покрытия — `cmd_cowork` (confirm/non-TTY/sudo/no-kvm/`FileNotFoundError`), `locked()`, `activate()` rollback, `.zst`/`MAX_EXTRACT_BYTES`/`validate_layout`, `_running_entries`, `self-update` (rollback/`same_content`/HTTPS), `cmd_doctor`, `timer status`/сбой, `verify-upstream` без `--download`, `gdbus`-fallback, `deb_arch`, `run_command` (127/124), `uninstall` (TTY/битый манифест); мёртвый код тестов (из прежней `AUD-019`) — `step_uses` (`test_workflows_and_shims.py:34-40`), дубль `77`, `CliTestCase.ctx` (`support.py:329-330`), двойная запись при `tamper_deb` (`support.py:205`). Решение: починить импорт и изоляцию в `test_launcher.py`, проверять границы argv через `printf '[%s]' "$@"`, заменить `"0.1.0"` на `cli.VERSION`, изолировать `DoctorTests`/`CoworkTests` и `check_free_space` в `CliBaseTestCase`, добавить целевые тесты и удалить перечисленный мёртвый код в `tests/`. Риски: минимальные.
- **Приёмка:** `python3 -m unittest tests.test_launcher` проходит; замена `"$@"`→`$@` в `LAUNCHER_TEMPLATE` валит тест; смена `VERSION` не ломает `test_updates_installed_cli`; мёртвый код в `tests/` удалён.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: подтверждено по всем 5 файлам `tests/` | шаг: после `AUD-001`, `AUD-010` | попыток: 0.

### AUD-018 — Убрать остаток шаблона из `bug_report.yml` и синхронизировать зафиксированный дрейф `AGENTS.md`
- **Трекер:** [#24](https://github.com/snaplyze/claude-desktop-fedora/issues/24) | **Тип:** документация / шаблоны / инструкции | **Приоритет:** `P2` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-016`
- **Результат и границы:** из `.github/ISSUE_TEMPLATE/bug_report.yml` удалён `- Install mode: (app, ide, both)`, а `AGENTS.md` (по решению владельца) синхронизирован с кодом и матрицей Python 3.15 из `AUD-016`. *(Подшаг уборки `docs/PROGRESS.md` выполнен промптом «Порядок в плане».)* Границы: `.github/ISSUE_TEMPLATE/bug_report.yml` и (по решению владельца) `AGENTS.md:6,8,10,44,49,51,61-62`.
- **Доказательство и решение:** `.github/ISSUE_TEMPLATE/bug_report.yml:58` → заменить на `Session: (Wayland, X11)` + `claude-update doctor` в `logs`; дрейф `AGENTS.md`: `6,10,51` (обновить `Python 3.10–3.14` → `3.15` после `AUD-016`), `44` (нет fallback `Release`+`Release.gpg`), `49` (не перечислены удаляемые `uninstall` каталоги/юниты/`--self`), `8,61-62` (увязан с `AUD-016`). Риски: нулевые.
- **Приёмка:** `bug_report.yml` не содержит `app, ide, both`; `AGENTS.md` согласован с кодом и матрицей CI.
- **Текущая запись:** `OPEN (учтено)` (подшаг `AGENTS.md` — `BLOCKED`: требуется согласие владельца; подшаг `docs/PROGRESS.md` выполнен) | решение намечено | проверка: подтверждено по файлам | шаг: после `AUD-016` | попыток: 0.

---

## Этап 3 (P3): чистка и дедупликация (компактно)

### AUD-019 — Удалить избыточные runtime-проверки и мёртвый код внутри `claude-update`
- **Трекер:** [#25](https://github.com/snaplyze/claude-desktop-fedora/issues/25) | **Тип:** избыточная проверка / мёртвый код | **Приоритет:** `P3` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-003`, `AUD-007`, `AUD-013`
- **Результат и границы:** в `claude-update` удалены 6 дублирующихся runtime-проверок, мелкие недочёты и мёртвый код (0 потребителей). Границы: только `claude-update` и подтверждающие тесты (чистка `tests/` → `AUD-017`, продуктовые микро-оптимизации → `AUD-021`).
- **Доказательство и решение:** избыточные проверки: (a) двойной `has_notification_daemon()` в `notify_update:1122→notify:1112` (`_send_notify`); (b) дубли `returncode==127` для `gpg` (`568-571,509-512` → `_run_gpg`); (c) `state_dir.mkdir` (`1364`) перед `write_file_atomic` (`246`); (d) двойной `installed_version` (`1588-1589`) и `exists()` перед `is_file()` (`1593-1597`) в `cmd_doctor`; (e) двойное чтение `manifest.json` (`1163,1193`) и двойной скан `/proc` (`1201,1211`, замер `1.385 ms`/скан) в `cmd_install`; (f) двойной `target.parent.resolve()` (`736`). Прочее: `subprocess.run(["id", "-nG"])` (`1643` → `run_command` или `os.getgroups()`/`grp`), `FileNotFoundError` на `sudo` (`1566`), `compare_versions == 0` (`1169`), уборка `.current.new` (`260-265`). Мёртвый код: параметр `env` (`run_command:222`), `human_size:273`, `main:1802`. Риски: сохранить точки мокирования `running_version_dirs`/`running_pids`.
- **Приёмка:** тесты подтверждают 1 вызов `busctl` в fallback `notify_update`, 1 скан `/proc` в `cmd_install` и `UpdateError` при отсутствии `sudo` в `cmd_cowork`.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: AST/grep и замеры выполнены | шаг: после `AUD-003`, `AUD-007`, `AUD-013` | попыток: 0.

### AUD-020 — Дедупликация `release.yml`, публикация `uninstall.sh`/notes из `CHANGELOG.md`, `+x` на `claude-update` и `upstream-smoke-test.yml`
- **Трекер:** [#26](https://github.com/snaplyze/claude-desktop-fedora/issues/26) | **Тип:** сборка и доставка / CI | **Приоритет:** `P3` | **Трудоёмкость:** `M` | **Зависимости:** `AUD-008`, `AUD-015`, `AUD-016`
- **Результат и границы:** единый staging в `release.yml` с `--notes-file` из `CHANGELOG.md` (и `uninstall.sh` в staging/`SHA256SUMS` при решении владельца), `100755` у `claude-update`, изолированные `XDG_*` и безопасный summary в `upstream-smoke-test.yml`. Границы: `.github/workflows/{release,upstream-smoke-test}.yml`, `docs/RELEASING.md`, git-режим `claude-update`, `tests/test_workflows_and_shims.py` (правки `release.yml` для `uninstall.sh`/notes перенесены из прежней `AUD-015`).
- **Доказательство и решение:** `release.yml:11-93,110-133` (5× `ruff`/`fetch-depth: 0`/staging, `--generate-notes`, 404 на `releases/latest/download/uninstall.sh` в `v0.1.0`); `git ls-files -s claude-update` → `100644`; `upstream-smoke-test.yml:24,45-46,64-66` (только `x86_64`, нет `unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_STATE_HOME`, 4-тильдовый забор `~~~~`). Разделить `release.yml` на `validate` (tag/ancestry/`VERSION`/`CHANGELOG`, `make lint`, staging + `SHA256SUMS`, вкл. `uninstall.sh` по решению владельца, + SHA-пиненный `upload-artifact`) + `test` + `publish` (`download-artifact` + `sha256sum -c --strict` + `--notes-file`); `chmod +x claude-update`; в `upstream-smoke-test.yml` добавить `unset XDG_DATA_HOME XDG_CONFIG_HOME XDG_STATE_HOME`, безопасный summary и оценить `arm64`. Риски: добавление `actions/{upload,download}-artifact` (SHA-пин + Dependabot).
- **Приёмка:** `git ls-files -s claude-update` → `100755`; единственная точка staging в `release.yml`; тело релиза строится из секции `CHANGELOG.md`.
- **Текущая запись:** `OPEN (учтено)` (подшаг публикации/удаления `uninstall.sh` — `BLOCKED`: требуется решение владельца) | решение намечено | проверка: подтверждено по workflows и `git ls-files -s` | шаг: после `AUD-008`, `AUD-015`, `AUD-016` | попыток: 0.

### AUD-021 — Продуктовые микро-оптимизации лаунчера (`gsettings | grep` → `case`) и кэшей рабочего стола (`refresh_desktop_caches`)
- **Трекер:** [#27](https://github.com/snaplyze/claude-desktop-fedora/issues/27) | **Тип:** производительность (продукт) | **Приоритет:** `P3` | **Трудоёмкость:** `S` | **Зависимости:** `AUD-006`, `AUD-013`
- **Результат и границы:** лаунчер `claude-desktop` не спаунит `grep`; `update` не перезаписывает неизменённые файлы интеграции и не перестраивает неизменённые кэши. *(Выделено из прежней `AUD-019` по шагу 3, чтобы не смешивать с чисткой проверок/мёртвого кода.)* Границы: `claude-update:895-916,942-988` и `LauncherTests`/`InstallTests`; `manifest.json` сохраняет полный список файлов интеграции.
- **Доказательство и решение:** `claude-update:903-906` (`gsettings ... | grep -q dark` → POSIX `case "$(gsettings ...)" in *dark*)`), `942-988` (безусловная перезапись файлов и `gtk-update-icon-cache -f -t` → сравнивать содержимое и обновлять только затронутые категории, при отсутствии кэш-файла — обновлять всегда). Риски: не пропустить обновление кэша при свежей установке.
- **Производительность (шаг 4):** путь — каждый запуск `claude-desktop`/`claude://` и каждый `claude-update update` (0–500+ иконок); инварианты — идентичная детекция тёмной темы (вкл. отсутствие `XDG_CURRENT_DESKTOP` в `test_launcher.py:45-47`), полный `manifest.json`, обязательное обновление кэшей на fresh install/при изменении; базовый замер — лаунчер `7.11 ms` vs `2.46 ms` (`NO_DARK_FIX=1`, 50 прогонов), `refresh_desktop_caches` `14.7 ms` (0 иконок) / `8.7 ms` (500 иконок); цель — цель не задана: нужно решение владельца; сравнение — `strace -f -e execve` + медиана 50 запусков лаунчера и счётчик кэш-утилит на no-change `update` (3 → 0); удаляется — конвейер `| grep -q dark` и безусловная перезапись/перестройка неизменённых кэшей.
- **Приёмка:** минус 1 `execve` в лаунчере; 0 запусков кэш-утилит при no-change `update` (3 на fresh install); все 10 `LauncherTests` и `InstallTests` зелёные.
- **Текущая запись:** `OPEN (учтено)` | решение намечено | проверка: базовые замеры сняты | шаг: после `AUD-006`, `AUD-013` | попыток: 0.

---

## Гипотезы (`Аудит 2026-12-05`, в трекер не переносятся до подтверждения)

- **HYP-001 (`Сборка и доставка`):** Работоспособность `.github/workflows/upstream-smoke-test.yml` на реальном `ubuntu-latest` не подтверждена (0 прогонов). *Проверка:* ручной `workflow_dispatch` (`index_only: false`) при разрешении владельца.
- **HYP-002 (`Сборка и доставка`):** Первый реальный Dependabot PR на хэшированный `requirements-{lint,test}.txt` не наблюдался (`No update needed`); комментарий версии в строке 1 может устареть. *Проверка:* первый реальный PR от Dependabot в CI с `--require-hashes`.
- **HYP-003 (`Данные`):** Частота расхождения `HOME` vs `/var/home` «из коробки» на живой Fedora Atomic (механизм бага закрывается в `AUD-002`) и необходимость `os.fsync` в `write_file_atomic` на btrfs при потере питания. *Проверка:* `echo "$HOME"; readlink -f "$HOME"` на живой Silverblue/Kinoite и оценка durability-требований.
- **HYP-004 (`Безопасность`):** Поля `Suite: stable` / `Codename: stable` / `Origin: Anthropic` в `Release` (`docs/UPSTREAM-NOTES.md:72-81`) сейчас не проверяются в `parse_release`. *Проверка:* подтвердить стабильность через `upstream-smoke-test.yml` до добавления проверки.
- **Опровергнутые гипотезы производительности (`4e12b46`):** `lzma(preset=6)` в `build_deb` (`0.135 s` / `0.3%`), `gpg --list-keys` в `resolve_latest` (`2.2 ms`/вызов / `0.4%`), верхнеуровневые импорты `urllib.request`/`tarfile`/`lzma` (`~2.2 ms` из `64.0 ms`).
