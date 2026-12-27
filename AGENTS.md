# AGENTS.md — fingerprint-chromium 的 AI 协作规则

本仓库是 **fingerprint-chromium** 的配置/补丁仓库：在 `ungoogled-chromium` 基础上叠加指纹伪装补丁的 Chromium 构建配置。**仓库里没有 Chromium 源码**，只有补丁、配置清单、Python 工具、验证脚本和文档；Chromium 源码通过 `utils/` 下载或克隆，再由构建环境编译。`CLAUDE.md` 只做 `@AGENTS.md` 导入，`AGENTS.md` 是唯一真源（两文件均已纳入 git 跟踪，改动规则时保持同步）。

## 仓库来源与分支

- fork 链：上游 `adryfish/fingerprint-chromium` → 本仓 `origin` `HeWenbin-bobo/fingerprint-chromium`（GitHub 网页 fork **不会自动复制上游 tag**；但**本地**仓库之前 fetch 上游时已有 129~150 的历史 tag 副本）。**`origin` 远端当前只有下面两个 tag**（历史 tag 未推送，勿顺手全推）：
- **源码在 tag 里，不在 `main`**：`main` 只有 `LICENSE`、`README.md`、`README-ZH.md`、`qqgroup.png`（下载公告）。源码按版本打 tag，且延迟一版公开（150 的源码随 151 发布；`150.0.7871.186` tag 只有 README）。
- 上游原版源码锚点：commit **`13b89eae304123f0710f2d33fd0816a2f61d7ffc`**（上游 `adryfish/fingerprint-chromium` 的 tag `148.0.7778.215` 指向它，上游 tag 永不改动）。需要纯净原版基线对照时用 `git show 13b89eae:<path>` 或 `git switch -c orig/148.0.7778.215 13b89eae`。
- 修复分支：`fix/148-fp-patches`（从 `13b89eae` 检出），包含 Canvas / measureText / WebGL readPixels 修复与 `tests/fingerprint/` 验证工具；已推送到 `origin/fix/148-fp-patches`。
- 本仓 tag 约定（2026-12-27 与用户确认定稿）：
  - 纯版本号 tag `148.0.7778.215` **保持指向原版 `13b89eae`**（本仓 `origin` 已还原为该指向；`origin` 上**没有** `148.0.7778.215` 同名分支，分支列表只有 `main`、`fix/148-fp-patches`）。同名纯版本 tag 只代表该版本原始源码，**绝不移动指向新代码**。
  - 修复版用**新 annotated tag `148.0.7778.215-1`** 发布（tag 名遵循 `chromium_version.txt-revision.txt` 约定，revision 当前为 1）。

### 已发布到 `origin` 的 tag 存档（固定不变，勿移动）

| tag 名 | 类型 | tag 对象 SHA | 指向的 commit SHA | 含义 |
|---|---|---|---|---|
| `148.0.7778.215` | 轻量（commit） | —（即 commit 本身） | `13b89eae304123f0710f2d33fd0816a2f61d7ffc` | 上游 148 原版源码，与上游同名 tag 完全一致 |
| `148.0.7778.215-1` | annotated（tag 对象） | `6aa03e7018cabf513557e7b385564e3d7249c65e` | `c2e40396238b88c8dec3a72d94f3174861ff3255` | 首个真机编译验证修复版（补丁修复 + `tests/fingerprint/` + 规则文档） |
- 拉新版本源码：`git fetch --tags https://github.com/adryfish/fingerprint-chromium.git` 后 `git checkout -b <ver> <ver>`。本地分支名和 tag 名同名时 `git` 报 `refname is ambiguous`，用全名 `refs/heads/<ver>` 或给分支改名。
- 未经用户明确要求，不向 `origin` 推 tag 或其他分支。

## 目录速查

