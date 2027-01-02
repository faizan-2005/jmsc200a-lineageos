#!/usr/bin/env python3
"""JMSC200A LineageOS 18.1 flashing toolkit.

Author: Faizan-2005
Purpose: educational, transparent command-line flashing for the Jio STB JMSC200A
(Amlogic S905X4 / ohm). The script never switches boot slots and refuses to flash
unless the image checksums match manifest.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

VERSION = "1.0.0"
AUTHOR = "Faizan-2005"
HERE = Path(__file__).resolve().parent
MANIFEST_PATH = HERE / "manifest.json"

DEFAULT_BOOTENV = [
    ("otg_device", "1"),
    ("EnableSelinux", "permissive"),
    ("hdmimode", "1080p60hz"),
    ("outputmode", "1080p60hz"),
    ("is.bestmode", "true"),
]


class ToolError(RuntimeError):
    pass


def human_size(value: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{value} B"
        value /= 1024.0
    return f"{value} B"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest() -> dict:
    if not MANIFEST_PATH.is_file():
        raise ToolError(f"manifest.json not found next to the script: {MANIFEST_PATH}")
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def resolve_asset_root(cli_value: Path | None) -> Path | None:
    if cli_value:
        return cli_value.expanduser().resolve()
    env_value = os.environ.get("JMSC200A_ASSET_ROOT")
    if env_value:
        return Path(env_value).expanduser().resolve()
    candidates = [Path.cwd() / "images", HERE / "images", HERE.parent]
    if HERE.parent.parent != HERE.parent:
        candidates.append(HERE.parent.parent / "JMSC200A_LineageOS18.1_Share")
    for candidate in candidates:
        if candidate.is_dir() and (
            (candidate / "lineage_os_18.1_v2").is_dir()
            or (candidate / "gapps_atv_fixed").is_dir()
        ):
            return candidate.resolve()
    return None


def clean_fastboot_line(line: str) -> str:
    line = line.strip()
    return re.sub(r"^(?:\(bootloader\)|INFO|OKAY)\s+", "", line)


def compact_output(text: str) -> str:
    lines = [clean_fastboot_line(line) for line in text.splitlines()]
    return " | ".join(line for line in lines if line)


class Bridge:
    def __init__(self, adb: str, fastboot: str, serial: str | None = None):
        self.adb = adb
        self.fastboot = fastboot
        self.serial = serial

    def run_raw(self, argv: list[str], timeout: int = 120, input_text: str | None = None, check: bool = True) -> tuple[int, str]:
        try:
            completed = subprocess.run(
                argv,
                input=input_text,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except FileNotFoundError as exc:
            raise ToolError(f"Executable not found: {argv[0]}") from exc
        except subprocess.TimeoutExpired as exc:
            raise ToolError(f"Timed out after {timeout}s: {' '.join(argv)}") from exc
        output = completed.stdout or ""
        if check and completed.returncode != 0:
            raise ToolError(f"Command failed (exit {completed.returncode}): {' '.join(argv)}\n{output.strip()}")
        return completed.returncode, output

    def run_adb(self, args: list[str], target: str | None = None, timeout: int = 120, input_text: str | None = None, check: bool = True) -> str:
        chosen = target if target is not None else self.serial
        argv = [self.adb]
        if chosen:
            argv += ["-s", chosen]
        argv += args
        return self.run_raw(argv, timeout=timeout, input_text=input_text, check=check)[1]

    def run_fastboot(self, args: list[str], timeout: int = 240, check: bool = True) -> str:
        argv = [self.fastboot]
        if self.serial:
            argv += ["-s", self.serial]
        argv += args
        return self.run_raw(argv, timeout=timeout, check=check)[1]

    def adb_devices(self) -> list[str]:
        _, output = self.run_raw([self.adb, "devices", "-l"], timeout=15, check=False)
        devices = []
        for line in output.splitlines()[1:]:
            line = line.strip()
            if not line or line.startswith("*"):
                continue
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
        return devices

    def fastboot_devices(self) -> list[str]:
        _, output = self.run_raw([self.fastboot, "devices"], timeout=15, check=False)
        devices = []
        for line in output.splitlines():
            parts = line.strip().split()
            if parts:
                devices.append(parts[0])
        return devices

    def getvar(self, name: str, timeout: int = 15) -> str:
        output = self.run_fastboot(["getvar", name], timeout=timeout, check=False)
        for line in output.splitlines():
            cleaned = clean_fastboot_line(line)
            if cleaned.lower().startswith(f"{name.lower()}:"):
                return cleaned.split(":", 1)[1].strip()
        if "not found" in output.lower() or "unknown" in output.lower():
            return ""
        raise ToolError(f"Could not read fastboot variable '{name}'. Is the device in fastbootd?\n{output.strip()}")

    def getvar_all(self, timeout: int = 30) -> str:
        output = self.run_fastboot(["getvar", "all"], timeout=timeout, check=False)
        return "\n".join(clean_fastboot_line(line) for line in output.splitlines())

    def adb_root_session(self, target: str | None = None) -> str:
        chosen = target if target is not None else self.serial
        if not chosen and len(self.adb_devices()) != 1:
            raise ToolError("Select an ADB device with --serial/--target (IP:5555 or serial).")
        self.run_adb(["root"], target=chosen, timeout=30, check=False)
        time.sleep(2)
        if chosen and ":" in chosen:
            self.run_raw([self.adb, "connect", chosen], timeout=15, check=False)
        deadline = time.time() + 45
        while time.time() < deadline:
            argv = [self.adb]
            if chosen:
                argv += ["-s", chosen]
            argv += ["get-state"]
            _, output = self.run_raw(argv, timeout=10, check=False)
            if "device" in output:
                break
            time.sleep(1)
        else:
            raise ToolError("ADB device did not come back after 'adb root'. Reconnect and retry.")
        uid = self.run_adb(["shell", "id -u"], target=chosen, timeout=15).strip()
        if uid != "0":
            raise ToolError("Root ADB is required. Enable Developer options -> Rooted debugging, then retry.")
        return chosen

    def shell_script(self, target: str, script: str, timeout: int = 60) -> str:
        return self.run_adb(["shell", "sh"], target=target, timeout=timeout, input_text=script)


def verify_group(manifest: dict, group: str, asset_root: Path | None) -> tuple[dict, list[tuple[dict, Path]]]:
    if asset_root is None:
        raise ToolError(
            "Asset folder not found. Put the image folders under ./images/ or pass --asset-root.\n"
            "Expected layout: <asset-root>/lineage_os_18.1_v2/ and <asset-root>/gapps_atv_fixed/"
        )
    if group not in manifest["groups"]:
        raise ToolError(f"Unknown image group '{group}'.")
    spec = manifest["groups"][group]
    base = asset_root / spec["root"]
    print(f"[verify] {group}: {base}")
    resolved: list[tuple[dict, Path]] = []
    for item in spec["items"]:
        path = base / item["file"]
        if not path.is_file():
            raise ToolError(f"Missing image: {path}")
        actual_size = path.stat().st_size
        if actual_size != item["file_size"]:
            raise ToolError(
                f"Size mismatch for {item['file']}: expected {item['file_size']} bytes, got {actual_size}."
            )
        print(f"  hashing {item['file']} ({human_size(actual_size)}) ...", flush=True)
        actual_hash = sha256_file(path)
        if actual_hash != item["sha256"]:
            raise ToolError(
                f"SHA-256 mismatch for {item['file']}.\n  expected: {item['sha256']}\n  actual:   {actual_hash}"
            )
        print(f"  OK {item['file']}")
        resolved.append((item, path))
    return spec, resolved


def require_confirmation(args: argparse.Namespace, prompt: str) -> None:
    if args.yes:
        return
    if not sys.stdin.isatty():
        raise ToolError("Refusing to continue without a terminal. Pass --yes to confirm non-interactively.")
    answer = input(f"{prompt}\nType YES to continue: ").strip()
    if answer != "YES":
        raise ToolError("Aborted by user.")


def fastboot_preflight(bridge: Bridge) -> str:
    if not bridge.fastboot_devices():
        raise ToolError("No fastboot device found. Run 'adb reboot fastboot' and check USB/otg_device=1.")
    if bridge.getvar("is-userspace").lower() != "yes":
        raise ToolError("Device is not in userspace fastbootd. Boot into fastbootd first.")
    if bridge.getvar("unlocked").lower() != "yes":
        raise ToolError("Bootloader is not unlocked; refusing to continue.")
    product = bridge.getvar("product")
    if not re.search(r"\bohm\b", product):
        raise ToolError(f"Unexpected product '{product}'. This toolkit is only for JMSC200A (ohm).")
    snapshot = bridge.getvar("snapshot-update-status")
    if snapshot.lower() != "none":
        raise ToolError(
            f"Unsafe snapshot state '{snapshot}'. Run 'fastboot snapshot-update cancel' and retry when it is 'none'."
        )
    slot = bridge.getvar("current-slot").strip().lower()
    if slot not in ("a", "b"):
        raise ToolError(f"Could not determine active slot: '{slot}'")
    print(f"[preflight] fastbootd OK, product={product}, active slot=_{slot}, snapshot={snapshot}")
    return slot


def has_logical(all_vars: str, partition: str) -> bool:
    return re.search(rf"is-logical:{re.escape(partition)}:\s*yes\b", all_vars) is not None


def cmd_manifest(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    print(f"{manifest['project']} v{VERSION} - manifest schema {manifest['schema']}")
    print(f"Author: {manifest['author']} (educational use only)")
    device = manifest["device"]
    print(f"Target: {device['model']} / {device['codename']} / {device['soc']} / {device['target_rom']}\n")
    for group, spec in manifest["groups"].items():
        print(f"[{group}] root={spec['root']} mode={spec['mode']}")
        for item in spec["items"]:
            print(
                f"  {item['file']:<28} -> {item['partition']:<10} "
                f"part={item['partition_size']:>10} file={item['file_size']:>10} "
                f"sha256={item['sha256'][:16]}..."
            )
        print()
    print(f"Backup partitions listed: {len(manifest['backup_partitions'])}")
    return 0


def download_file(url: str, dest: Path, expected_size: int, expected_hash: str) -> None:
    partial = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": f"jmscflash/{VERSION}"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, partial.open("wb") as handle:
            total = int(response.headers.get("Content-Length") or expected_size)
            done = 0
            last_print = 0.0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last_print >= 0.25 or done == total:
                    percent = f"{done * 100 / total:5.1f}%" if total else human_size(done)
                    sys.stdout.write(f"\r  {dest.name}: {percent} ({human_size(done)})")
                    sys.stdout.flush()
                    last_print = now
            sys.stdout.write("\n")
            sys.stdout.flush()
        actual_size = partial.stat().st_size
        if expected_size and actual_size != expected_size:
            raise ToolError(
                f"Downloaded size mismatch for {dest.name}: expected {expected_size} bytes, got {actual_size}."
            )
        print(f"  verifying {dest.name} ...", flush=True)
        actual_hash = sha256_file(partial)
        if expected_hash and actual_hash != expected_hash:
            raise ToolError(
                f"SHA-256 mismatch for downloaded {dest.name}.\n"
                f"  expected: {expected_hash}\n  actual:   {actual_hash}"
            )
        partial.replace(dest)
    except KeyboardInterrupt:
        partial.unlink(missing_ok=True)
        print()
        raise
    except ToolError:
        partial.unlink(missing_ok=True)
        raise
    except urllib.error.HTTPError as exc:
        partial.unlink(missing_ok=True)
        raise ToolError(f"Download failed for {dest.name}: HTTP {exc.code} {exc.reason} ({url})") from exc
    except (urllib.error.URLError, OSError) as exc:
        partial.unlink(missing_ok=True)
        raise ToolError(f"Download failed for {dest.name}: {exc}") from exc


def extract_zip_member(archive: zipfile.ZipFile, member_name: str, dest: Path, expected_size: int, expected_hash: str) -> None:
    try:
        info = archive.getinfo(member_name)
    except KeyError as exc:
        raise ToolError(f"Release archive is missing expected entry: {member_name}") from exc
    partial = dest.with_name(dest.name + ".part")
    digest = hashlib.sha256()
    done = 0
    try:
        with archive.open(info) as source, partial.open("wb") as handle:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                digest.update(chunk)
                done += len(chunk)
        if done != expected_size:
            raise ToolError(
                f"Extracted size mismatch for {dest.name}: expected {expected_size} bytes, got {done}."
            )
        actual_hash = digest.hexdigest()
        if actual_hash != expected_hash:
            raise ToolError(
                f"SHA-256 mismatch for extracted {dest.name}.\n"
                f"  expected: {expected_hash}\n  actual:   {actual_hash}"
            )
        partial.replace(dest)
    except Exception:
        partial.unlink(missing_ok=True)
        raise


def cmd_download(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    release = manifest.get("release") or {}
    base_url = str(release.get("url") or "").rstrip("/")
    if not base_url:
        raise ToolError("manifest.json has no release.url entry; cannot download images.")
    asset_root = resolve_asset_root(args.asset_root)
    if asset_root is None:
        asset_root = HERE / "images"
        print(f"[download] No asset root found; using {asset_root}")
    asset_root.mkdir(parents=True, exist_ok=True)
    groups = list(manifest["groups"]) if args.group == "all" else [args.group]
    print(f"[download] Release {release.get('tag', '?')} -> {base_url}")
    print(f"[download] Destination asset root: {asset_root}")
    downloaded = 0
    skipped = 0
    pending: list[tuple[dict, dict, Path]] = []
    for group in groups:
        spec = manifest["groups"][group]
        dest_dir = asset_root / spec["root"]
        dest_dir.mkdir(parents=True, exist_ok=True)
        for item in spec["items"]:
            dest = dest_dir / item["file"]
            expected_size = item["file_size"]
            expected_hash = item["sha256"].lower()
            if dest.is_file() and not args.force:
                if dest.stat().st_size == expected_size and sha256_file(dest) == expected_hash:
                    print(f"[skip] {item['file']} already present and verified")
                    skipped += 1
                    continue
                print(f"[download] {item['file']} exists but does not match the manifest; downloading again")
            pending.append((spec, item, dest))
    archive_name = str(release.get("archive") or "").strip()
    if pending and archive_name:
        archive_path = asset_root / archive_name
        archive_url = f"{base_url}/{archive_name}"
        archive_size = int(release.get("archive_size") or 0)
        archive_hash = str(release.get("archive_sha256") or "").lower()
        size_text = human_size(archive_size) if archive_size else "unknown size"
        print(f"[download] Archive {archive_name} ({size_text}) <- {archive_url}")
        try:
            download_file(archive_url, archive_path, archive_size, archive_hash)
            with zipfile.ZipFile(archive_path) as archive:
                for spec, item, dest in pending:
                    member_name = f"images/{spec['root']}/{item['file']}"
                    print(f"[extract] {member_name} -> {dest}")
                    extract_zip_member(
                        archive,
                        member_name,
                        dest,
                        item["file_size"],
                        item["sha256"].lower(),
                    )
                    print(f"  OK {item['file']}")
                    downloaded += 1
        except zipfile.BadZipFile as exc:
            raise ToolError(f"Downloaded archive is not a valid ZIP file: {archive_path.name}") from exc
        finally:
            archive_path.unlink(missing_ok=True)
    elif pending:
        for spec, item, dest in pending:
            url = f"{base_url}/{item['file']}"
            print(f"[download] {item['file']} ({human_size(item['file_size'])}) <- {url}")
            download_file(url, dest, item["file_size"], item["sha256"].lower())
            print(f"  OK {item['file']} -> {dest}")
            downloaded += 1
    print(f"\n[download] Done: {downloaded} downloaded, {skipped} skipped. Asset root: {asset_root}")
    return 0


def cmd_doctor(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    print(f"jmscflash {VERSION} by {AUTHOR} - educational use only")
    status = 0
    for label, exe in (("adb", args.adb), ("fastboot", args.fastboot)):
        found = shutil.which(exe)
        if found:
            print(f"  {label:<8} OK   {found}")
        else:
            print(f"  {label:<8} MISSING (install Android Platform Tools / add to PATH)")
            status = 1
    asset_root = resolve_asset_root(args.asset_root)
    if asset_root:
        print(f"  assets   OK   {asset_root}")
        for group, spec in manifest["groups"].items():
            base = asset_root / spec["root"]
            missing = [item["file"] for item in spec["items"] if not (base / item["file"]).is_file()]
            if missing:
                print(f"    {group}: missing {', '.join(missing)}")
            else:
                print(f"    {group}: all image files present")
    else:
        print("  assets   NOT FOUND (use --asset-root or place folders in ./images/)")
    try:
        adb_list = bridge.adb_devices()
        print(f"  adb devices: {', '.join(adb_list) if adb_list else '(none)'}")
    except ToolError as exc:
        print(f"  adb devices: error - {exc}")
    try:
        fb_list = bridge.fastboot_devices()
        print(f"  fastboot devices: {', '.join(fb_list) if fb_list else '(none)'}")
    except ToolError as exc:
        print(f"  fastboot devices: error - {exc}")
    print("  Tip: backup first, never switch slots, and keep stock boot/vendor untouched.")
    return status


def cmd_backup(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    target = args.serial
    if not target:
        devices = bridge.adb_devices()
        if len(devices) != 1:
            raise ToolError("Pass --target/--serial for backup (example: --target 192.168.1.180:5555).")
        target = devices[0]
    outdir = Path(args.out).expanduser().resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    print(f"[backup] target={target} out={outdir}")
    target = bridge.adb_root_session(target)
    partitions = (
        [p.strip() for p in args.partitions.split(",") if p.strip()]
        if args.partitions
        else list(manifest["backup_partitions"])
    )
    records: list[tuple[str, int, str]] = []
    errors: list[tuple[str, str]] = []
    for name in partitions:
        remote = None
        for candidate in (f"/dev/block/by-name/{name}", f"/dev/block/{name}"):
            answer = bridge.run_adb(
                ["shell", f"[ -e {candidate} ] && echo yes"],
                target=target,
                timeout=15,
                check=False,
            )
            if "yes" in answer:
                remote = candidate
                break
        if not remote:
            print(f"  SKIP {name}: block node not found")
            errors.append((name, "block node not found"))
            continue
        dest = outdir / f"{name}.img"
        print(f"  reading {name} ({remote}) ...", flush=True)
        argv = [args.adb, "-s", target, "exec-out", "cat", remote]
        try:
            with dest.open("wb") as handle:
                completed = subprocess.run(argv, stdout=handle, stderr=subprocess.PIPE, timeout=args.timeout)
        except subprocess.TimeoutExpired:
            errors.append((name, f"timeout after {args.timeout}s"))
            print(f"  FAIL {name}: timeout")
            continue
        if completed.returncode != 0:
            message = completed.stderr.decode("utf-8", errors="replace").strip()
            errors.append((name, message or f"exit {completed.returncode}"))
            print(f"  FAIL {name}: {message or completed.returncode}")
            continue
        size = dest.stat().st_size
        print(f"    hashing ...", flush=True)
        digest = sha256_file(dest)
        records.append((name, size, digest))
        print(f"  OK   {name}.img  {human_size(size)}  {digest[:16]}...")
    sums_path = outdir / "SHA256SUMS.txt"
    sums_path.write_text(
        "".join(f"{digest}  {name}.img\n" for name, _, digest in records),
        encoding="utf-8",
    )
    info_lines = [
        f"backup_time_utc={time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}",
        f"target_model={bridge.run_adb(['shell', 'getprop', 'ro.product.model'], target=target, check=False).strip()}",
        f"slot={bridge.run_adb(['shell', 'getprop', 'ro.boot.slot_suffix'], target=target, check=False).strip()}",
        f"build={bridge.run_adb(['shell', 'getprop', 'ro.build.display.id'], target=target, check=False).strip()}",
        f"files={len(records)}",
        f"skipped_or_failed={len(errors)}",
    ]
    for name, reason in errors:
        info_lines.append(f"error[{name}]={reason}")
    (outdir / "backup_info.txt").write_text("\n".join(info_lines) + "\n", encoding="utf-8")
    print(f"[backup] wrote {len(records)} images + SHA256SUMS.txt + backup_info.txt")
    if errors:
        print(f"[backup] {len(errors)} partition(s) were skipped/failed; see backup_info.txt")
    return 0 if records else 1


def cmd_vbmeta(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    image = Path(args.image).expanduser().resolve()
    if not image.is_file():
        raise ToolError(f"vbmeta image not found: {image}")
    slot = fastboot_preflight(bridge)
    print(
        f"[vbmeta] About to flash vbmeta_{slot} with verity/verification disabled.\n"
        "Use only your own stock backup of vbmeta for this slot. Example:\n"
        f"  fastboot flash --disable-verity --disable-verification vbmeta_{slot} {image}"
    )
    require_confirmation(args, "This changes AVB metadata on the active slot.")
    output = bridge.run_fastboot(
        ["flash", "--disable-verity", "--disable-verification", f"vbmeta_{slot}", str(image)],
        timeout=120,
    )
    print(f"  {compact_output(output)}")
    print(f"[vbmeta] Done. Reboot once and confirm stock/current ROM still boots before flashing LineageOS.")
    return 0


def cmd_flash_lineage(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    asset_root = resolve_asset_root(args.asset_root)
    _, resolved = verify_group(manifest, "lineage", asset_root)
    slot = fastboot_preflight(bridge)
    other = "b" if slot == "a" else "a"
    all_vars = bridge.getvar_all()
    for required in (f"vendor_{slot}", f"odm_{slot}"):
        if not has_logical(all_vars, required):
            raise ToolError(
                f"Logical partition '{required}' is missing. Do not continue; restore your stock super backup first."
            )
    print(
        f"\n[plan] Replace system_{slot}, system_ext_{slot}, product_{slot} with LineageOS 18.1 TV.\n"
        f"       Stock vendor_{slot}, odm_{slot}, boot_{slot}, vendor_boot_{slot}, dtbo_{slot}, env and factory stay untouched.\n"
        f"       Active slot remains _{slot}; slot switching is never attempted."
    )
    require_confirmation(args, "This deletes the old logical OS partitions on the active slot and flashes LineageOS.")
    deletion_order = [
        f"system_{slot}-cow",
        f"system_{other}-cow",
        f"system_{slot}",
        f"product_{slot}",
        f"system_ext_{slot}",
        f"system_{other}",
        f"product_{other}",
        f"system_ext_{other}",
    ]
    print("\n[1/3] Deleting old logical OS/COW partitions where present")
    for partition in deletion_order:
        if has_logical(all_vars, partition):
            print(f"  delete {partition}")
            bridge.run_fastboot(["delete-logical-partition", partition], timeout=60)
    print("\n[2/3] Creating logical partitions and flashing LineageOS images")
    for item, path in resolved:
        part = f"{item['partition']}_{slot}"
        print(f"  create {part} ({item['partition_size']} bytes)")
        bridge.run_fastboot(["create-logical-partition", part, str(item["partition_size"])], timeout=60)
        print(f"  flash  {part} <- {item['file']}")
        output = bridge.run_fastboot(["flash", part, str(path)], timeout=600)
        print(f"    {compact_output(output)}")
    print("\n[3/3] Keeping active slot unchanged")
    bridge.run_fastboot(["set_active", slot], timeout=30)
    print(f"\n[lineage] Flash complete on slot _{slot}.")
    print("MANDATORY NEXT STEP: on the TV fastbootd menu choose Enter recovery -> Wipe data/factory reset -> Reboot system now.")
    print("Do NOT boot straight into Android before wiping data.")
    return 0


def cmd_flash_gapps(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    asset_root = resolve_asset_root(args.asset_root)
    _, resolved = verify_group(manifest, "gapps", asset_root)
    slot = fastboot_preflight(bridge)
    all_vars = bridge.getvar_all()
    for required in (f"product_{slot}", f"system_ext_{slot}"):
        if not has_logical(all_vars, required):
            raise ToolError(
                f"Logical partition '{required}' is missing. Flash LineageOS first and boot it once before GApps."
            )
    print(
        f"\n[plan] Resize and replace product_{slot} and system_ext_{slot} with the supplied GApps images.\n"
        "       No data wipe is needed after this step."
    )
    require_confirmation(args, "The GApps images will replace product and system_ext on the active slot.")
    print("\n[1/1] Resizing logical partitions and flashing GApps images")
    for item, path in resolved:
        part = f"{item['partition']}_{slot}"
        print(f"  resize {part} -> {item['partition_size']} bytes")
        bridge.run_fastboot(["resize-logical-partition", part, str(item["partition_size"])], timeout=60)
        print(f"  flash  {part} <- {item['file']}")
        output = bridge.run_fastboot(["flash", part, str(path)], timeout=600)
        print(f"    {compact_output(output)}")
    print(f"\n[gapps] Flash complete on slot _{slot}. Run 'fastboot reboot' to boot LineageOS with GApps.")
    return 0


def parse_bootenv_settings(raw_settings: list[str] | None) -> list[tuple[str, str]]:
    if not raw_settings:
        return list(DEFAULT_BOOTENV)
    parsed: list[tuple[str, str]] = []
    for entry in raw_settings:
        if "=" not in entry:
            raise ToolError(f"Invalid --set value '{entry}'; expected key=value.")
        key, value = entry.split("=", 1)
        if not key:
            raise ToolError(f"Invalid --set value '{entry}'; key is empty.")
        parsed.append((key, value))
    return parsed


def apply_bootenv(bridge: Bridge, target: str, jar_path: Path, settings: list[tuple[str, str]]) -> None:
    if not jar_path.is_file():
        raise ToolError(f"bootenv.jar not found: {jar_path}")
    remote_jar = "/data/local/tmp/jmsc_bootenv.jar"
    bridge.run_adb(["push", str(jar_path), remote_jar], target=target, timeout=60)
    base = f"CLASSPATH={remote_jar}:/vendor/framework/droidlogic.jar /system/bin/app_process / BootEnv"
    try:
        for key, value in settings:
            command = f"{base} set {shlex.quote(key)} {shlex.quote(value)}"
            output = bridge.run_adb(["shell", command], target=target, timeout=30)
            print(f"  set {key}={value}  {output.strip()}")
        for key, _ in settings:
            output = bridge.run_adb(["shell", f"{base} read {shlex.quote(key)}"], target=target, timeout=30, check=False)
            print(f"  read {key}: {output.strip() or '(no output)'}")
    finally:
        bridge.run_adb(["shell", f"rm -f {remote_jar}"], target=target, timeout=15, check=False)


def cmd_bootenv(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    target = bridge.adb_root_session(args.serial)
    settings = parse_bootenv_settings(args.set)
    jar_path = Path(args.jar).expanduser().resolve()
    print(f"[bootenv] target={target} jar={jar_path}")
    apply_bootenv(bridge, target, jar_path, settings)
    print("[bootenv] Done. A full reboot is required for uboot environment values to take effect.")
    return 0


MAGISK_LOOKUP_SH = """MAGISK=""
if command -v magisk >/dev/null 2>&1; then
  MAGISK="magisk"
