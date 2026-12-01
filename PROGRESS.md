# PROGRESS

## Decisioni
- Linguaggio: Python 3, solo libreria standard
- Config: TOML (`tomllib`)
- Passphrase: solo da prompt interattivo, passate a cryptsetup via stdin; mai in config, argomenti o env
- Estrazione: layer squashfs della live (come curtin), non debootstrap
- Git: un branch per funzionalità, merge dopo test positivi
- Target: x86_64 Intel/AMD, UEFI + Secure Boot, RAM >= 8 GB, singolo SSD NVMe >= 120 GB (requisito verificato in preflight, non hardcoded)
- Disco singolo, cancellato per intero; niente dual boot, RAID, LVM
- Layout: ESP (chiaro) | /boot LUKS (sblocco GRUB) | root LUKS ext4 (keyfile in initramfs)
- Swap: swapfile dentro la root cifrata, `swap_size` parametro (0 = nessuno); niente ibernazione
- Ubuntu Desktop, anche non LTS
- Secure Boot: shim/GRUB firmati Canonical; procedura MOK con chiavi proprie in una fase successiva
- TRIM: `discard` in crypttab + `fstrim.timer` (non `discard` in fstab); parametro, default attivo
- Recovery: keyslot con passphrase di recovery + backup header LUKS esportato
- Installazione offline, solo dalla live
- Genericità: nessun valore legato a una macchina nel codice; tutto da config o rilevato a runtime (device, naming partizioni nvme/sata, UEFI, layer squashfs, versione Ubuntu); config diversa per ogni macchina

## Step

### 1. Skeleton (`feature/skeleton`)
- [x] branch creato
- [x] README con disclaimer
- [x] PROGRESS.md
- [x] struttura package e stub delle fasi
- [x] config di esempio
- [ ] review di Marco e merge

### 2. Rilievo del sistema attuale
- [x] `lsblk -f`, `/etc/crypttab`, `/etc/fstab`, config GRUB, header `luksDump`
- [x] schema `example.toml`
- [ ] chiarire: GRUB_ENABLE_CRYPTODISK (grub.d?), conf-hook initramfs, p2 da 10M, p4/WINDOWSDATA

### 3. runner (subprocess, dry-run, log)
### 4. preflight
### 5. partition
### 6. crypt
### 7. fmt
### 8. extract
### 9. chroot
### 10. cleanup
### 11. test end-to-end in QEMU
