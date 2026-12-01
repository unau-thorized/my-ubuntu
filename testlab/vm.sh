#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<EOF
uso: $0 <comando> [versione]

  install [versione]  scarica e verifica la ISO Desktop (default: $DEFAULT_VERSION),
                      crea la VM e la avvia dalla ISO
  boot                avvia la VM dal disco (sistema installato)
  reset               cancella disco e NVRAM della VM (la ISO resta)
  clean               cancella tutto, ISO compresa

variabili: WORK RAM CPUS DISK_SIZE DISPLAY_MODE OVMF_CODE OVMF_VARS_TEMPLATE
EOF
  exit 1
}

DEFAULT_VERSION="26.04"
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
WORK="${WORK:-$HERE/work}"
RAM="${RAM:-8192}"
CPUS="${CPUS:-4}"
DISK_SIZE="${DISK_SIZE:-30G}"
DISPLAY_MODE="${DISPLAY_MODE:-auto}"
OVMF_CODE="${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.secboot.fd}"
OVMF_VARS_TEMPLATE="${OVMF_VARS_TEMPLATE:-/usr/share/OVMF/OVMF_VARS_4M.ms.fd}"
CDIMAGE_FPRS="${CDIMAGE_FPRS:-843938DF228D22F7B3742BC0D94AA3F0EFE21092}"
MIN_FREE_GB=10

DISK="$WORK/disk.qcow2"
VARS="$WORK/OVMF_VARS.fd"

die() { echo "ERRORE: $*" >&2; exit 1; }

