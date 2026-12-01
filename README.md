# my-ubuntu

> **STATO: SPERIMENTALE — non ancora collaudato su hardware reale. Usare solo in macchina virtuale.**
> **STATUS: EXPERIMENTAL — not yet tested on real hardware. Use only in a virtual machine.**

> ## ⚠️ DISCLAIMER — LEGGERE PRIMA DI QUALSIASI USO / READ BEFORE ANY USE
>
> **IT** — Questo software **CANCELLA E SOVRASCRIVE DISCHI** e configura la cifratura del sistema. È fornito **"COSÌ COM'È"**, senza alcuna garanzia, espressa o implicita, di funzionamento, idoneità a uno scopo, sicurezza o assenza di errori.
> **Lo usi interamente a tuo rischio e pericolo.** L'autore **non è responsabile** in alcun modo e a nessun titolo di perdita di dati, danni a hardware o software, sistemi non avviabili, dati resi irrecuperabili dalla cifratura, perdita di passphrase o chiavi, violazioni di sicurezza, mancato guadagno o qualsiasi altro danno diretto, indiretto, incidentale o consequenziale derivante dall'uso, dal mancato uso o dall'uso improprio di questo software o della relativa documentazione.
> Utilizzandolo, scaricandolo, modificandolo o distribuendolo **accetti integralmente questi termini e rinunci a qualsiasi pretesa, azione o rivalsa nei confronti dell'autore**. È tua esclusiva responsabilità verificare il codice, eseguire backup completi e testare tutto in una macchina virtuale prima di usarlo su hardware reale. Se non accetti questi termini, non usare il software.
>
> **EN** — This software **ERASES AND OVERWRITES DISKS** and configures system encryption. It is provided **"AS IS"**, without warranty of any kind, express or implied, including but not limited to fitness for a particular purpose, security, or freedom from errors.
> **You use it entirely at your own risk.** The author **shall not be liable** in any way for data loss, hardware or software damage, unbootable systems, data made unrecoverable by encryption, lost passphrases or keys, security breaches, lost profits, or any other direct, indirect, incidental or consequential damage arising from the use, inability to use, or misuse of this software or its documentation.
> By using, downloading, modifying or distributing it, **you fully accept these terms and waive any claim, action or recourse against the author**. It is solely your responsibility to review the code, make complete backups and test everything in a virtual machine before using it on real hardware. If you do not accept these terms, do not use this software.
>
> See also [LICENSE](LICENSE) (MIT).

## Scopo

Riprodurre in modo automatico e ripetibile, partendo da una live di Ubuntu Desktop, un'installazione non ottenibile con l'installer standard:

- `/boot` cifrato con LUKS1, sbloccato da GRUB con passphrase
- root cifrata con LUKS2 (argon2id), sbloccata da un keyfile contenuto nell'initramfs (dracut dalla 26.04, initramfs-tools per le versioni precedenti, scelto in automatico)
- nessun segreto memorizzato in TPM
- chiave di recovery su un keyslot dedicato, backup opzionale degli header LUKS

## Layout risultante

| Partizione | Contenuto | Cifratura |
|---|---|---|
| p1 | ESP (`/boot/efi`, vfat) | no |
| p2 | `/boot` (ext4) | LUKS1, PBKDF2 (GRUB non supporta argon2) |
| p3 | `/` (ext4, swapfile opzionale) | LUKS2, argon2id |

Keyslot (uguali su p2 e p3): 0 = passphrase, 1 = recovery, 2 = keyfile `/etc/luks/boot_os.keyfile`.

## Requisiti

- Ubuntu Desktop live (anche non LTS) avviata in modalità UEFI, Secure Boot consigliato
- x86_64 Intel o AMD, RAM ≥ 8 GB, un SSD NVMe ≥ 120 GB che verrà **cancellato per intero**
- `python3` della live, solo libreria standard
- nessuna rete necessaria: tutto viene dalla ISO

## Uso

1. Avvia la live (serve la rete solo per questo passo), apri un terminale e scarica il progetto:
   ```
   wget -qO- https://github.com/unau-thorized/my-ubuntu/archive/refs/heads/main.tar.gz | tar xz
   cd my-ubuntu-main
   ```
   Senza rete: copia la cartella da una chiavetta.
2. Crea la tua config partendo dall'esempio (le chiavi omesse prendono il default):
   ```
   cp config/example.toml config/miopc.toml
   ```
   Obbligatori: `target.disk` e `user.name`.
3. Verifica il piano senza toccare nulla:
   ```
   sudo python3 -B myubuntu.py --config config/miopc.toml --dry-run
   ```
4. Installa:
   ```
   sudo python3 -B myubuntu.py --config config/miopc.toml
   ```
5. Riavvia. GRUB chiede la passphrase (tastiera **US**), poi il sistema parte senza altre richieste.

Una singola fase si lancia con `--stage <nome>`: se serve, `/target` viene rimontato e i volumi riaperti automaticamente. Se un'installazione si interrompe, `--stage cleanup` chiude i volumi. I mount avvengono in un mount namespace privato, così non restano agganciati ad altri processi della live.

Il log va in `/tmp/myubuntu-<data>.log` (permessi 0600) e a fine installazione viene copiato in `/var/log/myubuntu-install.log` del sistema installato. Passphrase e password non vengono mai scritte nel log.

## Fasi

| Fase        | Cosa fa |
|-------------|---------|
| `preflight` | disclaimer, verifiche ambiente e disco, conferma del disco, raccolta passphrase |
| `partition` | tabella GPT: ESP, /boot, root |
| `crypt`     | LUKS1 su /boot, LUKS2 su root, keyslot di recovery, apertura volumi |
| `fmt`       | filesystem e mount sotto `/target` |
| `extract`   | copia dei layer squashfs della live (stesso metodo di curtin) |
| `chroot`    | keyfile, crypttab, fstab, swapfile, GRUB, pacchetti dal repository della ISO, initramfs, utente, locale, verifiche finali |
| `cleanup`   | backup header LUKS, copia del log, smontaggio e chiusura dei volumi |

## Passphrase e recovery

- **Passphrase LUKS**: la digiti in GRUB a ogni avvio. GRUB usa la tastiera US: lettere, cifre e spazio sono nella stessa posizione della tastiera italiana, i simboli no. Il programma avvisa se ne usi.
- **Chiave di recovery**: generata casualmente (solo lettere minuscole e cifre, quindi sicura con qualsiasi layout), mostrata una volta sola. Scrivila su carta. Apre sia /boot sia root.
- **Backup header** (`crypt.header_backup_dir`): consigliato su una chiavetta esterna. Attenzione: chi ha il backup e una passphrase valida al momento del backup può decifrare il disco anche dopo un cambio di passphrase.

## Sicurezza: limiti noti

- Con le chiavi Secure Boot standard (shim Canonical) il file `EFI/ubuntu/grub.cfg` nella ESP non è firmato: chi ha accesso fisico può alterarlo (attacco "evil maid"). La procedura con chiavi MOK proprie è prevista in una fase successiva.
- `/boot` usa PBKDF2 perché GRUB non supporta argon2: una passphrase lunga compensa.
- Il TRIM (`discard`) rivela quali blocchi sono liberi; è disattivabile con `crypt.discard = false`.

## Test in macchina virtuale

La cartella [`testlab/`](testlab/README.md) contiene lo script che scarica e verifica la ISO, crea una VM con UEFI + Secure Boot e un SSD NVMe da 30 GB, e le istruzioni da eseguire nella live.

## Test unitari

```
make test
```

## Stato

Vedi [PROGRESS.md](PROGRESS.md).
