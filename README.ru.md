# Claude Desktop для Fedora

[English version](README.md)

Установщик и обновлятор **официального** Claude Desktop от Anthropic для Fedora,
включая Atomic-редакции (Silverblue, Kinoite, Bazzite). Всё устанавливается в ваш
домашний каталог: без `root`, без наслоения `rpm-ostree` и без пересборки пакетов.

> Неофициальный проект. Не связан с Anthropic и не одобрен ею. См. [NOTICE.md](NOTICE.md).

## Установка

```bash
curl -fsSL https://github.com/snaplyze/claude-desktop-fedora/releases/latest/download/install.sh | bash
```

`install.sh` скачивает `claude-update` из последнего релиза, сверяет его с
`SHA256SUMS`, кладёт в `~/.local/bin` и запускает `claude-update install`.
Хотите сначала прочитать код? Клонируйте репозиторий и выполните `./install.sh`.

Требуются `python3`, `gpg` (пакет `gnupg2`), `curl` и `sha256sum` — в Fedora они
уже установлены по умолчанию.

Убедитесь, что `~/.local/bin` есть в `PATH`, затем запустите Claude из меню
приложений или командой `claude-desktop`.

## Как это работает

1. Скачивает ключ подписи Anthropic и проверяет, что его отпечаток совпадает с
   закреплённым в `claude-update`.
2. Проверяет, что `InRelease` (или `Release` + `Release.gpg`) подписан именно этим
   ключом и не просрочен (`Valid-Until`).
3. Сверяет индекс `Packages` и сам `.deb` с подписанными контрольными суммами SHA-256.
4. Распаковывает пакет напрямую (без `dpkg`) в
   `~/.local/share/claude-desktop-fedora/versions/<version>` и атомарно переключает
   симлинк `current`.
5. Устанавливает лаунчер, `.desktop`-файл, иконки, обработчик `claude://` и
   поисковый провайдер для GNOME.

Никакого перераспространения: ваша машина общается с репозиторием Anthropic напрямую.
Файлы из пакета используются без изменений, кроме переписанных путей в `.desktop` и
D-Bus-сервисе поискового провайдера.

## Команды

| Команда | Назначение |
| --- | --- |
| `claude-update install` | Установить Claude Desktop (`--force`, `--dry-run`, `--no-timer`) |
| `claude-update update` | Установить новую версию, если она доступна |
| `claude-update check [--json]` | Сравнить версии; код выхода `100`, если доступно обновление |
| `claude-update status [--json]` | Установленная версия, пути, запущенные процессы, таймер |
| `claude-update doctor` | Проверить keyring, трей, требования Cowork и подсказать исправления |
| `claude-update timer enable\|disable\|status` | Ежедневная фоновая проверка обновлений |
| `claude-update config --auto-update on\|off` | Устанавливать обновления автоматически вместо уведомлений |
| `claude-update cowork` | Настроить зависимости Cowork (QEMU, OVMF, virtiofsd, группа `kvm`) |
| `claude-update self-update` | Обновить сам `claude-update` из GitHub Releases |
| `claude-update uninstall` | Удалить всё установленное (`--self` удалит и сам CLI) |

## Обновления

Пользовательский systemd-таймер проверяет обновления раз в день. По умолчанию
приходит уведомление с кнопкой **Update** (с откатом на обычное уведомление без
`systemd-run` и тихим пропуском, если демон уведомлений не запущен); команда
`claude-update config --auto-update on` включает автоматическую установку.
Предыдущая версия сохраняется рядом с новой, поэтому запущенный Claude продолжает
работать до перезапуска.

## Fedora Atomic

Самому приложению ничего за пределами домашнего каталога не нужно. Для Cowork
требуется виртуальная машина (QEMU, прошивка UEFI и `virtiofsd`), которую на Atomic
нужно наслоить: `claude-update cowork` на Atomic-системах печатает точные команды
`rpm-ostree` вместо запуска `dnf`.

## Окружения помимо GNOME

Специфичные для GNOME части условны: поисковый провайдер — это пара файлов, которые
другие окружения игнорируют, а флаг отключения запроса глобальных горячих клавиш
добавляется только когда `XDG_CURRENT_DESKTOP` содержит `GNOME`. Подсказку тёмной
темы GTK можно отключить через `CLAUDE_UPDATE_NO_DARK_FIX=1`.

## Удаление

```bash
claude-update uninstall
```

Удаляются только файлы из установочного манифеста внутри `$HOME`. Вход в аккаунт
и чаты в `~/.config/Claude` сохраняются.

## Статус

Версия `0.1.0`. Цепочка подписей, безопасная распаковка и сценарии
установки/обновления/удаления покрыты тестами на мок-репозитории с одноразовым
GPG-ключом и проверены на реальном репозитории Anthropic и Fedora 45. Еженедельный
workflow запускает `claude-update verify-upstream --download` против реального
репозитория Anthropic, чтобы заранее ловить изменения формата.

Claude Desktop для Linux — бета-версия Anthropic. Если раскладка пакета изменится,
`claude-update` откажется от установки вместо догадок.

## Разработка

```bash
python3 -m pip install -r requirements-dev.txt
make check
```

Подробнее см. [CONTRIBUTING.md](CONTRIBUTING.md) и [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Лицензия

MIT. См. [LICENSE](LICENSE) и [NOTICE.md](NOTICE.md).