| 路径 | 职责 | 注意 |
|---|---|---|
| `patches/series` | 全部补丁的应用顺序（当前 126 条，相对 `patches/`） | 新增/删除补丁必须同步；`#` 开头为注释 |
| `patches/core/` | 去 Google 依赖、安全浏览、域名替换相关 | 随 Chromium 升级必须保持可用 |
| `patches/extra/` | 功能增强；`extra/fingerprint/` 是本源特有指纹补丁 | 按来源分子目录（bromite/inox/iridium/ungoogled/fingerprint） |
| `patches/extra/fingerprint/` | 指纹伪装补丁 18 个（编号缺口：无 004/008/013/019；013 已删除，功能并入 012，017 为新增文件） | 见下方「指纹补丁地图」 |
| `patches/upstream-fixes/` | 上游修复补丁 | — |
| `chromium_version.txt` | 目标 Chromium 版本（当前 `148.0.7778.215`） | 升版必须改 |
| `revision.txt` | 补丁修订号（当前 `1`） | 与 `chromium_version.txt` 组成 tag 名 |
| `flags.gn` | GN 参数子集（按 key 排序、不可重复） | 不是平台完整 args.gn |
| `downloads.ini` | Chromium 源码 tarball 下载清单 | 用 `-d downloads.ini` 校验（见验证第 2 条） |
| `pruning.list` / `domain_substitution.list` / `domain_regex.list` | 二进制裁剪、域名替换清单与正则 | 前两个由 `devutils/update_lists.py` 生成，勿手改个别行；`domain_regex.list` 替换串必须以 `qjz9zk` 结尾 |
| `utils/` | 下载/解包、克隆源码、应用补丁、裁剪二进制、域名替换 | `utils/patches.py` 调 GNU `patch --ignore-whitespace --forward` |
| `devutils/` | 补丁/配置校验、列表更新、quilt 辅助、pytest | CI 对 `devutils/`、`utils/` 下所有 Python 跑 `yapf`+`pylint` |
| `tests/fingerprint/` | **本仓指纹补丁验证套件**：`cpp_asan/`（C++ ASan/UBSan 测试）、`browser_e2e/`（真机指纹探针与 A/B 分析）、`docker/`（Dockerfile 与工具链脚本） | 详见 `tests/fingerprint/README.md`；故意不放进 `devutils/` 以避开上游 yapf/pylint 全量检查 |
| `docs/` | 上游 ungoogled-chromium 英文文档 | 新增指纹说明优先放本文件或 `docs/flags.md` |
| `.github/workflows/` | CI：`ci.yml`（yapf → pylint → pytest → validate_config → validate_patches） | 见「验证」 |
| `build/`、`chromium_src/`、`chromium_download_cache/` | 本地构建/源码/下载缓存 | 已在 `.gitignore`，不入库 |
| `.idea/`、`.omc/`、`.remember/` | 本地 IDE / agent 状态 | 已在 `.gitignore`，**不要提交** |

## 指纹补丁地图（`patches/extra/fingerprint/`）

开关定义在 `000-add-fingerprint-switches.patch`（`components/ungoogled/ungoogled_switches.{cc,h}`，并加入 `RenderProcessHostImpl::PropagateBrowserCommandLineToRenderer` 转发给渲染进程）。

| 开关 | 语义 | 实际使用位置 |
|---|---|---|
| `--fingerprint=<seed>` | 指纹总开关 + 种子（**必须为数字**，见坑 3） | 几乎全部指纹补丁 |
| `--fingerprint-brand=chrome\|edge\|opera\|vivaldi\|<自定义>` | UA/UA-CH 品牌 | 002 |
| `--fingerprint-brand-version=<ver>` | 品牌版本 | 002 |
| `--fingerprint-platform=windows\|linux\|macos` | 平台/UA-CH/字体/WebGL 平台 | 002、006、011 |
| `--fingerprint-platform-version=<ver>` | UA-CH platformVersion | 002 |
| `--fingerprint-hardware-concurrency=<n>` | 硬编码 CPU 核数 | 005 |
| `--timezone=<IANA tz>` | 时区（**不是** `--fingerprint-timezone`） | 018 |
| `--disable-spoofing=<token>` | 关闭单项伪装，子串匹配 | token：`canvas`、`font`、`gpu`、`audio`、`clientrects`（`canvas` 同时控制 012 Canvas 三路、015 `measureText`、016 `readPixels`，已在真机浏览器实测） |
| `--fingerprint-screen-width` / `--fingerprint-screen-height` / `--fingerprint-device-scale-factor` / `--fingerprint-location` | 仅在 000 声明，**无任何补丁读取**（死开关） | — |

