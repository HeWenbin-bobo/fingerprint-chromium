#!/usr/bin/env python3
"""Extract ShuffleSubchannelColorData verbatim from the repo's 012 patch and run
ASan/UBSan checks in Docker (or directly on Linux with clang++).

Usage from repo root (Windows Git Bash / Linux):
  python tests/fingerprint/cpp_asan/run_cpp_asan.py --docker fp-chromium-build:rt
  # Or on a Linux host/container that already has clang++ + ASan runtime:
  python3 tests/fingerprint/cpp_asan/run_cpp_asan.py

Options:
  --docker IMAGE          Run the tests inside a fresh container of IMAGE.
  --image-ref REF         Git ref for baseline (original) 012 patch (default: refs/heads/148.0.7778.215).
  --baseline-patch FILE   Use this file as original 012 patch instead of git show.
  --compiler PATH         C++ compiler inside container (default: clang++).
  --skip-baseline         Skip original-code regression checks (only test new code).
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

PATCH_REL = "patches/extra/fingerprint/012-canvas-get-image-data.patch"
FN_SIGNATURE = "void StaticBitmapImage::ShuffleSubchannelColorData("


def extract_fn_from_patch(patch_text, label):
    """Extract the C++ function definition (with '+' prefix stripped) from patch text."""
    idx = patch_text.find(FN_SIGNATURE)
    if idx < 0:
        raise RuntimeError("Function %s not found in %s" % (FN_SIGNATURE, label))
    # Back up to start of its patch line
    start = patch_text.rfind("\n", 0, idx) + 1
    lines = patch_text[start:].splitlines()
    out = []
    depth = 0
    seen_open = False
    for raw in lines:
        # Keep added ('+') or context (' ') lines; skip removed ('-') lines and diff headers
        if raw.startswith("@@"):
            break
        if raw.startswith("+"):
            content = raw[1:]
        elif raw.startswith(" "):
            content = raw[1:]
        elif raw.startswith("-"):
            continue
        else:
            break
        out.append(content)
        # Count braces outside of string/char literals and // comments
        i = 0
        in_str = None
        while i < len(content):
            ch = content[i]
            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == in_str:
                    in_str = None
            else:
                if ch in ('"', "'"):
                    in_str = ch
                elif ch == "/" and i + 1 < len(content) and content[i + 1] == "/":
                    break
                elif ch == "{":
                    depth += 1
                    seen_open = True
                elif ch == "}":
                    depth -= 1
            i += 1
        if seen_open and depth == 0:
            break
    if not seen_open or depth != 0:
        raise RuntimeError("Unbalanced braces while extracting function from %s" % label)
    return "\n".join(out) + "\n"


def run_cmd(cmd, cwd=None, env=None):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def parse_kv(text):
    kv = {}
    for tok in text.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            kv[k] = v
    return kv


def run_inside(repo, compiler, baseline_patch_path):
    here = Path(__file__).resolve().parent
    main_cc = here / "main.cc"
    new_patch = (Path(repo) / PATCH_REL).read_text(encoding="utf-8")
    new_fn = extract_fn_from_patch(new_patch, str(PATCH_REL))
    if "minRowBytes()" not in new_fn or "command_line.h" not in new_patch:
        print("WARN: expected minRowBytes() and base/command_line.h include in fixed 012 patch")

    failures = []
    with tempfile.TemporaryDirectory(prefix="fp_asan_") as tmp:
        tmp = Path(tmp)
        (tmp / "new_fn.cc").write_text(new_fn, encoding="utf-8")

        # main.cc includes both old_fn.cc and new_fn.cc. The old function comes from the
        # archived verbatim snapshot baseline_old_fn.cc.txt (original 148 012 code);
        # the new function is extracted live from the current repo 012 patch above.
        has_baseline = baseline_patch_path is not None and baseline_patch_path.exists()
        if has_baseline:
            old_fn = baseline_patch_path.read_text(encoding="utf-8")
        else:
            old_fn = new_fn
        (tmp / "old_fn.cc").write_text(old_fn, encoding="utf-8")

        for r32 in (0, 16):
            plat = "linux(RGBA shift=0)" if r32 == 0 else "windows(BGRA shift=0, R shift=16)"
            bin_path = tmp / ("test_%d" % r32)
            compile_cmd = [
                compiler, "-std=c++17", "-O1", "-g", "-no-pie",
                "-fsanitize=address,undefined", "-fno-omit-frame-pointer",
                "-DSK_R32_SHIFT=%d" % r32,
                "-I", str(tmp), str(main_cc), "-o", str(bin_path),
            ]
            c = run_cmd(compile_cmd)
            if c.returncode != 0:
                print("COMPILE FAILED for %s:\n%s" % (plat, c.stderr[-3000:]))
                failures.append("compile failed (%s)" % plat)
                continue
            print("=== COMPILE OK: %s ===" % plat)

            # 1. New ShuffleSubchannelColorData algorithm invariants (must pass on both platforms)
            r = run_cmd([str(bin_path), "new_algos"])
            print(r.stdout.strip())
            kv = {}
            for line in r.stdout.splitlines():
                if line.startswith("NEW_ALGO "):
                    kv = parse_kv(line)
            for line in r.stdout.splitlines():
                if line.startswith("MEASURETEXT "):
                    mw = parse_kv(line)
            expected = {"deterministic": "1", "idempotent": "1", "subRectMismatch": "0",
                        "maxChannelDelta": "1", "alphaChanged": "0", "pureBWuntouched": "1"}
            for k, v in expected.items():
                if kv.get(k) != v:
                    failures.append("new_algos (%s) %s=%s (want %s)" % (plat, k, kv.get(k), v))
            if int(kv.get("changedPixels", "0")) <= 0:
                failures.append("new_algos (%s) changedPixels is 0 (noise never applied!)" % plat)
            if "runtime error:" in r.stderr or "AddressSanitizer" in r.stderr:
                failures.append("new_algos (%s) sanitizer report:\n%s" % (plat, r.stderr[:1000]))
            # Check measureText factor with 1.0 baseline
            new_w = float(mw.get("new_width", 0) or "0")
            old_w = float(mw.get("old_width", 0) or "0")
            if abs(new_w - 246.98) > 0.01 or new_w <= 0:
                failures.append("new measureText width implausible: %.6f" % new_w)
            if r32 == 0 and old_w < 0:
                print("  confirmed old 015 negative width: old_width=%.5f, new_width=%.5f" % (old_w, new_w))

            # 2. New 016 guard leaves non-RGBA/UBYTE formats untouched (6 formats)
            r = run_cmd([str(bin_path), "new_readpixels_guard"])
            for line in r.stdout.splitlines():
                if line.startswith("GUARD "):
                    print("  " + line)
                    if "untouched=1" not in line:
                        failures.append("new_readpixels_guard modified non-UBYTE buffer: " + line)
            if r.returncode != 0 or "AddressSanitizer" in r.stderr:
                failures.append("new_readpixels_guard sanitizer/crash (%s):\n%s" % (plat, r.stderr[:1000]))

            if has_baseline:
                # 3. Baseline old BGRA behavior: under Windows macros (SK_R32_SHIFT=16) original swaps R/B
                r = run_cmd([str(bin_path), "old_canvas_bgra_bug"])
                print("  baseline BGRA: " + r.stdout.strip())
                if r32 == 16:
                    kv_b = parse_kv(r.stdout)
                    if int(kv_b.get("maxRdiff", "0")) < 100:
                        failures.append("Expected baseline 012 to swap R/B under Windows macro (test harness broken?)")

        # 4. Baseline 016 unguarded format fallback must be caught by ASan as heap-buffer-overflow
        # Build once more with SK_R32_SHIFT=0 binary (already at test_0 if loop ran) and run old_readpixels_oob
        r = run_cmd([str(tmp / "test_0"), "old_readpixels_oob"])
        if has_baseline:
            if r.returncode == 0 or ("heap-buffer-overflow" not in r.stderr and "AddressSanitizer" not in r.stderr):
                failures.append("Expected ASan to catch baseline 016 heap-buffer-overflow, got rc=%d" % r.returncode)
            else:
                first = next((l.strip() for l in r.stderr.splitlines() if "ERROR: AddressSanitizer" in l), "ASan triggered")
                print("  confirmed baseline 016 OOB caught by ASan: %s (exit=%d)" % (first, r.returncode))

    if failures:
        print("\n=== FAILED CHECKS ===")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("\n=== ALL ASan/UBSAN HARNESS CHECKS PASSED ===")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=None, help="Repository root (auto-detected if omitted)")
    ap.add_argument("--docker", help="Docker image to run tests inside (e.g. fp-chromium-build:rt)")
    ap.add_argument("--image-ref", default="refs/heads/148.0.7778.215")
    ap.add_argument("--baseline-patch", help="Override baseline old_fn snapshot path (.cc file)")
    ap.add_argument("--compiler", default="clang++")
    ap.add_argument("--skip-baseline", action="store_true", help="Skip original-code regression checks")
    args = ap.parse_args()

    here = Path(__file__).resolve().parent
    repo = Path(args.repo).resolve() if args.repo else here.parents[2].resolve()

    if args.docker:
        # Host-side wrapper: prepare baseline patch file and mount everything read-only into Docker
        with tempfile.TemporaryDirectory(prefix="fp_baseline_") as tmp:
            tmp_path = Path(tmp)
            baseline_file = tmp_path / "old_fn_snapshot.cc"
            bp_arg = None
            if not args.skip_baseline:
                src_snapshot = Path(args.baseline_patch) if args.baseline_patch else (here / "baseline_old_fn.cc.txt")
                baseline_file.write_bytes(src_snapshot.read_bytes())
                bp_arg = "/baseline/old_fn_snapshot.cc" 
            cmd = [
                "docker", "run", "--rm",
                "-v", repo.as_posix() + ":/repo:ro",
                "-v", here.as_posix() + ":/harness:ro",
                "-v", tmp_path.as_posix() + ":/baseline:ro",
                args.docker,
                "python3", "/harness/run_cpp_asan.py",
                "--repo", "/repo", "--compiler", args.compiler,
            ]
            if bp_arg:
                cmd += ["--baseline-patch", bp_arg]
            else:
                cmd += ["--skip-baseline"]
            env = dict(os.environ, MSYS_NO_PATHCONV="1")
            print("Running in Docker image:", args.docker)
            r = subprocess.run(cmd, env=env)
            sys.exit(r.returncode)

    # Container / Linux host execution
    target_repo = Path(args.repo).resolve() if args.repo else repo
    baseline_path = Path(args.baseline_patch) if args.baseline_patch else None
    run_inside(target_repo, args.compiler, baseline_path)


if __name__ == "__main__":
    main()
