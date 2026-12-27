# fingerprint-chromium 验证工具集（`tests/fingerprint/`）

本目录存放本仓库指纹补丁（`patches/extra/fingerprint/`）的验证脚本与容器构建环境，按用途分三类：

| 目录 | 用途 | 运行成本 |
|---|---|---|
| `cpp_asan/` | C++ 单元级 ASan/UBSan 测试：`ShuffleSubchannelColorData` 直接从当前 `012` 补丁实时提取编译 | 约 1 分钟 |
| `browser_e2e/` | 完整 `chrome` 真机 A/B 指纹探针：页面异步采集后 HTTP POST 回传，不依赖 CDP `console` 事件 | 需已编译的 `chrome`；运行约 2~5 分钟 |
| `docker/` | 可复现的基础编译/运行镜像 `Dockerfile` 与工具链安装脚本 `setup_toolchains.sh` | 全量编译 `chrome` 约 1~2 小时（32 核） |

> 为什么放 `tests/fingerprint/` 而不是 `devutils/`：仓库 CI（`.github/workflows/ci.yml`）对 `utils/` 和 `devutils/` 下全部 Python 强制执行 `yapf` 和 `pylint`；本目录独立于上游工具目录，不影响 CI。

## 1. C++ ASan/UBSan 测试（快速验证 Canvas 012 与 WebGL 016 内存安全）

在 Windows Git Bash 仓库根目录执行（本机已构建 `fp-chromium-build:rt` 镜像）：

```bash
python tests/fingerprint/cpp_asan/run_cpp_asan.py --docker fp-chromium-build:rt
```

脚本做的事：
- 从**当前工作区** `patches/extra/fingerprint/012-canvas-get-image-data.patch` 实时提取 `ShuffleSubchannelColorData` 函数体编译（不是写死的快照）；
- 用 Clang + `-fsanitize=address,undefined -no-pie` 分别在 Linux 宏（`SK_R32_SHIFT=0`）和 Windows 宏（`SK_R32_SHIFT=16`）下编译运行；
- 硬断言：确定性、幂等（不污染画布）、子矩形与全图 0 差异、`maxChannelDelta=1`、`alpha` 不变、纯黑纯白不变、6 种非 `RGBA+UBYTE` 格式 0 写入；
- 对照组 `baseline_old_fn.cc.txt`（原版 012 函数逐字归档）验证测试环境能抓到原版问题：原版 016 对 16-bit 格式触发 ASan `heap-buffer-overflow`、原版 012 在 Windows 宏下 BGRA 红蓝互换、原版 015 缺 `1.0` 缩放因子算出负宽度。

实测通过输出（2026-12-27 真机重跑）：

```
=== COMPILE OK: linux(RGBA shift=0) ===
NEW_ALGO deterministic=1 idempotent=1 subRectMismatch=0 changedPixels=33 maxChannelDelta=1 alphaChanged=0 pureBWuntouched=1
MEASURETEXT old_width=-0.00058 new_width=246.97964 (orig=246.98)
=== COMPILE OK: windows(BGRA shift=0, R shift=16) ===
NEW_ALGO deterministic=1 idempotent=1 subRectMismatch=0 changedPixels=33 maxChannelDelta=1 alphaChanged=0 pureBWuntouched=1
  baseline BGRA: OLD_BGRA changed=10 maxRdiff=150 maxBdiff=151 (R and B swapped if maxdiff ~150)
  confirmed baseline 016 OOB caught by ASan: ...ERROR: AddressSanitizer: heap-buffer-overflow...
=== ALL ASan/UBSAN HARNESS CHECKS PASSED ===
```

## 2. 完整 Chromium 编译环境（Docker）

### 2.1 构建基础镜像

```bash
DOCKER_BUILDKIT=0 docker build --pull=false -t fp-chromium-build:rt tests/fingerprint/docker
```

（注：部分机器 BuildKit 拉元数据会被镜像加速器 401 拒绝，用 `DOCKER_BUILDKIT=0` + 本地已有 `python:3.10-slim-bookworm` 基础镜像可绕过；不在国内可传 `--build-arg APT_MIRROR=deb.debian.org`。）

### 2.2 下载源码与工具链、应用补丁、`gn gen`

源码 tarball（`chromium-148.0.7778.215-lite.tar.xz`，约 1.59 GB）下载地址和 SHA-256 见 `downloads.ini`。准备好 tarball 后执行：

```bash
docker volume create fp_chromium_src
MSYS_NO_PATHCONV=1 docker run --rm -it \
  -v fp_chromium_src:/src -v "G:/path/to/fingerprint-chromium:/repo:ro" \
  -v "G:/path/to/chromium-148.0.7778.215-lite.tar.xz:/work/src.tar.xz:ro" \
  -e TARBALL=/work/src.tar.xz \
  fp-chromium-build:rt bash /repo/tests/fingerprint/docker/setup_toolchains.sh
```