| 补丁 | 作用 |
|---|---|
| 000 | 开关定义与转发 |
| 001 | 禁用 `V8RuntimeAgentImpl` 的 `Runtime.enable` 相关回调（`addBindings` 直接 return、`messageAdded` 空、`enabled()` 恒 false）；**`Runtime.evaluate` 仍可用**，DevTools `Console` 域不受影响，但 CDP 收不到 `Runtime.consoleAPICalled` 事件 |
| 002 | UA/UA-CH：品牌列表（GREASE + Chromium + 可选品牌）、`fullVersionList`、platform/platformVersion/architecture、`navigator.platform`；版本常量在 `components/ungoogled/fingerprint_data.h`；含 `UpdateUserAgentMetadataFingerprint`（在 `user_agent_metadata.cc`） |
| 003 | OfflineAudioContext 采样率加 ±0.01 噪声（`getNoiseData` 已定义但未调用） |
| 005 | `hardwareConcurrency` 按 seed 派生或 `--fingerprint-hardware-concurrency` 覆盖；`deviceMemory` 按 seed 选值 |
| 006 | 字体：按 seed 隐藏字体 / 跨平台替换字体族（字体表写死在补丁里） |
| 007 | `Element.fakeShadowRoot`（暴露 closed shadow root） |
| 009 | `navigator.webdriver` 不因 AutomationControlled 返回 true |
| 010 | headless 产品名 `HeadlessChrome` → `Chrome` |
| 011 | WebGL：`getParameter`/`getShaderPrecisionFormat`/`getContextAttributes.antialias` 按 seed 选真实设备配置（数据在 `components/ungoogled/webgl_config_data.h`，**AUTO-GENERATED 勿手改**；未传 `--fingerprint-platform` 时默认按 `windows` 选配置，即使本机是 Linux 也会返回 Windows D3D11 风格的 renderer） |
| 012 | Canvas 像素噪声核心 `StaticBitmapImage::ShuffleSubchannelColorData(addr, info, srcX, srcY)`：按全局坐标 `(srcX+x, srcY+y)` 做纯整数 FNV-1a 哈希（约 1/256 像素）翻转 R/G/B 最低位；仅处理 `kRGBA_8888_SkColorType`/`kBGRA_8888_SkColorType`，用 `info.minRowBytes()` 步长和 `SK_RGBA_*`/`SK_BGRA_*` shift；不改 alpha、纯黑纯白不变；`getImageData` 直接改返回副本缓冲；`ImageDataBuffer` 的 `ToDataURL` 和 `EncodeImage` 经 `EncodeWithCanvasFingerprintNoise` **拷贝到独立 RGBA_8888 缓冲再加噪编码，不改原画布**（原 013 的 `toDataURL` 功能已并入此处，013 已删除） |
| 014 | `getClientRects`/`getBoundingClientRect`/Range 矩形按 seed 加偏移（`QuadF::Offset`），绝对定位且 top/left 确定值元素跳过 |
| 015 | `measureText` 缩放噪声：FNV-1a(seed) 映射 `[-0.5,0.5]`，`scale_factor = 1.0 + norm_x * 0.000006`（`TextMetrics::Shuffle` 是**乘法**，必须有 `1.0`）；**不限制 `LocalDOMWindow`**，保证主线程与 OffscreenCanvas/Worker 结果一致；受 `--disable-spoofing=canvas` 控制 |
| 016 | WebGL `readPixels` 扰动：**仅对 `GL_RGBA + GL_UNSIGNED_BYTE`（每像素 4 字节）** 调 `ShuffleSubchannelColorData`，其它 format/type 一律跳过防止堆越界写（受 `--disable-spoofing=canvas` 控制；hunk 净增行数保持 `+27` 以免扰动后续补丁行号） |
| 017 | `017-canvas-toblob.patch`：关闭开启指纹时的 `toBlob`/`convertToBlob` idle 逐行编码（`use_idle_encoding = !canvas_fp_noise && ...`），使其汇入 `ImageDataBuffer::EncodeImage` 统一加噪 |
| 018 | 时区：`GetCurrentTimezoneId` / 构造 / `SetIcuTimeZoneAndNotifyV8` 读取 `--timezone` |
| 020 | `getParameter(UNMASKED_VENDOR/RENDERER_WEBGL)` 加 16µs 忙等延迟 |
| 021 | `deviceMemory` 取值 `{8,16,32}`（Chromium 148 `kUpdatedDeviceMemoryLimitsFor2026` 默认开启，原生合法集 `{2,4,8,16,32}`、上限 32，**勿改回 8 封顶**） |

## 改补丁 / 升版工作流

- 补丁必须是 GNU quilt 格式：unified diff、`-p1`（`a/`、`b/` 前缀）、无 fuzz、UTF-8、以 `.patch` 结尾。
- 更新补丁（quilt，Linux）：
  1. `source devutils/set_quilt_vars.sh`
  2. `cd build/src && quilt push -a --refresh`；失败则 `quilt push -f` → 编辑 → `quilt refresh` → 重复
  3. `quilt pop -a`，回仓库根
  4. `./devutils/validate_config.py`、`./devutils/validate_patches.py -l build/src`
