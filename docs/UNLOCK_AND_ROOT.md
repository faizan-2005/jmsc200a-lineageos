# Bootloader unlock, root and Magisk modules

This guide covers the optional steps **before** flashing LineageOS with this toolkit:

1. Unlock the bootloader and enable permissive SELinux / `otg_device=1`.
2. Root the stock boot image with Magisk.
3. Install and manage Magisk modules over rooted ADB, including the helper commands in `jmscflash.py`.

> **Read this first**
>
> - Bootloader unlock, rooting and Magisk module installation modify security-sensitive parts of the device. They can void warranties, trip security features, or leave the STB unbootable if something goes wrong.
> - Keep your own stock backup. The unlock and root stages described here are performed with the upstream **OpenJioSTB-Systemless** toolkit by `themayankraut`; this repository does not bundle its files or exploits and is not affiliated with it.
> - Check the upstream project and its license (PolyForm Strict 1.0.0, noncommercial) before using it.
> - The workflow below was documented on a `JMSC200A` running stock **JioSTB-JMSC200A-25.1.9 (Android 11)**. Other firmware builds may behave differently.

---

## 0. What you need

- A **JMSC200A** STB (`ohm`, Android 11, 32-bit userspace).
- Windows 10/11 PC with an **Ethernet port** (or USB-to-Ethernet adapter) and an Ethernet cable connected directly between the PC and the STB. The initial ADB unlock uses MicroACS over the local Ethernet link, not Wi-Fi.
- **Python 3.10+** on the PC (required by OpenJioSTB-Systemless).
- A **4-pin USB data cable** (USB-A to USB-A, or USB-C data cable + OTG adapter) for fastbootd/fastboot work. Charge-only cables will not enumerate. If one USB port does not detect in fastboot, try the other port on your unit.
- Official **Magisk** by `topjohnwu` (use a current stable release). Avoid random pre-patched boot images from other people.
- Your own stock backup, created both by the upstream toolkit (Stage 2) and by this toolkit after rooted ADB is available.

---

## 1. Unlock the bootloader and prepare rooted ADB

The unlock is done with **OpenJioSTB-Systemless** (WebUI + MicroACS) while the STB is on stock firmware.

### 1.1 Start the upstream toolkit

