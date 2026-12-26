# Upstream Notes (Anthropic APT Repository)

Measured on: 2026-12-05 (Fedora 45, `x86_64`, isolated temporary `HOME`).
Everything fetched from `downloads.claude.ai` or unpacked from the `.deb` is
treated strictly as untrusted data.

## a) Signing key (`key.asc`)

Command:

```bash
curl -fsSL --proto '=https' --proto-redir '=https' \
  -o key.asc https://downloads.claude.ai/claude-desktop/key.asc
gpg --show-keys --with-fingerprint key.asc
gpg --show-keys --with-colons --with-fingerprint key.asc
```

Observed output (`key.asc`: 1,688 bytes, HTTP 200):

```text
pub   rsa4096 2026-03-30 [SCE]
      31DD DE24 DDFA B679 F42D  7BD2 BAA9 29FF 1A7E CACE
uid                      Anthropic Claude Code Release Signing <security@anthropic.com>
```

```text
pub:-:4096:1:BAA929FF1A7ECACE:1774907248:::-:::escESC::::::23::0:
fpr:::::::::31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE:
```

Findings:

- Fingerprint `31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE` **matches** `KEY_FINGERPRINT`
  pinned in `claude-update`.
- Single primary RSA-4096 key, created `2026-03-30`, capabilities `[SCE]`, no
  subkeys, no expiration date.
- The signed `.deb`'s `DEBIAN/postinst` embeds the identical ASCII-armored key
  block (`31DD DE24 DDFA B679 F42D 7BD2 BAA9 29FF 1A7E CACE`).

## b) Signed index (`InRelease` vs `Release` + `Release.gpg`)

Commands:

```bash
curl -sS -o /dev/null -w '%{http_code}\n' -I \
  https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/InRelease
curl -sS -o /dev/null -w '%{http_code}\n' -I \
  https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/Release
curl -sS -o /dev/null -w '%{http_code}\n' -I \
  https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/Release.gpg
gpg --homedir "$GNUPG" --batch --no-tty --status-fd 1 --verify Release.gpg Release
```

Observed output:

- `dists/stable/InRelease`: **HTTP 404** (discrepancy with initial `claude-update`,
  which only fetched `InRelease` and exited with code `75`).
- `dists/stable/Release`: **HTTP 200**.
- `dists/stable/Release.gpg`: **HTTP 200** (detached ASCII-armored PGP signature).
- `gpg --verify --status-fd 1 Release.gpg Release` exited `0`:

```text
[GNUPG:] GOODSIG BAA929FF1A7ECACE Anthropic Claude Code Release Signing <security@anthropic.com>
[GNUPG:] VALIDSIG 31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE 2026-12-04 1796426934 0 4 0 1 10 00 31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE
```

- Signed directly by the primary key (no subkeys); primary fingerprint in field
  10 of `VALIDSIG` equals `KEY_FINGERPRINT` and signing key matches `GOODSIG`.
- `Release` headers and `SHA256:` section:

```text
Acquire-By-Hash: yes
Architectures: amd64 arm64
Codename: stable
Components: main
Date: Fri, 04 Dec 2026 23:12:02 +0000
Valid-Until: Sun, 03 Jan 2027 23:12:02 UTC
Description: Anthropic Claude Desktop (stable) package repository
Label: Anthropic
Origin: Anthropic
Suite: stable
SHA256:
 8fb9eccd8ddb58845e987881e68bad9d1d9dd54f29f0c7e0fe766a79b7ac8208            81528 main/binary-amd64/Packages
 2240c1426c7794b77fdda7d506b9077407c38ab030a2f3f554e2cee7a29c5bfc             9121 main/binary-amd64/Packages.gz
 94e323f658a6032f5f3261dc0582b801ba952a91d939bb62d86bf83e26854b00            82428 main/binary-arm64/Packages
 3066ba5b9d3c4847e1163ef84b4e85b0a2e447573d4b234141e5c679bd3f7df0             9160 main/binary-arm64/Packages.gz
```

Resolution:

- Updated `claude-update` to try `dists/stable/InRelease` first and fall back to
  `dists/stable/Release` + `dists/stable/Release.gpg` **only on HTTP 404** (never
  on signature failure or other HTTP/network errors), enforcing the identical
  `GOODSIG` + pinned-primary `VALIDSIG` + `Valid-Until` checks via
  `gpg --verify -- Release.gpg Release`.
- Note: `DEBIAN/postinst` comments mention `InRelease`, so supporting both
  `InRelease` and detached `Release` + `Release.gpg` keeps compatibility if
  Anthropic publishes `InRelease` in the future.

## c) `Packages` index

Command:

```bash
curl -fsSL https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/main/binary-amd64/Packages
curl -fsSL https://downloads.claude.ai/claude-desktop/apt/stable/dists/stable/main/binary-arm64/Packages
```

