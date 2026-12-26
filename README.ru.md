<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/banner-light.svg">
  <img alt="Claude Desktop for Fedora — пользовательский установщик и обновлятор с криптографической проверкой" src="docs/assets/banner-dark.svg" width="100%">
</picture>

<br>

[English](README.md) · **Русский**

**Пользовательский установщик и обновлятор официального Claude Desktop от Anthropic для Fedora (`x86_64` и `aarch64`)**
*Закреплённый ключ OpenPGP · Атомарные обновления через симлинк · Нативный Wayland и интеграция с GNOME · Без root*

[![Последний релиз](https://img.shields.io/github/v/release/snaplyze/claude-desktop-fedora?style=flat-square&label=release&color=D97757&logo=claude&logoColor=white)](https://github.com/snaplyze/claude-desktop-fedora/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/snaplyze/claude-desktop-fedora/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/snaplyze/claude-desktop-fedora/actions/workflows/ci.yml)
[![CodeQL](https://img.shields.io/github/actions/workflow/status/snaplyze/claude-desktop-fedora/codeql.yml?branch=main&style=flat-square&label=CodeQL)](https://github.com/snaplyze/claude-desktop-fedora/actions/workflows/codeql.yml)
[![Fedora Workstation & Atomic](https://img.shields.io/badge/Fedora-Workstation%20%26%20Atomic-3C6EB4?style=flat-square&logo=fedora&logoColor=white)](#fedora-atomic-и-cowork)
[![Pinned OpenPGP](https://img.shields.io/badge/verified-Pinned%20OpenPGP-2EA043?style=flat-square)](#безопасность-и-цепочка-доверия)
[![Python 3.10–3.15 stdlib](https://img.shields.io/badge/Python-3.10%E2%80%933.15%20stdlib-3776AB?style=flat-square&logo=python&logoColor=white)](#разработка-и-проверки)
[![MIT License](https://img.shields.io/badge/license-MIT-6E7681?style=flat-square)](LICENSE)

[Сайт](https://snaplyze.github.io/claude-desktop-fedora/) · [Быстрый старт](#быстрый-старт) · [Возможности](#возможности) · [Безопасность](#безопасность-и-цепочка-доверия) · [Справочник CLI](#справочник-cli) · [Обновления](#автоматические-обновления) · [Fedora Atomic и Cowork](#fedora-atomic-и-cowork) · [Рабочий стол](#интеграция-с-рабочим-столом) · [Удаление](#удаление)

</div>

---

> [!NOTE]
> **Неофициальный проект сообщества.** Не связан с Anthropic и не одобрен ею.
> Никакого перераспространения: ваша машина скачивает пакет напрямую с `downloads.claude.ai` и локально проверяет подпись Anthropic. См. [NOTICE.md](NOTICE.md).

## Быстрый старт

Установите Claude Desktop прямо в `~/.local` (без `sudo` и без наслоения `rpm-ostree`):

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash
```

`install.sh` скачивает `claude-update` и `SHA256SUMS` из последнего GitHub Release по HTTPS, сверяет SHA-256, устанавливает CLI в `~/.local/bin` и запускает `claude-update install`.

Требуются `python3` (3.10+), `gpg` (`gnupg2`), `curl` и `sha256sum` — в Fedora они уже предустановлены. Убедитесь, что `~/.local/bin` есть в `PATH`, затем откройте **Claude** из меню приложений или выполните `claude-desktop`.

<details>
<summary>Альтернатива: предварительная проверка через <code>--dry-run</code> или установка из локального клона</summary>

Посмотреть, какая версия будет проверена и установлена, ничего не меняя на диске:

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash -s -- --dry-run
```

Хотите сначала изучить код? Клонируйте репозиторий и запустите локальный скрипт (в доверенном пользовательском клоне используется локальный `claude-update`):

```bash
git clone https://github.com/snaplyze/claude-desktop-fedora.git
cd claude-desktop-fedora
./install.sh
```

`install.sh` пробрасывает флаги в `claude-update install`: `--dry-run`, `--force`, `--no-timer`, `-y` / `--yes`.

</details>

---

## Возможности

| Направление | Что реализовано |
| --- | --- |
| **Без root и нативно для Atomic** | Всё хранится внутри `~/.local` и `~/.config`. Работает одинаково на Fedora Workstation, Silverblue, Kinoite и Bazzite — без `sudo` и без наслоения `rpm-ostree`. |
| **Сквозная криптографическая проверка** | Подлинность опирается на отпечаток RSA-4096 ключа Anthropic, закреплённый в коде (а не на TLS или URL): проверяются `key.asc`, `InRelease` / `Release` + `Release.gpg`, `Valid-Until`, `Packages`, а также размер и SHA-256 `.deb`. |
| **Защищённая распаковка на stdlib** | Читает `ar`-архив `.deb` и сжатый data-tar средствами стандартной библиотеки Python (без `dpkg`), извлекает только 3 нужных поддерева, отвергает `..`, хардлинки, устройства и выходящие наружу симлинки, снимает setuid/setgid и ограничивает суммарный размер. |
| **Безопасные живые обновления** | Подготавливает версию на той же файловой системе, атомарно переключает симлинк `current` и сохраняет предыдущую/запущенную версию, чтобы открытый Claude продолжал работать до перезапуска. |
| **Интерактивные автообновления** | Ежедневный пользовательский `systemd`-таймер показывает уведомление с кнопкой **Update** или незаметно обновляет клиент при включённом `auto_update`. |
| **Готовность к десктопу и Cowork** | Нативный Wayland, песочница Electron без SUID, иконки, схема `claude://`, поисковый провайдер GNOME Shell, автоподсказка тёмной темы GTK, чистый `xdg-open` shim, диагностика `doctor`, JSON-вывод и мастер настройки Cowork VM. |

---

## Безопасность и цепочка доверия

При каждой установке и обновлении цепочка подлинности полностью проверяется до каких-либо изменений активной версии:

```mermaid
flowchart LR
  Repo["downloads.claude.ai"] -->|"только HTTPS"| Key["key.asc"]
  Key -->|"закреплённый RSA-4096 FPR"| Sig["InRelease / Release.gpg"]
  Sig -->|"GOODSIG + VALIDSIG + Valid-Until"| Pkg["Packages"]
  Pkg -->|"подписанный SHA-256"| Deb["claude-desktop .deb"]
  Deb -->|"размер + SHA-256 + без даунгрейда"| Unpack["Защищённая распаковка"]
  Unpack -->|"атомарный симлинк"| Current["~/.local/.../current"]
```

- **Закреплённый первичный ключ:** `31DD DE24 DDFA B679 F42D  7BD2 BAA9 29FF 1A7E CACE` (`Anthropic Claude Code Release Signing <security@anthropic.com>`). Переопределить его флагами или переменными окружения невозможно.
- **Строгий транспорт и защита от повтора:** только HTTPS (редиректы на не-HTTPS отклоняются), проверка срока действия `Valid-Until` и запрет отката версии без `--force`.
- **Файлы пакета без модификаций:** в `.desktop`-файле `Exec=` (и `TryExec=`, если есть) переписываются на лаунчер `~/.local/bin/claude-desktop`, а путь `Exec=` в D-Bus-сервисе поискового провайдера GNOME — на `~/.local/share/claude-desktop-fedora/current`.
- **Проверенные самообновления:** `install.sh` и `claude-update self-update` сверяют `SHA256SUMS` из GitHub Releases по HTTPS перед установкой или заменой CLI.

<details>
<summary>Ручная проверка репозитория Anthropic и раскладка файлов</summary>

Проверить живой подписанный индекс Anthropic и структуру `.deb` без установки на систему:

```bash
claude-update verify-upstream --download
```

Все файлы установки находятся в домашнем каталоге; файлы интеграции рабочего стола и лаунчер фиксируются в `manifest.json`:

| Путь | Назначение |
| --- | --- |
| `~/.local/share/claude-desktop-fedora/versions/<ver>/` | Распакованные версии Claude Desktop |
| `~/.local/share/claude-desktop-fedora/current` | Относительный симлинк на активную версию |
| `~/.local/share/claude-desktop-fedora/manifest.json` | Установленная версия и список файлов интеграции |
| `~/.local/share/claude-desktop-fedora/shims/xdg-open` | Открыватель ссылок, очищающий `CHROME_DESKTOP` |
| `~/.local/bin/claude-desktop`, `~/.local/bin/claude-update` | Лаунчер приложения и CLI |
| `~/.local/share/applications/com.anthropic.Claude.desktop` | Ярлык приложения и обработчик `claude://` |
| `~/.local/share/icons/hicolor/`, `mime/packages/`, `gnome-shell/search-providers/`, `dbus-1/services/` | Иконки, MIME-типы и поисковый провайдер GNOME |
| `~/.config/claude-update/config.json` | Настройки пользователя (`auto_update`, `timer`) |
| `~/.config/systemd/user/claude-update.{service,timer}` | Ежедневная фоновая проверка обновлений |
| `~/.local/state/claude-update/` | Lock-файл и последняя версия из уведомления |

Подробная модель угроз и устройство внутренних модулей описаны в [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

</details>

---

## Справочник CLI

| Команда | Описание |
| --- | --- |
| `claude-update install` | Установить Claude Desktop (`--force`, `--dry-run`, `--no-timer`, `-y`) |
| `claude-update update` | Обновить до новой версии (`--force`, `--dry-run`) |
| `claude-update check [--json]` | Сравнить версии; код выхода `100`, если доступно обновление |
| `claude-update status [--json]` | Версия CLI, путь к приложению, активные PID, статус таймера и конфига |
| `claude-update doctor` | Проверить `PATH`, keyring, трей, требования Cowork и подсказать исправления |
| `claude-update timer [enable\|disable\|status]` | Управление ежедневным пользовательским таймером systemd |
| `claude-update config [--auto-update on\|off]` | Просмотр настроек или включение/отключение автоматической установки обновлений |
| `claude-update cowork [--dry-run] [-y]` | Настройка зависимостей Cowork VM (`qemu-system-x86-core`, `edk2-ovmf`, `virtiofsd`, доступ к `/dev/kvm`) |
| `claude-update self-update` | Обновить сам `claude-update` из GitHub Releases (с проверкой `SHA256SUMS`) |
| `claude-update verify-upstream [--download]` | Проверить подписанный индекс Anthropic (и раскладку `.deb` с `--download`) |
| `claude-update uninstall` | Удалить установленные файлы (`--self` / `--purge` удалит и `claude-update`; `--dry-run`, `-y`) |

<details>
<summary>Коды возврата, формат JSON и переменные окружения</summary>

**Коды возврата:** `0` успех · `1` ошибка · `75` временная сетевая ошибка · `100` доступно обновление (`check`).

**Примеры JSON-вывода:**

```json
// claude-update check --json
{
  "installed": "18.35363.2",
  "latest": "18.35363.2",
  "update_available": false,
  "arch": "amd64",
  "size": 195787872
}
```

```json
// claude-update status --json
{
  "cli_version": "0.2.2",
  "installed": "18.35363.2",
  "app_path": "/home/user/.local/share/claude-desktop-fedora/versions/18.35363.2",
  "launcher": "/home/user/.local/bin/claude-desktop",
  "running_pids": [],
  "timer_active": true,
  "auto_update": false,
  "timer_configured": true
}
```

**Переменные окружения:**

| Переменная | Назначение |
| --- | --- |
| `CLAUDE_UPDATE_NO_DARK_FIX=1` | Отключить автоматическую подсказку `GTK_THEME=Adwaita:dark` в лаунчере |
| `CLAUDE_UPDATE_NO_KEYRING_FIX=1` | Отключить автовыбор `--password-store` на нестандартных окружениях и композиторах |
| `CLAUDE_UPDATE_RELEASE_REPO` | Переопределить `owner/repo` для `install.sh`, `uninstall.sh` и `self-update` |
| `CLAUDE_UPDATE_RELEASE_BASE_URL` | Переопределить базовый HTTPS URL для `install.sh`, `uninstall.sh` и `self-update` |

</details>

---

## Автоматические обновления

При установке включается `claude-update.timer` (проверка раз в сутки через `systemd --user`).

- **Режим уведомлений (по умолчанию):** отправляет уведомление с кнопкой **Update** через временный юнит `systemd-run --user`. Нажатие **Update** запускает `claude-update update` в фоне и присылает итоговое уведомление. При отсутствии `systemd-run` откатывается к обычному уведомлению, а без активного демона уведомлений тихо пропускает шаг.
- **Автоматическая установка:** команда `claude-update config --auto-update on` включает фоновую установку новых версий без подтверждения.
- **Обновление без прерывания работы:** предыдущая версия остаётся рядом с новой (а каталоги запущенных версий никогда не удаляются), поэтому открытое окно Claude Desktop стабильно дорабатывает до перезапуска.

---

## Fedora Atomic и Cowork

Самому приложению Claude Desktop на Silverblue, Kinoite и Bazzite **ничего за пределами `$HOME` не нужно**.

Функция **Cowork** запускает локальную виртуальную машину и требует `qemu-system-x86-core`, `edk2-ovmf`, `virtiofsd`, модуль ядра `vhost_vsock` и доступ на чтение/запись к `/dev/kvm` (в Fedora выдаётся udev по умолчанию; иначе — участие в группе `kvm`) (только `x86_64`):

```bash
claude-update cowork --dry-run   # сначала посмотреть команды
claude-update cowork             # пошаговая настройка
```

> [!TIP]
> На системах Fedora Atomic (`/run/ostree-booted`) команда `claude-update cowork` никогда не запускает `dnf` или `sudo` — она автоматически определяет Atomic и печатает точные команды `rpm-ostree install`, `vhost_vsock` и (при необходимости) `usermod` перед перезагрузкой.

---

## Интеграция с рабочим столом

- **Wayland и песочница:** запускается нативно под Wayland с включённой user-namespace песочницей Electron (`chrome-sandbox` распаковывается с правами `0755`, без SUID-бита).
- **Ссылки, иконки и трей:** устанавливаются иконки `hicolor`, обработчик `claude://`, пользовательские MIME-типы (`*.mcpb`, `*.dxt`, `*.skill`), значок системного трея и чистый `xdg-open` shim для корректного открытия внешних ссылок в браузере по умолчанию.
- **GNOME и другие окружения:** части, специфичные для GNOME, не мешают в KDE Plasma, Sway, Hyprland и других композиторах — поисковый провайдер игнорируется вне GNOME, а флаг глобальных горячих клавиш применяется только при наличии `GNOME`, `umbriel` или `Umbriel` в `XDG_CURRENT_DESKTOP`. На композиторах и DE вне встроенного списка Chromium лаунчер определяет активный `org.freedesktop.secrets` или KWallet и передаёт `--password-store`, чтобы `safeStorage` Electron сохранял вход вместо отката в незашифрованный режим (отключается через `CLAUDE_UPDATE_NO_KEYRING_FIX=1`). Автоопределение тёмной темы GTK отключается через `CLAUDE_UPDATE_NO_DARK_FIX=1`.

---

## Удаление

```bash
claude-update uninstall
```

Чтобы удалить также сам `claude-update`:

```bash
claude-update uninstall --self
```

> [!IMPORTANT]
> Удаление затрагивает файлы интеграции и лаунчер из `manifest.json` внутри `$HOME`, собственные каталоги установщика (`~/.local/share/claude-desktop-fedora`, `~/.config/claude-update`, `~/.local/state/claude-update`), юниты таймера `claude-update.{service,timer}` (а с `--self`/`--purge` — также `~/.local/bin/claude-update`) и безопасно прерывается при запущенном Claude Desktop. Вход в аккаунт Anthropic и чаты в `~/.config/Claude` всегда сохраняются.

---

## Разработка и проверки

- **Офлайн-набор тестов:** юнит- и интеграционные тесты на локальном мок-репозитории APT с одноразовой Ed25519-подписью на `127.0.0.1` под Python `3.10`–`3.15` ([ci.yml](.github/workflows/ci.yml)).
- **Статический анализ и линтеры:** `ruff`, `shellcheck`, `bash -n`, а также GitHub CodeQL для Python и GitHub Actions ([codeql.yml](.github/workflows/codeql.yml)).
- **Еженедельный мониторинг upstream:** workflow по расписанию запускает `claude-update verify-upstream --download` против `downloads.claude.ai`, чтобы заранее выявлять изменения формата пакетов ([upstream-smoke-test.yml](.github/workflows/upstream-smoke-test.yml)).
- **Авторелизы по upstream:** релизы собираются и публикуются автоматически при выходе новых проверенных версий upstream (`v<X.Y.Z>`, либо `v<X.Y.Z>.<N>` при изменениях установщика) вместе с `SHA256SUMS` ([release.yml](.github/workflows/release.yml), [Релизы](docs/RELEASING.md)).
- **Трекер:** открытые задачи, планы, аудиты, вехи и гипотезы ведутся в [GitHub Issues](https://github.com/snaplyze/claude-desktop-fedora/issues); локальные файлы планов и аудитов в репозитории не хранятся.

```bash
python3 -m pip install -r requirements-dev.txt
make check
```

> [!NOTE]
> Claude Desktop для Linux — бета-версия Anthropic. Если раскладка пакета изменится, `claude-update` откажется от установки вместо догадок.

**Документация:** [Архитектура](docs/ARCHITECTURE.md) · [Заметки по upstream](docs/UPSTREAM-NOTES.md) · [Changelog](CHANGELOG.md) · [Вклад в проект](CONTRIBUTING.md) · [Политика безопасности](SECURITY.md) · [Релизы](docs/RELEASING.md) · [Issues](https://github.com/snaplyze/claude-desktop-fedora/issues)

---

## Лицензия

Распространяется под лицензией **MIT** — см. [LICENSE](LICENSE) и [NOTICE.md](NOTICE.md).
Claude и Claude Desktop являются проприетарным ПО компании Anthropic.