- **不用 quilt 手工生成补丁 hunk 时**：`a/` 基线必须是**已应用全部前序 series 补丁**的文件状态（例如 `012` 的前序基线包含前面的 bromite 补丁，**绝不能直接拿未打补丁的 tarball 源文件 diff**，否则上下文必然对不上且 `validate_patches.py` 报 context mismatch）。可用「已打补丁文件反向撤掉目标补丁得到前序文件 → 修改目标文件 → `difflib.unified_diff`/`diff -u` 生成 → 跑 `validate_patches.py` 实测」。
- **共享文件的补丁注意行号联动**：`015` 和 `012` 都改 `base_rendering_context_2d.cc`；`validate_patches.py` 对行号偏移（offset）**零容忍**，改前序补丁净增行数必须同步后续补丁 `@@` 行号。
- 不要对已做域名替换的源码树刷新补丁（先 `./utils/domain_substitution.py revert`）。在 `src_work` 局部对比版本时，若对个别文件反向撤补丁生成另一版，按**逆序**撤（先撤后序补丁如 015，再撤前序如 012）。
- **补丁校验 ≠ C++ 能编译**：`validate_patches.py` 只做补丁应用检查，查不出缺头文件或 API 名错误。本次 `012` 就因真机编译才发现：漏 `base/command_line.h` 和 `ungoogled_switches.h`、误写 `info.rowBytes()`（`SkImageInfo` 只有 **`minRowBytes()`**，`rowBytes()` 属于 `SkPixmap`）。改 C++ 补丁后尽量跑真机编译或至少 `tests/fingerprint/cpp_asan/` 编译验证。
- 升版（按上游 `docs/developing.md`）：改 `chromium_version.txt`/`revision.txt` → 下载/克隆新源码 → `./devutils/update_lists.py -t build/src` → 刷新补丁 → 校验 → 提交；同步 `fingerprint_data.h` 和 `webgl_config_data.h`。

## 验证

### 配置/补丁静态校验

本机 Windows Git Bash 可跑（`python3` 不在 PATH，用 `python`）：