Observed facts:

- Architectures published: `amd64`, `arm64`.
- `main/binary-amd64/Packages`: 81,528 bytes, SHA-256
  `8fb9eccd8ddb58845e987881e68bad9d1d9dd54f29f0c7e0fe766a79b7ac8208` (matches `Release`).
- `main/binary-arm64/Packages`: 82,428 bytes, SHA-256
  `94e323f658a6032f5f3261dc0582b801ba952a91d939bb62d86bf83e26854b00` (matches `Release`).
- Both indices contain 75 `Package: claude-desktop` stanzas spanning versions
  `1.17180.0` through `18.35363.2`; **0 entries** fail `VERSION_RE`,
  `FILENAME_RE`, `SHA256_RE`, or integer `Size`.
- Latest `amd64` stanza:

```text
Package: claude-desktop
Version: 18.35363.2
Architecture: amd64
Filename: pool/main/c/claude-desktop/claude-desktop_18.35363.2_amd64.deb
Size: 195787872
SHA256: 524f1235f3d5b49bcd7351569def75c5744155d81db4f1c2d05c42e94f40ea40
```

## d) `.deb` archive layout (`claude-desktop_18.35363.2_amd64.deb`)

Commands:

```bash
ar tv pkg.deb
xz -dc data.tar.xz | tar -tvf -
```

Observed output:

```text
rw-r--r-- 0/0      4 Dec  4 04:54 2026 debian-binary
rw-r--r-- 0/0   9620 Dec  4 04:54 2026 control.tar.xz
rw-r--r-- 0/0 195778060 Dec  4 04:54 2026 data.tar.xz
```

- Downloaded `.deb`: 195,787,872 bytes, SHA-256
  `524f1235f3d5b49bcd7351569def75c5744155d81db4f1c2d05c42e94f40ea40` (matches `Packages`).
- Data archive compression: `data.tar.xz` (144 tar entries; 701,947,607 bytes / 669.4 MiB unpacked;
  wanted paths: 701,872,983 bytes / 669.4 MiB).
- Main binary: `usr/lib/claude-desktop/claude-desktop` (`0o755`, 235,445,576 bytes).
- `chrome-sandbox`: `usr/lib/claude-desktop/chrome-sandbox` (`0o4755` setuid root, 15,216 bytes).
  `claude-update` intentionally drops the setuid bit to `0o755` during extraction.
- Bundled helpers under `usr/lib/claude-desktop/resources/`:
  - `linux-mime/com.anthropic.Claude.xml` (`0o644`, 608 bytes; registers `*.mcpb`, `*.dxt`, `*.skill`).
  - `gnome-search-provider/com.anthropic.Claude.search-provider.ini` (`0o644`, 165 bytes),
    `com.anthropic.Claude.SearchProvider.service` (`0o644`, 152 bytes,
    `Exec=/usr/bin/gjs -m /usr/lib/claude-desktop/resources/gnome-search-provider/searchProvider.js`),
    and `searchProvider.js` (`0o644`, 6,039 bytes).
  - `cowork-linux-helper`, `virtiofsd`, `smol-bin.x64.img`, `chrome-native-host`, `claude-ssh-askpass`,
    `TrayIconLinux.png`, `TrayIconLinux-Dark.png`, `app.asar`, `ion-dist.asar`.
- Desktop entry: `usr/share/applications/com.anthropic.Claude.desktop` (`0o644`, 888 bytes):
  - `Exec=claude-desktop %U`, `Icon=claude-desktop`, `StartupWMClass=com.anthropic.Claude`,
    `SingleMainWindow=true`, `MimeType=x-scheme-handler/claude;application/vnd.anthropic.mcpb;application/vnd.anthropic.skill;`,
    `Actions=NewChat;NewCode;` with two `[Desktop Action ...]` `Exec=claude-desktop "claude://..."` lines
    (all three `Exec=` lines are rewritten cleanly by `rewrite_desktop`).
- Icons under `usr/share/icons/hicolor/`: `16x16`, `32x32`, `48x48`, `128x128`, `256x256`
  `apps/claude-desktop.png` (plus `usr/share/pixmaps/claude-desktop.png`, ignored).
- Symlinks in the entire `.deb`: only `usr/bin/claude-desktop -> ../lib/claude-desktop/claude-desktop`,
  which is outside `EXTRACT_PREFIXES`; **0 symlinks** are skipped inside extracted subtrees.
- `DEBIAN/control` notes: `Recommends` includes `qemu-system-x86, ovmf, virtiofsd`,
  `libayatana-appindicator3-1 | libappindicator3-1`, `bubblewrap, socat, openssh-client`.

## End-to-end verification command

