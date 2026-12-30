# Credits and attribution

`jmsc200a-lineageos` is an independent, educational project by **Faizan-2005**. The Python code, manifest format, menu, command-line interface, and documentation in this repository were written for this project. It exists because of the work of many upstream projects and community contributors.

No ROM images, APKs, stock firmware dumps, DRM keys, serial numbers, or MAC addresses are distributed in this repository.

---

## Project author

- **Faizan-2005** — Python tooling, interactive menu, manifest-driven verification, documentation, and testing on a JMSC200A device.

---

## ROM and GApps projects

### LineageOS

- Project: **LineageOS**
- Website: https://lineageos.org
- GApps wiki: https://wiki.lineageos.org/gapps/
- Contribution: LineageOS 18.1 TV platform and the ROM images that this toolkit verifies and flashes.
- License/ownership: LineageOS and its contributors; all rights remain with them.

### MindTheGapps / Android TV GApps

- Project: **MindTheGapps**
- Website: https://mindthegapps.com/
- Repository mirror: https://gitlab.com/MindTheGapps/vendor_gapps
- Contribution: GApps package base used for Android TV 11; the fixed images referenced in `manifest.json` include the native libraries needed by Android TV media components.
- License/ownership: MindTheGapps and its contributors; all rights remain with them.

---

## Community tools and utilities

### ElectricEel

- Project: **ElectricEel**
- URL: https://github.com/cygnusx-1-org/electriceel
- Contribution: helper APK used during post-install setup (optional, supplied by the user in the `apks/` folder).
- License/ownership: cygnusx-1-org and ElectricEel contributors.

### OpenJioSTB-Systemless

- Project: **OpenJioSTB-Systemless**
- URL: https://github.com/themayankraut/OpenJioSTB-Systemless
- Contribution: upstream MicroACS ADB unlock, bootloader unlock/permissive pipeline, Magisk boot patching/root stages, bootloop protector, Magisk module tooling, and community documentation for Jio STB devices. This repository does not include its binaries, exploits, or module ZIPs; users obtain them from upstream. The documented unlock/root flow is described in [UNLOCK_AND_ROOT.md](UNLOCK_AND_ROOT.md).
- License/ownership: `themayankraut` and contributors; upstream is distributed under PolyForm Strict 1.0.0 (noncommercial). All rights remain with the upstream author.

### Magisk

- Project: **Magisk** (`topjohnwu/Magisk`)
- URL: https://github.com/topjohnwu/Magisk
- Contribution: root solution used for optional boot image patching (`KEEPVERITY=true`), `magisk --install-module` module installation, and `magisk --remove-modules` recovery. Magisk APKs, binaries, and module ZIPs are not included in this repository.
- License/ownership: `topjohnwu` and Magisk contributors.

### JFC-Group / Housekeeping-PoC

- Project: **Housekeeping-PoC**
- URL: https://github.com/JFC-Group/Housekeeping-PoC
- Contribution: initial JMS-series TR-069 exploit research used by the upstream OpenJioSTB-Systemless MicroACS unlock flow.
- License/ownership: JFC-Group and Housekeeping-PoC contributors.

### bootenv.jar / JioSTB-JMSD200A-Unlock

- Project: **4sudosu/JioSTB-JMSD200A-Unlock**
- URL: https://github.com/4sudosu/JioSTB-JMSD200A-Unlock
- File referenced: `bootenv.jar`
- Contribution: utility used to read and write Droidlogic uboot environment variables (for example `otg_device`, `hdmimode`, `outputmode`, `is.bestmode`) via `app_process`.
- License/ownership: 4sudosu and the JioSTB-JMSD200A-Unlock contributors. The jar is not included here; obtain it from the upstream project and respect its license.

### Android Platform Tools

- Project: **Android SDK Platform Tools (`adb`, `fastboot`)**
- URL: https://developer.android.com/tools/releases/platform-tools
- Contribution: host-side transport and fastbootd flashing commands.
- License/ownership: Google / Android Open Source Project.

### Amlogic / Droidlogic platform components

- `droidlogic.jar` and the `BootEnv` class live on the device and are referenced at runtime. They are not bundled in this repository.
- Android and Amlogic are trademarks of their respective owners. This project is independent and not endorsed by them.

---

## Helper APKs

The optional helper APKs installed by `post-install` are supplied by the user in `apks/`:

- `CornerClock.apk`
- `ElectricEel_stable_32.97.3_armeabi-v7a.apk` (ElectricEel, credited above)
- `JioBleMic.apk`
- `JioKeyMapper.apk`
- `VolumeOSD.apk`

These APKs are not part of this repository. Their copyright and licenses remain with their respective authors. If you redistribute them, keep their original notices and comply with their licenses.

---

## Community knowledge

Thanks to everyone in the Jio STB / Android TV modding community who documented partition layouts, fastbootd behaviour, recovery procedures, remote pairing tips, BLE stability observations, display/overscan experiments, and stock backup practices. Those shared findings made this project possible.

---

## Educational purpose

This repository is published **for educational and personal experimentation purposes only**. It is not an official Jio, Reliance, Google, LineageOS, MindTheGapps, Amlogic, or Droidlogic project. There is no warranty and no guarantee of fitness for any particular device, firmware version, or region.

If you fork or reuse this project, please keep this file and the upstream links intact, and do not remove the credit to **Faizan-2005** for the original Python toolkit and documentation.
