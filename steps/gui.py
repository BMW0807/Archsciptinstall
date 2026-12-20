import os
import subprocess
from pathlib import Path


class Gui:
    DESKTOPS = {
        "gnome": (("gnome", "gdm"), "gdm"),
        "plasma": (("plasma-meta", "sddm"), "sddm"),
        "xfce": (
            ("xfce4", "xfce4-goodies", "xorg-server", "lightdm", "lightdm-gtk-greeter"),
            "lightdm",
        ),
    }

    def __init__(self, target: str | Path = "/mnt") -> None:
        self.target = Path(target)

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

    def install(self) -> None:
        if os.geteuid() != 0:
            raise RuntimeError("Instalacja środowiska graficznego wymaga uprawnień root.")
        if not self.target.is_dir() or not self.target.is_mount():
            raise RuntimeError(f"Katalog systemu {self.target} nie jest zamontowanym rootem.")

        print("Dostępne środowiska: gnome, plasma, xfce")
        choice = input("Które środowisko zainstalować? (Enter anuluje): ").strip().lower()
        if not choice:
            print("Anulowano instalację środowiska graficznego.")
            return
        if choice not in self.DESKTOPS:
            raise ValueError(f"Nieobsługiwane środowisko: {choice}")

        packages, display_manager = self.DESKTOPS[choice]
        self._run(
            [
                "arch-chroot",
                str(self.target),
                "pacman",
                "-S",
                "--needed",
                "--noconfirm",
                *packages,
            ]
        )
        self._run(
            [
                "arch-chroot",
                str(self.target),
                "systemctl",
                "enable",
                display_manager,
            ]
        )
        print(f"Zainstalowano {choice}; włączono usługę {display_manager}.")