Command (isolated `HOME`, nothing touched in real `$HOME`):

```bash
HOME="$(mktemp -d)" python3 -u claude-update verify-upstream --download
```

Output (exit code `0`):

```text
signed index ok: claude-desktop 18.35363.2 (186.7 MiB)
==> downloading claude-desktop 18.35363.2 (186.7 MiB)
==> unpacking
package layout ok
  icons: present
  mime type: present
  GNOME search provider: present
```

## e) Electron `safeStorage` / Linux keyring behavior (`claude-desktop 18.35363.2`)

Measured on: 2026-12-06 (Fedora 45, `x86_64`, `XDG_CURRENT_DESKTOP=umbriel`,
`gnome-keyring-51.1-1.fc45`, `libsecret-0.21.8.2-2.fc45`, unlocked default
collection at `/org/freedesktop/secrets/aliases/default`).

Observed facts:

- The bundled Electron binary (`usr/lib/claude-desktop/claude-desktop`) links
  `libsecret-1.so.0` dynamically and compiles Chromium's `os_crypt` backend
  selector (`components/os_crypt/sync/key_storage_util_linux.cc`), accepting
  `--password-store=gnome-libsecret`, `kwallet`, `kwallet5`, `kwallet6`, and
  `basic`.
- On desktops outside Chromium's built-in `XDG_CURRENT_DESKTOP` allowlist
  (`GNOME`, `KDE`, `XFCE`, `X-Cinnamon`, `Unity`, `Pantheon`, `Deepin`, `UKUI`,
  `COSMIC`), `os_crypt` does not probe `org.freedesktop.secrets` and falls back
  to `basic_text` even when `gnome-keyring-daemon` is running and unlocked.
- In `~/.config/Claude/logs/main.log`, Claude Desktop logs:
  `[warn] [safeStorage] isEncryptionAvailable=false on linux at startup (backend=basic_text) — session will not persist; app secrets fall back to plaintext`
  and displays an in-app warning banner instructing the user to install and
  unlock GNOME Keyring.
- Inside `resources/app.asar`, Claude Desktop accepts the storage backends
  `macos_keychain`, `gnome_libsecret`, `kwallet`, `kwallet5`, and `kwallet6`,
  preserves `--password-store=[a-z0-9-]+` across internal relaunches, and on
  `KDE` checks `org.kde.kwalletd{6,5}` `wallets` (forcing `--password-store=basic`
  if `as 0` so Chromium's cookie-encryption init does not block on a wallet
  creation dialog).

Resolution:

- The generated `claude-desktop` launcher now inspects active D-Bus keyring
  services (`org.freedesktop.secrets` and `org.kde.kwalletd{6,5}`) when
  `XDG_CURRENT_DESKTOP` is outside Chromium's allowlist, skipping empty KWallet
  instances (`as 0`) and respecting user-supplied `--password-store` flags or
  `CLAUDE_UPDATE_NO_KEYRING_FIX=1`.
- `claude-update doctor` now checks lock/wallet state and warns when an
  outdated launcher or `CLAUDE_UPDATE_NO_KEYRING_FIX=1` prevents keyring use on
  non-standard desktops.

## f) Live upstream check (`2026-12-26`): `InRelease` `sigtype=0x00` (`BADSIG` in GnuPG, accepted by Sequoia/`apt 3.0`)

Measured on: 2026-12-26 (Fedora 45, `x86_64`, isolated temporary `HOME`, read-only,
plus throwaway `debian:trixie` container removed after verification).

Observed facts:

- `key.asc`: HTTP 200 (1,688 bytes), fingerprint unchanged
  (`31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE`).
- `dists/stable/InRelease`: **HTTP 200** (3,006 bytes,
  `Last-Modified: Thu, 24 Dec 2026 23:17:59 GMT`, `x-goog-generation: 1798154278932969`,
  previously HTTP 404 on `2026-12-05`).
  - `gpg --decrypt InRelease`, `gpg --verify InRelease`, and `gpgv` (GnuPG 2.4.9 /
    libgcrypt 1.12.2) exit `1` with `BADSIG BAA929FF1A7ECACE`.
  - Pure-Python RFC 4880 v4 packet inspection (independent of GnuPG) shows **two**
    RFC 4880 §7.1 violations in the clearsigned `InRelease` signature packet
    (`ctb=0x89`, `ver=4`, `pubalgo=1`, `hashalgo=10`, `created=1798154194`, `left16=8748`):
    1. `sigtype = 0x00` (binary document) instead of `0x01` (canonical text document).
    2. Raw LF line endings hashed (`Release[:-1]`, 2,123 bytes) instead of CRLF.
       (Omitting the final newline before `-----BEGIN PGP SIGNATURE-----` is normal
       for clearsign per RFC 4880 §7.1; a control `gpg --clearsign --digest-algo SHA512`
       emits `sigtype=0x01` and hashes `Release[:-1]` with CRLF.)
  - In a throwaway `debian:trixie` container:
    - `apt 3.0.4` with `sqv 1.3.0` (`sequoia-openpgp 2.0.0`): **`apt-get update` succeeds**
      on `InRelease` and loads both `amd64` and `arm64` `Packages`.
    - `sqv --cleartext --output ... InRelease`: exits `0` with
      `31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE`.
    - This explains why the defect went unnoticed on newer Debian/Ubuntu systems
      using `sqv` while breaking GnuPG (`gpg`/`gpgv`).
