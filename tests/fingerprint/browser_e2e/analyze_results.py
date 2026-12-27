#!/usr/bin/env python3
"""Standalone analyzer for fp_results_<label>.json (stdlib only)."""
import base64
import json
import struct
import sys
import zlib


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
            "pureBlackChanged": pure_b, "distinctRows": len(rows),
            "minRow": min(rows) if rows else -1, "maxRow": max(rows) if rows else -1}


def load_pix(results):
    out = {}
    for key, r in results.items():
        w = r.get("worker", {})
        gl = r.get("gl", {})
        out[key] = {
            "gid": (128, 128, base64.b64decode(r["gidB64"])) if r.get("gidB64") else None,
            "dataURL": decode_png(r.get("dataURL")) if r.get("dataURL") else None,
            "toBlob": decode_png(r.get("blobPngB64")) if r.get("blobPngB64") else None,
            "workerGid": (128, 128, base64.b64decode(w["gidB64"])) if w.get("gidB64") else None,
            "workerBlob": decode_png(w.get("blobPngB64")) if w.get("blobPngB64") else None,
            "gl": (64, 64, base64.b64decode(gl["pxB64"])) if gl.get("pxB64") else None,
        }
    return out


def analyze(path):
    d = json.load(open(path))
    res = d["results"]
    pix = load_pix(res)
    clean = pix["clean"]
    print("====== ANALYSIS:", path, "======")
    for k, p in pix.items():
        r = res[k]
        gid_vs_clean = diff_pixels(p["gid"], clean["gid"])
        wgid_vs_clean = diff_pixels(p["workerGid"], clean["workerGid"])
        wblob_vs_wblob = diff_pixels(p["workerBlob"], p["workerGid"])
        print(f"[{k}]")
        print(f"  measureWidths = {r.get('measureWidths')}  workerMW = {r.get('worker', {}).get('mw')}")
        print(f"  subRectChannelMismatches={r.get('subRectChannelMismatches')} rereadDiff={r.get('rereadDiff')} samePageDetDiff={r.get('samePageDeterminismDiff')}")
        print(f"  gid vs cleanGid       = {gid_vs_clean}")
        print(f"  toDataURL vs cleanGid = {diff_pixels(p['dataURL'], clean['gid'])}")
        print(f"  toBlob vs cleanGid    = {diff_pixels(p['toBlob'], clean['gid'])}")
        print(f"  toDataURL==gid? {diff_pixels(p['dataURL'], p['gid'])['changed']} px | toBlob==toDataURL? {diff_pixels(p['toBlob'], p['dataURL'])['changed']} px")
        print(f"  workerGid vs cleanWorkerGid = {wgid_vs_clean}")
        print(f"  workerBlob==workerGid? {wblob_vs_wblob['changed']} px")
        print(f"  readPixels vs cleanGL = {diff_pixels(p['gl'], clean['gl'])}  glErr={r.get('gl', {}).get('err')}")
    print("  cross-process determinism (fp12345_a vs b) gid:", diff_pixels(pix["fp12345_a"]["gid"], pix["fp12345_b"]["gid"])["changed"],
          "| toDataURL:", diff_pixels(pix["fp12345_a"]["dataURL"], pix["fp12345_b"]["dataURL"])["changed"],
          "| toBlob:", diff_pixels(pix["fp12345_a"]["toBlob"], pix["fp12345_b"]["toBlob"])["changed"],
          "| gl:", diff_pixels(pix["fp12345_a"]["gl"], pix["fp12345_b"]["gl"])["changed"])
    if "fp67890" in pix:
        print("  seed sensitivity fp12345 vs fp67890 gid diff:", diff_pixels(pix["fp12345_a"]["gid"], pix["fp67890"]["gid"])["changed"],
              "| gl diff:", diff_pixels(pix["fp12345_a"]["gl"], pix["fp67890"]["gl"])["changed"])
    env = res["fp12345_a"]
    print("  env (fp12345): UA=%s platform=%s hw=%s devMem=%s tz=%s webdriver=%s" % (
        env.get("ua"), env.get("platform"), env.get("hardwareConcurrency"), env.get("deviceMemory"), env.get("timeZone"), env.get("webdriver")))
    print("  GL vendor/renderer (fp12345):", res["fp12345_a"].get("gl", {}).get("vendor"), "|", res["fp12345_a"].get("gl", {}).get("renderer"))


if __name__ == "__main__":
    for p in sys.argv[1:]:
        analyze(p)
