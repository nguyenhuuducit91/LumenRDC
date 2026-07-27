# Versioning and release guide

This document goes from bumping the version number in the code to a user being
able to download and install the `.deb` — no repo clone, no build on their side.

The end goal is that the user types just two lines:

```bash
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
sudo apt install ./lumenrdc_<VERSION>.deb
```

The `.deb` is published as an **asset of a GitHub Release**, attached to the tag
`v<VERSION>`. The download URL has a fixed shape so it can be written straight
into the README; also `…/releases/latest` always points at the newest build —
use it for the "Download" button so the link needn't change each release.

Below, replace `<VERSION>` with the real number, e.g. `1.0.1`. Legend:
🟢 runs itself · 🔴 public / irreversible action, do it by hand.

---

## Step 0 — Blocking precondition: the repo must be public 🔴

A Release asset on a **private repo isn't publicly downloadable** — the `wget`
link returns a 404 page (HTML), and then `apt install` reports a broken file. So
before anything else:

- Repo **Settings** → bottom of the page, *Danger Zone* → **Change visibility** →
  **Make public**.
- Before clicking, review the git history for anything sensitive committed by
  accident (tokens, passwords, real `.rdp` files, screenshots with internal host
  names). Once public it's effectively leaked; deleting later won't undo it.

Only needs doing **once**. If you decide to stay private you must host the `.deb`
elsewhere (Cloudflare R2 / S3 / a web server / a Google Drive direct link) — see
the last section; the git steps below still apply.

---

## Step 1 — Bump the version number in the code

The **source of the version** is one place: `__version__` in
[`lumenrdc_app/__init__.py`](../lumenrdc_app/__init__.py). The `.deb` file name,
the package's `Version:` field, and the changelog all take it from there.

But **two files hard-code the version** for links/labels and must be edited by hand:

| File | What to change |
|---|---|
| `lumenrdc_app/__init__.py` | `__version__ = "<VERSION>"` |
| `tests/test_rename.py` | the assertion `__version__ == "<VERSION>"` |
| `README.md` | the `version-<VERSION>` badge and the `wget`/`apt` links pinned to `v<VERSION>` |

The README's "Download" button uses `/releases/latest`, so it does **not** need editing.

Quick check for the old number lingering anywhere:

```bash
grep -rn "<OLD_VERSION>" --include="*.py" --include="*.md" . | grep -v "^./dist"
```

## Step 2 — Test 🟢

```bash
cd /path/to/LumenRDC
python3 -m unittest discover -s tests -t .
```

If it's red, stop and fix before continuing.

## Step 3 — Build the package 🟢

```bash
./packaging/build-deb.sh
```

Produces two files in `dist/` (that directory is `.gitignore`d and doesn't go
into git — the `.deb` reaches GitHub via a Release, not a commit):

| File | Purpose |
|---|---|
| `lumenrdc_<VERSION>.deb` | the install package |
| `lumenrdc_<VERSION>.deb.sha256` | checksum, users verify with `sha256sum -c` |

Install it on your own machine before publishing:

```bash
sudo apt install ./dist/lumenrdc_<VERSION>.deb
lumenrdc --version        # must print: LumenRDC <VERSION>
```

## Step 4 — Commit 🟢

```bash
git add -A                # includes new files; dist/ is ignored so the .deb won't slip in
git commit -m "Release v<VERSION>"
```

## Step 5 — Create the tag 🟢

```bash
git tag -a v<VERSION> -m "LumenRDC <VERSION>"
```

Old tags stay as they are — one tag per release.

## Step 6 — Push to GitHub 🔴

```bash
git push origin main
git push origin v<VERSION>
```

The tag must reach the remote **before** creating the Release, because the
Release hooks onto the tag.

## Step 7 — Create the Release and attach the files 🔴 (on the web)

1. Open `https://github.com/nguyenhuuducit91/LumenRDC/releases/new?tag=v<VERSION>`
2. The *Choose a tag* box shows `v<VERSION>` already, **without** a "Create new
   tag" note. If you see that note the tag isn't pushed — go back to step 6.