脚本会：
- 按 `DEPS` 中的精确 `object_name`、`sha256sum`、`size_bytes` 下载官方 Clang 23、官方 Rust 工具链（`rustc 1.95.0-dev` + `libclang.so.23` + `bindgen`）、官方 Node（`v24.12.0`），并从虚拟主机域名 `https://<bucket>.storage.googleapis.com/<object>` 下载（绕过 `commondatastorage.googleapis.com` 的 SNI TLS 重置），支持断点续传和 SHA-256 校验；
- 安装 bullseye sysroot、配置 `gperf` 和与 `node_modules` 同版本（`0.25.1`）的 `esbuild` 二进制；
- 用 Clang 23 自举 GN（`--no-last-commit-position`），生成默认 `args.gn` 并跑 `gn gen`。

执行全量编译：

```bash
MSYS_NO_PATHCONV=1 docker run -d --name fp_build -v fp_chromium_src:/src fp-chromium-build:rt bash -c '
  cd /src/src_work
  export PATH=/src/chromium_src/third_party/llvm-build/Release+Asserts/bin:$PATH
  ninja -C out/Default -j 28 chrome > /src/ninja.log 2>&1
  echo $? > /src/NINJA_EXIT
'
```

### 2.3 增量做原版 vs 修复版对比

改动若只涉及少数 `.cc`（例如本分支相对原版只改 6 个 `.cc`）且 `is_component_build=true`：
1. 先在原版补丁树上跑完基线测试；
2. 只替换这 6 个 `.cc` 为修复版内容；
3. `ninja -C out/Default -j 28 chrome` 增量重编（只需重编这几个 `.cc` 并重链对应 `.so`，几分钟完成）。

注意：若在原版树上做过域名替换，不要对 `src_work` 直接重打全套补丁；若对个别文件反向撤补丁生成修复文件，要按逆序先撤后序补丁（例如 `015` 和 `012` 共用 `base_rendering_context_2d.cc`）。

## 3. 真机指纹探针 A/B 测试（`browser_e2e/`）

在编译好的容器里运行（把仓库挂载到 `/repo`）：

```bash
MSYS_NO_PATHCONV=1 docker run --rm \
  -v fp_chromium_src:/src \
  -v "G:/path/to/fingerprint-chromium:/repo:ro" \
  -e FP_RESULTS_DIR=/src/results \
  fp-chromium-build:rt bash -c '
    python3 /repo/tests/fingerprint/browser_e2e/run_fp_tests.py /src/src_work/out/Default orig full
    python3 /repo/tests/fingerprint/browser_e2e/analyze_results.py /src/results/fp_results_orig.json
  '
```

运行配置矩阵（`full` 模式 6 组独立浏览器实例）：
- `clean`（不传 `--fingerprint`，原生基准）
- `fp12345_a` / `fp12345_b`（同种子两次独立启动，验证跨进程确定性）
- `fp12345_nocanvas`（`--fingerprint=12345 --disable-spoofing=canvas`，验证开关）
- `fp67890`（换种子验证敏感性）
- `tz_tokyo`（`--fingerprint=12345 --timezone=Asia/Tokyo` 验证时区联动不冲突）

**为什么不用 `console.log` 或 CDP `Runtime.consoleAPICalled` 采集结果**：`001` 补丁把 `V8RuntimeAgentImpl` 的 `enabled()` 恒置 `false`、`console` 消息回调置空，原版和修复版都收不到 console 事件。探针页直接把所有异步结果 `fetch('/report', {method:'POST'})` 回本地临时 HTTP 服务，因此不受 `001` 影响。PNG 在 Python 端用标准库 `zlib` 自行解码（不经过画布二次 `getImageData`，避免二次加噪）。

## 4. 本次 A/B 真机实测结果摘要（Chromium 148.0.7778.215，Linux x64 Docker）

| 测试项 | 原版 126 补丁 | 修复版（012 合并 + 删 013 + 修 015/016 + 新增 017） |
|---|---|---|
| `measureText` 主线程（原生 `261.240234`） | `-0.000848`（负数） | `261.239866`（±3e-6 内微扰） |
| `measureText` Worker | `261.240234`（未伪装） | `261.239866`（与主线程一致） |
| `toBlob` vs 原生像素 | 0 像素变化（漏加噪泄露） | 与 `toDataURL`/`getImageData` 两两 0 差异 |
| 子矩形 vs 全图 `getImageData` | 8 通道不一致 | 0 不一致 |
| 噪声行分布 | 挤在第 0 行（`distinctRows=1`） | 分散在 55 个不同行 |
| 跨进程确定性（同种子两次启动） | 0 差异 | 0 差异 |
| 纯黑/纯白、alpha、maxDelta | 不变 / Δ≤1 | 不变 / Δ=1 / alphaChanged=0 |
| WebGL `readPixels`（RGBA+UBYTE） | 加噪但挤在第 0 行 | 加噪分散多行、`glErr=0` |
| `--disable-spoofing=canvas` | 部分路径生效 | Canvas 三路 + measureText（含 Worker）+ readPixels 全部关闭 |

未验证边界：Windows 桌面真机浏览器未跑（BGRA 顺序已在 `SK_R32_SHIFT=16` 的 C++ harness 中验证）；WebGL 非 `RGBA+UBYTE` 的越界拦截在 ASan harness 层验证（真实 GL 入口前 WebGL 规范校验已拦截非法组合）。
