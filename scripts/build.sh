#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C.UTF-8
export TZ=UTC
PACKAGE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
WORK="$PACKAGE/work"
OUT="$PACKAGE/artifacts"
mkdir -p "$WORK" "$OUT"
exec > >(tee "$OUT/build.log") 2>&1
trap 'printf "Build stopped at line %s (exit %s)\n" "$LINENO" "$?" >&2' ERR
REV=1d9922ed6b471dddd0740e73b065246ab0f2d48d
SRC="$WORK/source"
test ! -e "$SRC" || { echo "Use a clean work directory; source already exists"; exit 1; }
git init "$SRC"
git -C "$SRC" remote add origin https://github.com/Yuzhii0718/bl-mt798x-dhcpd.git
git -C "$SRC" fetch --depth 1 origin "$REV"
git -C "$SRC" checkout --detach FETCH_HEAD
test "$(git -C "$SRC" rev-parse HEAD)" = "$REV"
export SOURCE_DATE_EPOCH=$(git -C "$SRC" show -s --format=%ct HEAD)
export KBUILD_BUILD_TIMESTAMP="$(date -u -d "@$SOURCE_DATE_EPOCH" '+%Y-%m-%d %H:%M:%S UTC')"
export KBUILD_BUILD_USER=nx32u-ci KBUILD_BUILD_HOST=github-actions
export ARCH=arm CROSS_COMPILE=aarch64-linux-gnu-
python3 "$PACKAGE/scripts/prepare.py" "$SRC"
U="$SRC/uboot-mtk-20250711"
make -C "$U" olddefconfig
cp "$U/.config" "$OUT/uboot.config"
python3 "$PACKAGE/scripts/check_config.py" "$U"
git -C "$SRC" diff --binary > "$OUT/nx32u-source.patch"
# Preserve new custom environment as a separate artifact (git diff omits untracked files).
cp "$U/defenvs/nx32u_web_recovery_env" "$OUT/recovery.env"
(
  cd "$U/failsafe/embedded"
  test -f package-lock.json
  npm ci --ignore-scripts --no-audit --no-fund
  cp package-lock.json "$OUT/package-lock.json"
)
make -C "$U" -j"$(nproc)" all
cp "$U/u-boot.bin" "$OUT/NX32U-web-BL33-EXPERIMENTAL.bin"
cp "$U/u-boot.map" "$OUT/u-boot.map"
aarch64-linux-gnu-readelf -h "$U/u-boot" > "$OUT/elf-header.txt"
python3 - "$OUT/elf-header.txt" <<'PY'
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text()
if not re.search(r'Machine:\s+AArch64', text) or not re.search(r'Entry point address:\s+0x41e00000\b', text):
    raise SystemExit('Unexpected U-Boot architecture/entry point')
PY
FIP=openwrt-25.12.6-mediatek-filogic-netis_nx32u-bl31-uboot.fip
curl --fail --location --retry 2 --proto '=https' --tlsv1.2 \
  "https://downloads.openwrt.org/releases/25.12.6/targets/mediatek/filogic/$FIP" -o "$WORK/$FIP"
python3 "$PACKAGE/scripts/fip.py" "$WORK/$FIP" "$U/u-boot.bin" "$OUT/NX32U-web-EXPERIMENTAL-NOT-FOR-FLASHING.fip"
cp "$PACKAGE/README_RU.md" "$OUT/README_RU.md"
cp "$SRC/LICENSE" "$OUT/UPSTREAM-LICENSE"
printf '%s\n' "$REV" > "$OUT/upstream-commit.txt"
{
  aarch64-linux-gnu-gcc --version
  make --version
  python3 --version
  node --version
  npm --version
  dpkg-query -W
} > "$OUT/build-environment.txt"
printf '%s\n' 'EXPERIMENTAL. Not hardware tested. Do not flash.' > "$OUT/STATUS.txt"
(cd "$OUT" && find . -maxdepth 1 -type f ! -name SHA256SUMS ! -name build.log -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
echo 'Build complete. build.log is intentionally excluded from SHA256SUMS while still open.'
