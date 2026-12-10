<div align="center">

<img src="docs/img/icon.png" alt="LumenRDC" width="96" />

# LumenRDC

### A remote desktop client for Linux that gets out of your way.

Type a computer name and press **Connect**; open **Show Options** when you need the five
tabs of settings. `.rdp` files are read and written in the standard format, passwords live
in your desktop keyring, and FreeRDP does the protocol work.

![Platform](https://img.shields.io/badge/platform-Linux%20(GTK%203)-4c8fd0)
![Engine](https://img.shields.io/badge/engine-FreeRDP%202%20%7C%203-success)
![Version](https://img.shields.io/badge/version-1.0.4-blue)
![Package](https://img.shields.io/badge/package-.deb-orange)
![Tests](https://img.shields.io/badge/tests-297%20passing-success)
![License](https://img.shields.io/badge/license-MIT-blue)
![Made in Vietnam](https://img.shields.io/badge/made%20in-Vietnam%20%F0%9F%87%BB%F0%9F%87%B3-red)

<img src="docs/img/01-connect.png" alt="LumenRDC — the connect dialog" width="560" />

</div>

---

## ✨ What you get

- 🪟 **Small when you want it, complete when you need it** — collapsed it is *Computer*,
  *User name* and **Connect**; **Show Options** opens General / Display / Local
  Resources / Experience / Advanced, every setting reachable by keyboard.
- 📄 **`.rdp` files that survive the round trip** — read UTF‑16LE, UTF‑16BE and UTF‑8
  with or without a BOM; written back as **UTF‑16LE + BOM, CRLF**, keys in the
  conventional order. **Every unrecognised key is preserved**, so opening a file another
  client wrote, changing one thing and saving does not lose the rest. The `password 51`
  DPAPI blob is carried through untouched.
- 🗂️ **A profile per computer** — pick a machine from the *Computer* list and the user
  name, the password (from the keyring) and **every setting** you used last time come
  back. Machines with saved settings are shown in bold; right-click one to export it to
  an `.rdp` file, forget its settings, or drop it from the list.
- 🔐 **Passwords in the desktop keyring** — libsecret (gnome-keyring, KWallet), the
  equivalent of Windows Credential Manager. **The password never touches the command
  line**: FreeRDP 3 receives every argument through `/args-from:stdin`, FreeRDP 2
  receives the password through `/from-stdin`. A test reads `/proc/<pid>/cmdline` to
  prove it.
- 🛡️ **The certificate is checked before your password is sent** — the app opens the RDP
  port itself, asks for the TLS security layer (MS‑RDPBCGR §1.3.1.1) and inspects the
  certificate. Self-signed, expired, or a name that does not match raises the warning
  dialog *first*, with **Don't ask me again for connections to this computer**.
  The SHA‑256 thumbprint you were shown is then pinned with `/cert:fingerprint`.
- 🖥️ **A connection bar drawn by the app** — pin, computer name, minimise, full screen
  and close, in the app's own font and colours, floating above the session like the
  real one.
- 🧩 **Embedded sessions** — the session lives inside the app's own window through
  FreeRDP's `/parent-window`, on X11 or on Wayland through XWayland. Turn it off with
  `LUMENRDC_EMBED=0`.
- 🖥️🖥️ **Multi-monitor** — *Use all my monitors* spans the session across every screen.
- 🎛️ **The settings actually reach FreeRDP** — resolution, colour depth, display scaling,
  connection speed with per-speed effect presets, audio playback and recording,
  keyboard hook, printers, clipboard, smart cards, COM ports, drive redirection,
  RD Gateway, Network Level Authentication, admin session, auto-reconnect.
- 🐧 **Desktop integration** — appears in Activities as *LumenRDC*, and
  **double-clicking a `.rdp` file opens it** through the `application/x-rdp` MIME type.
- ⌨️ **A command line you can script** — `/v:` `/f` `/w:` `/h:` `/span` `/multimon`
  `/admin` `/prompt` `/public` `/edit`, slashes and all.
- ☀️ **One palette, always light** — a dark GTK theme is overridden for this process
  only, so the app never comes out half dark and half light.
- ⬆️ **Update notifications** — the *About* tab has a **Check for updates** button, and
  can check automatically at most once a day. When a newer release is on GitHub a thin
  bar offers **View** to open the download. It only ever contacts `api.github.com`,
  sends nothing about you, and turns off with the checkbox or `LUMENRDC_NO_UPDATE_CHECK=1`.

> The only place LumenRDC ever reaches is your RDP server, your keyring, and — for the
> update check alone — GitHub's public release API. Turn the update check off and it
> talks to nothing but your server and keyring.

---

## 📦 Install

### Option A — download the `.deb` (no git, no build)

**[⬇️ Download LumenRDC 1.0.4 (.deb)](https://github.com/nguyenhuuducit91/LumenRDC/releases/latest)**

Or from a terminal — two lines, nothing else needed:

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v1.0.4/lumenrdc_1.0.4.deb
sudo apt install ./lumenrdc_1.0.4.deb
```

`apt` pulls in FreeRDP, GTK and the rest by itself. Then run `lumenrdc`, or find
**LumenRDC** in Activities. The command `mstsc` is installed as an alias for anyone whose
fingers already type that.

> Use `apt install ./file.deb` — with the `./`. Without it apt looks for a *package named*
> `lumenrdc_1.0.4.deb` in the archives and fails. `dpkg -i` also works but does not
> install dependencies; if you used it, run `sudo apt install -f` afterwards.

**Verify what you downloaded** (optional):

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v1.0.4/lumenrdc_1.0.4.deb.sha256
sha256sum -c lumenrdc_1.0.4.deb.sha256      # -> lumenrdc_1.0.4.deb: OK
```

| | |
| --- | --- |
| Works on | Ubuntu 22.04 or newer, Debian 12 or newer, and derivatives (Mint, Pop!\_OS, Zorin) |
| Architecture | any — the package is `Architecture: all`, no compiled code |
| Where it installs | `/usr/bin/lumenrdc` (+ `mstsc` symlink), `/usr/share/lumenrdc/` |
| Dependencies | `python3 (>= 3.10)`, `python3-gi`, `gir1.2-gtk-3.0`, `freerdp3-x11 \| freerdp2-x11 \| freerdp-x11` — apt installs them for you |
| Recommended | `gir1.2-secret-1` + `libsecret-tools` (keyring), `python3-cryptography` (certificate details), `x11-utils` (connection bar over a multi-monitor session) — apt installs these too |
| Menu, icons, MIME type | registered by the package's dpkg triggers |
| Update | download the newer `.deb` and `apt install ./…` over it |
| Uninstall | `sudo apt remove lumenrdc` (add `&& sudo apt autoremove` to drop FreeRDP and the other auto-installed dependencies too) |

Your settings live in `~/.config/lumenrdc` and your passwords in the desktop keyring;
neither is touched by installing, updating or removing the package.

### Option B — build the `.deb` from source

```bash
git clone https://github.com/nguyenhuuducit91/LumenRDC.git
cd LumenRDC
./packaging/build-deb.sh          # -> dist/lumenrdc_1.0.4.deb
sudo apt install ./dist/lumenrdc_1.0.4.deb
```

Or build and install in one step: `./packaging/build-deb.sh --install`.

Useful flags: `--output DIR` to put the `.deb` somewhere else, `--revision N` to add a Debian
package revision. Building needs only `dpkg-deb` — no debhelper, no compilation. Publishing
a build for other people is written up in [docs/release.md](docs/release.md).

### Option C — into your home directory, no root

```bash
./packaging/install.sh                          # installs into ~/.local
./packaging/install.sh --no-deps                # don't offer to install FreeRDP
./packaging/install.sh --no-alias               # don't touch ~/.bashrc or ~/.zshrc
./packaging/install.sh --no-fonts               # don't offer to install the Selawik font
./packaging/install.sh --uninstall              # put everything back (asks before touching apt packages)
./packaging/install.sh --uninstall --purge-deps # also remove the apt packages it installed
./packaging/install.sh --uninstall --keep-deps  # leave them, don't ask
```

The app itself needs no root. Only the FreeRDP step does: when no FreeRDP binary is
found, the script runs `sudo apt install freerdp3-x11` (falling back to `freerdp2-x11`
or `freerdp-x11` depending on your release) and may ask for your password. Already have
it? That step is skipped.

Every apt package the script installs for you (FreeRDP, optionally the Selawik font) is
recorded. On `--uninstall` it offers to remove exactly those again — and only those, so
shared packages such as `python3-gi` or `gir1.2-gtk-3.0` are never touched, nor is a
FreeRDP you already had before. Pass `--purge-deps` to remove them without asking, or
`--keep-deps` to leave them; with no answer available (piped input) it keeps them and
prints the command to remove them later.

### Option D — straight from the source tree

```bash
./lumenrdc                       # no installation at all
./lumenrdc connection.rdp        # open a file and connect
./lumenrdc /v:pc.fabrikam.com    # connect to a machine
./lumenrdc /edit connection.rdp  # open for editing without connecting
```

---

## 📸 Screenshots

**Show Options** opens five tabs of settings, plus an About page.

| General | Display | Local Resources |
| --- | --- | --- |
| <img src="docs/img/01-connect.png" width="260" /> | <img src="docs/img/02-display.png" width="260" /> | <img src="docs/img/03-local-resources.png" width="260" /> |

| Experience | Advanced |
| --- | --- |
| <img src="docs/img/04-experience.png" width="260" /> | <img src="docs/img/05-advanced.png" width="260" /> |

The connection bar, drawn by the app rather than by FreeRDP:

<img src="docs/img/07-connection-bar.png" alt="Connection bar" width="540" />

---

## ⌨️ Command line

Slashes with values after a colon, not GNU's `-`:

| Option | What it does |
| --- | --- |
| `<file.rdp>` | open a connection file |
| `/v:<server[:port]>` | computer to connect to |
| `/f` | start full screen |
| `/w:<width>` `/h:<height>` | session window size, used together |
| `/span` | span the session across monitors placed side by side |
| `/multimon` | use every monitor |
| `/admin` | connect to the server's admin session |
| `/restrictedAdmin` | Restricted Admin mode (no password sent) |
| `/prompt` | always ask for credentials |
| `/public` | public mode: no keyring, no history |
| `/edit <file>` | open a file for editing without connecting |
| `/?` `--help` `--version` | help and version |

Give it a file or `/v:` and the app connects on startup.

**In a session** — FreeRDP's own shortcuts work: **Ctrl+Alt+Enter** toggles full
screen, **Ctrl+Alt+End** sends Ctrl+Alt+Del to the remote computer.

### Environment variables

| Variable | Effect |
| --- | --- |
| `LUMENRDC_FREERDP` | path to the FreeRDP binary to use, skipping auto-detection |
| `LUMENRDC_EMBED=0` | turn off embedded sessions; FreeRDP opens its own window |
| `LUMENRDC_NO_DETACH=1` | keep the process in the foreground when started from a terminal |
| `LUMENRDC_NATIVE_THEME=1` | keep plain GTK styling, don't load the bundled CSS — this is also the way to let a dark GTK theme through |

The `MSTSC_*` spelling from 0.x is still accepted for each of these.

---

## 📊 What is and is not implemented

Where something differs, the reason is written down rather than left for you to discover.

| Feature | Here | Notes |
| --- | --- | --- |
| Connect dialog, five tabs, Show Options | ✅ | keyboard-first layout, no duplicated mnemonics |
| `.rdp` read/write, unknown keys preserved | ✅ | UTF‑16LE + BOM, CRLF, conventional key order |
| Credential prompt, keyring storage | ✅ | libsecret; password never on the command line |
| Certificate warning with thumbprint pinning | ✅ | checked before credentials are sent |
| Resolution, colour depth, display scaling | ✅ | slider ending in Full Screen, 15/16/24/32-bit |
| Audio playback and recording, keyboard hook | ✅ | |
| Printers, clipboard, smart cards, COM ports, drives | ✅ | camera redirection is disabled if your FreeRDP lacks `/camera` |
| Experience presets, auto-reconnect | ✅ | an effect matrix per connection speed |
| RD Gateway | ✅ | server, user name, domain, bypass-for-local addresses, logon method |
| Multi-monitor | ✅ | see the trade-off below |
| Connection bar drawn by the app | ✅ | floating window: pin / minimise / full screen / close |
| Full-screen button while *Use all my monitors* is on | ❌ | FreeRDP owns that window and ignores state changes from outside — press **Ctrl+Alt+Enter**, its own shortcut |
| A profile per computer, filled in on selection | ✅ | shown in bold in the list; right-click to export, forget or remove |
| RemoteApp (`remoteapplicationmode`) | ◑ | round-trips in `.rdp`, no UI to edit it |
| Several sessions in tabs | ❌ | one session per window for now |

**The one trade-off worth knowing.** *Use all my monitors* and the embedded session are
mutually exclusive: given `/parent-window`, FreeRDP takes the parent window's size as the
one and only monitor and ignores the real layout. The feature wins — when multi-monitor
is on, the session gets its own window and the connection bar floats above it.

---

## 🔧 How it works

The RDP protocol itself is FreeRDP's job (NLA/CredSSP, RDPGFX/H.264, RDPDR, RDPSND,
gateway). This project is everything around it: the dialog, the file format, the
credentials, the session experience.

```
lumenrdc           launcher; runs from the repo or after installation
lumenrdc_app/
  rdpfile.py       .rdp reading and writing, format and unknown keys preserved
  settings.py      the model, one property per .rdp key, with its defaults
  freerdp.py       binary detection, Settings -> FreeRDP command line
  session.py       running and watching the FreeRDP process
  certs.py         fetching the server certificate, the trusted-host store
  creds.py         passwords in the keyring
  profiles.py      a saved profile per computer
  config.py        config directory, most-recently-used list, state.json
  updates.py       checking GitHub Releases for a newer version
  backend.py       picks the GDK backend before GTK opens the display
  cli.py           slash-style command line
  ui/
    app.py           Gtk.Application, initial Settings, loads style.css
    main_window.py   the main window and the connect flow
    embed.py         embedded session and the connection bar
    remote_window.py driving FreeRDP's own window over X11
    dialogs.py       credentials, certificate, audio, devices, gateway
    common.py        layout helpers for a compact dialog
    style.css        metrics and colours of the app
    tabs/            the five tabs, plus About
packaging/         .desktop, MIME type, icons, install.sh, build-deb.sh
tests/             219 automated tests
docs/              plan and progress notes
```

---

## 🛠️ Development

No build step — it is Python and GTK 3.

```bash
git clone https://github.com/nguyenhuuducit91/LumenRDC.git
cd LumenRDC
python3 -m unittest discover -s tests -t .    # 196 tests
./lumenrdc                                     # run it
```

What the tests actually check, beyond the usual:

- **`.rdp` round trip** — every encoding, unknown keys and the `password 51` blob kept.
- **Argument mapping** — each setting produces the right FreeRDP flag, and the generated
  argv is handed to the real `xfreerdp3` to be parsed. This caught a genuine bug:
  FreeRDP 3.30 has no `/camera` flag.
- **The password never reaches `ps`** — a fake FreeRDP binary is run and
  `/proc/<pid>/cmdline` is read, on both the FreeRDP 3 and the FreeRDP 2 path.
- **The GDK backend is chosen before GTK loads** — a stub `gi` module records
  `GDK_BACKEND` at the moment the app first imports it.
- **Connection-bar behaviour** — the title stays centred, and the buttons keep working
  while the window state is polled in the background (they once did not).

GUI tests skip themselves when there is no display, so the suite runs headless.

---

## ❤️ Support

If this saves you a trip back to Windows, a coffee is very welcome.

<div align="center">

| Bank transfer | PayPal |
| --- | --- |
| <img src="lumenrdc_app/ui/assets/qr-bank.png" width="200" /> | <img src="lumenrdc_app/ui/assets/qr-paypal.png" width="200" /> |

</div>

---

## 📄 Licence

MIT © 2026 Nguyễn Hữu Đức. See [LICENSE](LICENSE).

Windows and Remote Desktop are trademarks of Microsoft Corporation. This project is not
affiliated with or endorsed by Microsoft. FreeRDP is licensed under the Apache License
2.0 and is used as a separate program, not linked into this code.
