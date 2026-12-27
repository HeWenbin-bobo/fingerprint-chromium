#!/usr/bin/env bash
# Reproducible toolchain setup for building Chromium 148 (Linux amd64) from the
# official -lite.tar.xz source archive inside Docker.
#
# Run from Windows Git Bash (repo mounted at /repo, persistent volume at /src):
#   docker volume create fp_chromium_src
#   MSYS_NO_PATHCONV=1 docker run --rm -it \
#     -v fp_chromium_src:/src -v "$(pwd -W):/repo:ro" \
#     fp-chromium-build:rt bash /repo/tests/fingerprint/docker/setup_toolchains.sh
#
# Proven on Chromium 148.0.7778.215 in this project's Docker environment.
# Key facts discovered empirically:
#  - commondatastorage.googleapis.com TLS is often reset (SNI block), whereas
#    virtual-hosted URLs https://<bucket>.storage.googleapis.com/<object> work directly.
#  - Download official Chromium rust-toolchain (contains matching rustc nightly +
#    lib/libclang.so.23 + bindgen). Hand-assembled stable rustc fails on -Z flags and
#    libclang 14 fails on Chromium C++23 flags (-std=c++23, -fno-lifetime-dse, etc.).
#  - Node must be Chromium's official Node (v24.x in DEPS): Debian Node 18 fails on
#    import.meta.dirname and ESM .js loading in DevTools/WebUI build scripts.
#  - esbuild binary version must match node_modules/esbuild/package.json version.

set -euo pipefail

REPO_DIR=${REPO_DIR:-/repo}
WORK=${WORK:-/src}
SRC=${SRC:-$WORK/chromium_src}
WORK_SRC=${WORK_SRC:-$WORK/src_work}
TARBALL=${TARBALL:-}   # Optional path to pre-downloaded chromium-<ver>-lite.tar.xz
JOBS=${JOBS:-28}
IS_COMPONENT=${IS_COMPONENT:-true}

mkdir -p "$WORK/downloads"
cd "$WORK"

# --- 1. Source tarball ---
if [ ! -d "$SRC/third_party/blink" ]; then
  VER=$(cat "$REPO_DIR/chromium_version.txt")
  if [ -z "$TARBALL" ]; then
    TARBALL="$WORK/downloads/chromium-${VER}-lite.tar.xz"
    BUCKET=chromium-browser-official
    OBJ="chromium-${VER}-lite.tar.xz"
    if [ ! -f "$TARBALL" ]; then
      echo "Downloading $OBJ via virtual-hosted GCS URL ..."
      for i in $(seq 1 120); do
        curl -sS --http1.1 --connect-timeout 15 --max-time 600 -C - -o "$TARBALL" \
          "https://${BUCKET}.storage.googleapis.com/${OBJ}" && break || true
      done
    fi
    curl -sS --max-time 30 "https://${BUCKET}.storage.googleapis.com/${OBJ}.hashes" -o "$TARBALL.hashes" || true
    EXP_SHA=$(python3 -c "import re; t=open('$TARBALL.hashes').read(); m=re.search(r'\b[0-9a-fA-F]{64}\b', t); print(m.group(0) if m else '')" 2>/dev/null || true)
    if [ -n "$EXP_SHA" ]; then
      echo "$EXP_SHA  $TARBALL" | sha256sum -c -
    else
      tar -tf "$TARBALL" >/dev/null
      echo "WARN: .hashes unavailable; verified tar archive readability only."
    fi
  fi
  echo "Extracting $TARBALL into $SRC ..."
  mkdir -p "$SRC"
  tar -xf "$TARBALL" -C "$SRC" --strip-components=1
fi

# --- 2. Helper: download official GCS deps using DEPS object_name + sha256sum ---
python3 - "$REPO_DIR/DEPS" <<'EOF' > /tmp/gcs_deps.txt
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
want = ("src/third_party/llvm-build/Release+Asserts",
        "src/third_party/rust-toolchain",
        "src/third_party/node/linux")
found = {}
for m in re.finditer(r"'(src/[^']+)':\s*\{\s*'dep_type':\s*'gcs'.*?(?=\n  '|\Z)", s, re.S):
    path, body = m.group(1), m.group(0)
    if path not in want:
        continue
    bucket = re.search(r"'bucket':\s*'([^']+)'", body).group(1)
    objs = re.findall(r"'object_name':\s*'([^']+)',\s*'sha256sum':\s*'([0-9a-f]+)',\s*'size_bytes':\s*(\d+)", body)
    if path == "src/third_party/node/linux":
        chosen = objs[0]
    else:
        chosen = next(o for o in objs if "Linux_x64/" in o[0])
    found[path] = f"{path}|{bucket}|{chosen[0]}|{chosen[1]}|{chosen[2]}"
