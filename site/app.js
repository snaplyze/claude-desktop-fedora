(function () {
  'use strict';

  var STORAGE_THEME = 'cdf-theme';
  var STORAGE_LANG = 'cdf-lang';

  var STRINGS = {
    en: {
      pageTitle: 'Claude Desktop for Fedora — Zero-sudo Verified Installer & Updater',
      pageDesc: "Unofficial user-local installer and updater for Anthropic's official Claude Desktop on Fedora Workstation and Fedora Atomic desktops (x86_64 and aarch64).",
      skip: 'Skip to main content',
      langGroup: 'Language',
      themePrefix: 'Theme: ',
      themeSystem: 'Auto',
      themeLight: 'Light',
      themeDark: 'Dark',
      themeAnnounce: 'Theme set to ',
      langAnnounce: 'Language switched to English',
      heroKicker: 'User-local installer for Fedora Workstation & Atomic',
      heroTitle: 'Claude Desktop for Fedora',
      heroLead: "Unofficial zero-sudo installer and updater for Anthropic's official Claude Desktop. Downloads directly from downloads.claude.ai, verifies the pinned OpenPGP key locally, and lives entirely inside ~/.local and ~/.config.",
      factPlatformsLabel: 'Platforms',
      factVersionsLabel: 'Latest upstream',
      factTrustLabel: 'Verification',
      factTrustValue: 'Pinned RSA-4096 OpenPGP',
      ctaCli: 'CLI reference',
      ctaVerify: 'Trust chain & sums',
      installTabsAria: 'Installation method',
      tabRelease: 'One-line install',
      tabReleaseFull: 'Install from GitHub Releases (Recommended)',
      tabClone: 'Local clone',
      tabCloneFull: 'Alternative: Install from a local clone',
      recommended: 'Recommended',
      flagsLabel: 'bash · preview & verify',
      verifyLabel: 'bash · verification',
      copy: 'Copy',
      copied: 'Copied',
      copyFailed: 'Copy failed — select text manually',
      copiedAnnounce: 'Copied to clipboard',
      releaseNote: "Preview every step with --dry-run, or verify Anthropic's live signed repository without installing anything:",
      cloneNote: 'From a user-owned, non-world-writable clone without symlinks, ./install.sh runs the local claude-update script directly; otherwise it downloads and verifies the latest release asset over HTTPS.',
      featuresTitle: 'Engineered for Fedora Workstation & Atomic',
      featuresDesc: 'A single-file Python 3.10+ standard-library CLI (+ gpg) with thin POSIX shell shims — no third-party runtime dependencies, nothing repackaged or redistributed.',
      feat1Title: 'Zero-root & Fedora Atomic native',
      feat1Desc: 'Installs Claude Desktop, launchers, icons, and state strictly under ~/.local and ~/.config. Works identically on Workstation, Silverblue, Kinoite, and Bazzite without sudo or rpm-ostree layering.',
      feat2Title: 'Atomic symlink upgrades',
      feat2Desc: 'Stages each version beside the active one on the same filesystem, switches the current symlink atomically, and preserves previous and running versions so open windows keep working until restart.',
      feat3Title: 'Pinned OpenPGP & hardened unpacker',
      feat3Desc: "Verifies Anthropic's pinned RSA-4096 fingerprint, Valid-Until, Packages SHA-256, and .deb size + SHA-256. Reads ar and tar streams directly in Python, dropping setuid/setgid and blocking traversal.",
      feat4Title: 'Wayland, keyring & actionable notifications',
      feat4Desc: 'Native Wayland, non-SUID Electron sandbox, claude:// handler, GNOME search provider, dark GTK hint, keyring detection on non-standard compositors, clean xdg-open shim, and daily systemd --user updates.',
      cliTitle: 'CLI reference',
      cliDesc: 'All commands run without root. Only cowork uses sudo on Workstation (after confirmation), and on Fedora Atomic it prints the exact rpm-ostree commands to run.',
      thCommand: 'Command',
      thPurpose: 'Purpose',
      cmdInstall: "Verify Anthropic's signed repository and install Claude Desktop into ~/.local.",
      cmdUpdate: 'Upgrade to the newest verified upstream version without interrupting open sessions.',
      cmdCheck: 'Compare installed vs. upstream version; exits 100 when an update is available.',
      cmdStatus: 'Show CLI version, active path, running PIDs, and timer/config state.',
      cmdDoctor: 'Inspect PATH, gpg, keyring, tray, and Cowork prerequisites and print fixes.',
      cmdTimer: 'Manage the daily systemd --user update check timer.',
      cmdConfig: 'Toggle silent background installation (notify with Update button by default).',
      cmdCowork: 'Guide Cowork VM setup (qemu-system-x86-core, edk2-ovmf, virtiofsd, /dev/kvm).',
      cmdSelfUpdate: 'Update the CLI itself from GitHub Releases (SHA256SUMS verified).',
      cmdVerify: "Verify Anthropic's signed index (and .deb layout with --download).",
      securityTitle: 'Trust chain & release verification',
      securityDesc: "Authenticity rests on Anthropic's RSA-4096 signing key pinned in code — never on TLS or URLs alone. Releases are published automatically and immutably from GitHub Actions.",
      trustChainTitle: 'Verification guarantees',
      trustItem1: '<strong>Pinned Anthropic key:</strong> fingerprint <code>31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE</code> is hardcoded with no env var or CLI override.',
      trustItem2: '<strong>Signed index &amp; freshness:</strong> verifies <code>InRelease</code> (strict direct check for Anthropic\'s v4 <code>sigtype=0x00</code> LF packet on <code>BADSIG</code>, never falling back to <code>Release.gpg</code>; detached fallback only on HTTP 404), <code>GOODSIG</code> + primary <code>VALIDSIG</code>, and <code>Valid-Until</code>.',
      trustItem3: '<strong>Crash-durable writes &amp; bounded unpack:</strong> only three expected subtrees are unpacked, <code>..</code> aborts, setuid/setgid are dropped, total size is capped, and config/manifest writes fsync file and parent directory on <code>btrfs</code>.',
      artifactsTitle: 'Direct release assets',
      artInstall: 'Bootstrap installer shim',
      artUninstall: 'Bootstrap uninstaller shim',
      artCli: 'Single-file Python 3.10+ CLI',
      artSums: 'Release SHA-256 checksums',
      artDocs: 'Full documentation & architecture',
      verifySummary: 'Verify downloaded release assets independently',
      opsTitle: 'Cowork on Atomic & clean removal',
      opsDesc: "Claude Desktop itself needs nothing outside $HOME. Cowork's local VM needs QEMU, OVMF, and virtiofsd (x86_64 only).",
      opsCoworkTitle: 'Layer Cowork packages on Fedora Atomic',
      opsCoworkDesc: 'On Silverblue, Kinoite, and Bazzite, claude-update cowork prints the exact layering commands instead of invoking dnf or sudo:',
      opsRemoveTitle: 'Uninstall cleanly',
      opsRemoveDesc: 'Removes integration files recorded in manifest.json and installer directories inside $HOME. Your Anthropic sign-in and chats in ~/.config/Claude are always preserved.',
      disclaimer: 'Unofficial community project maintained by snaplyze; not affiliated with or endorsed by Anthropic. Repository scripts, tests, docs, and static portal (site/, excluding the embedded official Claude starburst mark) are MIT-licensed; Claude Desktop binaries and the Claude mark remain proprietary software and trademarks of Anthropic.',
      footerRepo: 'Repository',
      footerReleases: 'Releases',
      footerIssues: 'Issues',
      footerLicense: 'License'
    },
    ru: {
      pageTitle: 'Claude Desktop для Fedora — проверенный установщик без sudo',
      pageDesc: 'Неофициальный пользовательский установщик и обновлятор официального Claude Desktop от Anthropic для Fedora Workstation и Fedora Atomic (x86_64 и aarch64).',
      skip: 'Перейти к основному содержимому',
      langGroup: 'Язык',
      themePrefix: 'Тема: ',
      themeSystem: 'Авто',
      themeLight: 'Светлая',
      themeDark: 'Тёмная',
      themeAnnounce: 'Тема переключена: ',
      langAnnounce: 'Язык переключён на русский',
      heroKicker: 'Пользовательский установщик для Fedora Workstation и Atomic',
      heroTitle: 'Claude Desktop для Fedora',
      heroLead: 'Неофициальный установщик и обновлятор без sudo для официального Claude Desktop от Anthropic. Скачивает напрямую с downloads.claude.ai, локально проверяет закреплённый ключ OpenPGP и работает целиком в ~/.local и ~/.config.',
      factPlatformsLabel: 'Платформы',
      factVersionsLabel: 'Актуальный апстрим',
      factTrustLabel: 'Проверка',
      factTrustValue: 'Закреплённый RSA-4096 OpenPGP',
      ctaCli: 'Справочник CLI',
      ctaVerify: 'Цепочка доверия и суммы',
      installTabsAria: 'Способ установки',
      tabRelease: 'Одна команда',
      tabReleaseFull: 'Установка из GitHub Releases (рекомендуется)',
      tabClone: 'Локальная копия',
      tabCloneFull: 'Альтернатива: установка из локальной копии',
      recommended: 'Рекомендуется',
      flagsLabel: 'bash · просмотр и проверка',
      verifyLabel: 'bash · проверка',
      copy: 'Копировать',
      copied: 'Скопировано',
      copyFailed: 'Не удалось скопировать — выделите текст вручную',
      copiedAnnounce: 'Скопировано в буфер обмена',
      releaseNote: 'Посмотрите шаги через --dry-run или проверьте живой подписанный репозиторий Anthropic без установки:',
      cloneNote: 'Из принадлежащего пользователю локального каталога без прав записи для всех и без симлинков ./install.sh запускает локальный claude-update; иначе скачивает и проверяет последний релиз по HTTPS.',
      featuresTitle: 'Сделано для Fedora Workstation и Atomic',
      featuresDesc: 'Однофайловый CLI на стандартной библиотеке Python 3.10+ (+ gpg) и тонкие shell-обёртки — ноль сторонних зависимостей в рантайме и без переупаковки.',
      feat1Title: 'Без root и нативно для Atomic',
      feat1Desc: 'Claude Desktop, лаунчеры, иконки и состояние хранятся только в ~/.local и ~/.config. Одинаково чисто работает на Workstation, Silverblue, Kinoite и Bazzite без sudo и rpm-ostree.',
      feat2Title: 'Атомарное обновление через симлинк',
      feat2Desc: 'Распаковка рядом с активной версией на той же ФС, атомарная подмена симлинка current и сохранение предыдущей/запущенной версии — открытые окна дорабатывают до перезапуска.',
      feat3Title: 'Закреплённый OpenPGP и безопасная распаковка',
      feat3Desc: 'Проверяет закреплённый отпечаток RSA-4096 ключа Anthropic, Valid-Until, SHA-256 Packages и размер + SHA-256 .deb. Читает ar/tar напрямую в Python, снимает setuid/setgid и блокирует traversal.',
      feat4Title: 'Wayland, keyring и уведомления с кнопкой',
      feat4Desc: 'Нативный Wayland, песочница Electron без SUID, обработчик claude://, поиск GNOME, автоподсказка тёмной темы GTK, выбор keyring, чистый xdg-open shim и ежедневный таймер systemd --user.',
      cliTitle: 'Справочник CLI',
      cliDesc: 'Все команды работают без root. Только cowork использует sudo на Workstation (после подтверждения), а на Fedora Atomic просто выводит команды rpm-ostree.',
      thCommand: 'Команда',
      thPurpose: 'Назначение',
      cmdInstall: 'Проверить подписанный репозиторий Anthropic и установить Claude Desktop в ~/.local.',
      cmdUpdate: 'Обновить до новой проверенной версии апстрима без прерывания открытых сессий.',
      cmdCheck: 'Сравнить установленную и апстрим-версии; код 100 при наличии обновления.',
      cmdStatus: 'Показать версию CLI, путь к активной версии, PID и статус таймера/конфига.',
      cmdDoctor: 'Проверить PATH, gpg, keyring, трей, зависимости Cowork и подсказать исправления.',
      cmdTimer: 'Управление ежедневным пользовательским таймером systemd --user.',
      cmdConfig: 'Включить/выключить тихую фоновую установку (по умолчанию — уведомление с кнопкой Update).',
      cmdCowork: 'Настройка зависимостей Cowork VM (qemu-system-x86-core, edk2-ovmf, virtiofsd, /dev/kvm).',
      cmdSelfUpdate: 'Обновить сам CLI из GitHub Releases (с проверкой SHA256SUMS).',
      cmdVerify: 'Проверить подписанный индекс Anthropic (и раскладку .deb с --download).',
      securityTitle: 'Цепочка доверия и проверка релизов',
      securityDesc: 'Подлинность опирается на отпечаток ключа RSA-4096 Anthropic, закреплённый в коде — не только на TLS и URL. Релизы публикуются автоматически и неизменяемо из GitHub Actions.',
      trustChainTitle: 'Гарантии проверки',
      trustItem1: '<strong>Закреплённый ключ Anthropic:</strong> отпечаток <code>31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE</code> зашит в код без переопределения через env или флаги.',
      trustItem2: '<strong>Подписанный индекс и свежесть:</strong> проверяет <code>InRelease</code> (строгая прямая проверка v4-пакета <code>sigtype=0x00</code> LF при <code>BADSIG</code>, без отката на <code>Release.gpg</code>; отсоединённый fallback только на HTTP 404), <code>GOODSIG</code> + первичный <code>VALIDSIG</code> и <code>Valid-Until</code>.',
      trustItem3: '<strong>Устойчивая запись и ограниченная распаковка:</strong> извлекаются только три нужных поддерева, <code>..</code> прерывает установку, setuid/setgid снимаются, размер ограничен, а запись конфига/манифеста делает fsync файла и каталога на <code>btrfs</code>.',
      artifactsTitle: 'Прямые файлы релиза',
      artInstall: 'Bootstrap-обёртка установки',
      artUninstall: 'Bootstrap-обёртка удаления',
      artCli: 'Однофайловый CLI на Python 3.10+',
      artSums: 'Контрольные суммы SHA-256',
      artDocs: 'Полная документация и архитектура',
      verifySummary: 'Независимая проверка скачанных файлов релиза',
      opsTitle: 'Cowork на Atomic и чистое удаление',
      opsDesc: 'Самому Claude Desktop ничего вне $HOME не нужно. Локальной ВМ Cowork нужны QEMU, OVMF и virtiofsd (только x86_64).',
      opsCoworkTitle: 'Наслоение пакетов Cowork на Fedora Atomic',
      opsCoworkDesc: 'На Silverblue, Kinoite и Bazzite команда claude-update cowork выводит точные команды вместо вызова dnf или sudo:',
      opsRemoveTitle: 'Чистое удаление',
      opsRemoveDesc: 'Удаляет файлы интеграции из manifest.json и каталоги установщика внутри $HOME. Вход в аккаунт Anthropic и чаты в ~/.config/Claude всегда сохраняются.',
      disclaimer: 'Неофициальный проект сообщества, поддерживаемый snaplyze; не связан с Anthropic. Скрипты репозитория, тесты, документация и статический портал (site/, кроме встроенного официального знака Claude) распространяются под лицензией MIT; бинарные сборки Claude Desktop и знак Claude остаются проприетарным ПО и товарными знаками Anthropic.',
      footerRepo: 'Репозиторий',
      footerReleases: 'Релизы',
      footerIssues: 'Задачи',
      footerLicense: 'Лицензия'
    }
  };

  var liveStatus = document.getElementById('live-status');
  var announceTimer = null;
  var currentLang = 'en';
  var currentTheme = 'system';

  function announce(msg) {
    if (!liveStatus) return;
    if (announceTimer) {
      window.clearTimeout(announceTimer);
      announceTimer = null;
    }
    if (liveStatus.textContent === msg) {
      liveStatus.textContent = '';
      announceTimer = window.setTimeout(function () {
        announceTimer = null;
        liveStatus.textContent = msg;
      }, 20);
    } else {
      liveStatus.textContent = msg;
    }
  }

  function safeStorageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (_) {
      return null;
    }
  }

  function safeStorageSet(key, val) {
    try {
      if (val === null) localStorage.removeItem(key);
      else localStorage.setItem(key, val);
    } catch (_) {}
  }

  function detectInitialLang() {
    var saved = safeStorageGet(STORAGE_LANG);
    if (saved === 'en' || saved === 'ru') return saved;
    var langs = (navigator.languages && navigator.languages.length)
      ? navigator.languages
      : [navigator.language || 'en'];
    for (var i = 0; i < langs.length; i++) {
      if (typeof langs[i] !== 'string') continue;
      var code = langs[i].toLowerCase();
      if (code === 'ru' || code.indexOf('ru-') === 0 || code.indexOf('ru_') === 0) {
        return 'ru';
      }
      if (code === 'en' || code.indexOf('en-') === 0 || code.indexOf('en_') === 0) {
        return 'en';
      }
    }
    return 'en';
  }

  function applyLang(lang, shouldAnnounce) {
    if (lang !== 'en' && lang !== 'ru') lang = 'en';
    currentLang = lang;
    var dict = STRINGS[lang];
    document.documentElement.lang = lang;
    document.title = dict.pageTitle;
    var descMeta = document.querySelector('meta[name="description"]');
    if (descMeta) descMeta.setAttribute('content', dict.pageDesc);

    var textNodes = document.querySelectorAll('[data-i18n]');
    for (var i = 0; i < textNodes.length; i++) {
      var key = textNodes[i].getAttribute('data-i18n');
      if (Object.prototype.hasOwnProperty.call(dict, key)) {
        textNodes[i].textContent = dict[key];
      }
    }

    var htmlNodes = document.querySelectorAll('[data-i18n-html]');
    for (var j = 0; j < htmlNodes.length; j++) {
      var hkey = htmlNodes[j].getAttribute('data-i18n-html');
      if (Object.prototype.hasOwnProperty.call(dict, hkey)) {
        htmlNodes[j].innerHTML = dict[hkey];
      }
    }

    var ariaNodes = document.querySelectorAll('[data-i18n-aria]');
    for (var k = 0; k < ariaNodes.length; k++) {
      var akey = ariaNodes[k].getAttribute('data-i18n-aria');
      if (Object.prototype.hasOwnProperty.call(dict, akey)) {
        ariaNodes[k].setAttribute('aria-label', dict[akey]);
      }
    }

    var langBtns = document.querySelectorAll('[data-lang]');
    for (var n = 0; n < langBtns.length; n++) {
      langBtns[n].setAttribute('aria-pressed', String(langBtns[n].getAttribute('data-lang') === lang));
    }

    var copiedBtns = document.querySelectorAll('[data-copied="true"]');
    for (var c = 0; c < copiedBtns.length; c++) {
      copiedBtns[c].removeAttribute('data-copied');
    }

    var docsLink = document.getElementById('docs-link');
    var repo = document.body.getAttribute('data-repo');
    if (docsLink && repo) {
      docsLink.href = lang === 'ru'
        ? 'https://github.com/' + repo + '/blob/main/README.ru.md#безопасность-и-цепочка-доверия'
        : 'https://github.com/' + repo + '#security-and-trust-chain';
    }

    updateThemeLabel();
    if (shouldAnnounce) announce(dict.langAnnounce);
  }

  function updateThemeLabel() {
    var label = document.getElementById('theme-label');
    if (!label) return;
    var dict = STRINGS[currentLang];
    if (currentTheme === 'light') label.textContent = dict.themeLight;
    else if (currentTheme === 'dark') label.textContent = dict.themeDark;
    else label.textContent = dict.themeSystem;
  }

  function applyTheme(theme, shouldAnnounce) {
    if (theme !== 'light' && theme !== 'dark') theme = 'system';
    currentTheme = theme;
    if (theme === 'system') {
      document.documentElement.removeAttribute('data-theme');
      safeStorageSet(STORAGE_THEME, null);
    } else {
      document.documentElement.setAttribute('data-theme', theme);
      safeStorageSet(STORAGE_THEME, theme);
    }
    updateThemeLabel();
    if (shouldAnnounce) {
      var dict = STRINGS[currentLang];
      var name = theme === 'light' ? dict.themeLight : theme === 'dark' ? dict.themeDark : dict.themeSystem;
      announce(dict.themeAnnounce + name);
    }
  }

  function initTabs() {
    var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
    if (!tabs.length) return;

    function activateTab(tab, moveFocus) {
      for (var i = 0; i < tabs.length; i++) {
        var t = tabs[i];
        var active = t === tab;
        t.setAttribute('aria-selected', String(active));
        t.setAttribute('tabindex', active ? '0' : '-1');
        var panel = document.getElementById(t.getAttribute('aria-controls'));
        if (panel) {
          panel.hidden = !active;
          panel.classList.toggle('is-active', active);
        }
      }
      if (moveFocus) tab.focus();
    }

    for (var i = 0; i < tabs.length; i++) {
      (function (tab, index) {
        tab.addEventListener('click', function () {
          activateTab(tab, false);
        });
        tab.addEventListener('keydown', function (ev) {
          var next = null;
          if (ev.key === 'ArrowRight') next = tabs[(index + 1) % tabs.length];
          else if (ev.key === 'ArrowLeft') next = tabs[(index - 1 + tabs.length) % tabs.length];
          else if (ev.key === 'Home') next = tabs[0];
          else if (ev.key === 'End') next = tabs[tabs.length - 1];
          if (next) {
            ev.preventDefault();
            activateTab(next, true);
          }
        });
      })(tabs[i], i);
    }

    activateTab(tabs[0], false);
  }

  function copyText(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var prev = document.activeElement;
      var area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      try {
        var ok = document.execCommand('copy');
        document.body.removeChild(area);
        if (prev && typeof prev.focus === 'function') prev.focus();
        if (ok) resolve();
        else reject(new Error('execCommand copy failed'));
      } catch (err) {
        document.body.removeChild(area);
        if (prev && typeof prev.focus === 'function') prev.focus();
        reject(err);
      }
    });
  }

  function initCopyButtons() {
    var btns = document.querySelectorAll('[data-copy-target]');
    for (var i = 0; i < btns.length; i++) {
      (function (btn) {
        var resetTimer = null;
        btn.addEventListener('click', function () {
          var targetId = btn.getAttribute('data-copy-target');
          var el = document.getElementById(targetId);
          if (!el) return;
          var text = (el.textContent || '').trim();
          var labelSpan = btn.querySelector('span');
          var origKey = labelSpan ? labelSpan.getAttribute('data-i18n') : null;
          copyText(text).then(function () {
            var dict = STRINGS[currentLang];
            var copyMsg = dict.copiedAnnounce;
            btn.setAttribute('data-copied', 'true');
            if (labelSpan) labelSpan.textContent = dict.copied;
            announce(copyMsg);
            if (resetTimer) window.clearTimeout(resetTimer);
            resetTimer = window.setTimeout(function () {
              btn.removeAttribute('data-copied');
              if (labelSpan && origKey && STRINGS[currentLang][origKey]) {
                labelSpan.textContent = STRINGS[currentLang][origKey];
              }
              if (liveStatus && liveStatus.textContent === copyMsg) {
                liveStatus.textContent = '';
              }
            }, 2200);
          }).catch(function () {
            announce(STRINGS[currentLang].copyFailed);
          });
        });
      })(btns[i]);
    }
  }

  var savedTheme = safeStorageGet(STORAGE_THEME);
  applyTheme(savedTheme === 'light' || savedTheme === 'dark' ? savedTheme : 'system', false);
  applyLang(detectInitialLang(), false);
  initTabs();
  initCopyButtons();

  var langButtons = document.querySelectorAll('[data-lang]');
  for (var i = 0; i < langButtons.length; i++) {
    langButtons[i].addEventListener('click', function () {
      var nextLang = this.getAttribute('data-lang');
      safeStorageSet(STORAGE_LANG, nextLang);
      applyLang(nextLang, true);
    });
  }

  var themeToggle = document.getElementById('theme-toggle');
  if (themeToggle) {
    themeToggle.addEventListener('click', function () {
      var order = ['system', 'dark', 'light'];
      var next = order[(order.indexOf(currentTheme) + 1) % order.length];
      applyTheme(next, true);
    });
  }
})();
