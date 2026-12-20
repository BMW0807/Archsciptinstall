import argparse
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path


EFI_SIZE_MIB = 1024
MIN_DISK_SIZE_BYTES = 3 * 1024**3
LSBLK_COLUMNS = "NAME,PATH,SIZE,TYPE,MODEL,RM,RO,MOUNTPOINTS"


def run_command(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, check=True, text=True, capture_output=True)
    except FileNotFoundError as error:
        raise RuntimeError(f"Nie znaleziono wymaganego polecenia: {command[0]}") from error
    except subprocess.CalledProcessError as error:
        details = error.stderr.strip() or error.stdout.strip()
        raise RuntimeError(
            f"Polecenie {' '.join(command)} zakończyło się błędem"
            + (f": {details}" if details else "")
        ) from error


def get_disks() -> list[dict]:
    result = run_command(
        ["lsblk", "--json", "--bytes", "--paths", "--output", LSBLK_COLUMNS]
    )
    block_devices = json.loads(result.stdout).get("blockdevices", [])
    return [
        device
        for device in block_devices
        if device.get("type") == "disk"
        and not Path(str(device.get("name", ""))).name.startswith(("loop", "ram", "zram"))
    ]


def format_size(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TiB"


def print_disks(disks: list[dict]) -> None:
    if not disks:
        print("Nie wykryto żadnych dysków.")
        return

    print("Wykryte dyski:")
    for index, disk in enumerate(disks, start=1):
        model = disk.get("model") or "brak danych o modelu"
        removable = "tak" if disk.get("rm") else "nie"
        read_only = "tak" if disk.get("ro") else "nie"
        print(
            f"  {index}. {disk.get('path')} — {format_size(disk.get('size') or 0)}, "
            f"{model}, wymienny: {removable}, tylko do odczytu: {read_only}"
        )


def mounted_descendants(device: dict) -> list[str]:
    mounts: list[str] = []
    mountpoints = device.get("mountpoints") or []
    mounts.extend(str(point) for point in mountpoints if point)
    for child in device.get("children") or []:
        mounts.extend(mounted_descendants(child))
    return mounts


def require_tools() -> None:
    required = ("lsblk", "parted", "partprobe", "udevadm", "mkfs.fat", "mkfs.ext4")
    missing = [tool for tool in required if shutil.which(tool) is None]
    if missing:
        raise RuntimeError(f"Brak wymaganych narzędzi: {', '.join(missing)}")


def validate_disk(disk: dict) -> Path:
    disk_path = Path(str(disk["path"]))
    try:
        disk_stat = disk_path.stat()
    except OSError as error:
        raise RuntimeError(f"Nie można odczytać urządzenia {disk_path}: {error}") from error

    if not stat.S_ISBLK(disk_stat.st_mode):
        raise RuntimeError(f"{disk_path} nie jest urządzeniem blokowym.")
    if disk.get("ro"):
        raise RuntimeError(f"Dysk {disk_path} jest tylko do odczytu.")
    if (disk.get("size") or 0) < MIN_DISK_SIZE_BYTES:
        raise RuntimeError("Dysk jest za mały dla partycji EFI 1 GiB i systemowej.")

    mounts = mounted_descendants(disk)
    if mounts:
        raise RuntimeError(
            f"Na dysku są zamontowane systemy plików ({', '.join(mounts)}). "
            "Odłącz je przed partycjonowaniem."
        )

    return disk_path


def partition_disk(disk: dict) -> None:
    disk_path = validate_disk(disk)
    require_tools()

    print(f"\nPlan dla {disk_path}:")
    print("  1. GPT, partycja EFI 1 GiB (FAT32)")
    print("  2. Partycja systemowa ext4 na pozostałym miejscu")
    print("UWAGA: wszystkie dane i dotychczasowe partycje na tym dysku zostaną usunięte.")
    confirmation = input(f"Aby kontynuować, wpisz dokładnie ERASE {disk_path}: ").strip()
    if confirmation != f"ERASE {disk_path}":
        print("Anulowano. Dysk nie został zmieniony.")
        return

    current_disk = next(
        (candidate for candidate in get_disks() if candidate.get("path") == str(disk_path)),
        None,
    )
    if current_disk is None:
        raise RuntimeError(f"Dysk {disk_path} nie jest już dostępny.")
    validate_disk(current_disk)

    if os.geteuid() != 0:
        raise RuntimeError("Uruchom skrypt z uprawnieniami root (np. przez sudo).")

    efi_end = EFI_SIZE_MIB + 1
    run_command(
        [
            "parted",
            "--script",
            str(disk_path),
            "mklabel",
            "gpt",
            "mkpart",
            "EFI",
            "fat32",
            "1MiB",
            f"{efi_end}MiB",
            "set",
            "1",
            "esp",
            "on",
            "mkpart",
            "ROOT",
            "ext4",
            f"{efi_end}MiB",
            "100%",
        ]
    )
    run_command(["partprobe", str(disk_path)])
    run_command(["udevadm", "settle"])

    name = disk_path.name
    partition_suffix = "p" if name[-1:].isdigit() else ""
    efi_partition = Path("/dev") / f"{name}{partition_suffix}1"
    root_partition = Path("/dev") / f"{name}{partition_suffix}2"
    run_command(["mkfs.fat", "-F32", str(efi_partition)])
    run_command(["mkfs.ext4", "-F", str(root_partition)])

    print(f"Gotowe: EFI={efi_partition}, system={root_partition}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Wyświetla dyski; opcjonalnie tworzy na wybranym dysku układ GPT/EFI/ext4."
    )
    parser.add_argument(
        "--partition",
        action="store_true",
        help="uruchom interaktywny proces partycjonowania (usuwa dane z wybranego dysku)",
    )
    args = parser.parse_args()

    try:
        disks = get_disks()
        print_disks(disks)
        if not disks or not args.partition:
            return 0

        selection = input("\nPodaj numer dysku do partycjonowania (Enter anuluje): ").strip()
        if not selection:
            print("Anulowano.")
            return 0
        if not selection.isdigit() or not 1 <= int(selection) <= len(disks):
            raise RuntimeError("Nieprawidłowy numer dysku.")

        partition_disk(disks[int(selection) - 1])
        return 0
    except (RuntimeError, json.JSONDecodeError) as error:
        print(f"Błąd: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nPrzerwano.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