for path in want:
    assert path in found, "missing GCS dep " + path
    print(found[path])
EOF

fetch_gcs() {  # bucket object_name sha256 out_file
  local bucket=$1 obj=$2 sha=$3 out=$4
  mkdir -p "$(dirname "$out")"
  for i in $(seq 1 80); do
    if [ -f "$out" ] && echo "$sha  $out" | sha256sum -c - >/dev/null 2>&1; then
      return 0
    fi
    curl -sS --http1.1 --connect-timeout 15 --max-time 600 -C - -o "$out" \
      "https://${bucket}.storage.googleapis.com/${obj}" || true
  done
  echo "$sha  $out" | sha256sum -c -
}

echo "=== Official Clang from tools/clang/scripts/update.py (via virtual-hosted GCS URL) ==="
mkdir -p "$SRC/third_party/llvm-build/Release+Asserts"
# Official update.py honors CDS_CLANG_BUCKET_OVERRIDE; appending no path suffix works because
# update.py appends '/Linux_x64/' itself. Virtual-hosted host avoids commondatastorage SNI resets.
CDS_CLANG_BUCKET_OVERRIDE="https://chromium-browser-clang.storage.googleapis.com" \
  python3 "$SRC/tools/clang/scripts/update.py" --output-dir "$SRC/third_party/llvm-build/Release+Asserts"
test -x "$SRC/third_party/llvm-build/Release+Asserts/bin/clang"

echo "=== Official Rust toolchain (nightly rustc + libclang.so.23 + bindgen) ==="
RUST_LINE=$(grep '^src/third_party/rust-toolchain|' /tmp/gcs_deps.txt | head -1)
IFS='|' read -r _ RBUCKET ROBJ RSHA RSIZE <<< "$RUST_LINE"
fetch_gcs "$RBUCKET" "$ROBJ" "$RSHA" "$WORK/downloads/$(basename "$ROBJ")"
rm -rf "$SRC/third_party/rust-toolchain"
mkdir -p "$SRC/third_party/rust-toolchain"
tar -xf "$WORK/downloads/$(basename "$ROBJ")" -C "$SRC/third_party/rust-toolchain"

echo "=== Official Node.js ==="
NODE_LINE=$(grep '^src/third_party/node/linux|' /tmp/gcs_deps.txt | head -1)
IFS='|' read -r _ NBUCKET NOBJ NSHA NSIZE <<< "$NODE_LINE"
fetch_gcs "$NBUCKET" "$NOBJ" "$NSHA" "$WORK/downloads/node-linux-x64.tar.gz"
mkdir -p "$WORK/downloads/node_official"
tar -xzf "$WORK/downloads/node-linux-x64.tar.gz" -C "$WORK/downloads/node_official"
mkdir -p "$SRC/third_party/node/linux/node-linux-x64/bin"
ln -sfn "$WORK/downloads/node_official/node-linux-x64/bin/node" "$SRC/third_party/node/linux/node-linux-x64/bin/node"

echo "=== bullseye sysroot ==="
python3 "$SRC/build/linux/sysroot_scripts/install-sysroot.py" --arch=amd64

echo "=== gperf + esbuild (version matched to node_modules/esbuild) ==="
mkdir -p "$SRC/third_party/gperf/cipd/bin"
ln -sfn /usr/bin/gperf "$SRC/third_party/gperf/cipd/bin/gperf"

DT="$SRC/third_party/devtools-frontend/src"
ESB_VER=$(python3 -c "import json; print(json.load(open('$DT/node_modules/esbuild/package.json'))['version'])")
curl -sSL --retry 3 -o "$WORK/downloads/esbuild-${ESB_VER}.tgz" "https://registry.npmmirror.com/@esbuild/linux-x64/-/linux-x64-${ESB_VER}.tgz"
mkdir -p "$WORK/downloads/esbuild_pkg" "$DT/third_party/esbuild" "$DT/node_modules/@esbuild/linux-x64/bin"
tar -xzf "$WORK/downloads/esbuild-${ESB_VER}.tgz" -C "$WORK/downloads/esbuild_pkg"
cp "$WORK/downloads/esbuild_pkg/package/bin/esbuild" "$DT/third_party/esbuild/esbuild"
cp "$WORK/downloads/esbuild_pkg/package/bin/esbuild" "$DT/node_modules/@esbuild/linux-x64/bin/esbuild"
chmod 755 "$DT/third_party/esbuild/esbuild" "$DT/node_modules/@esbuild/linux-x64/bin/esbuild"
echo "{\"name\":\"@esbuild/linux-x64\",\"version\":\"${ESB_VER}\"}" > "$DT/node_modules/@esbuild/linux-x64/package.json"