1. `python devutils/check_gn_flags.py`（rc=0）
2. `python devutils/check_downloads_ini.py -d downloads.ini`（**必须加 `-d`**；默认参数把 `str` 当 `Path` 调 `.open` 会抛 `AttributeError`）
3. `python devutils/check_patch_files.py`（series 可读、无重复、无未引用补丁；**请在 Linux 容器中跑**——Windows 下它同样因 `\` 路径分隔符把全部补丁误报为 `Unused patch`，Linux 下实测 0 警告、rc=0）
4. `python -m py_compile utils/*.py devutils/*.py` 或 `ast.parse` 语法检查

在 Linux（或 Linux Docker 容器）中跑：

5. `./devutils/validate_config.py`：Linux 上已通过（rc=0）；**Windows 上必失败**（`check_unused_patches` 用 `\` 路径分隔符把所有补丁误报为 Unused，已知平台假阳性，不要误判为补丁没引用）。
6. `./devutils/validate_patches.py -l <干净未打补丁源码树>`：全量 126/126 `Passed validation` 已实测通过。无完整源码树时可用局部干净树：把 `series` 所有补丁 `--- a/<path>` 引用的源文件从干净源码树按相对路径拷入同一目录（本次 666 个文件即可），再执行 `python3 devutils/validate_patches.py -l /path/to/validate_tree -p /path/to/repo/patches`。
7. `python -m pytest -c devutils/pytest.ini`（在 `devutils/` 下）与 `python -m pytest -c utils/pytest.ini`（在 `utils/` 下，需 GNU `patch`）；CI 还跑 `yapf` 和 `pylint`（`.github/workflows/ci.yml`）。

### 指纹补丁行为与内存安全验证（三层）

| 层级 | 工具 | 说明 |
|---|---|---|
| L1 静态 | 上面第 1~6 项 | 只证明补丁格式/位置/配置正确，**不证明 C++ 编译过、不证明运行时行为** |
| L2 C++ ASan/UBSan | `python tests/fingerprint/cpp_asan/run_cpp_asan.py --docker fp-chromium-build:rt` | 从当前 012 补丁实时提取函数编译，在 Linux/Windows 两套宏下做硬断言与 ASan/UBSan 检查 |
| L3 真机浏览器 A/B | `tests/fingerprint/browser_e2e/`（`run_fp_tests.py` + `analyze_results.py`） | 真实编译出的 `chrome` 加载探针页，测 Canvas 三路一致性、measureText、Worker、readPixels、开关、跨进程确定性 |

完成判据：跑过的命令给出实际输出，没跑的写明「未验证」。**改补丁后必须至少跑 `validate_patches.py`**；宣称“修复有效”或“浏览器没坏”时，优先拿 L2 + L3 真机证据，不要只拿 Python 模拟充当浏览器实测。

## Docker 真机 C++ 编译与运行（已实测跑通 Chromium 148）

完整可复现步骤见 `tests/fingerprint/README.md` 与 `tests/fingerprint/docker/`。本节记录关键经验和本机现成资产。

### 本机已有可复用资产（不在 git 仓库内，存在 Docker 本地）

- 镜像：`fp-chromium-build:rt`（含编译工具、Clang 14/libclang-rt-14、运行库与字体，可直接跑 `chrome` 和 ASan harness）；`fp-chromium-build:llvm20`。
- Docker volume `fp_chromium_src`（挂到容器 `/src`）：
  - `/src/src_work`：已应用补丁（当前工作区源码为修复版 6 文件状态）+ 域名替换，`out/Default/chrome` **已编译完成**（`is_component_build=true`，链接 `./chrome` 成功）；
  - `/src/chromium_src`：干净源码 + 官方 Clang 23（`third_party/llvm-build/Release+Asserts`）+ bullseye sysroot + 官方 Rust 工具链（`rustc 1.95.0-dev` + `libclang.so.23` + `bindgen`）；
  - `/src/backup_orig_6files`：原版 126 补丁下本分支涉及的 6 个 `.cc` 备份（拷回 `src_work` 再跑 `ninja` 几分钟即可切回原版）；
  - `/src/validate_tree`：666 文件局部干净树，可用于 `validate_patches.py`；
  - `/src/fp_results_orig.json`、`/src/fp_results_fixed.json`：原版与修复版各 6 组浏览器运行的完整原始探针结果。

### 工具链踩坑与正确做法（都真机踩过）

1. **源码 tarball**：官方 `chromium-<ver>-lite.tar.xz`（约 1.59 GB）含全部子仓库源码（v8/skia/angle/webrtc），但缺 CIPD/GCS 预编译工具（clang、gn、node、rust-toolchain、sysroot、esbuild）。GitHub 的 `chromium/chromium` 镜像只有主仓，**没有 DEPS 子仓库，不能用来编译**。
2. **GCS 下载绕过 SNI 重置**：`commondatastorage.googleapis.com` 常被 TLS 重置，而虚拟主机地址 `https://<bucket>.storage.googleapis.com/<object>` 在直连网络畅通时可用（网络抖动时用 `curl --http1.1 -C -` 循环续传直到 SHA-256 匹配）。DEPS 中 `dep_type: 'gcs'` 条目的 `object_name`/`sha256sum`/`size_bytes` 是精确下载依据（官方 `tools/clang/scripts/update.py` 可用 `CDS_CLANG_BUCKET_OVERRIDE=https://chromium-browser-clang.storage.googleapis.com` 直接跑）。
3. **Rust 工具链必须用官方完整包**：手工用国内镜像拼稳定版 `rustc` 会因 `-Z allow-features=` 等 nightly 参数报错（`the option 'Z' is only accepted on the nightly compiler`），而 cargo 自编译的 bindgen 配系统 libclang 14 会因 Clang 23 参数（`-std=c++23`、`-fno-lifetime-dse`、`-mllvm` 等）解析失败。下载 DEPS 指定的 `rust-toolchain-*.tar.xz` 一次解决（自带 `rustc` nightly、`lib/libclang.so.23`、`bin/bindgen`；GN 不需要再写 `rust_sysroot_absolute`/`rustc_version` 覆盖）。
4. **Node 必须用官方包**：DevTools/WebUI 脚本使用 `import.meta.dirname` 和 `.js` ESM，Debian Node 18 必挂；DEPS 的 `src/third_party/node/linux`（Chromium 官方 Node v24.12.0）下载解压后把 `third_party/node/linux/node-linux-x64/bin/node` 软链过去即可（`check_version` 也要求它）。
5. **esbuild 版本严格匹配**：`third_party/devtools-frontend/src/node_modules/esbuild/package.json` 要求什么版本（148 为 `0.25.1`），`third_party/esbuild/esbuild` 二进制就得是什么版本（`esbuild.js` 用 `ESBUILD_BINARY_PATH` 指到这里）。
6. **GN bootstrap 与 `args.gn`**：GN bootstrap 需要 `mkdir -p out/Default` + Clang 23（`CC`/`CXX` 环境变量）+ `CXXFLAGS="-Wno-error=deprecated-declarations"` + `--no-last-commit-position`。`args.gn` 中删掉已废弃参数（`build_chromecast`、`enable_nacl`、`use_goma`）以避免 `--fail-on-unused-args`；`use_cups = false` 绕过 sysroot 无 `cups-config`。`gperf` 软链 `/usr/bin/gperf` 到 `third_party/gperf/cipd/bin/gperf`。
7. **`is_component_build=true` 的额外本地构建修改**：上游指纹补丁在分 `.so` 链接下会暴露未声明依赖/导出宏缺失（`libblink_core.so`/`libblink_common.so` 找不到 `switches::kFingerprint*` 和 `UpdateUserAgentMetadataFingerprint`）。本地构建树改法（**不写进仓库补丁**，官方默认 `is_component_build=false` 静态链接不需要）：
   - `third_party/blink/public/common/BUILD.gn` 的 `component("common")` 的 `public_deps` 加 `"//components/ungoogled:ungoogled_switches"`；
   - `third_party/blink/renderer/core/BUILD.gn` 的 `component("core")` 的 `deps` 加 `"//components/ungoogled:ungoogled_switches"`；
   - `user_agent_metadata.h` 的 `UpdateUserAgentMetadataFingerprint`/`GetUserAgentFingerprintBrandInfo` 加 `BLINK_COMMON_EXPORT`。
8. **增量切换原版/修复版**：`is_component_build=true` 且有 `.TOC` 机制，只替换改动的几个 `.cc` 再 `ninja chrome` 只重编几个目标 + 重链相关 `.so`；不要切 `is_component_build`（那会改 `-DCOMPONENT_BUILD` 宏导致数万个 `.o` 全量重编）。
9. **Docker 使用细节**：Windows Git Bash 调 docker 必须带 `MSYS_NO_PATHCONV=1`（否则 `-w /src` 被 MSYS 转成 Windows 路径）；Python 给 `docker run` 传 stdin 要加 `-i`；长编译用 detached 容器 + 写 `/src/*_EXIT` 退出码文件并在后台监控（同时监听容器退出与非零退出码，避免假死等待）。本机还有其他常驻容器（如 `calciumion/new-api` 的 `new-api-slave`），清理时**只删本次任务创建的具名临时容器**，绝不按镜像名或泛称批量杀容器。

## 踩过的坑与约束（规则速查）

1. **不要把 `main` 当源码分支**：`main` 只有 4 个文件；源码在 tag。fork 默认不带 tag。
2. **本地分支与 tag 同名**：不要写 `git checkout 148.0.7778.215`（可能切到 tag 分离头指针），**也不要写 `git checkout refs/heads/...`（Git 会把完整 ref 路径当 commit-ish 处理而进入 detached HEAD，已实测踩中）**；切分支统一用 **`git switch <分支名>`**（switch 只接受分支名）并检查 `git symbolic-ref HEAD` 非空确认在分支上。
3. **`--fingerprint` 种子必须是纯数字**：005/021 用 `std::stoull`（非数字抛异常可能崩渲染进程），002 用 `base::StringToInt`、011 用 `base::StringToUint64`（非数字静默为 0）。字符串 id 先转数字哈希。
4. **死开关不要写进文档当可用功能**：`--fingerprint-screen-width/height`、`--fingerprint-device-scale-factor`、`--fingerprint-location` 只声明未实现。
5. **`--disable-spoofing=canvas` 同时控制多项 canvas 类伪装**：012（getImageData/编码）、015（measureText 含 Worker）、016（readPixels）都判断了 `canvas` token，不只是关 2D Canvas。
6. **`measureText` 的 `TextMetrics::Shuffle(factor)` 是乘法缩放**（bromite 补丁定义，`width_ *= factor`），因子必须是 `1.0 + noise`。原版 015 传 `norm_x * 0.00001`（无 `1.0`），真机实测主线程文字宽度变成 `-0.00085`；且原版 `HostAsOffscreenCanvas()` 分支强转 `LocalDOMWindow` 在 Worker 中恒为 null，导致原版 Worker `measureText` 完全未加噪——主线程负值/Worker 正常是极易被网站识破的指纹破绽。
7. **图像编码有三条路径**：`getImageData`（直接改返回的 `ImageData` 缓冲）、`toDataURL`（`ImageDataBuffer::ToDataURL` **直接调 `ImageEncoder::Encode`**，不经过 `EncodeImage`）、`toBlob`/`convertToBlob`（`CanvasAsyncBlobCreator`：主线程 PNG/JPEG 默认走 idle 逐行 `ImageEncoder::Create`+`encodeRows` **绕过 `EncodeImage`**，Worker/WebP 走 `EncodeImage`）。原版只在 012/013/EncodeImage 零散加噪，真机实测原版 `toBlob` 返回像素与原生 `clean` **0 像素差异（完全漏加噪）**，这就是新增 017 + 012 统一编码加噪的原因。
8. **`ImageDataBuffer` 原地改像素会污染原画布**：非纹理、非 lazy、非 unpremul 时才拷贝到独立 `SkData`，其余分支 `peekPixels` 引用原图内存；所以 012 编码加噪必须拷贝到自建 `std::vector<uint8_t>` RGBA_8888 缓冲再编码。
9. **`SkGetPackedR32` 与平台宏陷阱**：`SK_R32_SHIFT` 在 Windows=16、Linux=0，BGRA 分支混用 `SK_R32_SHIFT` 会在 Windows 上 R/B 互换（ASan harness 实测 `maxRdiff=150`）；按 `colorType` 用 `SK_RGBA_*`/`SK_BGRA_*` 常量宏。Bromite 旧宏 `writable_addr(T,p,s,x,y)` 外层无括号会触发 UBSan misaligned load，新代码不用该宏。
10. **WebGL `readPixels` 格式校验**：C++ 层 `ReadPixelsHelper` 的扰动只能作用于 `GL_RGBA + GL_UNSIGNED_BYTE`（4 字节/像素）；对 `UNSIGNED_SHORT_4_4_4_4` 等 2 字节格式按 4 字节读写会直接堆越界（原版 ASan 3/3 复现）。网页调非法 format/type 组合虽先被 WebGL 规范层拒绝，但合法实现色格式（`IMPLEMENTATION_COLOR_READ_*`）存在非 UBYTE 组合，C++ 守卫不可省。
11. **WebGL 011 在 Linux/未知平台行为**：011 只有 Windows（13 套）和 macOS（2 套）配置；未传 `--fingerprint-platform` 时默认按 `windows` 选配置（所以在 Linux 浏览器里 `UNMASKED_RENDERER` 会显示 `Intel Arc ... D3D11`），传 `--fingerprint-platform=linux` 时不伪装（返回 nullptr）。这是既有行为，不是 bug 回归。
12. **`--fingerprint-timezone` 不存在**，开关名是 `--timezone`。
13. **`001` 对自动化采集的影响**：`001` 只禁 `V8RuntimeAgentImpl` 的 enable/消息回调，不禁 `Runtime.evaluate`，也不影响 `Console` 域；但 Playwright/CDP 监听 `console` 事件或 `Runtime.consoleAPICalled` 会收不到页面日志。写自动化验证时用 `Runtime.evaluate` 读返回值或页面内 `fetch` POST 回传结果。
14. **`deviceMemory` 上限 32 是 Chromium 148 原生行为**：`kUpdatedDeviceMemoryLimitsFor2026` 默认开启，合法集 `{2,4,8,16,32}`（本机官方 Chrome 158 实测也是 32），不要把 021 改回 8 封顶（上游 issue #100 说 16/32 是假值的结论不适用于 148）。
15. **Windows 检出 CRLF**：`core.autocrlf=true`、仓库 blob 多为 LF。修改补丁文件时统一用 LF 写补丁内容，不要提交整文件 CRLF 翻转；`validate_patches.py` 严格匹配上下文行。仓库已加 `.gitattributes` 强制 `*.sh` 以 LF 检出，避免 shell 脚本挂载进 Linux 容器出现 `\r` 语法错误。
16. **`webgl_config_data.h` 是生成文件**（`AUTO-GENERATED ... DO NOT EDIT`），不要手改个别条目。
17. **上游 README（148 tag）是通用 ungoogled-chromium 文档**，fingerprint 的下载/源码发布说明在 `main` 的 `README-ZH.md`/`README.md`；本仓库没有平台打包脚本，Windows/macOS 打包参考 ungoogled 对应平台仓库并把 ungoogled-chromium 子模块 URL 换成 `fingerprint-browser`。
18. **隐私/凭据**：仓库不应出现密码、API key、cookie、代理凭据；审查配置时不得复述凭据值；不要修改用户的代理软件配置。
19. **发版流程**：tag 名 = `chromium_version.txt`-`revision.txt`；`main` 的 README 表格登记源码 tag 与下载链接；源码 tag 延迟一版发布。

## Git 协作

- 远程：`origin` = `HeWenbin-bobo/fingerprint-chromium`（fork）；上游 = `adryfish/fingerprint-chromium`（未配置为 remote，按需直接 URL fetch）。
- 未经用户明确要求，不执行 `git commit`/`git tag`/`git push`。用户明确要求 push 时，**只推用户确认的 ref**（分支或 tag），不要顺手推未确认的其它分支或 tag、不动 `main`。
- **发 tag 原则（2026-12-27 与用户讨论定稿）**：**tag 是版本锚点，新版本发新 tag，绝不把已有同名版本 tag 移向新 commit**（否则同名版本会出现两套代码、破坏可复现性）。
  1. 纯版本号 tag（如 `148.0.7778.215`）只对应原版发布源码，与上游同名 tag 保持同一 commit。
  2. 后续修复版发布用 `chromium_version.txt-revision.txt` 格式的新 tag（如 `148.0.7778.215-1`，必要时递增 `revision.txt` 或用明确的 `-fpfixN` 后缀并记录），并用 **annotated tag（`git tag -a`）** 写入发布说明（改了什么、为什么、验证数据与未验证项），推送 `origin` 时不推上游。
  3. 分支合并（merge）是分支集成动作，不等于发 tag；**不要为了满足「合并回 tag」而把同名 tag 移动走**。若确实需要移动或删除远端已有 tag，必须先记录旧 SHA、说明影响并单独征得用户明确同意；远端分支删除也需明确确认，禁止默认强推。

### 提交信息规则（硬性）

> **每次 commit 都要写详细到底做了什么。**

1. **标题格式**：提交标题沿用现有风格：`Update to Chromium <ver>` 或 `<type>: <英文简述>`（`fix`/`feat`/`refactor`/`test`/`docs`/`chore` 等）。标题只写一句话概括，**详细内容写在 commit body（正文）里**。
2. **commit body 必须写清三部分，不能省略成一两句空话**：
   - **做了什么（Changes）**：逐文件/补丁列出具体改动——改了哪个补丁的哪个函数/hunk、新增了哪个文件、删除了哪个补丁、配置或 series 怎么调整、每个改动点具体怎么实现的。
   - **为什么改（Why）**：原代码/原补丁的真实缺陷或需求背景（最好带具体复现现象或触发条件）。
   - **怎么验证的（Verification）**：列出实际执行过的验证命令和真实结果（通过的项写具体输出指标），**没跑/没覆盖的项明确写「未验证」**，严禁把没跑的说成已验证或假绿。
3. **暂存区审查**：提交前检查 `git status` 与 `git diff --cached`：不得包含 `build/`、`chromium_src/`、`chromium_download_cache/`、`__pycache__/`、`.coverage`、`.idea/`、`.omc/`、`.remember/`、大型编译产物、原始探针大 JSON 或任何凭据。
4. **规则文档同步**：`AGENTS.md` 和 `CLAUDE.md` 已纳入 git 跟踪：更新规则或补丁地图时必须同步更新它们并一起提交（`CLAUDE.md` 保持只含 `@AGENTS.md`）。
5. **自检失败禁假绿与脚本防中断**：① 任何写在 commit body 里的「已验证 / 已断言通过」都必须是刚真实跑过且退出码为 0 的检查；若检查脚本报错（如 AssertionError）必须先停下查清原因，**严禁检查失败后继续 commit/push 并在正文写通过**；② 多步执行验证+提交时脚本开头必须 `set -e`，防止中间断言失败后仍继续往下 commit。③ 另注意脚本化 merge/tag/push：多步合并脚本开头必须 `set -e`，且**推送前硬断言 `HEAD` 非分离、merge commit 的第二父提交等于被合并分支 SHA**（不能盲信 `MERGE_SHA=$(git rev-parse HEAD)`——merge 失败时它会返回旧 HEAD）。另外 `git merge` 自身就会创建 merge commit，提交身份必须同时传给 `git -c user.name=... -c user.email=... merge ...`（只传给后面的 `git commit` 会导致 merge 报 `Committer identity unknown` 中止）。
6. **推 annotated tag 与校验 ref**：`git ls-remote --tags` 会同时输出 tag 对象 SHA（无 `^{}` 行）和解包后的目标 commit SHA（`^{}` 行），**两者本来不同，不是推错**；本地核对 `git rev-parse refs/tags/<tag>` 是 tag 对象、`git rev-parse "refs/tags/<tag>^{commit}"` 才是 commit。推分支/tag 时 refspec 一律写全 `refs/heads/<b>:refs/heads/<b>`、`refs/tags/<t>:refs/tags/<t>`，避免同名歧义或误删（删除远端分支同理用 `:refs/heads/<name>` 全路径）。
7. **本机 git 提交/推送环境注意**（2026-12 实测）：
   - Windows Schannel 直连 GitHub 常报 `schannel: ... CRYPT_E_REVOCATION_OFFLINE`，走系统代理 `127.0.0.1:7897` 又可能出现 TLS EOF。可在**单条 git 命令**上加 `-c http.sslBackend=openssl -c http.proxy=`（直连 openssl）绕过，**不要改全局 git config 或系统代理设置**。
   - 本机未配置全局 `user.name`/`user.email`，提交时用 `git -c user.name="..." -c user.email="..." commit ...`（默认用仓库 owner 身份 `HeWenbin-bobo <HeWenbin-bobo@users.noreply.github.com>`，除非用户指定其它身份；不写全局配置）。
   - 系统已配 Git Credential Manager（`credential.helper` 在 `--system` 作用域）；push 时设 `GIT_TERMINAL_PROMPT=0` 避免无凭据时无限挂起交互输入。

## 用户偏好

- 中文交流；补丁内注释、文档用简体中文（与 `patches/extra/fingerprint/*` 现有中文注释一致）或与所在文件一致的语言。
- 对「界面/文档声称与实现不一致」零容忍：死开关、未生效参数、`.gitignore` 实际未忽略的路径都要如实标明并修正。
- 对「静默失败 / 假绿」零容忍：验证必须给实际输出，未跑写明「未验证」；脚本断言失败必须以非零退出码失败，不能只打印一行字继续绿。
- 改补丁前先追完整条链：`patches/series` → 补丁 hunk → 目标 Chromium 源文件 → 开关读取处 → 构建结果。
- 本机进程与系统红线：不 kill 主对话进程或无关进程（不按名称批量 `taskkill`/`pkill`），不动用户的 `new-api-slave` 等常驻容器，不改 Clash/代理配置。
