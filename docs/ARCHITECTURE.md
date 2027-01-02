# Architecture notes

This document explains how `jmscflash.py` is structured and why the flashing logic is ordered the way it is. It is aimed at someone who wants to audit, fork, or extend the toolkit.

---

## Files and responsibilities

| Path | Role |
| --- | --- |
| `jmscflash.py` | Single-file CLI and interactive menu. Standard library only. |
| `manifest.json` | Static description of device, image groups, partition names, byte sizes, SHA-256 hashes, and backup partition list. |
| `docs/` | Human-readable workflow, architecture, troubleshooting, and credits. |

There is no hidden state and no configuration database. The manifest is the only source of truth for what gets flashed.

---

## Manifest schema

```json
{
  "schema": 1,
  "project": "jmsc200a-lineageos",
  "author": "Faizan-2005",
  "release": {
    "tag": "v1.1.0",
    "url": "https://github.com/faizan-2005/jmsc200a-lineageos/releases/download/v1.1.0",
    "archive": "jmsc200a-images-v1.1.0.zip",
    "archive_size": 699012397,
    "archive_sha256": "3549a595f88de12488a3aaf3d9be3e062bdd6d5d9abeeae8a7cf9347f7067a62"
  },
  "device": {
    "model": "JMSC200A",
    "codename": "ohm",
    "soc": "Amlogic S905X4",
    "stock_android": "11",
    "target_rom": "LineageOS 18.1 TV",
    "bootloader_note": "fastbootd (userspace fastboot) is required for logical-partition flashing"
  },
  "groups": {
    "lineage": {
      "root": "lineage_os_18.1_v2",
      "mode": "create",
      "items": [
        {
          "file": "system_lineage.img",
          "partition": "system",
          "partition_size": 606732288,
          "file_size": 604872864,
          "sha256": "..."
        }
      ]
    }
  },
  "backup_partitions": ["super", "boot_a", "boot_b", "..."]
}
```

- `release.url` is the base URL used by `download`; each item is fetched as `<release.url>/<file>`.
- `groups.lineage.mode` is `create`: each item's logical partition is deleted if present, recreated with the manifest `partition_size`, then flashed.
- `groups.gapps.mode` is `resize`: existing logical partitions (`product`, `system_ext`) are resized to `partition_size` and then flashed.
- Partition names in `items` are **base names** (for example `system`). The active slot suffix (`_a` or `_b`) is appended at runtime and is always derived from the device, never hardcoded.
- `partition_size` is the logical partition size passed to `create-logical-partition` / `resize-logical-partition`. `file_size` is the exact byte size of the image file on disk. These can differ: sparse/raw Lineage system images are smaller than the partition that holds them. The script checks `file_size` and `sha256` against the downloaded file, then uses `partition_size` when talking to fastbootd.

If you use a custom image build, update `partition_size`, `file_size`, and `sha256` for each changed file. The script refuses to flash when the file size or hash does not match on disk.

---

## Asset resolution

`resolve_asset_root()` follows this order:

1. `--asset-root` argument
2. `JMSC200A_ASSET_ROOT` environment variable
3. `./images/`
4. repository directory
5. parent directory of the repository
6. sibling `JMSC200A_LineageOS18.1_Share` folder, if present

A directory qualifies when it contains `lineage_os_18.1_v2/` or `gapps_atv_fixed/`. Helper APKs are looked up at `<asset-root>/apks/` during `post-install` unless `--apks-dir` is supplied.

---

## Image download flow (`download`)

`cmd_download()` reads `release.url` from the manifest and downloads into the detected asset root (or `HERE/images/` when no asset root exists yet):

1. Existing files are hashed and skipped when they already match `file_size` and `sha256` (unless `--force`).
2. Each missing/invalid file is streamed with `urllib.request` to `<file>.part` while printing progress.
3. The `.part` file is checked against `file_size` and `sha256` from the manifest; only then is it renamed to the final name. Failed downloads remove the `.part` file.
4. `--group lineage|gapps` limits the download to one group; `--asset-root` chooses the destination.

No third-party Python package is required: downloads use only the standard library.

---

## Fastboot command flow

### Preflight (`fastboot_preflight`)

Every fastboot operation first verifies:

1. At least one fastboot device is visible.
2. `is-userspace` is `yes` — the device must be in userspace fastbootd, not bootloader fastboot.
3. `unlocked` is `yes`.
4. `product` matches `ohm`.
5. `snapshot-update-status` is `none`.
6. `current-slot` is `a` or `b`.

The slot reported here is the only slot the toolkit will touch.

### `flash-lineage`

