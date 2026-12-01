#!/usr/bin/env bash
set -euo pipefail

usage() { echo "uso: $0 install <ubuntu-desktop.iso> | boot | reset"; exit 1; }

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
WORK="${WORK:-$HERE/work}"
RAM="${RAM:-8192}"
CPUS="${CPUS:-4}"
DISK_SIZE="${DISK_SIZE:-130G}"
OVMF_CODE="${OVMF_CODE:-/usr/share/OVMF/OVMF_CODE_4M.secboot.fd}"
OVMF_VARS_TEMPLATE="${OVMF_VARS_TEMPLATE:-/usr/share/OVMF/OVMF_VARS_4M.ms.fd}"

mkdir -p "$WORK"
DISK="$WORK/disk.qcow2"
VARS="$WORK/OVMF_VARS.fd"

case "${1:-}" in
  reset) rm -f "$DISK" "$VARS"; echo "VM azzerata"; exit 0 ;;
  install) [[ -f "${2:-}" ]] || usage ;;
  boot) ;;
  *) usage ;;
esac

[[ -f "$OVMF_CODE" && -f "$OVMF_VARS_TEMPLATE" ]] || { echo "OVMF non trovato: sudo apt install ovmf"; exit 1; }
[[ -f "$VARS" ]] || cp "$OVMF_VARS_TEMPLATE" "$VARS"
[[ -f "$DISK" ]] || qemu-img create -f qcow2 "$DISK" "$DISK_SIZE" >/dev/null

ARGS=(
  -machine q35,smm=on,accel=kvm -cpu host -m "$RAM" -smp "$CPUS"
  -global driver=cfi.pflash01,property=secure,value=on
  -drive if=pflash,format=raw,unit=0,file="$OVMF_CODE",readonly=on
  -drive if=pflash,format=raw,unit=1,file="$VARS"
  -drive file="$DISK",if=none,id=nvm,format=qcow2,discard=unmap
  -device nvme,serial=myubuntu0001,drive=nvm
  -device virtio-vga -display gtk
  -nic user,model=virtio-net-pci
)

if [[ "$1" == install ]]; then
  ARGS+=(
    -drive file="$2",media=cdrom,readonly=on
    -virtfs local,path="$REPO",mount_tag=myubuntu,security_model=none,readonly=on
    -boot order=d
  )
fi

exec qemu-system-x86_64 "${ARGS[@]}"
