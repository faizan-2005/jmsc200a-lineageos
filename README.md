# JMSC200A LineageOS 18.1 Flashing Toolkit

> **A clean, Python-based flashing companion for the Jio STB `JMSC200A` (Amlogic S905X4 / `ohm`)**
>
> Author: **Faizan-2005** · Version: **1.0.0** · Purpose: **educational and personal experimentation**

This project is my own take on installing and setting up **LineageOS 18.1 TV** on the Jio STB `JMSC200A`. It is written from scratch in Python, with a transparent manifest, SHA-256 verification before every flash, slot-aware fastbootd logic, and a colourful terminal menu for people who prefer selecting options instead of remembering long commands.

> **This repository is not affiliated with Reliance Jio, Google, LineageOS, MindTheGapps, Amlogic, or any other project mentioned here.** No ROM images or APKs are stored in git; the five flashable image files are attached to the Releases page. You still keep your own stock backup. Read [docs/CREDITS.md](docs/CREDITS.md) for full attribution.

---

## Screenshots

Screenshots from a working `JMSC200A` running LineageOS 18.1 with the Google Play Store and helper setup. Personal details in the settings screenshot are redacted.

| About / LineageOS build | Google Play Store |
| --- | --- |
| ![About device](docs/screenshots/about.png) | ![Google Play Store](docs/screenshots/play-store.png) |
| **Glass launcher / app grid** | **Settings** |
| ![Launcher app grid](docs/screenshots/launcher-apps.png) | ![Settings](docs/screenshots/settings.png) |

---

## Why this toolkit exists

- **One Python entry point** instead of a pile of shell snippets.
- **Colourful interactive menu** when you run `python jmscflash.py` with no arguments.
- **Slot-aware flashing**: detects the active slot (`_a` or `_b`), never switches slots, and never touches `boot`, `vendor_boot`, `dtbo`, `vendor`, `odm`, `env`, or `factory`.
- **Manifest-driven verification**: every image is checked against its expected file size and SHA-256 from [manifest.json](manifest.json) before fastboot is allowed to write anything.
- **Clear safety checks**: fastbootd `is-userspace: yes`, `unlocked: yes`, `product: ohm`, `snapshot-update-status: none`, and stock logical `vendor` / `odm` presence.
- **Post-install automation**: BLE remote stability fixes, HDMI-CEC power settings, helper APK installs, accessibility/overlay permissions, and optional `BootEnv` values.
- **Original documentation**: installation flow, architecture, troubleshooting, and credits are all documented in this repository.

---

## Repository layout

```text
jmsc200a-lineageos/
├── jmscflash.py            # Toolkit entry point (interactive menu)
├── manifest.json           # Device info, image checksums, partition map, backup list
├── README.md               # You are reading this file
├── LICENSE                 # MIT license for the code/docs in this repo
├── docs/
│   ├── FLASHING.md         # Step-by-step flashing walkthrough
│   ├── ARCHITECTURE.md     # How the script and fastbootd flow work
│   ├── TROUBLESHOOTING.md  # Common device/USB/ADB/display issues
│   ├── UNLOCK_AND_ROOT.md  # Bootloader unlock, Magisk root, module install
│   └── CREDITS.md          # Upstream projects and full attribution
├── images/                 # Your local image assets
├── apks/                   # Helper APKs for post-install
├── backups/                # Your stock backup output
└── .gitignore
```