elif [ -x /system/bin/magisk ]; then
  MAGISK="/system/bin/magisk"
elif [ -x /data/adb/magisk/magisk64 ]; then
  MAGISK="/data/adb/magisk/magisk64"
elif [ -x /data/adb/magisk/magisk32 ]; then
  MAGISK="/data/adb/magisk/magisk32"
elif [ -x /debug_ramdisk/magisk ]; then
  MAGISK="/debug_ramdisk/magisk"
fi
"""


def cmd_root_status(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    target = bridge.adb_root_session(args.serial)
    print(f"[root-status] target={target}")
    script = (
        'echo "model=$(getprop ro.product.model)"\n'
        'echo "device=$(getprop ro.product.device)"\n'
        'echo "android=$(getprop ro.build.version.release)"\n'
        'echo "lineage=$(getprop ro.lineage.version)"\n'
        'echo "slot=$(getprop ro.boot.slot_suffix)"\n'
        'echo "boot_state=$(getprop ro.boot.vbmeta.device_state)"\n'
        'echo "verified_boot=$(getprop ro.boot.verifiedbootstate)"\n'
        'echo "selinux=$(getenforce 2>/dev/null || true)"\n'
        'echo "su_path=$(command -v su 2>/dev/null || true)"\n'
        + MAGISK_LOOKUP_SH
        + 'if [ -n "$MAGISK" ]; then\n'
        '  echo "magisk_path=$MAGISK"\n'
        '  echo "magisk_version=$($MAGISK -v 2>&1 | head -n 1)"\n'
        '  echo "magisk_code=$($MAGISK -V 2>&1 | head -n 1)"\n'
        'else\n'
        '  echo "magisk_path="\n'
        'fi\n'
        'if [ -d /data/adb/modules ]; then\n'
        '  for d in /data/adb/modules/*; do\n'
        '    [ -d "$d" ] || continue\n'
        '    id=""; name=""; version=""\n'
        '    p="$d/module.prop"\n'
        '    if [ -f "$p" ]; then\n'
        '      while IFS="=" read -r k v; do\n'
        '        case "$k" in\n'
        '          id) id="$v" ;;\n'
        '          name) name="$v" ;;\n'
        '          version) version="$v" ;;\n'
        '        esac\n'
        '      done < "$p"\n'
        '    fi\n'
        '    state="enabled"\n'
        '    [ -f "$d/disable" ] && state="disabled"\n'
        '    [ -f "$d/remove" ] && state="remove"\n'
        '    printf "module=%s\\t%s\\t%s\\t%s\\n" "${id:-$(basename "$d")}" "${name:-?}" "${version:-?}" "$state"\n'
        '  done\n'
        'fi\n'
        'true\n'
    )
    output = bridge.shell_script(target, script, timeout=60)
    values: dict[str, str] = {}
    modules: list[list[str]] = []
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith("module="):
            parts = line[len("module="):].split("\t")
            while len(parts) < 4:
                parts.append("?")
            modules.append(parts)
        elif "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    print(
        f"  device: {values.get('model') or '?'} / {values.get('device') or '?'} / "
        f"Android {values.get('android') or '?'}"
    )
    if values.get("lineage"):
        print(f"  LineageOS: {values['lineage']}")
    print(f"  slot: {values.get('slot') or '?'}   boot_state: {values.get('boot_state') or '?'}   "
          f"verified_boot: {values.get('verified_boot') or '?'}   selinux: {values.get('selinux') or '?'}")
    su_path = values.get("su_path") or ""
    print(f"  su binary: {su_path or 'not found'}")
    magisk_path = values.get("magisk_path") or ""
    if magisk_path:
        version = values.get("magisk_version") or "?"
        code = values.get("magisk_code") or "?"
        print(f"  Magisk: {version} (code {code}) at {magisk_path}")
    else:
        print("  Magisk: not detected")
    print(f"  Magisk modules: {len(modules)}")
    for module_id, name, version, state in modules:
        print(f"    - {module_id} | {name} | {version} | {state}")
    if not magisk_path:
        print("  Hint: bootloader unlock / Magisk root are documented in docs/UNLOCK_AND_ROOT.md")
    return 0


def cmd_magisk_module(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    zip_path = Path(args.zip).expanduser().resolve()
    if not zip_path.is_file():
        raise ToolError(f"Magisk module ZIP not found: {zip_path}")
    if zip_path.suffix.lower() != ".zip":
        raise ToolError(f"Magisk modules must be .zip files: {zip_path}")
    target = bridge.adb_root_session(args.serial)
    print(f"[magisk-module] target={target} zip={zip_path}")
    remote = "/data/local/tmp/jmscflash_module.zip"
    bridge.run_adb(["push", str(zip_path), remote], target=target, timeout=600)
    script = (
        MAGISK_LOOKUP_SH
        + 'if [ -z "$MAGISK" ]; then\n'
        '  echo "MAGISK_NOT_FOUND"\n'
        '  exit 0\n'
        'fi\n'
        '"$MAGISK" --install-module ' + remote + '\n'
    )
    try:
        output = bridge.shell_script(target, script, timeout=600)
    finally:
        bridge.run_adb(["shell", f"rm -f {remote}"], target=target, timeout=15, check=False)
    clean = output.strip()
    if clean:
        print(clean)
    if "MAGISK_NOT_FOUND" in clean:
        raise ToolError("Magisk is not installed or not in PATH on the device. See docs/UNLOCK_AND_ROOT.md")
    lowered = clean.lower()
    if "installation failed" in lowered or "install failed" in lowered:
        raise ToolError(f"Magisk reported a module installation failure for {zip_path.name}.")
    print(f"[magisk-module] Installed {zip_path.name}. A reboot activates the module.")
    if args.reboot:
        print("[magisk-module] Rebooting device...")
        bridge.run_adb(["reboot"], target=target, timeout=30, check=False)
    else:
        print(f"[magisk-module] Run: adb -s {target} reboot")
    return 0


def cmd_post_install(args: argparse.Namespace, bridge: Bridge, manifest: dict) -> int:
    target = bridge.adb_root_session(args.serial)
    print(f"[post-install] target={target}")
    if not args.skip_ble:
        print("\n[1/6] BLE remote stability setup")
        script = (
            "mkdir -p /data/vendor/bluetooth || true\n"
            "chown bluetooth:bluetooth /data/vendor/bluetooth || true\n"
            "chmod 0770 /data/vendor/bluetooth || true\n"
            "restorecon -R /data/vendor/bluetooth 2>/dev/null || true\n"
            "settings put global wifi_scan_always_enabled 0\n"
            "true\n"
        )
        bridge.shell_script(target, script)
        print("  done")
    if not args.skip_cec:
        print("\n[2/6] HDMI-CEC single power button setup")
        script = (
            "settings put global hdmi_control_enabled 1\n"
            "settings put global hdmi_control_auto_device_off_enabled 1\n"
            "settings put global hdmi_control_auto_wakeup_enabled 1\n"
            "true\n"
        )
        bridge.shell_script(target, script)
        print("  done")
    if args.bootenv_jar:
        print("\n[3/6] Applying uboot environment preset")
        apply_bootenv(bridge, target, Path(args.bootenv_jar).expanduser().resolve(), list(DEFAULT_BOOTENV))
    else:
        print("\n[3/6] BootEnv skipped (no --bootenv-jar provided)")
    failures: list[str] = []
    if not args.skip_apks:
        print("\n[4/6] Installing helper APKs")
        asset_root = resolve_asset_root(args.asset_root)
        apk_dir = (
            Path(args.apks_dir).expanduser().resolve()
            if args.apks_dir
            else ((asset_root / "apks") if asset_root else None)
        )
        if not apk_dir or not apk_dir.is_dir():
            print(f"  WARNING: APK folder not found ({apk_dir}); skipping APK installs")
        else:
            apks = sorted(apk_dir.glob("*.apk"))
            if not apks:
                print(f"  WARNING: no .apk files in {apk_dir}")
            for apk in apks:
                output = bridge.run_adb(
                    ["install", "-r", "-g", str(apk)],
                    target=target,
                    timeout=300,
                    check=False,
                )
                success = "Success" in output
                print(f"  {'OK  ' if success else 'FAIL'} {apk.name}")
                if not success:
                    failures.append(apk.name)
                    print(f"       {output.strip().splitlines()[-1] if output.strip() else 'no output'}")
    else:
        print("\n[4/6] APK installation skipped")
    print("\n[5/6] Configuring permissions, accessibility, overlays and wake service")
    script = (
        "pm grant com.helper.jiokeys android.permission.READ_LOGS 2>/dev/null || true\n"
        "settings put secure enabled_accessibility_services com.helper.jiokeys/com.helper.jiokeys.KeyMapperService\n"
        "settings put secure accessibility_enabled 1\n"
        "pm grant com.helper.jioblemic android.permission.ACCESS_FINE_LOCATION 2>/dev/null || true\n"
        "pm grant com.helper.jioblemic android.permission.RECORD_AUDIO 2>/dev/null || true\n"
        "appops set com.helper.volumeosd SYSTEM_ALERT_WINDOW allow || true\n"
        "am start-foreground-service -n com.helper.volumeosd/.VolumeService || true\n"
        "appops set com.helper.cornerclock SYSTEM_ALERT_WINDOW allow || true\n"
        "dumpsys deviceidle whitelist +com.helper.cornerclock || true\n"
        "am start-foreground-service -n com.helper.cornerclock/.ClockService || true\n"
        "true\n"
    )
    bridge.shell_script(target, script)
    print("  done")
    print("\n[6/6] Reboot once so HDMI-CEC and boot environment changes take effect: adb reboot")
    if failures:
        raise ToolError(f"Some APKs failed to install: {', '.join(failures)}")
    return 0


COLOR_CODES = {
    "reset": "0",
    "bold": "1",
    "dim": "2",
    "red": "91",
    "green": "92",
    "yellow": "93",
    "blue": "94",
    "magenta": "95",
    "cyan": "96",
    "white": "97",
}
_COLOR_ENABLED = False


def enable_ansi() -> bool:
    global _COLOR_ENABLED
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        _COLOR_ENABLED = False
        return False
    if os.name == "nt":
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            if handle in (0, -1):
                _COLOR_ENABLED = False
                return False
            mode = ctypes.c_uint32()
            if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                _COLOR_ENABLED = False
                return False
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            _COLOR_ENABLED = False
            return False
    _COLOR_ENABLED = True
    return True


def paint(text: str, *styles: str) -> str:
    if not _COLOR_ENABLED:
        return text
    prefix = "".join(f"\033[{COLOR_CODES.get(style, '0')}m" for style in styles)
    return f"{prefix}{text}\033[0m"


def clear_screen() -> None:
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(paint(f"  {prompt}{suffix}: ", "cyan", "bold")).strip()
    except EOFError:
        return default
    return value or default


def menu_ns(**overrides: object) -> argparse.Namespace:
    base = {
        "asset_root": None,
        "adb": "adb",
        "fastboot": "fastboot",
        "serial": None,
        "yes": False,
    }
    base.update(overrides)
    return argparse.Namespace(**base)


def adb_default_target(bridge: Bridge, state: dict) -> str:
    if state.get("serial"):
        return str(state["serial"])
    try:
        devices = bridge.adb_devices()
    except ToolError:
        devices = []
    if devices:
        print(paint(f"  ADB devices: {', '.join(devices)}", "blue"))
    return devices[0] if len(devices) == 1 else ""


def fastboot_default_serial(bridge: Bridge, state: dict) -> str:
    if state.get("serial"):
        return str(state["serial"])
    try:
        devices = bridge.fastboot_devices()
    except ToolError:
        devices = []
    if devices:
        print(paint(f"  Fastboot devices: {', '.join(devices)}", "blue"))
    return devices[0] if len(devices) == 1 else ""


def pause() -> None:
    try:
        input(paint("\n  Press Enter to return to the menu...", "dim"))
    except EOFError:
        pass


def run_menu() -> int:
    enable_ansi()
    manifest = load_manifest()
    state: dict[str, object] = {"asset_root": None, "serial": None}
    bridge = Bridge("adb", "fastboot", None)
    while True:
        clear_screen()
        auto_root = resolve_asset_root(state["asset_root"] if isinstance(state["asset_root"], Path) else None)
        print()
        print(paint("=" * 66, "cyan", "bold"))
        print(paint("   JMSC200A LineageOS 18.1 Flashing Toolkit", "magenta", "bold"))
        print(paint(f"   Author: {AUTHOR}   |   Educational use only", "yellow"))
        print(paint("=" * 66, "cyan", "bold"))
        print(
            paint("   Device: ", "bold", "white")
            + paint(f"{manifest['device']['model']} / {manifest['device']['codename']} / {manifest['device']['soc']}", "white")
        )
        root_text = str(auto_root) if auto_root else "not found (option 3 downloads images into ./images)"
        print(paint("   Assets: ", "bold", "white") + paint(root_text, "green" if auto_root else "red"))
        target_text = str(state["serial"]) if state["serial"] else "auto"
        print(paint("   Target: ", "bold", "white") + paint(target_text, "green"))
        print(paint("-" * 66, "dim"))
        menu_items = [
            ("1", "Doctor / environment check", "cyan"),
            ("2", "Show manifest & checksums", "cyan"),
            ("3", "Download flashing images (GitHub Release)", "green"),
            ("4", "Backup stock partitions (rooted ADB)", "yellow"),
            ("5", "Prepare vbmeta (disable AVB verity/verification)", "yellow"),
            ("6", "Flash LineageOS 18.1 TV (fastbootd)", "green"),
            ("7", "Flash GApps ATV images (fastbootd)", "green"),
            ("8", "Set BootEnv values (otg_device, 1080p, permissive)", "magenta"),
            ("9", "Post-install setup (BLE, CEC, helper APKs)", "magenta"),
            ("10", "Check root / Magisk status (rooted ADB)", "cyan"),
            ("11", "Install Magisk module ZIP (rooted ADB)", "magenta"),
            ("12", "Configure asset root / default target", "blue"),
            ("0", "Exit", "red"),
        ]
        for key, label, colour in menu_items:
            print(f"   {paint(f'[{key}]', 'bold', colour)} {paint(label, colour)}")
        print(paint("-" * 66, "dim"))
        try:
            choice = input(paint("  Select an option: ", "bold", "white")).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice in ("0", "q", "exit"):
            print(paint("\n  Bye. Flash safely and keep your stock backup.", "cyan"))
            return 0
        try:
            if choice == "1":
                args = menu_ns(asset_root=state["asset_root"])
                cmd_doctor(args, bridge, manifest)
            elif choice == "2":
                cmd_manifest(menu_ns(), bridge, manifest)
            elif choice == "3":
                root_text = ask("Download destination asset root (blank = auto / ./images)", str(state["asset_root"] or ""))
                group = ask("Group to download (all/lineage/gapps)", "all").lower()
                if group not in ("all", "lineage", "gapps"):
                    raise ToolError("Group must be all, lineage, or gapps.")
                args = menu_ns(
                    asset_root=Path(root_text).expanduser() if root_text else state["asset_root"],
                    group=group,
                    force=False,
                )
                cmd_download(args, bridge, manifest)
            elif choice == "4":
                default_target = adb_default_target(bridge, state)
                target = ask("ADB target (serial or IP:5555)", default_target)
                if not target:
                    raise ToolError("Target is required for backup.")
                out = ask("Backup output folder", "backups")
                partitions = ask("Partitions (comma separated, blank = all listed)", "")
                timeout_text = ask("Per-partition timeout in seconds", "1800")
                try:
                    timeout_value = int(timeout_text)
                except ValueError as exc:
                    raise ToolError(f"Invalid timeout value: {timeout_text}") from exc
                args = menu_ns(
                    serial=target,
                    out=out,
                    partitions=partitions or None,
                    timeout=timeout_value,
                )
                bridge.serial = target
                cmd_backup(args, bridge, manifest)
            elif choice == "5":
                default_serial = fastboot_default_serial(bridge, state)
                serial = ask("Fastboot serial (blank = only device)", default_serial)
                image = ask("Path to your own stock vbmeta_<slot>.img", "")
                if not image:
                    raise ToolError("vbmeta image path is required.")
                args = menu_ns(serial=serial or None, image=image)
                bridge.serial = serial or None
                cmd_vbmeta(args, bridge, manifest)
            elif choice == "6":
                default_serial = fastboot_default_serial(bridge, state)
                serial = ask("Fastboot serial (blank = only device)", default_serial)
                root_text = ask("Asset root (blank = auto)", str(state["asset_root"] or ""))
                args = menu_ns(
                    asset_root=Path(root_text).expanduser() if root_text else None,
                    serial=serial or None,
                    yes=False,
                )
                bridge.serial = serial or None
                cmd_flash_lineage(args, bridge, manifest)
            elif choice == "7":
                default_serial = fastboot_default_serial(bridge, state)
                serial = ask("Fastboot serial (blank = only device)", default_serial)
                root_text = ask("Asset root (blank = auto)", str(state["asset_root"] or ""))
                args = menu_ns(
                    asset_root=Path(root_text).expanduser() if root_text else None,
                    serial=serial or None,
                    yes=False,
                )
                bridge.serial = serial or None
                cmd_flash_gapps(args, bridge, manifest)
            elif choice == "8":
                default_target = adb_default_target(bridge, state)
                target = ask("ADB target (serial or IP:5555)", default_target)
                if not target:
                    raise ToolError("Target is required for BootEnv.")
                jar = ask("Path to bootenv.jar", "")
                if not jar:
                    raise ToolError("bootenv.jar path is required.")
                overrides = ask("Custom KEY=VALUE,KEY=VALUE (blank = default preset)", "")
                set_list = [part.strip() for part in overrides.split(",") if part.strip()] if overrides else None
                args = menu_ns(serial=target, jar=jar, set=set_list)
                bridge.serial = target
                cmd_bootenv(args, bridge, manifest)
            elif choice == "9":
                default_target = adb_default_target(bridge, state)
                target = ask("ADB target (serial or IP:5555)", default_target)
                if not target:
                    raise ToolError("Target is required for post-install.")
                jar = ask("bootenv.jar path (blank = skip BootEnv)", "")
                apks_dir = ask("APK folder (blank = auto <asset-root>/apks)", "")
                args = menu_ns(
                    serial=target,
                    asset_root=state["asset_root"],
                    apks_dir=apks_dir or None,
                    bootenv_jar=jar or None,
                    skip_ble=False,
                    skip_cec=False,
                    skip_apks=False,
                )
                bridge.serial = target
                cmd_post_install(args, bridge, manifest)
            elif choice == "10":
                default_target = adb_default_target(bridge, state)
                target = ask("ADB target (serial or IP:5555)", default_target)
                if not target:
                    raise ToolError("Target is required for root status.")
                bridge.serial = target
                cmd_root_status(menu_ns(serial=target), bridge, manifest)
            elif choice == "11":
                default_target = adb_default_target(bridge, state)
                target = ask("ADB target (serial or IP:5555)", default_target)
                if not target:
                    raise ToolError("Target is required for Magisk module install.")
                zip_path = ask("Magisk module ZIP path", "")
                if not zip_path:
                    raise ToolError("Magisk module ZIP path is required.")
                reboot_answer = ask("Reboot after install? (y/N)", "n").lower()
                bridge.serial = target
                args = menu_ns(
                    serial=target,
                    zip=zip_path,
                    reboot=reboot_answer in ("y", "yes"),
                )
                cmd_magisk_module(args, bridge, manifest)
            elif choice == "12":
                root_text = ask("Asset root folder (blank = auto)", str(state["asset_root"] or ""))
                state["asset_root"] = Path(root_text).expanduser().resolve() if root_text else None
                state["serial"] = ask("Default target / serial (blank = auto)", str(state["serial"] or "")) or None
                print(paint("  Saved for this session.", "green"))
            else:
                print(paint(f"  Unknown option: {choice}", "red"))
        except ToolError as exc:
            print(paint(f"\n  error: {exc}", "red", "bold"))
        except KeyboardInterrupt:
            print(paint("\n  Cancelled.", "yellow"))
        pause()


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--asset-root",
        type=Path,
        help="Parent folder containing lineage_os_18.1_v2/ and gapps_atv_fixed/ (or apks/ for post-install).",
    )
    common.add_argument("--adb", default="adb", help="Path to adb executable (default: adb).")
    common.add_argument("--fastboot", default="fastboot", help="Path to fastboot executable (default: fastboot).")
    common.add_argument("--serial", "--target", dest="serial", default=None, help="ADB serial / IP:5555 or fastboot serial.")
    common.add_argument("-y", "--yes", action="store_true", help="Skip interactive YES confirmation for flashing steps.")

    parser = argparse.ArgumentParser(
        prog="jmscflash",
        description="JMSC200A (Jio STB, S905X4) LineageOS 18.1 flashing toolkit - educational use only.",
        epilog=f"Author: {AUTHOR}. No warranty; always keep your own stock backup.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("menu", parents=[common], help="Open the colorful interactive menu (default when no command is given).")
    p.set_defaults(func=None)

    p = sub.add_parser("doctor", parents=[common], help="Check adb/fastboot, connected devices and image asset layout.")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("manifest", parents=[common], help="Print the image manifest and checksums.")
    p.set_defaults(func=cmd_manifest)

    p = sub.add_parser("download", parents=[common], help="Download and verify the flashable images from the GitHub Release.")
    p.add_argument("--group", choices=("all", "lineage", "gapps"), default="all", help="Which image group to download (default: all).")
    p.add_argument("--force", action="store_true", help="Re-download even if a verified copy already exists.")
    p.set_defaults(func=cmd_download)

    p = sub.add_parser("backup", parents=[common], help="Back up stock partitions over rooted ADB.")
    p.add_argument("--out", default="backups", help="Output directory (default: backups).")
    p.add_argument("--partitions", default=None, help="Comma-separated partition names (default: manifest list).")
    p.add_argument("--timeout", type=int, default=1800, help="Per-partition read timeout in seconds (default: 1800).")
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("prepare-vbmeta", parents=[common], help="Flash your own stock vbmeta with AVB verity/verification disabled.")
    p.add_argument("--image", required=True, help="Path to your own stock vbmeta_<slot>.img backup.")
    p.set_defaults(func=cmd_vbmeta)

    p = sub.add_parser("flash-lineage", parents=[common], help="Verify and flash LineageOS 18.1 TV to the active slot in fastbootd.")
    p.set_defaults(func=cmd_flash_lineage)

    p = sub.add_parser("flash-gapps", parents=[common], help="Verify and flash GApps images to the active slot in fastbootd.")
    p.set_defaults(func=cmd_flash_gapps)

    p = sub.add_parser("bootenv", parents=[common], help="Set Droidlogic uboot environment values using bootenv.jar over rooted ADB.")
    p.add_argument("--jar", required=True, help="Path to bootenv.jar.")
    p.add_argument("--set", action="append", metavar="KEY=VALUE", help="Repeatable; overrides the default preset when at least one is given.")
    p.set_defaults(func=cmd_bootenv)

    p = sub.add_parser("post-install", parents=[common], help="Apply BLE/CEC settings, install helper APKs and configure permissions.")
    p.add_argument("--apks-dir", default=None, help="Folder containing helper APKs (default: <asset-root>/apks).")
    p.add_argument("--bootenv-jar", default=None, help="Optional bootenv.jar path to also apply the default uboot preset.")
    p.add_argument("--skip-ble", action="store_true", help="Skip BLE remote stability settings.")
    p.add_argument("--skip-cec", action="store_true", help="Skip HDMI-CEC settings.")
    p.add_argument("--skip-apks", action="store_true", help="Skip installing helper APKs.")
    p.set_defaults(func=cmd_post_install)

    p = sub.add_parser("root-status", parents=[common], help="Show bootloader/slot/Magisk/root and installed Magisk module status over rooted ADB.")
    p.set_defaults(func=cmd_root_status)

    p = sub.add_parser("magisk-module", parents=[common], help="Install a Magisk module ZIP over rooted ADB.")
    p.add_argument("--zip", required=True, help="Path to a Magisk module .zip file.")
    p.add_argument("--reboot", action="store_true", help="Reboot the device after installing the module.")
    p.set_defaults(func=cmd_magisk_module)

    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if not raw or raw[0] == "menu":
        try:
            return run_menu()
        except ToolError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    parser = build_parser()
    args = parser.parse_args(raw)
    manifest = load_manifest()
    bridge = Bridge(args.adb, args.fastboot, args.serial)
    try:
        return int(args.func(args, bridge, manifest))
    except ToolError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
