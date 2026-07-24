<div align="center">

<img src="docs/img/icon.png" alt="mstsc for Linux" width="96" />

# mstsc for Linux

### The Remote Desktop Connection dialog Windows users already know — on Linux.

A faithful rebuild of **`mstsc.exe`** (Remote Desktop Connection) for GTK: the small
connect dialog, **Show Options** with the five tabs, the credential and certificate
prompts, and `.rdp` files that round-trip with Windows. FreeRDP does the protocol; this
is everything else.

![Platform](https://img.shields.io/badge/platform-Linux%20(GTK%203)-4c8fd0)
![Engine](https://img.shields.io/badge/engine-FreeRDP%202%20%7C%203-success)
![Package](https://img.shields.io/badge/package-.deb-orange)
![Tests](https://img.shields.io/badge/tests-149%20passing-success)
![License](https://img.shields.io/badge/license-MIT-blue)
![Made in Vietnam](https://img.shields.io/badge/made%20in-Vietnam%20%F0%9F%87%BB%F0%9F%87%B3-red)

<img src="docs/img/01-connect.png" alt="mstsc for Linux — the connect dialog" width="560" />

</div>

---

## ✨ What you get

- 🪟 **The mstsc dialog, not an approximation** — collapsed it is *Computer*, *User name*
  and **Connect**; **Show Options** opens General / Display / Local Resources /
  Experience / Advanced with Microsoft's own wording, spacing and mnemonics.
- 📄 **`.rdp` files that survive the round trip** — read UTF‑16LE, UTF‑16BE and UTF‑8
  with or without a BOM; written back as **UTF‑16LE + BOM, CRLF**, keys in the order
  mstsc emits them. **Every unrecognised key is preserved**, so opening a file Windows
  wrote, changing one thing and saving does not lose the rest. The `password 51` DPAPI
  blob is carried through untouched.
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
  certificate. Self-signed, expired, or a name that does not match raises the mstsc
  warning dialog *first*, with **Don't ask me again for connections to this computer**.
  The SHA‑256 thumbprint you were shown is then pinned with `/cert:fingerprint`.
- 🖥️ **A connection bar drawn by the app** — pin, computer name, minimise, full screen
  and close, in the app's own font and colours, floating above the session like the
  real one.
- 🧩 **Embedded sessions** — the session lives inside the app's own window through
  FreeRDP's `/parent-window`, on X11 or on Wayland through XWayland. Turn it off with
  `MSTSC_EMBED=0`.
- 🖥️🖥️ **Multi-monitor** — *Use all my monitors* spans the session across every screen.
- 🎛️ **The settings actually reach FreeRDP** — resolution, colour depth, display scaling,
  connection speed with mstsc's own effect presets, audio playback and recording,
  keyboard hook, printers, clipboard, smart cards, COM ports, drive redirection,
  RD Gateway, Network Level Authentication, admin session, auto-reconnect.
- 🐧 **Desktop integration** — appears in Activities as *Remote Desktop Connection*, and
  **double-clicking a `.rdp` file opens it** through the `application/x-rdp` MIME type.
- ⌨️ **mstsc's command line** — `/v:` `/f` `/w:` `/h:` `/span` `/multimon` `/admin`
  `/prompt` `/public` `/edit`, slashes and all.
- ☀️ **The Windows 11 light palette, always** — mstsc has no dark mode and neither does
  this. A dark GTK theme is overridden for this process only, so the app never comes out
  half dark and half light.

> Nothing is sent anywhere. The app talks to your RDP server and to your keyring.

---

## 📦 Install

### Option A — the `.deb` package (recommended)

Build the package from the source tree and let `apt` pull in FreeRDP, GTK and the rest:

```bash
git clone https://github.com/nguyenhuuducit91/LumenRDC.git
cd LumenRDC
./packaging/build-deb.sh          # -> dist/mstsc_0.1.0-1_all.deb
sudo apt install ./dist/mstsc_0.1.0-1_all.deb
```

Or build and install in one step:

```bash
./packaging/build-deb.sh --install
```

Then run `mstsc`, or find **Remote Desktop Connection** in Activities.

| | |
| --- | --- |
| Where it installs | `/usr/bin/mstsc`, `/usr/share/mstsc/` |
| Dependencies | `python3 (>= 3.10)`, `python3-gi`, `gir1.2-gtk-3.0`, `freerdp3-x11 \| freerdp2-x11 \| freerdp-x11` — apt installs them for you |
| Recommended | `gir1.2-secret-1` + `libsecret-tools` (keyring), `python3-cryptography` (certificate details), `x11-utils` (connection bar over a multi-monitor session) — apt installs these too |
| Menu, icons, MIME type | registered by the package's dpkg triggers |
| Uninstall | `sudo apt remove mstsc` |

Useful flags: `--output DIR` to put the `.deb` somewhere else, `--revision N` to bump the
package revision. Building needs only `dpkg-deb` — no debhelper, no compilation; the
package is `Architecture: all`.

### Option B — into your home directory, no root

```bash
./packaging/install.sh              # installs into ~/.local
./packaging/install.sh --no-deps    # don't offer to install FreeRDP
./packaging/install.sh --no-alias   # don't touch ~/.bashrc or ~/.zshrc
./packaging/install.sh --uninstall  # put everything back
```

The app itself needs no root. Only the FreeRDP step does: when no FreeRDP binary is
found, the script runs `sudo apt install freerdp3-x11` (falling back to `freerdp2-x11`
or `freerdp-x11` depending on your release) and may ask for your password. Already have
it? That step is skipped.

### Option C — straight from the source tree

```bash
./mstsc                       # no installation at all
./mstsc connection.rdp        # open a file and connect
./mstsc /v:pc.fabrikam.com    # connect to a machine
./mstsc /edit connection.rdp  # open for editing without connecting
```

---

## 📸 Screenshots

**Show Options** opens the same five tabs as on Windows, plus an About page.

| General | Display | Local Resources |
| --- | --- | --- |
| <img src="docs/img/01-connect.png" width="260" /> | <img src="docs/img/02-display.png" width="260" /> | <img src="docs/img/03-local-resources.png" width="260" /> |

| Experience | Advanced | About |
| --- | --- | --- |
| <img src="docs/img/04-experience.png" width="260" /> | <img src="docs/img/05-advanced.png" width="260" /> | <img src="docs/img/06-about.png" width="260" /> |

The connection bar, drawn by the app rather than by FreeRDP:

<img src="docs/img/07-connection-bar.png" alt="Connection bar" width="540" />

A dark desktop gets a dark app:

<img src="docs/img/08-dark.png" alt="Dark theme" width="420" />

---

## ⌨️ Command line

mstsc's syntax, with `/`, not GNU's `-`:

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

Give it a file or `/v:` and the app connects on startup, exactly as mstsc does.

### Environment variables

| Variable | Effect |
| --- | --- |
| `MSTSC_FREERDP` | path to the FreeRDP binary to use, skipping auto-detection |
| `MSTSC_EMBED=0` | turn off embedded sessions; FreeRDP opens its own window |
| `MSTSC_NATIVE_THEME=1` | keep plain GTK styling, don't load the Windows-like CSS — this is also the way to let a dark GTK theme through |

---

## 📊 Compared with mstsc on Windows

Where something differs, the reason is written down rather than left for you to discover.

| Feature | Here | Notes |
| --- | --- | --- |
| Connect dialog, five tabs, Show Options | ✅ | Windows 11 layout and wording |
| `.rdp` read/write, unknown keys preserved | ✅ | UTF‑16LE + BOM, CRLF, mstsc key order |
| Credential prompt, keyring storage | ✅ | libsecret; password never on the command line |
| Certificate warning with thumbprint pinning | ✅ | checked before credentials are sent |
| Resolution, colour depth, display scaling | ✅ | slider ending in Full Screen, 15/16/24/32-bit |
| Audio playback and recording, keyboard hook | ✅ | |
| Printers, clipboard, smart cards, COM ports, drives | ✅ | camera redirection is disabled if your FreeRDP lacks `/camera` |
| Experience presets, auto-reconnect | ✅ | the same effect matrix mstsc applies per connection speed |
| RD Gateway | ◑ | server, user name, domain, bypass-for-local addresses; the smart-card credential source is not in the UI |
| Multi-monitor | ✅ | see the trade-off below |
| Connection bar drawn by the app | ✅ | floating window: pin / minimise / full screen / close |
| Full-screen button while *Use all my monitors* is on | ❌ | FreeRDP owns that window and ignores state changes from outside — press **Ctrl+Alt+Enter**, its own shortcut |
| A profile per computer, filled in on selection | ✅ | more than mstsc does — it only keeps a most-recently-used list |
| RemoteApp (`remoteapplicationmode`) | ◑ | round-trips in `.rdp`, no UI to edit it — mstsc has none either |
| Several sessions in tabs | ❌ | one session per window for now |

**The one trade-off worth knowing.** *Use all my monitors* and the embedded session are
mutually exclusive: given `/parent-window`, FreeRDP takes the parent window's size as the
one and only monitor and ignores the real layout. The feature wins — when multi-monitor
is on, the session gets its own window and the connection bar floats above it.

---

## 🔧 How it works

The RDP protocol itself is FreeRDP's job (NLA/CredSSP, RDPGFX/H.264, RDPDR, RDPSND,
gateway). This project is the part that makes it *mstsc*: the dialog, the file format,
the credentials, the session experience.

```
mstsc              launcher; runs from the repo or after installation
mstsc_app/
  rdpfile.py       .rdp reading and writing, format and unknown keys preserved
  settings.py      the model, one property per .rdp key, with mstsc's defaults
  freerdp.py       binary detection, Settings -> FreeRDP command line
  session.py       running and watching the FreeRDP process
  certs.py         fetching the server certificate, the trusted-host store
  creds.py         passwords in the keyring
  profiles.py      a saved profile per computer
  config.py        config directory, most-recently-used list
  backend.py       picks the GDK backend before GTK opens the display
  cli.py           mstsc-style command line
  ui/
    app.py           Gtk.Application, initial Settings, loads style.css
    main_window.py   the main window and the connect flow
    embed.py         embedded session and the connection bar
    remote_window.py driving FreeRDP's own window over X11
    dialogs.py       credentials, certificate, audio, devices, gateway
    common.py        Windows-like layout helpers
    style.css        Windows 11 metrics and colours
    tabs/            the five tabs, plus About
packaging/         .desktop, MIME type, icons, install.sh, build-deb.sh
tests/             149 automated tests
docs/              plan and progress notes
```

---

## 🛠️ Development

No build step — it is Python and GTK 3.

```bash
git clone https://github.com/nguyenhuuducit91/LumenRDC.git
cd LumenRDC
python3 -m unittest discover -s tests -t .    # 149 tests
./mstsc                                        # run it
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
| <img src="mstsc_app/ui/assets/qr-bank.png" width="200" /> | <img src="mstsc_app/ui/assets/qr-paypal.png" width="200" /> |

</div>

---

## 📄 Licence

MIT © 2026 Nguyen Huu Duc (VIETIS). See [LICENSE](LICENSE).

Remote Desktop Connection, mstsc and Windows are trademarks of Microsoft Corporation.
This project is not affiliated with or endorsed by Microsoft. FreeRDP is licensed under
the Apache License 2.0 and is used as a separate program, not linked into this code.
