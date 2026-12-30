# Flashing walkthrough

This is the long-form guide for `jmscflash.py`. Read [README.md](../README.md) first, especially the safety rules. The short version: **back up your own stock partitions, keep the stock boot chain, never switch slots, and expect to wipe data from stock recovery after flashing LineageOS.**

If your STB is still locked/unrooted, complete [UNLOCK_AND_ROOT.md](UNLOCK_AND_ROOT.md) first; that guide covers the upstream OpenJioSTB-Systemless bootloader unlock, Magisk root, and module install flow. The flashing steps below assume your own stock backup exists and that you are on the stock boot chain unless you explicitly opted into the optional root workflow.

The commands below assume you are in the repository root and that your image folders are either in `./images/` or in the asset root auto-detected by the script.

---

## 0. Prepare the file layout

The easiest way is to let the script download and verify all five images:

```bash
python jmscflash.py download
```

Add `--asset-root PATH` to choose where they go; otherwise it uses an existing asset root or creates `./images/`. You can also download manually from the [GitHub Releases page](https://github.com/faizan-2005/jmsc200a-lineageos/releases/latest) and arrange the files in two folders. The release does **not** include `boot` or `vbmeta` images; those come from your own stock backup:

```text
<asset-root>/
├── lineage_os_18.1_v2/
│   ├── system_ext_lineage.img
│   ├── product_lineage.img
│   └── system_lineage.img
├── gapps_atv_fixed/
│   ├── system_ext_gapps.img
│   └── product_gapps.img
└── apks/                         # optional, used by post-install
    ├── CornerClock.apk
    ├── ElectricEel_stable_32.97.3_armeabi-v7a.apk
    ├── JioBleMic.apk
    ├── JioKeyMapper.apk
    └── VolumeOSD.apk
```

Check what Python sees:

```bash
python jmscflash.py doctor
python jmscflash.py manifest
```

If the folders are somewhere else:

```bash
python jmscflash.py flash-lineage --asset-root "D:\path\to\asset-root"
```

or export `JMSC200A_ASSET_ROOT` for the session.

---

## 1. Verify the device and take a backup

Start from a rooted stock setup with USB debugging enabled. The security state should show an unlocked bootloader. If you have not done that yet, see [UNLOCK_AND_ROOT.md](UNLOCK_AND_ROOT.md) (upstream OpenJioSTB-Systemless unlock + Magisk stages).

```bash
adb devices -l
adb shell getprop ro.boot.slot_suffix
adb shell getprop ro.boot.vbmeta.device_state
```

Create a complete stock backup. The backup command reads through `adb root`, so enable **Rooted debugging** first. For network ADB, use `target:5555`.

```bash
python jmscflash.py backup --target 192.168.1.180:5555 --out backups
```

What you get:

```text
backups/
├── super.img
├── boot_a.img / boot_b.img
├── vendor_boot_a.img / vendor_boot_b.img
├── vbmeta_a.img / vbmeta_b.img
├── vbmeta_system_a.img / vbmeta_system_b.img
├── dtbo_a.img / dtbo_b.img
├── env.img
├── factory.img
├── ...other partitions...
├── SHA256SUMS.txt
└── backup_info.txt
```

`super.img` is large (about 2 GB) and can take a while over network ADB. Keep this backup safe; it is your primary rescue image.

> The script also records the partition list in `manifest.json` under `backup_partitions`. You can pass `--partitions super,boot_b,vbmeta_b` to back up only a subset when testing.

---

## 2. Boot into userspace fastbootd

From Android with USB debugging enabled:

```bash
adb reboot fastboot
```

Then verify the mode before doing anything destructive:

```bash
fastboot getvar is-userspace
fastboot getvar unlocked
fastboot getvar product
fastboot getvar current-slot
fastboot getvar snapshot-update-status
```

Expected values:

```text
is-userspace: yes
unlocked: yes
product: ohm
current-slot: a or b
snapshot-update-status: none
```

If `snapshot-update-status` reports `merging`:

```bash
fastboot snapshot-update cancel
fastboot getvar snapshot-update-status
```

Wait until it says `none`.

### USB fastbootd not showing up?

Common causes and fixes:

- **Wrong USB port:** use the black USB 2.0/OTG port on the STB, not the blue host-only port.
- **Wireless dongle attached:** unplug any USB wireless keyboard/mouse receiver from the STB.
- **`otg_device=0`:** a data wipe resets this Droidlogic uboot variable. Boot Android, enable rooted ADB, and apply the `BootEnv` preset (`otg_device=1`) before retrying `adb reboot fastboot`.
- **Warm reboot did not apply the value:** after changing `otg_device`, do a full reboot, then enter fastbootd again.

---

## 3. Disable AVB on the active slot's vbmeta

Use **your own** stock `vbmeta` backup for the slot reported by `current-slot`. The script runs this against the active slot only:

```bash
python jmscflash.py prepare-vbmeta --image backups/vbmeta_b.img
```

It executes the equivalent of:

```text
fastboot flash --disable-verity --disable-verification vbmeta_<slot> <your vbmeta image>
```

After it finishes, reboot once to Android and confirm the current stock system still boots cleanly. This step proves the boot chain is healthy before you replace the OS.

---

## 4. Flash LineageOS 18.1 TV

Re-enter fastbootd:

```bash
adb reboot fastboot
python jmscflash.py flash-lineage
```

The script will:

1. Verify file size and SHA-256 of `system_ext_lineage.img`, `product_lineage.img`, and `system_lineage.img`.
2. Check `is-userspace: yes`, `unlocked: yes`, `product: ohm`, `snapshot-update-status: none`.
3. Detect the active slot (`_a` or `_b`) and confirm `vendor_<slot>` and `odm_<slot>` are still logical partitions.
4. Ask for a `YES` confirmation (skip with `--yes`).
5. Delete old logical OS partitions and any COW partitions listed in its plan.
6. Create `system_<slot>`, `system_ext_<slot>`, and `product_<slot>` with the manifest `partition_size` values.
7. Flash each image.
8. Call `set_active` only with the already-active slot.

It does **not** touch `boot_<slot>`, `vendor_boot_<slot>`, `dtbo_<slot>`, `vendor_<slot>`, `odm_<slot>`, `oem_<slot>`, `odm_ext_<slot>`, `env`, `factory`, or the bootloader.

---

## 5. Mandatory data wipe from stock recovery

Do not reboot straight into Android after the LineageOS flash.

On the TV fastbootd menu (control it with a USB keyboard plugged into the STB):

1. Choose **Enter recovery**
2. Choose **Wipe data/factory reset**
3. Confirm **Factory data reset**
4. Choose **Reboot system now**

The first LineageOS boot can take 1-2 minutes.

> Do not use `fastboot -w` or `fastboot erase userdata`; Amlogic fastbootd rejects those operations.

If you cannot reach the TV menu, the pinhole recovery method on this hardware generally requires holding the reset pinhole while connecting power, and keeping it held through the boot logo until recovery appears. Release it only when the recovery menu is visible.

---

## 6. Re-enable USB fastbootd and 1080p output with BootEnv

The data wipe usually resets `otg_device=0`, which disables USB ADB and USB fastbootd. On the freshly booted LineageOS:

1. Complete the initial on-screen setup enough to reach Android.
2. Open **Settings -> System -> Developer options**.
3. Enable **USB debugging** and **Rooted debugging**.
4. Connect ADB over Ethernet/Wi-Fi or USB:

```bash
adb connect 192.168.1.180:5555
adb devices -l
```

Then apply the known-good environment values using `bootenv.jar` (from the upstream `4sudosu/JioSTB-JMSD200A-Unlock` project; see [CREDITS.md](CREDITS.md)):

```bash
python jmscflash.py bootenv --target 192.168.1.180:5555 --jar bootenv.jar
```

The default preset sets:

```text
otg_device=1
EnableSelinux=permissive
hdmimode=1080p60hz
outputmode=1080p60hz
is.bestmode=true
```

Custom values are supported:

```bash
python jmscflash.py bootenv --target 192.168.1.180:5555 --jar bootenv.jar --set otg_device=1 --set hdmimode=1080p60hz
```

A full reboot is required before changed uboot environment values take effect. After rebooting, verify:

```bash
adb shell getprop ro.boot.otg_device
```

---

## 7. Flash GApps images in fastbootd

With `otg_device=1` active and USB fastbootd working again:

```bash
adb reboot fastboot
fastboot devices
python jmscflash.py flash-gapps --yes
fastboot reboot
```

The script verifies both GApps images, checks the active slot, resizes `system_ext_<slot>` and `product_<slot>` to the manifest `partition_size` values, and flashes the fixed GApps images. No additional data wipe is needed.

The GApps images are the fixed ATV packages with the native `.so` libraries included for components such as AndroidMediaShell, Katniss, and related Google TV packages. Use the exact images whose hashes are in `manifest.json`, or update the manifest for your own build.

---

## 8. Run post-install setup

Once Android has booted with GApps, enable rooted ADB and run:

```bash
python jmscflash.py post-install --target 192.168.1.180:5555
```

If you also want to apply the BootEnv preset in the same command:

```bash
python jmscflash.py post-install --target 192.168.1.180:5555 --bootenv-jar bootenv.jar
```

If you rooted the device with Magisk, you can verify root and install Magisk module ZIPs afterwards (see [UNLOCK_AND_ROOT.md](UNLOCK_AND_ROOT.md)):

```bash
python jmscflash.py root-status --target 192.168.1.180:5555
python jmscflash.py magisk-module --target 192.168.1.180:5555 --zip path\to\module.zip
```

Remember that the recovery data wipe removed `/data/adb`, so Magisk modules must be installed again after the first LineageOS boot.

What it configures:

- Creates `/data/vendor/bluetooth` with the expected ownership and mode, and sets `wifi_scan_always_enabled=0` to reduce Bluetooth/Wi-Fi coexistence issues with the BLE remote.
- Enables HDMI-CEC settings:
  - `hdmi_control_enabled=1`
  - `hdmi_control_auto_device_off_enabled=1`
  - `hdmi_control_auto_wakeup_enabled=1`
- Installs every `.apk` in the helper APK folder with `adb install -r -g`.
- Grants the helper apps their runtime permissions and sets the accessibility service for `com.helper.jiokeys/com.helper.jiokeys.KeyMapperService`.
- Allows overlay permissions for the volume OSD and corner clock apps, whitelists the corner clock from Doze, and starts its foreground service.

Reboot once afterwards:

```bash
adb reboot
```

---

## 9. Pair the remote and check the display

- Put the Jio BLE remote in pairing mode and pair it from **Settings -> Remotes & accessories**.
- Verify **Settings -> Accessibility -> JioKeyMapper** is enabled. Re-enable it if a GApps setup/reset cleared it.
- If the UI scale needs adjustment, use the normal Android display settings or the `wm density` tool manually. This project intentionally leaves display scaling alone by default.

---

## What to do if something goes wrong

- **Fastbootd missing after wipe:** boot Android, apply `bootenv` with `otg_device=1`, full reboot, retry.
- **`snapshot-update-status: merging`:** `fastboot snapshot-update cancel`, confirm `none`.
- **Hash mismatch:** do not flash. Re-copy the image or update `manifest.json` for your own build.
- **Need stock again:** use your own backup (`super.img` and the boot/vbmeta images) from fastbootd/recovery, or restore the stock boot chain first. None of the LineageOS steps modify the stock boot/recovery partitions, which is why this rescue path stays available.

More detailed troubleshooting is in [TROUBLESHOOTING.md](TROUBLESHOOTING.md). For project credits, see [CREDITS.md](CREDITS.md).
