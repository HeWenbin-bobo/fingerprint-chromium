#!/usr/bin/env python3
"""Run fingerprint probe inside container against a built Chromium chrome binary.

Usage: python3 run_fp_tests.py <chrome_dir> <label> [quick|full]
Writes <FP_RESULTS_DIR or cwd>/fp_results_<label>.json and prints a summary.
Note: results are posted from the page via HTTP POST, so patch 001 (which silences
Runtime.consoleAPICalled) does not affect data collection.
"""
import base64
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHROME_DIR = sys.argv[1]
LABEL = sys.argv[2]
MODE = sys.argv[3] if len(sys.argv) > 3 else "full"
CHROME = os.path.join(CHROME_DIR, "chrome")
HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fp_test.html")
RESULTS_DIR = os.environ.get("FP_RESULTS_DIR", os.getcwd())


def decode_png(b64_or_dataurl):
    if b64_or_dataurl is None:
        return None
    s = b64_or_dataurl
    if s.startswith("data:"):
        s = s.split(",", 1)[1]
    raw = base64.b64decode(s)
    assert raw[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos = 8
    idat = bytearray()
    w = h = bit_depth = ctype = interlace = None
    plte = None
    trns = None
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        chunk_type = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if chunk_type == b"IHDR":
            w, h, bit_depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", data)
        elif chunk_type == b"PLTE":
            plte = [tuple(data[i:i + 3]) for i in range(0, len(data), 3)]
        elif chunk_type == b"tRNS":
            trns = data
        elif chunk_type == b"IDAT":
            idat.extend(data)
        elif chunk_type == b"IEND":
            break
    assert bit_depth == 8 and interlace == 0, (bit_depth, ctype, interlace)
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    bpp = channels
    stride = w * bpp
    dec = zlib.decompress(bytes(idat))
    out = bytearray()
    prev = bytearray(stride)
    p = 0
    for _y in range(h):
        ftype = dec[p]
        p += 1
        row = bytearray(dec[p:p + stride])
        p += stride
        if ftype == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                row[i] = (row[i] + pr) & 0xFF
        elif ftype != 0:
            raise ValueError("bad filter %d" % ftype)
        prev = row
        out.extend(row)
    rgba = bytearray(w * h * 4)
    for i in range(w * h):
        if ctype == 6:
            rgba[i * 4:i * 4 + 4] = out[i * 4:i * 4 + 4]
        elif ctype == 2:
            rgba[i * 4:i * 4 + 3] = out[i * 3:i * 3 + 3]
            rgba[i * 4 + 3] = 255
        elif ctype == 0:
            g = out[i]
            rgba[i * 4:i * 4 + 4] = bytes((g, g, g, 255))
        elif ctype == 3:
            idx = out[i]
            r, g, b = plte[idx]
            a = trns[idx] if trns and idx < len(trns) else 255
            rgba[i * 4:i * 4 + 4] = bytes((r, g, b, a))
        elif ctype == 4:
            g, a = out[i * 2:i * 2 + 2]
            rgba[i * 4:i * 4 + 4] = bytes((g, g, g, a))
    return (w, h, bytes(rgba))


def diff_pixels(a, b):
    if a is None or b is None or a[0] != b[0] or a[1] != b[1]:
        return {"error": "size mismatch or missing"}
    w, h = a[0], a[1]
    pa, pb = a[2], b[2]
    changed = alpha_changed = max_delta = r_ch = g_ch = b_ch = 0
    pure_w = pure_b = 0
    rows = set()
    for y in range(h):
        row_diff = False
        for x in range(w):
            i = (y * w + x) * 4
            dr, dg, db = abs(pa[i] - pb[i]), abs(pa[i + 1] - pb[i + 1]), abs(pa[i + 2] - pb[i + 2])
            da = abs(pa[i + 3] - pb[i + 3])
            if dr or dg or db or da:
                changed += 1
                row_diff = True
                if dr: r_ch += 1
                if dg: g_ch += 1
                if db: b_ch += 1
                max_delta = max(max_delta, dr, dg, db, da)
                if pa[i] == 255 and pa[i + 1] == 255 and pa[i + 2] == 255:
                    pure_w += 1
                if pa[i] == 0 and pa[i + 1] == 0 and pa[i + 2] == 0:
                    pure_b += 1
            if da:
                alpha_changed += 1
        if row_diff:
            rows.add(y)
    return {"changed": changed, "alphaChanged": alpha_changed, "maxDelta": max_delta,
            "r_ch": r_ch, "g_ch": g_ch, "b_ch": b_ch, "pureWhiteChanged": pure_w,
            "pureBlackChanged": pure_b, "distinctRows": len(rows)}


def extract_pixels(results):
    out = {}
    for key in list(results.keys()):
        r = results[key]
        gid = r.get("gidB64")
        out[key] = {
            "gid": (128, 128, base64.b64decode(gid)) if gid else None,
            "dataURL": decode_png(r.get("dataURL")) if r.get("dataURL") else None,
            "toBlob": decode_png(r.get("blobPngB64")) if r.get("blobPngB64") else None,
            "workerGid": (128, 128, base64.b64decode(r["worker"]["gidB64"])) if r.get("worker", {}).get("gidB64") else None,
            "workerBlob": decode_png(r.get("worker", {}).get("blobPngB64")) if r.get("worker", {}).get("blobPngB64") else None,
            "gl": (64, 64, base64.b64decode(r["gl"]["pxB64"])) if r.get("gl", {}).get("pxB64") else None,
        }
    return out


def summarize(results, pix):
    summary = {}
    for k, r in results.items():
        p = pix[k]
        mw = r.get("measureWidths", [None])
        summary[k] = {
            "subRectChannelMismatches": r.get("subRectChannelMismatches"),
            "rereadDiff": r.get("rereadDiff"),
            "samePageDeterminismDiff": r.get("samePageDeterminismDiff"),
            "measureWidth0": mw[0] if mw else None,
            "tz": r.get("timeZone"), "tzOffset": r.get("tzOffset"),
            "hwConc": r.get("hardwareConcurrency"), "devMem": r.get("deviceMemory"),
            "ua": r.get("ua"), "webdriver": r.get("webdriver"),
            "glErr": r.get("gl", {}).get("err"),
            "workerErr": r.get("worker", {}).get("error"),
            "fatalError": r.get("fatalError"),
            "vsClean_gid": diff_pixels(p["gid"], pix["clean"]["gid"]),
            "toDataURL_vs_getImageData": diff_pixels(p["dataURL"], p["gid"]),
            "toBlob_vs_toDataURL": diff_pixels(p["toBlob"], p["dataURL"]),
            "workerBlob_vs_mainBlob": diff_pixels(p["workerBlob"], p["toBlob"]),
            "workerGid_vs_mainGid": diff_pixels(p["workerGid"], p["gid"]),
        }
    return summary


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = open(HTML_PATH, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(n).decode("utf-8"))
        self.server.received = payload
        self.server.event.set()
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")


def run_one(name, extra_flags, timeout=90):
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    httpd.event = threading.Event()
    httpd.received = None
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    prof = "/tmp/prof_" + name
    shutil.rmtree(prof, ignore_errors=True)
    cmd = [
        CHROME,
        "--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu-sandbox",
        "--enable-unsafe-swiftshader", "--use-gl=angle", "--use-angle=swiftshader",
        "--no-first-run", "--no-default-browser-check", "--disable-background-networking",
        "--disable-component-update", "--disable-sync", "--disable-extensions",
        "--user-data-dir=" + prof,
    ] + extra_flags + ["http://127.0.0.1:%d/fp_test.html" % port]
    proc = subprocess.Popen(cmd, cwd=CHROME_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True)
    got = httpd.event.wait(timeout)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    out, err = proc.communicate(timeout=15)
    httpd.shutdown()
    shutil.rmtree(prof, ignore_errors=True)
    if not got:
        return {"launchError": "timeout waiting for POST", "stderrTail": err.decode("utf-8", "replace")[-3000:]}
    return httpd.received


def main():
    configs = [
        ("clean", []),
        ("fp12345_a", ["--fingerprint=12345"]),
        ("fp12345_b", ["--fingerprint=12345"]),
        ("fp12345_nocanvas", ["--fingerprint=12345", "--disable-spoofing=canvas"]),
    ]
    if MODE == "full":
        configs += [
            ("fp67890", ["--fingerprint=67890"]),
            ("tz_tokyo", ["--fingerprint=12345", "--timezone=Asia/Tokyo"]),
        ]
    results = {}
    for name, flags in configs:
        results[name] = run_one(name, flags)
        r = results[name]
        mw = r.get("measureWidths", [None])
        print("[%s] mw=%s subMismatch=%s tz=%s hw=%s devMem=%s err=%s" % (
            name, mw[0] if mw else None, r.get("subRectChannelMismatches"),
            r.get("timeZone"), r.get("hardwareConcurrency"), r.get("deviceMemory"),
            r.get("fatalError") or r.get("launchError")), flush=True)
    pix = extract_pixels(results)
    summary = summarize(results, pix)
    cross = {
        "deterministic_across_runs_fp12345": diff_pixels(pix["fp12345_a"]["gid"], pix["fp12345_b"]["gid"]),
        "deterministic_readPixels_fp12345": diff_pixels(pix["fp12345_a"]["gl"], pix["fp12345_b"]["gl"]),
        "deterministic_toDataURL_fp12345": diff_pixels(pix["fp12345_a"]["dataURL"], pix["fp12345_b"]["dataURL"]),
        "seed_sensitivity_fp12345_vs_fp67890": diff_pixels(pix["fp12345_a"]["gid"], pix["fp67890"]["gid"]) if "fp67890" in pix else None,
    }
    out = {"results": results, "summary": summary, "cross": cross}
    os.makedirs(RESULTS_DIR, exist_ok=True)
    path = os.path.join(RESULTS_DIR, "fp_results_%s.json" % LABEL)
    with open(path, "w") as f:
        json.dump(out, f, ensure_ascii=False)
    print("SAVED", path)
    print("=== SUMMARY TABLE ===")
    for k, s in summary.items():
        vc = s["vsClean_gid"]
        print("%s: mw=%s subMM=%s reread=%s | gidDiff(clean) changed=%s maxD=%s alphaCh=%s pureW=%s pureB=%s rows=%s | dURL==gid changed=%s | toBlob==dURL changed=%s | workerBlob==blob changed=%s workerGid==gid changed=%s" % (
            k, s["measureWidth0"], s["subRectChannelMismatches"], s["rereadDiff"],
            vc.get("changed"), vc.get("maxDelta"), vc.get("alphaChanged"),
            vc.get("pureWhiteChanged"), vc.get("pureBlackChanged"), vc.get("distinctRows"),
            s["toDataURL_vs_getImageData"].get("changed"),
            s["toBlob_vs_toDataURL"].get("changed"),
            s["workerBlob_vs_mainBlob"].get("changed"),
            s["workerGid_vs_mainGid"].get("changed"),
        ), flush=True)
    print("=== CROSS ===")
    print(json.dumps(cross), flush=True)


if __name__ == "__main__":
    main()
