# Archsciptinstall

## Wykrywanie i partycjonowanie dysków

Skrypt korzysta z `lsblk` do wyświetlenia wykrytych dysków. Domyślne uruchomienie
niczego nie zmienia:

```bash
python3 disk.py
```

Aby rozpocząć partycjonowanie, uruchom go z `sudo` i podaj `--partition`:

```bash
sudo python3 disk.py --partition
```

Po wybraniu dysku skrypt jeszcze raz pokaże plan i poprosi o wpisanie
`ERASE /dev/...`. Dopiero wtedy utworzy tablicę GPT, partycję EFI FAT32 (1 GiB)
i partycję systemową ext4 zajmującą pozostałe miejsce. **Ta operacja usuwa
istniejące partycje i dane z wybranego dysku.** Skrypt odmówi działania, jeśli
partycje dysku są zamontowane. Wymaga narzędzi `lsblk`, `parted`, `partprobe`,
`udevadm`, `mkfs.fat` i `mkfs.ext4`.

## Instalacja bootloadera

`steps/bootloader.py` udostępnia klasę `Bootloader` dla GRUB-a i systemd-boot.
Wywołaj ją po zainstalowaniu systemu docelowego, zamontowaniu jego partycji
root pod `/mnt` oraz partycji EFI pod `/mnt/boot`. Instalator musi działać jako
root w trybie UEFI.

```python
from steps.bootloader import Bootloader

# Instalacja GRUB-a
Bootloader("grub").install()

# Zamiast GRUB-a: systemd-boot (wymaga zainstalowanego kernela linux)
Bootloader("systemd-boot", root_partition="/dev/sdX2").install()
```

W systemd-boot zastąp `/dev/sdX2` ścieżką do swojej partycji root. Klasa
instaluje wskazany bootloader i konfiguruje go; nie montuje partycji ani nie
instaluje systemu bazowego i kernela.

## Instalacja środowiska graficznego

`steps/gui.py` instaluje GNOME, Plasma albo XFCE w systemie zamontowanym pod
`/mnt`, a następnie włącza odpowiedni display manager. Uruchom po instalacji
systemu bazowego, z uprawnieniami root:

```python
from steps.gui import Gui

Gui().install()
```

Wybór środowiska następuje w terminalu; Enter anuluje operację. Klasa nie
instaluje systemu bazowego ani nie montuje partycji.
