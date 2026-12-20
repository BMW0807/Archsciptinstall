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
