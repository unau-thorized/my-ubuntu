# PROGRESS

## Decisioni
- Linguaggio: Python 3, solo libreria standard
- Config: TOML (`tomllib`)
- Passphrase: solo da prompt interattivo, passate a cryptsetup via stdin; mai in config, argomenti o env
- Estrazione: layer squashfs della live (come curtin), non debootstrap
- Git: per questo progetto si lavora direttamente su `main` (test solo a progetto completo); un commit per microstep
- Target: x86_64 Intel/AMD, UEFI + Secure Boot, RAM >= 8 GB, singolo SSD NVMe >= 120 GB (requisito verificato in preflight, non hardcoded)
- Disco singolo, cancellato per intero; niente dual boot, RAID, LVM
- Layout: ESP (chiaro) | /boot LUKS (sblocco GRUB) | root LUKS ext4 (keyfile in initramfs)
- Swap: swapfile dentro la root cifrata, `swap_size` parametro (0 = nessuno); niente ibernazione
- Ubuntu Desktop, anche non LTS
- Secure Boot: shim/GRUB firmati Canonical; procedura MOK con chiavi proprie in una fase successiva
- TRIM: `discard` in crypttab + `fstrim.timer` (non `discard` in fstab); parametro, default attivo
- Recovery: keyslot con passphrase di recovery + backup header LUKS esportato
- /boot 10G di default (margine per kernel vecchi)
- kdump: parametro, default attivo come Ubuntu
- Mount di dischi aggiuntivi (es. NTFS): fase opzionale futura, fuori dall'installer base
- Installazione offline, solo dalla live
- Genericità: nessun valore legato a una macchina nel codice; tutto da config o rilevato a runtime (device, naming partizioni nvme/sata, UEFI, layer squashfs, versione Ubuntu); config diversa per ogni macchina

## Step

### 1. Skeleton (`feature/skeleton`)
- [x] branch creato
- [x] README con disclaimer
- [x] PROGRESS.md
- [x] struttura package e stub delle fasi
- [x] config di esempio
- [x] review di Marco e merge

### 2. Rilievo del sistema attuale
- [x] `lsblk -f`, `/etc/crypttab`, `/etc/fstab`, config GRUB, header `luksDump`
- [x] schema `example.toml`
- [x] chiarito: CRYPTODISK in grub.d/local.cfg, KEYFILE_PATTERN=/etc/luks/*.keyfile, UMASK=0077, p2 = bios_grub inutile, WINDOWSDATA su altro disco (fase opzionale futura)

### 3. runner (subprocess, dry-run, log)
- [x] `Runner.run(cmd, input, secret, check, readonly)`: solo liste, niente shell
- [x] dry-run (i comandi `readonly` vengono eseguiti comunque)
- [x] log con timestamp, file 0600 in /tmp; `secret` oscura stdin/stdout/stderr anche nelle eccezioni
- [x] `Context(cfg, runner)` passato alle fasi
- [x] test unitari (`python3 -m unittest`)
- [ ] copia del log in /target/var/log a fine installazione (fase cleanup)
### 4. preflight
### 5. partition
### 6. crypt
### 7. fmt
### 8. extract
### 9. chroot
### 10. cleanup
### 11. test end-to-end in QEMU