1. Download and extract [OpenJioSTB-Systemless](https://github.com/themayankraut/OpenJioSTB-Systemless) on the Windows PC.
2. Run `start_toolkit.bat` as Administrator.
3. The WebUI opens at `http://127.0.0.1:8766`.

### 1.2 Unlock ADB over Ethernet (MicroACS)

1. Connect the Ethernet cable directly between the PC and the STB.
2. In the **TR-069 MicroACS** panel choose:
   - Series: **JMS (Housekeeping-PoC)** for `JMSC200A`
   - PC IP: `192.168.10.1`
   - STB IP: `192.168.10.2`
3. Click **Start MicroACS**.
4. Power-cycle the STB and wait 30-90 seconds until the console reports that the STB received `192.168.10.2` and ADB is unlocked.
5. Click **Connect** (`192.168.10.2:5555`) then **Probe**. Confirm the model, build and active slot appear.
6. You can click **Stop** on MicroACS after the ADB connection is established.

### 1.3 Run the unlock stage

In the **Systemless Pipeline** panel, run the stages in order:

- **Stage 1 - Unlock & Permissive:** sets the bootloader unlock state (`lock=10100000`), `EnableSelinux=permissive` and `otg_device=1` through the upstream exploit and `bootenv.jar`. The STB reboots. Wait about 30 seconds, then **Connect** and **Probe** again.
- **Stage 2 - Backup Stock Boot:** backs up the original `boot<slot>.img`, plus `bootup.bmp` and `logo.img`. Do not skip this; it is your rescue path and is also used for root patching.
- **Stage 3 - Patch & Flash Magisk:** patches the backed-up stock boot image on-device with Magisk (`KEEPVERITY=true`), flashes it with readback verification, populates `/data/adb/magisk`, installs Magisk Manager, and optionally applies a stock-matched boot logo. The STB reboots with Magisk root active.

### 1.4 Verify unlock and root

After the STB boots, reconnect ADB (Ethernet `192.168.10.2:5555` or network ADB) and check:

```bash
adb -s 192.168.10.2:5555 shell getprop ro.boot.vbmeta.device_state
adb -s 192.168.10.2:5555 shell getenforce
adb shell magisk -v
adb shell su -c id
```

Expected: bootloader state `unlocked`, SELinux `Permissive`, a Magisk version string, and `uid=0(root)` from `su`.

Then take a full stock partition backup once rooted ADB is available:

```bash
python jmscflash.py backup --target 192.168.10.2:5555 --out backups
```

Keep the backup folder somewhere safe. `super.img`, `boot_<slot>.img`, `vbmeta_<slot>.img`, `vendor_boot_<slot>.img`, `dtbo_<slot>.img`, `env.img` and `factory.img` are the important rescue files.

### 1.5 Optional: check with this toolkit

```bash
python jmscflash.py root-status --target 192.168.1.180:5555
```

The command uses rooted ADB (enable **Developer options -> Rooted debugging** on LineageOS) and prints the device build, slot, bootloader state, SELinux, `su` path, Magisk version and installed Magisk modules.

---

## 2. Rooting after LineageOS (optional/manual)

The safest order is: unlock and root on stock, then flash LineageOS. This toolkit's `flash-lineage`, `flash-gapps` and `prepare-vbmeta` commands never write to `boot_<slot>`, so a Magisk-patched stock boot image that is already in place stays there. Note that the **data wipe from recovery removes `/data/adb` and all Magisk modules**, so you will need to reinstall the Magisk app and your modules after the first LineageOS boot (see section 3).

If your device is already on LineageOS and not rooted, root it manually with official Magisk:

1. Back up your current `boot_<slot>.img` from rooted ADB or fastbootd (keep this stock copy).
2. Copy the boot image to the STB, open the official **Magisk** app, choose **Install -> Select and Patch a File**, and select your boot image.
3. Transfer the patched image back to the PC.
4. Flash **only** the matching boot partition for the active slot, for example:

   ```bash
   adb reboot fastboot
   fastboot flash boot_b magisk_patched_boot_b.img
   fastboot reboot
   ```

   Replace `_b` with your actual `current-slot` value. Do not mix slots and do not flash a patched image built from a different firmware or boot image.
5. Install the Magisk app on the STB, open it to complete setup, and verify with `python jmscflash.py root-status --target <stb-ip>:5555`.
6. If the device does not boot, restore your own backed-up stock `boot_<slot>.img` in fastbootd.

> These manual boot-image steps are intentionally **not** automated by `jmscflash.py`; the flashing commands in this toolkit keep the stock boot chain untouched by design. Use the upstream OpenJioSTB pipeline whenever possible.

---

## 3. Install Magisk modules

### 3.1 Before installing

- Make sure the module supports **Android 11 / 32-bit `armeabi-v7a` userspace** and your Magisk version.
- Keep a **bootloop protector** module (for example `jio_bootloop_protector` from OpenJioSTB-Systemless) installed and enabled. It disables other modules automatically after repeated failed boots.
- Do **not** install an Android TV GApps Magisk module on top of the fixed GApps images flashed by this toolkit; they would duplicate `product`/`system_ext` GApps content. Choose one GApps method.
- Module ZIPs are third-party files. Download them from their upstream authors and follow their licenses; this repository does not redistribute them.

### 3.2 Using the Magisk app

1. Copy the module `.zip` to the STB.
2. Open **Magisk -> Modules -> Install from storage**.
3. Select the ZIP, let Magisk install it, then reboot the STB.

### 3.3 Using this toolkit over rooted ADB

The `magisk-module` command pushes the ZIP to `/data/local/tmp`, runs the Magisk installer on-device, removes the temporary file, and optionally reboots:

```bash
python jmscflash.py magisk-module --target 192.168.1.180:5555 --zip path\to\module.zip
python jmscflash.py magisk-module --target 192.168.1.180:5555 --zip path\to\module.zip --reboot
```

Requirements: rooted ADB (on LineageOS enable **Developer options -> Rooted debugging**), a working Magisk installation detected by the script, and a valid module `.zip`. The interactive menu exposes the same helpers as:

- `[10] Check root / Magisk status (rooted ADB)`
- `[11] Install Magisk module ZIP (rooted ADB)`

### 3.4 Check installed modules

```bash
python jmscflash.py root-status --target 192.168.1.180:5555
```

The output lists each module's ID, name, version and the state read from `/data/adb/modules` (`enabled`, `disabled` when a `disable` file exists, or `remove` when a `remove` file exists).

To disable one module manually, create the `disable` flag over rooted ADB and reboot:

```bash
adb shell touch /data/adb/modules/<module-id>/disable
adb reboot
```

### 3.5 If a module causes a bootloop

- Use **Disable All Modules** in the upstream OpenJioSTB-Systemless toolkit if it is available, or remove the module flags over rooted/recovery ADB: create `remove` files or delete the module folders under `/data/adb/modules/`.
- From a rooted shell, `magisk --remove-modules` removes all installed modules and reboots.
- If Android never boots, restore your own stock `boot_<slot>.img` in fastbootd and use your `super.img` / full stock backup as needed.
- On stock firmwares, the upstream toolkit's **Full Stock Revert** removes Magisk modules/state, restores your boot image and logo, and reboots. On LineageOS, use your own backups and the steps in [FLASHING.md](FLASHING.md).

---

## 4. After flashing LineageOS

If you unlocked and rooted first, then ran the LineageOS + GApps flow:

1. The first boot still requires the recovery **Wipe data/factory reset** described in [FLASHING.md](FLASHING.md).
2. That wipe removes `/data/adb` (modules and Magisk settings). Reinstall the Magisk app and your module ZIPs after LineageOS boots.
3. Run `python jmscflash.py root-status --target <stb-ip>:5555` to confirm root and Magisk.
4. Reinstall only modules compatible with LineageOS 18.1 / Android 11 TV.
5. Keep the full stock backup and your stock `boot_<slot>.img` / `vbmeta_<slot>.img` safe for recovery.

---

## Credits

- **OpenJioSTB-Systemless** by `themayankraut` - MicroACS, bootloader unlock pipeline, Magisk root stages, module tooling and bootloop protector. See [docs/CREDITS.md](CREDITS.md).
- **Housekeeping-PoC** by `JFC-Group` - initial JMS TR-069 exploit research.
- **Magisk** by `topjohnwu` - root, magiskboot patching, module installation and `magisk --install-module`.
- **LineageOS** and **MindTheGapps** - ROM and GApps platforms referenced by this toolkit.
