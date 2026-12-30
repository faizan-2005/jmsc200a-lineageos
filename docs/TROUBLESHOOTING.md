# Troubleshooting

This is a living list of issues commonly seen around JMSC200A flashing and post-install setup. Always start with:

```bash
python jmscflash.py doctor
```

---

## Fastboot / fastbootd issues

### `fastboot devices` shows nothing

1. Make sure the STB is in **userspace fastbootd**, not bootloader fastboot. The TV should show the fastbootd menu.
2. Confirm `fastboot getvar is-userspace` reports `yes`.
3. Use the **black USB 2.0/OTG port** on the STB; the blue port is host-only on this hardware.
4. Unplug any USB wireless keyboard/mouse dongle from the STB before connecting to the PC.
5. Replug the PC-side USB cable, try a different cable, and avoid unpowered hubs.
6. If the device just came out of a data wipe, `otg_device` may be `0`. Boot Android, enable **Rooted debugging**, run `bootenv` with the default preset, do a full reboot, then try `adb reboot fastboot` again.
7. On Windows, check Device Manager for an Android ADB Interface / Android Bootloader Interface entry and install the Google USB Driver if needed.

### `Device is not in userspace fastbootd`

Run:

```bash
adb reboot fastboot
```

If the device instead boots into the old bootloader fastboot or Android, check `ro.boot.slot_suffix`, make sure the stock boot chain is intact, and try `adb reboot fastboot` again from Android with USB debugging authorised.

### `snapshot-update-status` is `merging`

```bash
fastboot snapshot-update cancel
fastboot getvar snapshot-update-status
```

Proceed only when it prints `none`.

### `Logical partition 'vendor_<slot>' is missing`

The toolkit refuses to flash LineageOS if the stock `vendor` or `odm` logical partitions are missing. Restore your stock `super.img` backup first. Do not try to work around this check.

### "Bootloader is not unlocked"

The bootloader must be unlocked (`unlocked: yes`). Follow the unlock process for your own device/firmware. This repository does not include an unlock exploit.

---

## ADB issues

### ADB reconnects but `id -u` is not `0`

Enable **Settings -> System -> Developer options -> Rooted debugging**, then reconnect and retry. On LineageOS `userdebug` builds this allows `adb root`; a missing `su` binary is expected.

### Network ADB disconnects after `adb root`

This is normal on some builds. The script automatically reconnects to `IP:5555`. If it still fails:

```bash
adb disconnect 192.168.1.180:5555
adb connect 192.168.1.180:5555
adb devices -l
```

Use the STB's actual IP address.

### `adb root` is not allowed

Rooted debugging must be enabled in Developer options. If the option is missing, complete the initial setup, confirm the build is `userdebug`, and reboot once.

---

## BootEnv / bootenv.jar issues

### `ClassNotFoundException` or `BootEnv` error

Verify the jar path and that the command runs as root. The expected invocation is:

```text
CLASSPATH=/data/local/tmp/jmsc_bootenv.jar:/vendor/framework/droidlogic.jar /system/bin/app_process / BootEnv set <key> <value>
```

The `jmscflash.py bootenv` command handles pushing the jar and cleaning it up. Obtain `bootenv.jar` from the upstream `4sudosu/JioSTB-JMSD200A-Unlock` project (see [CREDITS.md](CREDITS.md)).

### Values were set but nothing changed

The Droidlogic uboot environment is read early at boot. Do a full reboot, then verify with:

```bash
adb shell getprop ro.boot.otg_device
```

or re-run `BootEnv read`.

---

## Remote and post-install issues

### Jio BLE remote says "Couldn't pair"

1. Run `post-install` (or at least the BLE part) so `/data/vendor/bluetooth` exists with the correct ownership and `wifi_scan_always_enabled=0`.
2. Reboot the STB once.
3. Keep the remote close to the STB, use fresh batteries, and enter pairing mode.
4. Try again from **Settings -> Remotes & accessories**.
5. If pairing still fails, capture logs while retrying:

```bash
adb logcat -c
# retry pairing on screen
adb logcat -d | findstr /i "bluetooth ble pair gatt"
```

### JioKeyMapper stops working after reboot or GApps setup

Open **Settings -> Accessibility** and re-enable **JioKeyMapper**. Some setup wizards and resets clear the accessibility service setting.

### Helper APK install fails

- If the failure is a verification error, update Google Play Protect/verifier settings or re-run after a reboot.
- If the failure is `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, an existing package has a different signature. Uninstall the old package first or keep the existing one.
- If the failure is `INSTALL_FAILED_VERSION_DOWNGRADE`, a newer version is already installed.

---

## Display and overscan notes

- LineageOS TV may come up at a different HDMI mode after installation. The BootEnv preset writes `hdmimode=1080p60hz`, `outputmode=1080p60hz`, and `is.bestmode=true`; a full reboot is needed to apply them.
- If UI elements look zoomed or cut off on a particular TV, check the TV's own picture size/overscan setting first ("Just Scan", "Screen Fit", "16:9", etc.).
- Changing Android display density changes UI scale; it is not the same as changing the HDMI output resolution. The toolkit does not alter display density automatically.

---

## Recovery and rollback

- Stock `boot`, `vendor_boot`, `dtbo`, `vendor`, `odm`, and the bootloader are not modified by the LineageOS flashing step, which keeps stock recovery and fastbootd reachable.
- To restore stock, use your own backup from `backups/` (or equivalent) and your documented stock restore flow.
- Never run `fastboot -w` or erase partitions on this device; use the recovery menu for data wipes.

If you open an issue in a fork of this repo, include:

- `python jmscflash.py doctor` output
- `fastboot getvar all` output (redact serial numbers/MACs if you prefer)
- the exact command you ran and the full error text