3. **Release title**: `LumenRDC <VERSION>`
4. Description box — template:

   ```markdown
   ## Install

       wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
       sudo apt install ./lumenrdc_<VERSION>.deb

   Needs Ubuntu 22.04+ / Debian 12+. apt installs FreeRDP, GTK and the rest.

   ## Verify the download

       sha256sum -c lumenrdc_<VERSION>.deb.sha256
   ```

5. **Attach binaries** — drag and drop **both** files from `dist/`:
   `lumenrdc_<VERSION>.deb` and `lumenrdc_<VERSION>.deb.sha256`. Wait for both to
   reach **100%** before continuing.
6. Tick **Set as the latest release**.
7. **Publish release**.

If you forget to attach a file it's still fixable: go to the release → **Edit** →
add the file → **Update release**, no need to delete the tag.

## Step 8 — Verify as a user would 🟢

Run in an empty directory (ideally with a logged-out browser window too, to be
sure the link is really public):

```bash
cd "$(mktemp -d)"
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb
wget https://github.com/nguyenhuuducit91/LumenRDC/releases/download/v<VERSION>/lumenrdc_<VERSION>.deb.sha256
sha256sum -c lumenrdc_<VERSION>.deb.sha256     # must print: OK
file lumenrdc_<VERSION>.deb                     # must be "Debian binary package"
sudo apt install ./lumenrdc_<VERSION>.deb
```

The `file` line catches the fastest mistake: an `HTML document` means the
download hit a 404 page — the repo is still private, or you forgot to attach the
asset.

---

## Making it shorter next time with `gh`

Install the GitHub CLI once and step 7 collapses into a single command, no web:

```bash
sudo apt install gh
gh auth login        # choose GitHub.com → HTTPS → sign in via browser (do it yourself)
```

Then, for each release:

```bash
gh release create v<VERSION> \
    dist/lumenrdc_<VERSION>.deb \
    dist/lumenrdc_<VERSION>.deb.sha256 \
    --title "LumenRDC <VERSION>" \
    --latest \
    --notes "See the Install section in the README."
```

`gh auth login` opens a browser and asks for your GitHub password, so it must be
done by the account owner; `gh release create` then both creates the release and
attaches the files automatically.

---

## Reminders for users (also in the README)

- **The `./` is required** in `apt install ./lumenrdc_<VERSION>.deb`. Without it,
  apt looks for a *package named* `lumenrdc_<VERSION>.deb` in the archives and
  reports it not found.
- `dpkg -i` also installs it but does **not** pull in dependencies; if you used
  it, fix with `sudo apt install -f`.
- The package is `Architecture: all` (pure Python, nothing compiled), so it runs
  on amd64, arm64, whatever.
- Upgrade: download the newer build and `apt install ./…` over it. The config in
  `~/.config/lumenrdc` and the passwords in the keyring aren't touched.

---

## Summary (quick paste)

Replace `X.Y.Z`, then run each block:

```bash
# 1. edit __version__ in lumenrdc_app/__init__.py, tests/test_rename.py, README.md
# 2-3. test + build the package
python3 -m unittest discover -s tests -t .
./packaging/build-deb.sh
sudo apt install ./dist/lumenrdc_X.Y.Z.deb && lumenrdc --version
# 4-6. git
git add -A
git commit -m "Release vX.Y.Z"
git tag -a vX.Y.Z -m "LumenRDC X.Y.Z"
git push origin main && git push origin vX.Y.Z
# 7. create the Release on the web (or gh release create …), attach the 2 files in dist/
# 8. verify in an empty directory with wget + sha256sum -c + file
```

---

## If you later want users to get updates via "apt update"

The current approach (a standalone file) doesn't self-update. For that you'd need
an **APT repository**: sign packages with GPG, generate `Packages`/`Release`,
host it via GitHub Pages or a web server, and have users add a `deb [signed-by=…]`
line to `/etc/apt/sources.list.d/`. Considerably heavier — only worth it once the
user base is large enough to justify maintaining the signing key and release
pipeline.