1. Verify every image in the `lineage` group (size + SHA-256).
2. Run fastboot preflight.
3. Read `fastboot getvar all` and confirm `is-logical:vendor_<slot>:yes` and `is-logical:odm_<slot>:yes`. If either is missing, the script aborts and asks you to restore your stock `super` backup first.
4. Ask for `YES` confirmation unless `--yes` is passed.
5. Delete known old OS/COW logical partitions when present:
   - `system_<slot>-cow`, `system_<other>-cow`
   - `system_<slot>`, `product_<slot>`, `system_ext_<slot>`
   - `system_<other>`, `product_<other>`, `system_ext_<other>`
6. For each item in manifest order:
   - `fastboot create-logical-partition <base>_<slot> <size>`
   - `fastboot flash <base>_<slot> <image>`
7. Run `fastboot set_active <slot>` with the **same** slot that was already active. The tooling has no code path that switches to the other slot.

### `flash-gapps`

1. Verify the `gapps` group.
2. Run fastboot preflight.
3. Confirm `product_<slot>` and `system_ext_<slot>` are logical partitions.
4. Ask for confirmation unless `--yes` is passed.
5. For each item:
   - `fastboot resize-logical-partition <base>_<slot> <size>`
   - `fastboot flash <base>_<slot> <image>`

### `prepare-vbmeta`

Uses the same preflight check, then flashes the user-supplied image to `vbmeta_<slot>` with `--disable-verity --disable-verification`. The image is expected to be the user's own stock `vbmeta_<slot>.img` backup.

---

## ADB command flow

### Root session

`adb_root_session()` runs `adb root`, waits for the device to reconnect (including `adb connect <ip>:5555` for network targets), and verifies `id -u` is `0`. If not, it stops with a reminder to enable **Rooted debugging**.

### Backup

`backup` locates each partition under `/dev/block/by-name/<name>` (falling back to `/dev/block/<name>`), reads it with `adb exec-out cat`, writes `<name>.img`, and records size + SHA-256. Metadata is written to `backup_info.txt` and checksums to `SHA256SUMS.txt`.

### BootEnv

`apply_bootenv()` pushes the supplied `bootenv.jar` to `/data/local/tmp/jmsc_bootenv.jar`, invokes:

```text
CLASSPATH=/data/local/tmp/jmsc_bootenv.jar:/vendor/framework/droidlogic.jar /system/bin/app_process / BootEnv set <key> <value>
```

for each setting, reads each key back with `BootEnv read`, and removes the temporary jar. The default preset is `otg_device=1`, `EnableSelinux=permissive`, `hdmimode=1080p60hz`, `outputmode=1080p60hz`, `is.bestmode=true`.

### Post-install

`post-install` applies shell scripts over `adb shell sh` for:

- BLE stability: `/data/vendor/bluetooth` ownership/mode, `restorecon`, `wifi_scan_always_enabled=0`
- HDMI-CEC: `hdmi_control_enabled`, `hdmi_control_auto_device_off_enabled`, `hdmi_control_auto_wakeup_enabled`
- Permissions/accessibility/overlays/Doze/corner clock foreground service
- Optional BootEnv preset via `--bootenv-jar`
- APK installation via `adb install -r -g`

### Root status

`root-status` opens a rooted ADB session and runs a single `adb shell sh` script that reads device properties (`ro.product.model`, Android/Lineage build, active slot, `ro.boot.vbmeta.device_state`, verified boot state, `getenforce`), locates `su` and a Magisk binary (checking `magisk` in PATH, `/system/bin/magisk`, `/data/adb/magisk/magisk64|32`, `/debug_ramdisk/magisk`), prints Magisk version/code, and parses `module.prop` plus `disable`/`remove` flags under `/data/adb/modules/`.

### Magisk modules

`magisk-module --zip <file>` validates that the input is a `.zip`, opens a rooted ADB session, pushes it to `/data/local/tmp/jmscflash_module.zip`, runs the detected Magisk binary with `--install-module`, and removes the temporary ZIP. `--reboot` reboots after a successful install. The shell script never interpolates the local filename into device commands, so paths with spaces are safe. No boot image is downloaded, modified, or flashed by this command; unlock/root steps are documented in [UNLOCK_AND_ROOT.md](UNLOCK_AND_ROOT.md) and use the upstream OpenJioSTB-Systemless pipeline or the official Magisk app.

---

## Interactive menu

The menu uses ANSI escape sequences and enables virtual-terminal processing on Windows through `SetConsoleMode`. It automatically disables colour when stdout is not a terminal, when `NO_COLOR` is set, or when ANSI enabling fails. Every menu action collects the needed values, builds the same `argparse.Namespace` used by the CLI, and calls the same command function, so the menu and CLI share one implementation and one set of safety checks.

---

## Error handling philosophy

- Refuse early and loudly before destructive operations.
- Never skip checksum verification automatically.
- Treat unexpected product names, missing stock logical partitions, active snapshots, and locked bootloaders as fatal.
- For non-destructive multi-item operations such as APK installation, continue and report a summary at the end.
- Keep all subprocess output attached to errors so the user can see the exact fastboot/adb response.
