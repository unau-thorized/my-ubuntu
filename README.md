# my-ubuntu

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

Riprodurre in modo automatico e ripetibile, partendo da una live di Ubuntu, un'installazione non ottenibile con l'installer standard:

- `/boot` cifrato con LUKS, sbloccato da GRUB con passphrase
- root cifrata con LUKS, sbloccata da un keyfile contenuto nell'initramfs
- nessun segreto memorizzato in TPM

## Requisiti

- Ubuntu live (desktop) avviata in modalità UEFI
- `python3` (già presente nella live), solo libreria standard
- privilegi di root

## Uso

```
sudo python3 myubuntu.py --config config/example.toml --dry-run
sudo python3 myubuntu.py --config config/example.toml
sudo python3 myubuntu.py --config config/example.toml --stage partition
```

All'avvio il programma mostra il disclaimer e richiede l'accettazione esplicita.

## Fasi

| Fase        | Cosa fa                                              |
|-------------|------------------------------------------------------|
| `preflight` | verifiche ambiente, disclaimer, conferma disco       |
| `partition` | tabella GPT, ESP, /boot, root                        |
| `crypt`     | LUKS su /boot e root                                 |
| `fmt`       | filesystem e mount sotto `/target`                   |
| `extract`   | copia dei layer squashfs della live                  |
| `chroot`    | fstab, crypttab, keyfile, initramfs, GRUB, utente    |
| `cleanup`   | smontaggio e chiusura dei volumi                     |

## Stato

Vedi [PROGRESS.md](PROGRESS.md).