- `dists/stable/Release`: HTTP 200 (2,124 bytes,
  `Last-Modified: Thu, 24 Dec 2026 23:18:01 GMT`).
- `dists/stable/Release.gpg`: HTTP 200 (833 bytes, `sigtype=0x00`, `hashalgo=10`,
  `created=1798154193`, `left16=561b`).
  - `gpg --verify Release.gpg Release`, `gpgv`, and `sqv Release.gpg Release` all
    succeed over the full 2,124-byte `Release` (with trailing `\n`).
- `Release` headers remain stable across `2026-12-05` and `2026-12-26`:
  `Suite: stable`, `Codename: stable`, `Origin: Anthropic`, `Label: Anthropic`,
  `Components: main`, `Architectures: amd64 arm64`,
  `Valid-Until: Sat, 23 Jan 2027 23:15:59 UTC`.
- Latest version in both `amd64` and `arm64` `Packages.gz`: `20.3155.1`
  (up from `18.35363.2` on `2026-12-05` and `19.9903.1` in scheduled smoke-test
  run `49427466071` on `2026-12-15`).
- Scheduled `upstream-smoke-test.yml` run `50817151482` (`2026-12-21`) failed on
  both `amd64` and `arm64` with `error: the InRelease signature check failed`.

Resolution:

- Keep **no** fallback from a bad `InRelease` to detached `Release` + `Release.gpg`
  (HTTP 404 remains the only detached fallback).
- When `gpg --decrypt InRelease` fails solely with `BADSIG` for the pinned key
  ID (no `NO_PUBKEY`, expiration, revocation, or `ERRSIG` statuses),
  `verify_inrelease` strictly validates a single-packet OpenPGP v4 `sigtype=0x00`
  SHA-2 LF clearsign envelope (no CR, only `Hash:` headers, no dash-escaping, no
  trailing bytes, canonical base64, single signature packet, CRC24 syntax checked
  in Python and checksum verified by `gpg --verify`) and verifies the exact
  extracted body bytes with `gpg --verify --` against the pinned `KEY_FINGERPRINT`
  (`GOODSIG` + primary `VALIDSIG`), printing a warning to stderr. Standard
  `gpg --decrypt` remains the primary path and will succeed cleanly with no
  warning once Anthropic switches `InRelease` to `sigtype=0x01` + CRLF. Tracked
  in issue #55.

## g) `GlobalShortcuts` portal prompt on `umbriel` (`claude-desktop 20.3155.1`)

Measured on: 2026-12-26 (Fedora 45, `x86_64`, `XDG_CURRENT_DESKTOP=umbriel`,
`umbriel 1.0.0`, `xdg-desktop-portal-umbriel`).

Observed facts:

- `org.freedesktop.impl.portal.desktop.umbriel` advertises
  `org.freedesktop.portal.GlobalShortcuts`.
- On every unapproved launch, `claude-desktop` logs
  `[globalShortcut] GlobalShortcuts portal availability: true` and calls
  `CreateSession` (`com.anthropic.Claude`), `ListShortcuts` (returns `[]`), and
  `BindShortcuts` with a hex-prefixed ID:
  `"7AC2CF34DB2DB52E6C3A034D4CE49AF2-Ctrl+Alt+Space"`, description
  `"Claude shortcut: Ctrl+Alt+Space"`, `preferred_trigger: "CTRL+ALT+space"`.
- `umbriel global-shortcuts` reports the binding as live and `pending true`
  with no D-Bus `Response` within 4 s.
- Passing `--disable-features=GlobalShortcutsPortal` produces `0`
  `GlobalShortcuts` D-Bus calls and leaves `umbriel global-shortcuts` empty
  (only logging `[warn] Global shortcut registration refused { accelerator: 'Ctrl+Alt+Space', identifier: 0 }` in `main.log`).

Resolution:

- Extend the launcher's `GlobalShortcutsPortal` opt-out `case` from `*GNOME*`
  to `*GNOME*|*umbriel*|*Umbriel*`, keeping `KDE` and `Hyprland` unchanged.
  Tracked in issue #72.
