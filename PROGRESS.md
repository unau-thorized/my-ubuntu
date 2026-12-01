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
- [x] disclaimer con accettazione esplicita (`ACCETTO`), anche per `--stage` singole
- [x] controlli: root, x86_64, Intel/AMD, UEFI, RAM, Secure Boot (avviso), live, comandi, /target, mapper
- [x] disco: tipo, NVMe, dimensione, non montato, non swap, non è la live, spazio per il layout
- [x] conferma riscrivendo il percorso del disco
- [x] passphrase LUKS (avviso tastiera US in GRUB), password utente, chiave di recovery generata

### 5. partition
- [x] GPT con sfdisk (util-linux, sempre presente): ESP, /boot, root (tipo LUKS)
- [x] testato su loop device

### 6. crypt
- [x] /boot LUKS1 PBKDF2, root LUKS2 argon2id, sector 4096
- [x] keyslot 0 passphrase, 1 recovery (via file 0600 in /run, cancellato subito), apertura con allow-discards
- [x] testato su loop device: tutte le chiavi aprono entrambi i volumi, nessun segreto nel log

### 7. fmt
- [x] vfat + ext4, mount sotto /target (ESP con umask=0077)

### 8. extract
- [x] selezione layer: minimal[.standard][.<lingua>], fallback filesystem.squashfs
- [x] overlay read-only + rsync -aHAXx
- [x] testato con squashfs finti: whiteout, hardlink ok

### 9. chroot
- [x] keyfile 4096 byte casuali, 0400, slot 2 con PBKDF veloce (il keyfile è già casuale)
- [x] crypttab (luks,discard), fstab, swapfile
- [x] grub.d/local.cfg (CRYPTODISK, timeout, cmdline extra, font) scritto PRIMA dei pacchetti
- [x] pacchetti mancanti dal repository della ISO (firma verificata, niente trusted=yes); purge kdump se disattivato
- [x] KEYFILE_PATTERN, UMASK=0077, hostname, hosts, machine-id, timezone, locale, tastiera, fstrim.timer
- [x] utente con gruppi esistenti, password via stdin
- [x] update-initramfs, grub-install --uefi-secure-boot, update-grub
- [x] verifiche: keyfile nell'initramfs, initramfs 0600, cryptomount nel grub.cfg della ESP
- [ ] **non testabile qui**: serve il test in VM

### 10. cleanup
- [x] backup header LUKS opzionale, copia log, umount -R, close, sync

### 11. test end-to-end in QEMU
- [x] `testlab/vm.sh`: download ISO con verifica firma (gpgv, chiave CD Image Ubuntu) e checksum, VM QEMU con OVMF Secure Boot, NVMe 30 GB, repo via 9p
- [x] `testlab/vm.toml` (requisiti ridotti per la VM) e `testlab/README.md` con istruzioni per la live
- [x] `Makefile`: createTestlabVM, openTestlabVM, destroyTestlabVM, purgeTestlab, test
- [ ] esecuzione da parte di Marco su ISO reale
  - [x] giro 1 (26.04): preflight, partition, crypt, fmt, extract OK; chroot fallito su `apt-get update` (NO_PUBKEY 1BC4DB0A475955C8: chiave non in trusted.gpg.d del target)
  - [x] fix: il keyring che verifica `Release.gpg` della ISO viene cercato tra quelli del sistema installato e passato con `signed-by`
  - [x] giro 2: la chiave che firma la pool della ISO 26.04 (EDDSA 6501BC17…475955C8) non è in nessun keyring del target; `cleanup`: LUKS_ROOT "still in use" dopo umount -R
  - [x] fix: dalla 26.04 la ISO porta `/etc/apt/sources.list.d/cdrom.sources` nello squashfs (come fa subiquity lo usiamo per apt, montando la ISO su /target/cdrom, poi lo rimuoviamo dal sistema installato); per ISO vecchie resta la ricerca del keyring con signed-by
  - [x] fix: close con retry, diagnostica (dmsetup, findmnt, fuser, mountinfo di altri processi) e `--deferred` come ultima risorsa
  - [x] diagnostica giro 2: nessun processo usa LUKS_ROOT (fuser vuoto) ma il mount resta nel mountinfo di ~10 processi → copie in altri mount namespace
  - [x] fix: il programma si ri-esegue sotto `unshare --mount --propagation private`; le fasi successive rimontano /target (e riaprono i volumi) da sole
  - [x] fix: output e log in UTF-8
  - [x] giro 3: apt con `cdrom.sources` della ISO OK; `cryptsetup-initramfs` non esiste nella pool: dalla 26.04 il generatore initramfs di default è dracut (con systemd)
  - [x] fix: `packages.initrd = auto|dracut|initramfs-tools`; con dracut: `systemd-cryptsetup`, `/etc/dracut.conf.d/90-myubuntu.conf` (modulo crypt + keyfile), `rd.luks.name/key/options` sulla cmdline via grub.d, verifica con lsinitrd; initramfs-tools resta per le versioni precedenti
  - [x] giro 4: installazione completata; al boot GRUB sblocca /boot e carica il kernel, ma l'initrd resta in attesa di LUKS_ROOT e LUKS_BOOT
  - [x] causa: dracut in modalità hostonly ha incorporato `rd.luks.uuid` per entrambi i volumi (anche /boot) in conflitto con i nostri `rd.luks.name/key`
  - [x] fix: `hostonly="no"`, `hostonly_cmdline="no"`, `rd.luks.crypttab=no`: l'initrd apre solo root col keyfile, /boot lo apre systemd dopo; verifica che l'initrd non contenga `rd.luks.uuid`; creazione utente idempotente
  - [ ] giro 5: ripresa con `--stage chroot` + `--stage cleanup` dalla live, poi boot

### Prossime fasi (future)
- [ ] chiavi Secure Boot proprie (MOK) e GRUB con config firmata
- [ ] mount opzionali di altri dischi (es. WINDOWSDATA NTFS)
