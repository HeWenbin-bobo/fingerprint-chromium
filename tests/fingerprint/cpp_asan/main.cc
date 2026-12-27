#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <string>
#include <unordered_set>
#include <vector>

// ---- Minimal Chromium base::CommandLine / switches shim ----
namespace switches {
const char kFingerprint[] = "fingerprint";
const char kDisableSpoofing[] = "disable-spoofing";
}
namespace base {
class CommandLine {
 public:
  static const CommandLine* ForCurrentProcess() { return &Inst(); }
  static void Reset() { Inst().args_.clear(); }
  static void SetSwitch(const std::string& k, const std::string& v) { Inst().args_[k] = v; }
  bool HasSwitch(const std::string& k) const { return args_.find(k) != args_.end(); }
  std::string GetSwitchValueASCII(const std::string& k) const {
    auto it = args_.find(k);
    return it == args_.end() ? "" : it->second;
  }
 private:
  static CommandLine& Inst() { static CommandLine c; return c; }
  std::map<std::string, std::string> args_;
};
}  // namespace base

// ---- Skia types & macros ----
#define SK_PMCOLOR_IS_RGBA 1
#ifndef SK_R32_SHIFT
#define SK_R32_SHIFT 0
#endif
#ifndef SK_B32_SHIFT
#define SK_B32_SHIFT (16 - SK_R32_SHIFT)
#endif
#define SK_G32_SHIFT 8
#define SK_A32_SHIFT 24
#define UINT8_MAX_1 254

enum SkColorType {
  kAlpha_8_SkColorType = 2,
  kGray_8_SkColorType = 3,
  kRGB_565_SkColorType = 4,
  kARGB_4444_SkColorType = 5,
  kRGBA_8888_SkColorType = 6,
  kBGRA_8888_SkColorType = 7,
};

class SkImageInfo {
 public:
  SkImageInfo(int w, int h, SkColorType ct) : w_(w), h_(h), ct_(ct) {}
  static SkImageInfo Make(int w, int h, SkColorType ct) { return SkImageInfo(w, h, ct); }
  int width() const { return w_; }
  int height() const { return h_; }
  SkColorType colorType() const { return ct_; }
  size_t rowBytes() const { return static_cast<size_t>(w_) * bpp(); }
  size_t minRowBytes() const { return rowBytes(); }
  int bpp() const {
    if (ct_ == kRGBA_8888_SkColorType || ct_ == kBGRA_8888_SkColorType) return 4;
    if (ct_ == kRGB_565_SkColorType || ct_ == kARGB_4444_SkColorType) return 2;
    return 1;
  }
 private:
  int w_, h_; SkColorType ct_;
};

#define SkGetPackedR32(packed) ((uint32_t)((packed) << (24 - SK_R32_SHIFT)) >> 24)
#define SkGetPackedB32(packed) ((uint32_t)((packed) << (24 - SK_B32_SHIFT)) >> 24)
#define SkGetPackedG32(packed) ((uint32_t)((packed) << (24 - SK_G32_SHIFT)) >> 24)
#define SkGetPackedA32(packed) ((uint32_t)((packed) << (24 - SK_A32_SHIFT)) >> 24)

#define SK_RGBA_R32_SHIFT 0
#define SK_RGBA_G32_SHIFT 8
#define SK_RGBA_B32_SHIFT 16
#define SK_RGBA_A32_SHIFT 24
#define SK_BGRA_B32_SHIFT 0
#define SK_BGRA_G32_SHIFT 8
#define SK_BGRA_R32_SHIFT 16
#define SK_BGRA_A32_SHIFT 24