The binary images and APKs are **not included** in git history. The script can download and verify the five flashable images for you (see [Download the image files](#download-the-image-files)), looks for them automatically in a few sensible places, or accepts `--asset-root`.

### Asset lookup order

`jmscflash.py` searches for `lineage_os_18.1_v2/` and `gapps_atv_fixed/` in:

1. `--asset-root PATH` (or `--asset-root` in the menu)
2. `JMSC200A_ASSET_ROOT` environment variable
3. `./images/` inside the repo
4. The repository folder itself
5. The parent folder of the repository (handy if the repo sits inside an existing share package)

If the folders are found, helper APKs are taken from `<asset-root>/apks/` unless you pass `--apks-dir`.

---

## Download the image files

The five flashable image files are attached to the GitHub Release, not stored in git:

**Releases page:** <https://github.com/faizan-2005/jmsc200a-lineageos/releases/latest>

Let the toolkit download and verify them automatically:

```bash
python jmscflash.py download
```

It downloads into the detected asset root, or `./images/` inside the repo when none exists, shows progress, checks each file's size and SHA-256 against `manifest.json`, and skips files that are already valid. Useful options:

```text
--asset-root PATH          Download into a specific asset root
--group lineage|gapps      Download only one group (default: all)
--force                    Re-download even if a verified file exists
```

Or download manually:

| Group | File | Partition | File size | Partition size |
| --- | --- | --- | ---: | ---: |
| LineageOS | [`system_ext_lineage.img`](https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.0.0/system_ext_lineage.img) | `system_ext` | 80,519,232 | 80,760,832 |
| LineageOS | [`product_lineage.img`](https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.0.0/product_lineage.img) | `product` | 137,756,772 | 138,174,464 |
| LineageOS | [`system_lineage.img`](https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.0.0/system_lineage.img) | `system` | 604,872,864 | 606,732,288 |
| GApps | [`system_ext_gapps.img`](https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.0.0/system_ext_gapps.img) | `system_ext` | 115,343,360 | 115,343,360 |
| GApps | [`product_gapps.img`](https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.0.0/product_gapps.img) | `product` | 629,145,600 | 629,145,600 |

The `download` command creates this layout automatically; if you download manually, arrange the files like this:

```text
images/
├── lineage_os_18.1_v2/
│   ├── system_ext_lineage.img
│   ├── product_lineage.img
│   └── system_lineage.img
└── gapps_atv_fixed/
    ├── system_ext_gapps.img
    └── product_gapps.img
```

> **Boot and vbmeta images are not downloadable and not included.** `boot_<slot>.img` and `vbmeta_<slot>.img` are device-specific stock partitions: back them up from your own STB with `python jmscflash.py backup ...` before flashing. The toolkit never flashes `boot` and only uses your own backed-up `vbmeta_<slot>.img` in `prepare-vbmeta`.

---

## Requirements

- Windows, Linux, or macOS with Python **3.10+**
- Android Platform Tools (`adb` and `fastboot`) available in `PATH`
- A **JMSC200A** STB (`ohm`, Amlogic S905X4) with an **unlocked bootloader** (see [docs/UNLOCK_AND_ROOT.md](docs/UNLOCK_AND_ROOT.md) if it is still locked)
- Rooted ADB access (for backup, BootEnv, post-install, root status, and Magisk module install; enable **Developer options -> Rooted debugging** on LineageOS)
- Optional Magisk root on the device for `root-status` / `magisk-module`; see [docs/UNLOCK_AND_ROOT.md](docs/UNLOCK_AND_ROOT.md)
- Your **own full backup** of the stock partitions, especially `super`, `boot_<slot>`, `vendor_boot_<slot>`, `vbmeta_<slot>`, `vbmeta_system_<slot>`, `dtbo_<slot>`, `env`, and `factory`
- The image files listed in `manifest.json`; checksums are checked automatically

No extra Python packages are needed. The toolkit uses only the Python standard library.

---

## Safety first

1. **Back up your own stock partitions before flashing anything.** A stock backup is the difference between a bad evening and a bricked box.
2. **Never switch slots.** The script only ever calls `set_active` with the already-active slot. On this hardware the slots can alias the same physical `super` storage, so manual slot switching is dangerous.
3. **Do not flash or erase** `boot_*`, `vendor_boot_*`, `dtbo_*`, `vendor_*`, `odm_*`, `oem_*`, `odm_ext_*`, `bootloader*`, `tee`, `param`, or `factory` during the normal flashing flow. The toolkit's flashing commands never write to these partitions. The only documented exception is the optional manual Magisk root step in [docs/UNLOCK_AND_ROOT.md](docs/UNLOCK_AND_ROOT.md), where you flash only your own matching patched boot image for the active slot; keeping the stock boot chain backed up is what keeps fastbootd and recovery available as your rescue path.
4. **Unplug USB wireless dongles** from the STB before using `fastboot` / `fastbootd` on the PC. They can cause USB write timeouts on Amlogic's `dwc2_a` controller.
5. **Watch `snapshot-update-status`.** It must be `none`. If it says `merging`, run `fastboot snapshot-update cancel` first.
6. **Use Android Recovery for wiping**, not `fastboot -w` or `fastboot erase userdata` (Amlogic fastbootd rejects those).
7. **Wiping data resets `otg_device=0`** and can turn SELinux back to enforcing. Re-enable `otg_device=1` over rooted network ADB before the next fastbootd session.
8. **First boot after LineageOS requires a data wipe** from stock recovery. Follow [docs/FLASHING.md](docs/FLASHING.md).
9. **Bootloader unlock and root are optional, advanced steps** documented in [docs/UNLOCK_AND_ROOT.md](docs/UNLOCK_AND_ROOT.md). They modify the bootloader/security state and (for Magisk) the boot image; the `flash-lineage`, `flash-gapps`, and `prepare-vbmeta` commands themselves never write to `boot_*`. Always use your own backed-up images and keep the full stock backup.

---

## Bootloader unlock, root and Magisk modules

Full step-by-step instructions are in [docs/UNLOCK_AND_ROOT.md](docs/UNLOCK_AND_ROOT.md). Summary:

1. **Unlock + permissive + OTG:** use the upstream **OpenJioSTB-Systemless** toolkit (`MicroACS` over direct Ethernet, then Stage 1). It runs the unlock exploit, sets `EnableSelinux=permissive` and `otg_device=1`.
2. **Backup stock boot/logo:** upstream Stage 2, plus `python jmscflash.py backup --target <ip>:5555 --out backups` once rooted ADB is available.
3. **Root with Magisk:** upstream Stage 3 patches your own stock boot image with Magisk (`KEEPVERITY=true`) and flashes it, or see the manual Magisk patch section in the guide.
4. **Install modules over rooted ADB:**

   ```bash
   # Check slot, boot state, su, Magisk and installed modules
   python jmscflash.py root-status --target 192.168.1.180:5555

   # Install a module ZIP (optional --reboot)
   python jmscflash.py magisk-module --target 192.168.1.180:5555 --zip path\to\module.zip
   ```

The interactive menu has the same helpers under `[10]` (root status) and `[11]` (install Magisk module). The repo does **not** bundle unlock tools, exploit code, Magisk APKs, or module ZIPs; get them from their upstream authors and respect their licenses.

---

## Quick start

### 1. Check your setup

```bash
python jmscflash.py doctor
```

### 2. Open the colourful interactive menu

```bash
python jmscflash.py
```

```text
==================================================================
   JMSC200A LineageOS 18.1 Flashing Toolkit
   Author: Faizan-2005   |   Educational use only
==================================================================
   Device: JMSC200A / ohm / Amlogic S905X4
   Assets: D:\JMSC200A_LineageOS18.1_Share\JMSC200A_LineageOS18.1_Share
   Target: auto
------------------------------------------------------------------
   [1] Doctor / environment check
   [2] Show manifest & checksums
   [3] Download flashing images (GitHub Release)
   [4] Backup stock partitions (rooted ADB)
   [5] Prepare vbmeta (disable AVB verity/verification)
   [6] Flash LineageOS 18.1 TV (fastbootd)
   [7] Flash GApps ATV images (fastbootd)
   [8] Set BootEnv values (otg_device, 1080p, permissive)
   [9] Post-install setup (BLE, CEC, helper APKs)
   [10] Check root / Magisk status (rooted ADB)
   [11] Install Magisk module ZIP (rooted ADB)
   [12] Configure asset root / default target
   [0] Exit
------------------------------------------------------------------
```

The menu prompts for the target, file paths, and confirmations before running each action. It uses ANSI colours on Windows Terminal/PowerShell, Linux, and macOS, and automatically disables colour when output is redirected or `NO_COLOR` is set.

### 3. Or use the CLI directly

```bash
# Download the five verified images from the GitHub Release
python jmscflash.py download

# Inspect the manifest and checksums
python jmscflash.py manifest

# Backup stock partitions over rooted ADB
python jmscflash.py backup --target 192.168.1.180:5555 --out backups

# Enter fastbootd first: adb reboot fastboot
python jmscflash.py prepare-vbmeta --image backups/vbmeta_b.img --yes

# Flash LineageOS 18.1 TV to the active slot
python jmscflash.py flash-lineage --yes

# Wipe data in recovery manually, boot LineageOS, then enable rooted ADB and:
python jmscflash.py bootenv --target 192.168.1.180:5555 --jar bootenv.jar
adb reboot fastboot

# Flash GApps ATV images
python jmscflash.py flash-gapps --yes
fastboot reboot

# After the device boots again:
python jmscflash.py post-install --target 192.168.1.180:5555 --bootenv-jar bootenv.jar
adb reboot

# Optional: check root/Magisk and install a Magisk module over rooted ADB
python jmscflash.py root-status --target 192.168.1.180:5555
python jmscflash.py magisk-module --target 192.168.1.180:5555 --zip path\to\module.zip
```

For a complete walkthrough with explanations, recovery menu steps, and notes about the first boot, read [docs/FLASHING.md](docs/FLASHING.md).

---

## Command reference

| Command | What it does |
| --- | --- |
| `jmscflash.py` / `jmscflash.py menu` | Opens the colourful interactive menu |
| `jmscflash.py doctor` | Checks `adb`/`fastboot`, connected devices, and image asset layout |
| `jmscflash.py manifest` | Prints image names, target partitions, sizes, and checksum prefixes |
| `jmscflash.py download` | Downloads the flashable images from the GitHub Release and verifies size + SHA-256 (`--group`, `--force`) |
| `jmscflash.py backup` | Reads partitions over rooted ADB into `.img` files and writes `SHA256SUMS.txt` + `backup_info.txt` |
| `jmscflash.py prepare-vbmeta --image <stock vbmeta>` | Flashes your own stock `vbmeta_<slot>.img` with verity/verification disabled |
| `jmscflash.py flash-lineage` | Verifies LineageOS images, recreates logical OS partitions on the active slot, and flashes them |
| `jmscflash.py flash-gapps` | Verifies and flashes the GApps `product`/`system_ext` images by resizing the existing logical partitions |
| `jmscflash.py bootenv --jar bootenv.jar` | Sets Droidlogic uboot environment values through `app_process` and `BootEnv` |
| `jmscflash.py post-install` | Applies BLE/CEC settings, installs helper APKs, grants permissions, enables accessibility, and configures overlays |
| `jmscflash.py root-status` | Shows slot, bootloader state, SELinux, `su`, Magisk version, and installed Magisk modules over rooted ADB |
| `jmscflash.py magisk-module --zip <module.zip>` | Installs a Magisk module ZIP over rooted ADB (`--reboot` optional) |

Common options:

```text
--asset-root PATH     Folder containing lineage_os_18.1_v2/ and gapps_atv_fixed/
--serial / --target   ADB target or fastboot serial (e.g. 192.168.1.180:5555 or RNOSBFLGE017380)
--yes, -y             Skip the interactive YES prompt for flashing commands
--adb PATH            Custom adb executable
--fastboot PATH       Custom fastboot executable
```

`bootenv` accepts repeatable `--set KEY=VALUE` options. Without `--set`, it applies this default preset:

```text
otg_device=1
EnableSelinux=permissive
hdmimode=1080p60hz
outputmode=1080p60hz
is.bestmode=true
```

---

## Image manifest

`manifest.json` is the single source of truth for the flashable groups. It records:

- Device identity (`JMSC200A` / `ohm` / Amlogic S905X4)
- GitHub Release tag and base URL used by `download`
- LineageOS 18.1 TV images (`system`, `system_ext`, `product`) — flash mode `create`
- GApps ATV images (`system_ext`, `product`) — flash mode `resize`
- Logical **partition sizes** (used for `create-logical-partition` / `resize-logical-partition`), exact **file sizes**, and SHA-256 hashes
- Suggested stock backup partitions

Current expected image checksums:

| Image | Partition size | File size | SHA-256 |
| --- | ---: | ---: | --- |
| `system_ext_lineage.img` | 80,760,832 | 80,519,232 | `184450340c78699c1a8539682522a08a132763ab612ab3a0651fa02e367e6513` |
| `product_lineage.img` | 138,174,464 | 137,756,772 | `e7356f87a70958055a3a9d593651fbf40c9e636709c858dfe6c051f57a659121` |
| `system_lineage.img` | 606,732,288 | 604,872,864 | `5772de4cc80c06a146cbdca237e5378bce61d1a5c8455e31db58ad0a01f8268e` |
| `system_ext_gapps.img` | 115,343,360 | 115,343,360 | `84a1b8559c30122fb732e9162a445144a40d0a704f833ec1d34b8ce02ed999f4` |
| `product_gapps.img` | 629,145,600 | 629,145,600 | `b2fdd28f647f053881ad9bebf7f5d6e1c53bf332521d6acb6e0c3053eb5cbdb7` |

The Lineage files are smaller than the logical partitions that hold them; the script verifies the file size and SHA-256, then uses the partition size when talking to fastbootd. Run `python jmscflash.py manifest` to print the same table from the file. If you use a different image build, update `manifest.json` (`partition_size`, `file_size`, `sha256`) before flashing; the script intentionally refuses mismatches.

---

## How it was developed and tested

The workflow in this repo was put together while working on a real `JMSC200A` unit. Key behaviours that shaped the tooling:

- Logical partitions are managed from **userspace fastbootd**, not the bootloader's fastboot.
- The active slot is discovered at runtime and kept fixed.
- Stock boot chain partitions stay untouched so recovery and fastbootd remain available.
- After a recovery data wipe, USB fastbootd may stay hidden until `otg_device=1` is restored through the Droidlogic `BootEnv` mechanism.
- The fixed GApps images include the native libraries needed by Android TV media components; the manifest enforces those exact images.

Full technical notes and troubleshooting are in the `docs/` folder.

---

## Credits and attribution

This repo is **my original Python tooling and documentation**, built on top of community knowledge and upstream projects. Full details are in [docs/CREDITS.md](docs/CREDITS.md); key credits:

- **Project author and maintainer:** Faizan-2005
- **LineageOS** — LineageOS 18.1 TV ROM and build system
- **MindTheGapps / LineageOS Android TV GApps work** — GApps base images and packaging
- **ElectricEel** — `https://github.com/cygnusx-1-org/electriceel`
- **OpenJioSTB-Systemless** — community MicroACS unlock, Magisk root pipeline and module tooling: `https://github.com/themayankraut/OpenJioSTB-Systemless`
- **JFC-Group / Housekeeping-PoC** — initial JMS TR-069 unlock research: `https://github.com/JFC-Group/Housekeeping-PoC`
- **Magisk** — root, boot image patching and module installation: `https://github.com/topjohnwu/Magisk`
- **`4sudosu/JioSTB-JMSD200A-Unlock`** — `bootenv.jar` utility used for Droidlogic `BootEnv` values
- **Android Platform Tools** — `adb` and `fastboot`
- All helper APK authors and community testers who documented Jio STB experiments

If you reuse or adapt this repository, please keep the credits and upstream links intact.

---

## Educational purpose and disclaimer

This project is shared **for educational and personal tinkering purposes only**. Unlocking bootloaders, flashing custom ROMs, changing partitions, and modifying system settings can void warranties, trip security features, delete data, or permanently damage a device. You are responsible for what you do with your hardware.

- Use only files you have the right to use.
- Keep your own stock backup.
- Do not distribute proprietary or DRM-protected content through this repo.
- Follow the laws and terms that apply to you.

The code is provided **as-is**, without warranty of any kind. See [LICENSE](LICENSE).

---

## License

The code and documentation in this repository are released under the **MIT License** (`LICENSE`). Third-party names, ROMs, images, APKs, and tools referenced here remain the property of their respective authors and remain under their own licenses.
