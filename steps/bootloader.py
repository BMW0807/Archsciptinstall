import os
import subprocess
import sys
from pathlib import Path


class Bootloader:
    def __init__(
        self,
        name: str,
        *,
        target: str | Path = "/mnt",
        efi_mount: str | Path = "/boot",
        root_partition: str | Path | None = None,
        kernel: str = "linux",
    ) -> None:
        if name not in {"grub", "systemd-boot"}:
            raise ValueError("Bootloader musi mieć wartość 'grub' albo 'systemd-boot'.")
        if not Path(efi_mount).is_absolute():
            raise ValueError("efi_mount musi być ścieżką absolutną, np. /boot.")

        self.name = name
        self.target = Path(target)
        self.efi_mount = Path(efi_mount)
        self.root_partition = Path(root_partition) if root_partition else None
        self.kernel = kernel

    def _run(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            return subprocess.run(command, check=True, text=True, capture_output=True)
        except FileNotFoundError as error:
            raise RuntimeError(f"Nie znaleziono wymaganego polecenia: {command[0]}") from error
        except subprocess.CalledProcessError as error:
            details = error.stderr.strip() or error.stdout.strip()
            message = f"Polecenie {' '.join(command)} zakończyło się błędem"
            if details:
                message += f": {details}"
            raise RuntimeError(message) from error

    def _validate_environment(self) -> Path:
        if os.geteuid() != 0:
            raise RuntimeError("Instalacja bootloadera wymaga uprawnień root.")
        if not Path("/sys/firmware/efi").is_dir():
            raise RuntimeError("Ten tryb instalacji obsługuje system uruchomiony w trybie UEFI.")
        if not self.target.is_dir() or not self.target.is_mount():
            raise RuntimeError(f"Katalog systemu {self.target} nie jest zamontowanym rootem.")

        efi_path = self.target / self.efi_mount.relative_to("/")
        if not efi_path.is_mount():
            raise RuntimeError(f"Partycja EFI nie jest zamontowana w {efi_path}.")

        return efi_path

    def install(self) -> None:
        efi_path = self._validate_environment()

        if self.name == "grub":
            self._install_grub()
        else:
            self._install_systemd_boot(efi_path)

    def _install_grub(self) -> None:
        self._run(
            [
                "arch-chroot",
                str(self.target),
                "pacman",
                "-S",
                "--needed",
                "--noconfirm",
                "grub",
                "efibootmgr",
            ]
        )
        self._run(
            [
                "arch-chroot",
                str(self.target),
                "grub-install",
                "--target=x86_64-efi",
                f"--efi-directory={self.efi_mount}",
                "--bootloader-id=GRUB",
            ]
        )
        self._run(
            [
                "arch-chroot",
                str(self.target),
                "grub-mkconfig",
                "-o",
                "/boot/grub/grub.cfg",
            ]
        )

    def _install_systemd_boot(self, efi_path: Path) -> None:
        if self.efi_mount != Path("/boot"):
            raise RuntimeError("systemd-boot wymaga, aby partycja EFI była zamontowana w /boot.")
        if self.root_partition is None or not self.root_partition.is_block_device():
            raise RuntimeError("Podaj root_partition jako urządzenie partycji systemowej.")

        kernel_path = efi_path / f"vmlinuz-{self.kernel}"
        initramfs_path = efi_path / f"initramfs-{self.kernel}.img"
        if not kernel_path.is_file() or not initramfs_path.is_file():
            raise RuntimeError(
                f"Nie znaleziono {kernel_path} lub {initramfs_path}. "
                "Najpierw zainstaluj kernel w systemie docelowym."
            )

        root_uuid = self._run(
            ["blkid", "-s", "UUID", "-o", "value", str(self.root_partition)]
        ).stdout.strip()
        if not root_uuid:
            raise RuntimeError(f"Nie można odczytać UUID partycji {self.root_partition}.")

        self._run(
            [
                "arch-chroot",
                str(self.target),
                "bootctl",
                f"--esp-path={self.efi_mount}",
                "install",
            ]
        )

        loader_dir = efi_path / "loader"
        entries_dir = loader_dir / "entries"
        entries_dir.mkdir(parents=True, exist_ok=True)
        (loader_dir / "loader.conf").write_text(
            "default arch.conf\ntimeout 3\neditor no\n",
            encoding="utf-8",
        )
        (entries_dir / "arch.conf").write_text(
            f"title Arch Linux\n"
            f"linux /vmlinuz-{self.kernel}\n"
            f"initrd /initramfs-{self.kernel}.img\n"
            f"options root=UUID={root_uuid} rw\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    print(
        "Zaimportuj Bootloader w instalatorze i wywołaj "
        "Bootloader('grub').install() albo Bootloader('systemd-boot', "
        "root_partition='/dev/sdX2').install().",
        file=sys.stderr,
    )