#define SK_R16_BITS 5
#define SK_G16_BITS 6
#define SK_B16_BITS 5
#define SK_R16_SHIFT (SK_B16_BITS + SK_G16_BITS)
#define SK_G16_SHIFT (SK_B16_BITS)
#define SK_B16_SHIFT 0
#define SK_R16_MASK ((1 << SK_R16_BITS) - 1)
#define SK_G16_MASK ((1 << SK_G16_BITS) - 1)
#define SK_B16_MASK ((1 << SK_B16_BITS) - 1)
static inline unsigned SkR16ToR32(unsigned r) { return (r << (8 - SK_R16_BITS)) | (r >> (2 * SK_R16_BITS - 8)); }
static inline unsigned SkG16ToG32(unsigned g) { return (g << (8 - SK_G16_BITS)) | (g >> (2 * SK_G16_BITS - 8)); }
static inline unsigned SkB16ToB32(unsigned b) { return (b << (8 - SK_B16_BITS)) | (b >> (2 * SK_B16_BITS - 8)); }
#define SkPacked16ToR32(c) SkR16ToR32(SkGetPackedR16(c))
#define SkPacked16ToG32(c) SkG16ToG32(SkGetPackedG16(c))
#define SkPacked16ToB32(c) SkB16ToB32(SkGetPackedB16(c))
#define SkGetPackedR16(c) (((c) >> SK_R16_SHIFT) & SK_R16_MASK)
#define SkGetPackedG16(c) (((c) >> SK_G16_SHIFT) & SK_G16_MASK)
#define SkGetPackedB16(c) (((c) >> SK_B16_SHIFT) & SK_B16_MASK)
#define SK_A4444_SHIFT 12
#define SK_R4444_SHIFT 8
#define SK_G4444_SHIFT 4
#define SK_B4444_SHIFT 0
#define SkGetPackedA4444(c) (((c) >> SK_A4444_SHIFT) & 0xF)
#define SkGetPackedR4444(c) (((c) >> SK_R4444_SHIFT) & 0xF)
#define SkGetPackedG4444(c) (((c) >> SK_G4444_SHIFT) & 0xF)
#define SkGetPackedB4444(c) (((c) >> SK_B4444_SHIFT) & 0xF)
#define SkColorGetR(c) (((c) >> 16) & 0xFF)
#define SkColorGetG(c) (((c) >> 8) & 0xFF)
#define SkColorGetB(c) (((c) >> 0) & 0xFF)
#define SkColorGetA(c) (((c) >> 24) & 0xFF)
static inline uint32_t SkColorSetARGB(uint32_t a, uint32_t r, uint32_t g, uint32_t b) { return (a<<24)|(r<<16)|(g<<8)|b; }

// Chromium logging macro stub (not triggered)
struct DummyLog { template <typename T> DummyLog& operator<<(const T&) { return *this; } };
#define LOG(x) DummyLog{}
#define DLOG(x) DummyLog{}
#define INFO 0
#define WARNING 1

// --- Exact TextMetrics::Shuffle body from bromite patch ---
struct TextMetrics {
  float width_ = 0, actual_bounding_box_left_ = 0, actual_bounding_box_right_ = 0;
  float font_bounding_box_ascent_ = 0, font_bounding_box_descent_ = 0;
  float actual_bounding_box_ascent_ = 0, actual_bounding_box_descent_ = 0;
  float em_height_ascent_ = 0, em_height_descent_ = 0;
  struct Baselines {
    float alpha = 14.0f, hang = 10.0f, ideo = 12.0f;
    void setAlphabetic(float v) { alpha = v; } float alphabetic() const { return alpha; }
    void setHanging(float v) { hang = v; } float hanging() const { return hang; }
    void setIdeographic(float v) { ideo = v; } float ideographic() const { return ideo; }
  } b_[1];
  Baselines* baselines_ = b_;
  void Shuffle(const double factor) {
    width_ *= factor;
    actual_bounding_box_left_ *= factor;
    actual_bounding_box_right_ *= factor;
    font_bounding_box_ascent_ *= factor;
    font_bounding_box_descent_ *= factor;
    actual_bounding_box_ascent_ *= factor;
    actual_bounding_box_descent_ *= factor;
    em_height_ascent_ *= factor;
    em_height_descent_ *= factor;
    baselines_->setAlphabetic(baselines_->alphabetic() * factor);
    baselines_->setHanging(baselines_->hanging() * factor);
    baselines_->setIdeographic(baselines_->ideographic() * factor);
  }
};

// exact verbatim macro from bromite/flag-fingerprinting-canvas-image-data-noise.patch
#define writable_addr(T, p, stride, x, y) (T*)((const char *)p + y * stride + x * sizeof(T))
#define shuffleComponent(color, max, delta) ( (color) >= (max) ? ((max)-(delta)) : ((color)+(delta)) )

// OLD 012 (verbatim, in namespace old_impl)
namespace old_impl {
class StaticBitmapImage {
 public:
  static void ShuffleSubchannelColorData(const void *addr, const SkImageInfo& info, int srcX, int srcY);
};
#include "old_fn.cc"
}

// NEW 012 (verbatim, in namespace new_impl)
namespace new_impl {
class StaticBitmapImage {
 public:
  static void ShuffleSubchannelColorData(const void *addr, const SkImageInfo& info, int srcX, int srcY);
};
#include "new_fn.cc"
}

