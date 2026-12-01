# testlab — prova di my-ubuntu in una VM

> Valgono integralmente il disclaimer e le condizioni del [README principale](../README.md): uso a tuo esclusivo rischio, nessuna responsabilità dell'autore.

La VM ha UEFI con Secure Boot attivo (OVMF con chiavi Microsoft, come un PC reale), un SSD **NVMe emulato da 30 GB** (file qcow2 sparso, occupa solo lo spazio usato) e rete NAT.

## 1. Sull'host

Requisiti: Linux con KVM, circa 10 GB liberi per la ISO.

```
sudo apt install qemu-system-x86 qemu-utils ovmf curl gpgv virt-viewer
make createTestlabVM                  # Ubuntu Desktop 26.04 (default)
make createTestlabVM VERSION=26.10    # oppure un'altra versione
```

Lo script scarica `SHA256SUMS`, ne verifica la firma con la chiave CD Image di Ubuntu (inclusa in `testlab/keys/`, fingerprint `8439 38DF 228D 22F7 B374 2BC0 D94A A3F0 EFE2 1092` fissato nello script), scarica la ISO (riprende i download interrotti), ne verifica il checksum, crea la VM e la avvia dalla ISO.

Con `virt-viewer` installato la VM si apre in una finestra SPICE con **copia/incolla condiviso** tra host e VM (la live di Ubuntu include già `spice-vdagent`). Senza, ripiega sulla finestra GTK senza clipboard. Il clipboard condiviso va bene per una VM di test; non usarlo per passare passphrase reali.

Variabili utili: `DISPLAY_MODE=gtk` (forza la finestra GTK), `RAM=6144`, `CPUS=2`, `DISK_SIZE=40G`, `WORK=/percorso/con/spazio`.

## 2. Nella live (dentro la VM)

Al menu della live scegli **Try Ubuntu** e chiudi l'installer. Apri un terminale (Ctrl+Alt+T).

La tastiera della live è US: per l'italiano esegui prima

```
gsettings set org.gnome.desktop.input-sources sources "[('xkb','it')]"
```

### Scarica il progetto da GitHub

```
cd ~
wget -qO- https://github.com/unau-thorized/my-ubuntu/archive/refs/heads/main.tar.gz | tar xz
cd my-ubuntu-main
```

Per provare un commit preciso al posto dell'ultimo, sostituisci `refs/heads/main` con l'hash del commit; la cartella si chiamerà `my-ubuntu-<hash>`.

### In alternativa: la tua copia locale

Utile per provare modifiche non ancora pubblicate. La cartella della repo sull'host è condivisa in sola lettura con la VM:

```
sudo mkdir -p /mnt/myubuntu
sudo mount -t 9p -o trans=virtio,ro myubuntu /mnt/myubuntu
cd /mnt/myubuntu
```

### Lancio

```
sudo python3 -B myubuntu.py --config testlab/vm.toml --dry-run
sudo python3 -B myubuntu.py --config testlab/vm.toml
```

Il disco da confermare è `/dev/nvme0n1`. Alla fine annota la chiave di recovery mostrata e copia il log se serve:

```
ls /tmp/myubuntu-*.log
```

### Riprendere dopo un errore

Il programma lavora in un mount namespace privato: i suoi mount spariscono quando termina e non restano agganciati ad altri processi della live. Se una fase si ferma, i volumi LUKS restano aperti; ripartendo da una fase successiva il programma rimonta `/target` da solo (e se i volumi sono chiusi, per esempio dopo un riavvio della live, li riapre chiedendo la passphrase). Dopo aver aggiornato il codice si riparte dalla fase fallita e si prosegue con le successive, per esempio:

```
sudo python3 -B myubuntu.py --config testlab/vm.toml --stage chroot
sudo python3 -B myubuntu.py --config testlab/vm.toml --stage cleanup
```

Per ricominciare da zero: `--stage cleanup`, poi l'installazione completa.

## 3. Primo avvio del sistema installato

Spegni la VM, poi sull'host:

```
make openTestlabVM
```

Cosa verificare:

- GRUB chiede la passphrase (tastiera US) e sblocca `/boot`
- il sistema parte senza chiedere altre password per root
- login con l'utente `test`
- nel sistema installato:
  ```
  lsblk -f
  sudo cryptsetup luksDump /dev/nvme0n1p2 | grep -E "Version|Key Slot"
  sudo cryptsetup luksDump /dev/nvme0n1p3 | grep -E "Version|^  [0-9]: luks2"
  cat /etc/crypttab /etc/fstab
  sudo lsinitramfs /boot/initrd.img-$(uname -r) | grep cryptroot
  mokutil --sb-state
  systemctl is-enabled fstrim.timer
  swapon --show
  ```
- prova anche la chiave di recovery al posto della passphrase in GRUB

## Ripartire da zero

```
make destroyTestlabVM   # cancella disco e NVRAM, la ISO resta
make purgeTestlab       # cancella anche la ISO
```

I target `make` chiamano `testlab/vm.sh`, utilizzabile anche direttamente.