need() {
  local missing=()
  for c in "$@"; do command -v "$c" >/dev/null || missing+=("$c"); done
  ((${#missing[@]} == 0)) || die "comandi mancanti: ${missing[*]} (sudo apt install qemu-system-x86 qemu-utils ovmf curl gpgv virt-viewer)"
}

check_host() {
  need qemu-system-x86_64 qemu-img
  [[ -r /dev/kvm ]] || die "/dev/kvm non accessibile (virtualizzazione disattivata o utente non nel gruppo kvm)"
  [[ -f "$OVMF_CODE" && -f "$OVMF_VARS_TEMPLATE" ]] || die "OVMF non trovato (sudo apt install ovmf)"
}

verify_signature() {
  local keyrings=() k status fpr
  for k in "$HERE"/keys/*.gpg /usr/share/keyrings/ubuntu-*.gpg /etc/apt/trusted.gpg.d/ubuntu-*.gpg; do
    [[ -f "$k" && "$k" != *removed* ]] && keyrings+=(--keyring "$k")
  done
  status=$(gpgv --status-fd 1 "${keyrings[@]}" "$1" "$2" 2>/dev/null) || die "firma di $(basename "$2") non valida"
  fpr=$(awk '$2 == "VALIDSIG" {print $3}' <<<"$status" | head -1)
  for k in $CDIMAGE_FPRS; do
    if [[ "$fpr" == "$k" ]]; then
      echo "firma di $(basename "$2") verificata (chiave $fpr)" >&2
      return 0
    fi
  done
  die "firma valida ma da una chiave non attesa: ${fpr:-nessuna}"
}

fetch_iso() {
  local version="$1" base="https://releases.ubuntu.com/$1" dir="$WORK/iso-$1"
  need curl gpgv sha256sum
  mkdir -p "$dir"
  local free_gb
  free_gb=$(df -BG --output=avail "$dir" | tail -1 | tr -dc 0-9)
  ((free_gb >= MIN_FREE_GB)) || die "spazio libero insufficiente in $dir: ${free_gb}G < ${MIN_FREE_GB}G"

  curl -fsSL -o "$dir/SHA256SUMS" "$base/SHA256SUMS"
  curl -fsSL -o "$dir/SHA256SUMS.gpg" "$base/SHA256SUMS.gpg"
  verify_signature "$dir/SHA256SUMS.gpg" "$dir/SHA256SUMS"

  local name candidates c
  candidates=$(grep -oE 'ubuntu-[0-9.]+-desktop-amd64\.iso' "$dir/SHA256SUMS" | sort -uV)
  [[ -n "$candidates" ]] || die "nessuna ISO desktop amd64 in $base/SHA256SUMS"
  name=$(tail -1 <<<"$candidates")
  for c in $candidates; do
    if [[ -f "$dir/$c" ]]; then name="$c"; fi
  done

  if ! iso_ok "$dir" "$name"; then
    echo "scarico $name ..." >&2
    curl -fL -C - --progress-bar -o "$dir/$name" "$base/$name"
    iso_ok "$dir" "$name" || { rm -f "$dir/$name"; die "checksum della ISO non valido, file rimosso"; }
  fi
  ISO_PATH="$dir/$name"
  echo "ISO verificata: $ISO_PATH" >&2
}

iso_ok() {
  local expected actual
  [[ -f "$1/$2" ]] || return 1
  expected=$(awk -v n="$2" '{f=$2; sub(/^\*/, "", f)} f == n {print $1}' "$1/SHA256SUMS")
  [[ -n "$expected" ]] || return 1
  echo "verifica checksum di $2 ..." >&2
  actual=$(sha256sum "$1/$2" | awk '{print $1}')
  [[ "$actual" == "$expected" ]]
}

prepare_vm() {
  mkdir -p "$WORK"
  [[ -f "$VARS" ]] || cp "$OVMF_VARS_TEMPLATE" "$VARS"
  [[ -f "$DISK" ]] || qemu-img create -f qcow2 "$DISK" "$DISK_SIZE" >/dev/null
}

qemu_args() {
  QARGS=(
    -name myubuntu-test
    -machine q35,smm=on,accel=kvm -cpu host -m "$RAM" -smp "$CPUS"
    -global driver=cfi.pflash01,property=secure,value=on
    -drive if=pflash,format=raw,unit=0,file="$OVMF_CODE",readonly=on
    -drive if=pflash,format=raw,unit=1,file="$VARS"
    -drive file="$DISK",if=none,id=nvm,format=qcow2,discard=unmap
    -device nvme,serial=myubuntu0001,drive=nvm
    -device virtio-vga
    -nic user,model=virtio-net-pci
  )
  local mode="$DISPLAY_MODE"
  if [[ "$mode" == auto ]]; then
    if command -v remote-viewer >/dev/null; then mode=spice-app; else mode=gtk; fi
  fi
  if [[ "$mode" == spice-app ]]; then
    QARGS+=(
      -display spice-app
      -device virtio-serial-pci
      -chardev spicevmc,id=vdagent,name=vdagent
      -device virtserialport,chardev=vdagent,name=com.redhat.spice.0
    )
  else
    echo "AVVISO: display $mode senza copia/incolla (sudo apt install virt-viewer per abilitarlo)" >&2
    QARGS+=(-display "$mode")
  fi
}

case "${1:-}" in
  install)
    check_host
    fetch_iso "${2:-$DEFAULT_VERSION}" >/dev/null
    prepare_vm
    qemu_args
    QARGS+=(
      -drive file="$ISO_PATH",media=cdrom,readonly=on
      -virtfs local,path="$REPO",mount_tag=myubuntu,security_model=none,readonly=on
      -boot order=d
    )
    echo "Avvio della live. Istruzioni da eseguire nella VM: $HERE/README.md"
    exec qemu-system-x86_64 "${QARGS[@]}"
    ;;
  boot)
    check_host
    [[ -f "$DISK" ]] || die "nessun disco: esegui prima '$0 install'"
    qemu_args
    exec qemu-system-x86_64 "${QARGS[@]}"
    ;;
  reset) rm -f "$DISK" "$VARS"; echo "disco e NVRAM della VM cancellati" ;;
  clean) rm -rf "$WORK"; echo "$WORK cancellata" ;;
  *) usage ;;
esac
