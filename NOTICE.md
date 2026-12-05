# Notice

- The verification chain (pinned key fingerprint, signed `InRelease`,
  `Valid-Until`, `Packages` and package checksums), the launcher behaviour
  (dark theme, `xdg-open` shim, GNOME shortcut flag) and the Cowork prerequisites
  follow [ajithakdev/claude-desktop-rpm](https://github.com/ajithakdev/claude-desktop-rpm)
  (MIT). This project reimplements them in Python and adds a versioned install
  layout, a manifest-based uninstall, a CLI and tests.
- The repository layout, bootstrap shims and release workflow follow
  [snaplyze/antigravity-fedora](https://github.com/snaplyze/antigravity-fedora) (MIT).
- Claude and Claude Desktop are products of Anthropic. This project is not
  affiliated with or endorsed by Anthropic. It never redistributes Anthropic's
  software: every install downloads the package from Anthropic's own
  repository and verifies Anthropic's signature on the user's machine.