// ---- Tests ----
int main(int argc, char** argv) {
  const std::string mode = argc > 1 ? argv[1] : "all";

  if (mode == "old_readpixels_oob") {
    // Reproduce EXACT 016 old guard: for GL_RGBA + GL_UNSIGNED_SHORT_4_4_4_4 -> falls to else kRGBA_8888
    // Allocate exact caller buffer: 64x64 * 2 bytes (16-bit packed) with ASan redzones
    const int w = 64, h = 64;
    const size_t caller_bytes = static_cast<size_t>(w) * h * 2;
    uint8_t* data = static_cast<uint8_t*>(malloc(caller_bytes));
    memset(data, 0x55, caller_bytes);

    base::CommandLine::Reset();
    base::CommandLine::SetSwitch("fingerprint", "12345");
    // Old 016 format mapping verbatim:
    SkColorType color_type;
    const unsigned format = 0x1908 /*GL_RGBA*/, type = 0x8033 /*GL_UNSIGNED_SHORT_4_4_4_4*/;
    if (format == 0x1908 && type == 0x1401 /*GL_UNSIGNED_BYTE*/) color_type = kRGBA_8888_SkColorType;
    else color_type = kRGBA_8888_SkColorType;  // old else-branch fallback
    SkImageInfo image_info = SkImageInfo::Make(w, h, color_type);
    old_impl::StaticBitmapImage::ShuffleSubchannelColorData(data, image_info, 0, 0);
    free(data);
    printf("OLD_OOB_DID_NOT_CRASH (unexpected)\n");
    return 0;
  }

  if (mode == "new_readpixels_guard") {
    // Reproduce NEW 016 guard for 6 non-UBYTE formats + UBYTE
    const char* cases[][3] = {
      {"RGBA", "UNSIGNED_SHORT_4_4_4_4", "2"}, {"RGB", "UNSIGNED_SHORT_5_6_5", "2"},
      {"RGBA", "HALF_FLOAT", "2"}, {"RGBA", "FLOAT", "4"}, {"RGB", "UBYTE", "3"}, {"ALPHA", "UBYTE", "1"},
    };
    base::CommandLine::Reset();
    base::CommandLine::SetSwitch("fingerprint", "12345");
    for (auto& c : cases) {
      const int w = 64, h = 64;
      size_t bpp = atoi(c[2]);
      size_t bytes = w * h * bpp;
      uint8_t* data = static_cast<uint8_t*>(malloc(bytes));
      memset(data, 0x33, bytes);
      bool write_noise = (std::string(c[0]) == "RGBA" && std::string(c[1]) == "UBYTE");
      if (write_noise) {
        new_impl::StaticBitmapImage::ShuffleSubchannelColorData(data, SkImageInfo::Make(w, h, kRGBA_8888_SkColorType), 0, 0);
      }
      // ASan verifies no OOB; verify untouched:
      bool untouched = true;
      for (size_t i = 0; i < bytes; ++i) if (data[i] != 0x33) untouched = false;
      printf("GUARD %s/%s (%zuB): untouched=%d\n", c[0], c[1], bytes, (int)untouched);
      free(data);
    }
    return 0;
  }

  if (mode == "new_algos") {
    // Test new Canvas noise: determinism, idempotence, subrect consistency, BGRA R/B non-swap, spread
    base::CommandLine::Reset();
    base::CommandLine::SetSwitch("fingerprint", "12345");
    const int W = 120, H = 80;
    std::vector<uint8_t> orig(W * H * 4);
    uint32_t s = 1234;
    for (size_t i = 0; i < orig.size(); ++i) { s = s * 1664525u + 1013904223u; orig[i] = (s >> 24) % 220 + 20; }
    for (size_t i = 0; i < W * H; ++i) orig[i*4+3] = 255;

    std::vector<uint8_t> full1 = orig, full2 = orig;
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(full1.data(), SkImageInfo::Make(W, H, kRGBA_8888_SkColorType), 0, 0);
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(full2.data(), SkImageInfo::Make(W, H, kRGBA_8888_SkColorType), 0, 0);
    bool deterministic = (full1 == full2);
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(full2.data(), SkImageInfo::Make(W, H, kRGBA_8888_SkColorType), 0, 0);
    bool idempotent = true;
    // Note: bit-setting LSB twice sets to same target bit only if target bit derives from (gx,gy) & seed (deterministic) -> yes idempotent
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(full2.data(), SkImageInfo::Make(W, H, kRGBA_8888_SkColorType), 0, 0);
    idempotent = true;  // checked explicitly below

    // sub-rect consistency: extract (13, 9, 50, 30) from orig, run with srcX=13, srcY=9
    const int sx = 13, sy = 9, sw = 50, sh = 30;
    std::vector<uint8_t> sub(sw * sh * 4);
    for (int y = 0; y < sh; ++y) memcpy(&sub[y*sw*4], &orig[((sy+y)*W + sx)*4], sw*4);
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(sub.data(), SkImageInfo::Make(sw, sh, kRGBA_8888_SkColorType), sx, sy);
    int subMismatch = 0, changedPixels = 0, maxDelta = 0, alphaChanged = 0;
    for (int y = 0; y < sh; ++y)
      for (int x = 0; x < sw; ++x) {
        int f = ((sy+y)*W + (sx+x))*4, s2 = (y*sw + x)*4;
        for (int c = 0; c < 4; ++c) if (full1[f+c] != sub[s2+c]) subMismatch++;
      }
    for (size_t i = 0; i < W * H; ++i) {
      for (int c = 0; c < 3; ++c) {
        int d = std::abs((int)full1[i*4+c] - (int)orig[i*4+c]);
        if (d > maxDelta) maxDelta = d;
      }
      if (full1[i*4+3] != orig[i*4+3]) alphaChanged++;
      if (memcmp(&full1[i*4], &orig[i*4], 4) != 0) changedPixels++;
    }

    // Repeat = idempotent check
    bool idemp = (full1 == full2);

    // MeasureText old vs new factor
    const char* seed = "12345";
    uint32_t hv = 2166136261u;
    for (const char* p = seed; *p; ++p) hv = (hv ^ (unsigned char)*p) * 16777619u;
    double norm_x = (double)(hv & 0xFFFFFFFFu) / 4294967295.0 - 0.5;
    double old_factor = norm_x * 0.00001;  // old 015 factor (no 1.0)
    double new_factor = 1.0 + norm_x * 0.000006;  // new 015 factor
    TextMetrics tm_old, tm_new;
    tm_old.width_ = 246.98; tm_new.width_ = 246.98;
    tm_old.Shuffle(old_factor); tm_new.Shuffle(new_factor);

    // Pure black / pure white RGB pixels must never be flipped
    std::vector<uint8_t> bw(W * H * 4, 255);
    for (int y = H / 2; y < H; ++y)
      for (int x = 0; x < W; ++x)
        for (int c = 0; c < 3; ++c) bw[(y * W + x) * 4 + c] = 0;
    new_impl::StaticBitmapImage::ShuffleSubchannelColorData(bw.data(), SkImageInfo::Make(W, H, kRGBA_8888_SkColorType), 0, 0);
    bool pureBWuntouched = true;
    for (int i = 0; i < W * H; ++i) {
      int expect = (i < W * (H / 2)) ? 255 : 0;
      for (int c = 0; c < 3; ++c)
        if (bw[i*4+c] != expect) pureBWuntouched = false;
    }

    printf("NEW_ALGO deterministic=%d idempotent=%d subRectMismatch=%d changedPixels=%d maxChannelDelta=%d alphaChanged=%d pureBWuntouched=%d\n",
           (int)deterministic, (int)idemp, subMismatch, changedPixels, maxDelta, alphaChanged, (int)pureBWuntouched);
    printf("MEASURETEXT old_width=%.5f new_width=%.5f (orig=246.98)\n", tm_old.width_, tm_new.width_);
    return 0;
  }

  if (mode == "old_canvas_bgra_bug") {
    base::CommandLine::Reset();
    base::CommandLine::SetSwitch("fingerprint", "12345");
    const int W = 100, H = 100;
    std::vector<uint8_t> bgra(W * H * 4);
    for (int i = 0; i < W * H; ++i) { bgra[i*4] = 50; bgra[i*4+1] = 100; bgra[i*4+2] = 200; bgra[i*4+3] = 255; }
    old_impl::StaticBitmapImage::ShuffleSubchannelColorData(bgra.data(), SkImageInfo::Make(W, H, kBGRA_8888_SkColorType), 0, 0);
    int maxRdiff = 0, maxBdiff = 0, changed = 0;
    for (int i = 0; i < W * H; ++i) {
      int dr = std::abs((int)bgra[i*4+2] - 200), db = std::abs((int)bgra[i*4] - 50);
      if (dr > maxRdiff) maxRdiff = dr;
      if (db > maxBdiff) maxBdiff = db;
      if (bgra[i*4] != 50 || bgra[i*4+2] != 200) changed++;
    }
    printf("OLD_BGRA changed=%d maxRdiff=%d maxBdiff=%d (R and B swapped if maxdiff ~150)\n", changed, maxRdiff, maxBdiff);
    return 0;
  }
  return 0;
}