echo "=== GN bootstrap (using Clang 23) ==="
cd "$SRC"
export PATH="$SRC/third_party/llvm-build/Release+Asserts/bin:$SRC/third_party/rust-toolchain/bin:$PATH"
mkdir -p out/Default
if [ ! -x out/Default/gn ]; then
  CC="$SRC/third_party/llvm-build/Release+Asserts/bin/clang" \
  CXX="$SRC/third_party/llvm-build/Release+Asserts/bin/clang++" \
  CXXFLAGS="-Wno-error=deprecated-declarations" \
    python3 tools/gn/bootstrap/bootstrap.py --no-last-commit-position -o out/Default/gn
fi

# --- Working source tree with patches applied ---
if [ ! -f "$WORK/src_work/.patches_applied" ]; then
  echo "Preparing working tree $WORK_SRC (copy + domain substitution + patches) ..."
  cp -a "$SRC" "$WORK_SRC"
  # Symlink large toolchains instead of copying
  for d in third_party/llvm-build third_party/rust-toolchain build/linux/debian_bullseye_amd64-sysroot third_party/node/linux; do
    rm -rf "$WORK_SRC/$d"
    mkdir -p "$(dirname "$WORK_SRC/$d")"
    ln -sfn "$SRC/$d" "$WORK_SRC/$d"
  done
  cd "$WORK_SRC"
  python3 "$REPO_DIR/utils/domain_substitution.py" apply \
    "$REPO_DIR/domain_regex.list" "$REPO_DIR/domain_substitution.list" .
  python3 "$REPO_DIR/utils/patches.py" apply "$WORK_SRC" "$REPO_DIR/patches"
  touch "$WORK_SRC/.patches_applied"
fi

cd "$WORK_SRC"
cat > out/Default/args.gn <<EOF
target_os = "linux"
target_cpu = "x64"
is_debug = false
is_official_build = false
is_component_build = ${IS_COMPONENT}
symbol_level = 0
use_remoteexec = false
use_siso = false
chrome_pgo_phase = 0
treat_warnings_as_errors = false
clang_use_chrome_plugins = false
disable_fieldtrial_testing_config = true
safe_browsing_mode = 0
use_official_google_api_keys = false
google_api_key = ""
google_default_client_id = ""
google_default_client_secret = ""
enable_widevine = false
proprietary_codecs = true
ffmpeg_branding = "Chrome"
use_custom_libcxx = true
enable_rust = true
use_cups = false
EOF

if [ "$IS_COMPONENT" = "true" ]; then
  # Local build-only workaround for is_component_build=true (NOT needed for official static
  # release builds where is_component_build=false):
  # upstream fingerprint patches only declare ungoogled_switches in blink/platform and omit
  # BLINK_COMMON_EXPORT on two UA helper functions.
  python3 - <<'EOF'
p1 = "third_party/blink/public/common/user_agent/user_agent_metadata.h"
s = open(p1).read()
s = s.replace("void UpdateUserAgentMetadataFingerprint(", "BLINK_COMMON_EXPORT void UpdateUserAgentMetadataFingerprint(", 1)
s = s.replace("std::string GetUserAgentFingerprintBrandInfo();", "BLINK_COMMON_EXPORT std::string GetUserAgentFingerprintBrandInfo();", 1)
open(p1, "w").write(s)

p2 = "third_party/blink/public/common/BUILD.gn"
s = open(p2).read()
if "//components/ungoogled:ungoogled_switches" not in s:
    i = s.index('component("common")')
    j = s.index("public_deps = [\n", i) + len("public_deps = [\n")
    s = s[:j] + '    "//components/ungoogled:ungoogled_switches",\n' + s[j:]
    open(p2, "w").write(s)
EOF
fi

./out/Default/gn gen out/Default
echo "=== Ready. Build with: ninja -C $WORK_SRC/out/Default -j $JOBS chrome ==="
