# PROGRESS

## Decisioni
- Linguaggio: Python 3, solo libreria standard
- Config: TOML (`tomllib`)
- Passphrase: solo da prompt interattivo, passate a cryptsetup via stdin; mai in config, argomenti o env
- Estrazione: layer squashfs della live (come curtin), non debootstrap
- Git: un branch per funzionalità, merge dopo test positivi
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
- [ ] `lsblk -f`, `/etc/crypttab`, `/etc/fstab`, config GRUB, header `luksDump`
- [ ] definire config target

### 3. runner (subprocess, dry-run, log)
### 4. preflight
### 5. partition
### 6. crypt
### 7. fmt
### 8. extract
### 9. chroot
### 10. cleanup
### 11. test end-to-end in QEMU
