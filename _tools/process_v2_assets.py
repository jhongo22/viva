#!/usr/bin/env python3
"""
Process original Cartagena / Calle Viva assets into a 4-keyframe pixel-locked cinema sequence:
  - Frame 0 (street-f0): Midday Caribbean daylight
  - Frame 1 (street-f1): Golden Hour / Atardecer Dorado
  - Frame 2 (street-f2): Blue Hour / Crepúsculo + Wave-1 Neon Ignition
  - Frame 3 (street-f3): Full Neon Night
Plus terracotta/teal facade, coral-stone ledge, brand compass-arch icons, and og-image.jpg.
"""

import os
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva"
RAW = os.path.join(ROOT, "_raw")
IMG = os.path.join(ROOT, "img")
os.makedirs(IMG, exist_ok=True)


def crop_to_aspect(im: Image.Image, target_aspect: float, y_bias: float = 0.5) -> Image.Image:
    w, h = im.size
    cur = w / h
    if abs(cur - target_aspect) < 1e-4:
        return im
    if cur < target_aspect:
        new_h = int(round(w / target_aspect))
        top = int(round((h - new_h) * y_bias))
        return im.crop((0, top, w, top + new_h))
    new_w = int(round(h * target_aspect))
    left = int(round((w - new_w) * 0.5))
    return im.crop((left, 0, left + new_w, h))


def blur_np(arr: np.ndarray, radius: float) -> np.ndarray:
    if arr.ndim == 2:
        pil = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="L")
        pil = pil.filter(ImageFilter.GaussianBlur(radius=radius))
        return np.asarray(pil, dtype=np.float32) / 255.0
    pil = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    pil = pil.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(pil, dtype=np.float32) / 255.0


def build_sky_mask(rgb: np.ndarray) -> np.ndarray:
    h, w, _ = rgb.shape
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sky_cand = (lum > 0.55) & (b >= r - 0.025) & (b >= g - 0.03)
    sky_cand[int(h * 0.62):, :] = False

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(int(w * 0.24), int(w * 0.76)):
        if sky_cand[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if sky_cand[6, x] and not visited[6, x]:
            visited[6, x] = True
            q.append((6, x))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and sky_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    mask = visited.astype(np.float32)
    pil_m = Image.fromarray((mask * 255).astype(np.uint8), mode="L")
    pil_m = pil_m.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.6))
    return np.asarray(pil_m, dtype=np.float32) / 255.0


# Exact sign bounding boxes measured from _raw/v2-grid.jpg:
# (x0, y0, x1, y1, wave, color_rgb)
SIGNS = [
    (0.036, 0.112, 0.100, 0.498, 1, (1.00, 0.62, 0.22)),  # CANTINA - golden amber
    (0.150, 0.252, 0.312, 0.354, 1, (1.00, 0.44, 0.20)),  # EL MIRADOR - coral amber
    (0.232, 0.408, 0.275, 0.556, 1, (1.00, 0.64, 0.22)),  # SON - golden amber
    (0.354, 0.494, 0.376, 0.610, 2, (1.00, 0.40, 0.22)),  # TEATRO - warm coral
    (0.380, 0.530, 0.398, 0.615, 2, (1.00, 0.68, 0.28)),  # CAFÉ - warm amber
    (0.400, 0.540, 0.416, 0.616, 2, (0.28, 0.90, 0.82)),  # VINILO - turquoise neon
    (0.600, 0.530, 0.618, 0.625, 2, (0.28, 0.90, 0.82)),  # JAZZ - turquoise neon
    (0.625, 0.504, 0.644, 0.612, 2, (1.00, 0.62, 0.22)),  # MESÓN - golden amber
    (0.658, 0.468, 0.684, 0.608, 2, (1.00, 0.46, 0.22)),  # POSADA - warm coral
    (0.774, 0.348, 0.816, 0.556, 1, (1.00, 0.64, 0.22)),  # RITMO - golden amber
    (0.904, 0.122, 0.968, 0.500, 1, (1.00, 0.46, 0.20)),  # TERRAZA - coral amber
]


def extract_sign_masks(rgb: np.ndarray):
    """Extract crisp tube masks per sign from dark housings."""
    h, w, _ = rgb.shape
    masks = []
    for (fx0, fy0, fx1, fy1, wave, col) in SIGNS:
        x0, x1 = int(w * fx0), int(w * fx1)
        y0, y1 = int(h * fy0), int(h * fy1)
        patch = rgb[y0:y1, x0:x1]
        pluma = 0.299 * patch[:, :, 0] + 0.587 * patch[:, :, 1] + 0.114 * patch[:, :, 2]
        ph, pw = pluma.shape
        wx = np.maximum(np.sin(np.linspace(0, np.pi, pw, dtype=np.float32)), 0.0) ** 0.32
        wy = np.maximum(np.sin(np.linspace(0, np.pi, ph, dtype=np.float32)), 0.0) ** 0.32
        win = wy[:, None] * wx[None, :]

        local_med = blur_np(pluma, radius=max(2.0, min(pw, ph) * 0.16))
        diff = pluma - local_med
        # High-contrast bright stroke tubes on dark charcoal housing
        raw_m = np.clip((diff - 0.045) / 0.17, 0.0, 1.0)
        # Also include direct bright outlines (pluma > 0.42 inside dark box)
        raw_m = np.maximum(raw_m, np.clip((pluma - 0.42) / 0.28, 0.0, 1.0))
        masks.append((x0, y0, x1, y1, wave, np.array(col, dtype=np.float32), raw_m * win))
    return masks


def add_warm_pools(h: int, w: int, rgb: np.ndarray, sky_mask: np.ndarray, strength: float, cobble_boost: float) -> np.ndarray:
    yy_grid, xx_grid = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy_grid / h
    xn = xx_grid / w
    warm_pools = np.zeros((h, w), dtype=np.float32)
    pools = [
        (0.088, 0.62, 0.032, 0.15, 0.35),   # left doorway CANTINA
        (0.245, 0.64, 0.030, 0.12, 0.28),   # SON window
        (0.790, 0.62, 0.030, 0.12, 0.28),   # RITMO window
        (0.905, 0.64, 0.035, 0.16, 0.36),   # TERRAZA doorway
        (0.500, 0.65, 0.035, 0.045, 0.30),  # vanishing horizon lantern glow
        (0.160, 0.85, 0.16,  0.14, 0.22 * cobble_boost),  # left cobble bounce
        (0.840, 0.85, 0.16,  0.14, 0.22 * cobble_boost),  # right cobble bounce
        (0.500, 0.80, 0.20,  0.16, 0.14 * cobble_boost),  # central cobble warm sheen
    ]
    for cx, cy, rx, ry, st in pools:
        d2 = ((xn - cx) / rx) ** 2 + ((yn - cy) / ry) ** 2
        warm_pools += st * strength * np.exp(-d2 * 1.45)

    pool_col = np.array([0.96, 0.52, 0.18], dtype=np.float32)
    albedo = np.clip(rgb.mean(axis=2) + 0.15, 0.15, 1.0)[:, :, None]
    return warm_pools[:, :, None] * pool_col[None, None, :] * albedo * (1.0 - sky_mask[:, :, None])


def apply_neon_pass(base: np.ndarray, sign_masks, w1_gain: float, w2_gain: float, h: int, w: int) -> np.ndarray:
    out = base.copy()
    neon_accum = np.zeros_like(base)

    # Accumulate per-hue glow channels cleanly using tight/med/wide blurs
    for (x0, y0, x1, y1, wave, col, m) in sign_masks:
        gain = w1_gain if wave == 1 else w2_gain
        if gain <= 0.01:
            continue
        # Darken housing slightly as neon turns on
        h_dark = 1.0 - 0.55 * min(1.0, gain)
        out[y0:y1, x0:x1] *= (1.0 - (1.0 - m)[:, :, None] * (1.0 - h_dark))

        # Place mask into padded full-frame slice or local padded box for fast blur
        pad = 96
        px0, py0 = max(0, x0 - pad), max(0, y0 - pad)
        px1, py1 = min(w, x1 + pad), min(h, y1 + pad)
        loc = np.zeros((py1 - py0, px1 - px0), dtype=np.float32)
        loc[y0 - py0 : y1 - py0, x0 - px0 : x1 - px0] = np.clip(m * gain, 0.0, 1.15)

        tight = blur_np(np.clip(loc, 0.0, 1.0), radius=2.6)
        med   = blur_np(np.clip(loc, 0.0, 1.0), radius=12.0)
        wide  = blur_np(np.clip(loc, 0.0, 1.0), radius=42.0)

        core_col = col * 0.45 + np.array([0.55, 0.52, 0.45], dtype=np.float32)
        glow = (
            loc[:, :, None]   * core_col[None, None, :] * 0.92
            + tight[:, :, None] * col[None, None, :]     * 0.80
            + med[:, :, None]   * (col * 0.88)[None, None, :] * 0.62
            + wide[:, :, None]  * (col * 0.65)[None, None, :] * 0.48
        )
        neon_accum[py0:py1, px0:px1] += glow

    combined = out + neon_accum * (1.0 - out * 0.42)
    over = np.maximum(combined - 0.90, 0.0)
    combined = np.where(combined > 0.90, 0.90 + over / (1.0 + over * 2.4), combined)
    return np.clip(combined, 0.0, 1.0)


def synthesize_keyframes(day_pil: Image.Image):
    rgb = np.asarray(day_pil, dtype=np.float32) / 255.0
    h, w, _ = rgb.shape
    sky_mask = build_sky_mask(rgb)
    sign_masks = extract_sign_masks(rgb)

    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    t_sky = np.clip(yy / 0.64, 0.0, 1.0)[:, :, None]
    cloud_var = np.clip((rgb.mean(axis=2) - 0.72) * 0.45, -0.05, 0.08)[:, :, None]

    # Compress harsh midday cobble highlight patch (y > 0.68) for dusk/night frames
    luma = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2])[:, :, None]
    road_zone = np.clip((yy - 0.68) / 0.16, 0.0, 1.0)[:, :, None]
    sun_patch = np.clip((luma - 0.45) / 0.42, 0.0, 1.0) * road_zone
    rgb_even = rgb * (1.0 - sun_patch * 0.42)

    # --- FRAME 1: GOLDEN HOUR / ATARDECER DORADO ---
    sky_f1 = np.array([0.28, 0.22, 0.40], dtype=np.float32)[None, None, :] * (1.0 - t_sky) ** 1.3 \
           + np.array([0.96, 0.52, 0.28], dtype=np.float32)[None, None, :] * (1.0 - np.abs(t_sky - 0.65) * 1.4).clip(0, 1) \
           + np.array([1.00, 0.76, 0.42], dtype=np.float32)[None, None, :] * (t_sky ** 1.4)
    sky_f1 = np.clip(sky_f1 * 0.82 + cloud_var * np.array([1.0, 0.72, 0.45], dtype=np.float32), 0.0, 1.0)
    # Warm golden sunlight raking facades & cobbles
    street_f1 = np.power(np.clip(rgb, 0.0, 1.0), 1.18) * np.array([1.06, 0.82, 0.58], dtype=np.float32)
    f1 = street_f1 * (1.0 - sky_mask[:, :, None]) + sky_f1 * sky_mask[:, :, None]
    f1 = np.clip(f1 + add_warm_pools(h, w, rgb, sky_mask, strength=0.35, cobble_boost=0.3), 0.0, 1.0)

    # --- FRAME 2: CREPÚSCULO AZUL / PRIMER ENCENDIDO ---
    sky_f2 = np.array([0.075, 0.115, 0.255], dtype=np.float32)[None, None, :] * (1.0 - t_sky) \
           + np.array([0.245, 0.240, 0.430], dtype=np.float32)[None, None, :] * t_sky
    sky_f2 = np.clip(sky_f2 + cloud_var * np.array([0.45, 0.48, 0.72], dtype=np.float32), 0.0, 1.0)
    luma_e = (0.299 * rgb_even[:, :, 0] + 0.587 * rgb_even[:, :, 1] + 0.114 * rgb_even[:, :, 2])[:, :, None]
    cool_f2 = rgb_even * 0.70 + luma_e * 0.30
    street_f2 = np.power(np.clip(cool_f2, 0.0, 1.0), 1.45) * np.array([0.36, 0.41, 0.62], dtype=np.float32) + np.array([0.015, 0.020, 0.042], dtype=np.float32)
    f2_base = street_f2 * (1.0 - sky_mask[:, :, None]) + sky_f2 * sky_mask[:, :, None]
    f2_base = np.clip(f2_base + add_warm_pools(h, w, rgb, sky_mask, strength=0.65, cobble_boost=0.6), 0.0, 1.0)
    f2 = apply_neon_pass(f2_base, sign_masks, w1_gain=0.92, w2_gain=0.28, h=h, w=w)

    # --- FRAME 3: NOCHE DE NEÓN TOTAL ---
    sky_f3 = np.array([0.032, 0.055, 0.118], dtype=np.float32)[None, None, :] * (1.0 - t_sky) \
           + np.array([0.088, 0.135, 0.245], dtype=np.float32)[None, None, :] * t_sky
    sky_f3 = np.clip(sky_f3 + cloud_var * np.array([0.30, 0.40, 0.65], dtype=np.float32), 0.0, 1.0)
    cool_f3 = rgb_even * 0.60 + luma_e * 0.40
    street_f3 = np.power(np.clip(cool_f3, 0.0, 1.0), 1.72) * np.array([0.21, 0.26, 0.42], dtype=np.float32) + np.array([0.010, 0.014, 0.028], dtype=np.float32)
    f3_base = street_f3 * (1.0 - sky_mask[:, :, None]) + sky_f3 * sky_mask[:, :, None]
    f3_base = np.clip(f3_base + add_warm_pools(h, w, rgb, sky_mask, strength=1.0, cobble_boost=1.0), 0.0, 1.0)
    f3 = apply_neon_pass(f3_base, sign_masks, w1_gain=1.12, w2_gain=1.08, h=h, w=w)

    return (
        Image.fromarray((f1 * 255.0).astype(np.uint8), mode="RGB"),
        Image.fromarray((f2 * 255.0).astype(np.uint8), mode="RGB"),
        Image.fromarray((f3 * 255.0).astype(np.uint8), mode="RGB"),
    )


def process_facade(facade_pil: Image.Image) -> Image.Image:
    """Scale v2-facade symmetrically (~39% width) on exact #EFE4D6 stage background."""
    arr = np.asarray(facade_pil, dtype=np.float32)
    h, w, _ = arr.shape
    stage_col = np.array([239.0, 228.0, 214.0], dtype=np.float32)  # #EFE4D6
    bg = arr[15, 15]
    diff = np.abs(arr - bg[None, None, :]).max(axis=2)

    upper = diff[: int(h * 0.93), :] > 20.0
    b_cols = np.where(upper.sum(axis=0) > 20)[0]
    bx0, bx1 = int(b_cols[0]), int(b_cols[-1])
    b_rows = np.where((diff[:, bx0:bx1] > 20.0).sum(axis=1) > 20)[0]
    by0, by1 = int(b_rows[0]), int(b_rows[-1])

    building = arr[by0 : by1 + 1, bx0 : bx1 + 1].copy()
    bh, bw, _ = building.shape
    b_diff = np.abs(building - bg[None, None, :]).max(axis=2)
    fg_mask = np.clip((b_diff - 10.0) / 14.0, 0.0, 1.0)
    fg_mask[int(bh * 0.06) : int(bh * 0.97), int(bw * 0.04) : int(bw * 0.96)] = 1.0
    fg_mask = np.asarray(
        Image.fromarray((fg_mask * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.0)),
        dtype=np.float32,
    ) / 255.0

    comp = building * fg_mask[:, :, None] + stage_col[None, None, :] * (1.0 - fg_mask[:, :, None])
    b_pil = Image.fromarray(np.clip(comp, 0, 255).astype(np.uint8), mode="RGB")

    cw, ch = 1920, 1280
    target_bw = int(round(cw * 0.390))
    target_bh = int(round(bh * (target_bw / bw)))
    b_resized = b_pil.resize((target_bw, target_bh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGB", (cw, ch), (239, 228, 214))
    paste_x = (cw - target_bw) // 2
    paste_y = int(round((ch - target_bh) * 0.56))
    canvas.paste(b_resized, (paste_x, paste_y))
    return canvas


def process_ledge(ledge_pil: Image.Image) -> Image.Image:
    arr = np.asarray(ledge_pil, dtype=np.float32)
    row_mean = arr.mean(axis=(1, 2))
    lit = np.where(row_mean > 15.0)[0]
    y_start = int(lit[0]) if len(lit) and lit[0] > 3 else 0
    cropped = ledge_pil.crop((0, y_start, ledge_pil.width, ledge_pil.height))
    cropped = crop_to_aspect(cropped, 3120.0 / 1328.0, y_bias=0.0)
    out = cropped.resize((1920, 818), Image.Resampling.LANCZOS)

    o_arr = np.asarray(out, dtype=np.float32)
    oh = o_arr.shape[0]
    fade_start = int(oh * 0.85)
    alpha = np.ones((oh, 1, 1), dtype=np.float32)
    alpha[fade_start:, 0, 0] = np.linspace(1.0, 0.0, oh - fade_start, dtype=np.float32) ** 1.4
    band_col = np.array([11.0, 12.0, 16.0], dtype=np.float32)  # #0b0c10
    blended = o_arr * alpha + band_col[None, None, :] * (1.0 - alpha)
    return Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGB")


def save_webp_variants(im: Image.Image, prefix: str, widths_and_q: list):
    w0, h0 = im.size
    for w, q in widths_and_q:
        h = int(round(h0 * (w / w0)))
        resized = im.resize((w, h), Image.Resampling.LANCZOS) if w != w0 else im
        out_path = os.path.join(IMG, f"{prefix}-{w}.webp")
        resized.save(out_path, "WEBP", quality=q, method=6)
        print(f"  {prefix}-{w}.webp: {w}x{h} -> {os.path.getsize(out_path)/1024.0:.1f} KB (q={q})")


def generate_icons_and_og(night_pil: Image.Image):
    # Original Calle Viva emblem: colonial arch + 4-point Caribbean compass star
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0b0c10"/>
  <g transform="translate(10,7)">
    <path d="M5 50V22C5 10.4 12.6 3 22 3s17 7.4 17 19v28h-6.5V22c0-7.2-4.4-12.5-10.5-12.5S11.5 14.8 11.5 22v28z" fill="#f4f2ee"/>
    <path d="M22 14l2.4 6.6L31 23l-6.6 2.4L22 32l-2.4-6.6L13 23l6.6-2.4z" fill="#ff9436"/>
    <path d="M15 50V37h14v13h-4.5v-8.5h-5V50z" fill="#38c6b8"/>
  </g>
</svg>
"""
    with open(os.path.join(ROOT, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg)

    def make_icon(size: int) -> Image.Image:
        ss = 4
        S = size * ss
        im = Image.new("RGBA", (S, S), (11, 12, 16, 255))
        draw = ImageDraw.Draw(im)
        scale = S / 64.0
        ox, oy = 10.0 * scale, 7.0 * scale
        pt = lambda x, y: (ox + x * scale, oy + y * scale)
        cream = (244, 242, 238, 255)
        amber = (255, 148, 54, 255)
        teal = (56, 198, 184, 255)
        dark = (11, 12, 16, 255)

        draw.pieslice([pt(5, 3), pt(39, 37)], 180, 360, fill=cream)
        draw.rectangle([pt(5, 20), pt(39, 50)], fill=cream)
        draw.pieslice([pt(11.5, 9.5), pt(32.5, 30.5)], 180, 360, fill=dark)
        draw.rectangle([pt(11.5, 20), pt(32.5, 50)], fill=dark)
        star = [pt(22, 14), pt(24.4, 20.6), pt(31, 23), pt(24.4, 25.4), pt(22, 32), pt(19.6, 25.4), pt(13, 23), pt(19.6, 20.6)]
        draw.polygon(star, fill=amber)
        draw.rectangle([pt(15, 37), pt(29, 50)], fill=teal)
        draw.rectangle([pt(19.5, 41.5), pt(24.5, 50)], fill=dark)
        return im.resize((size, size), Image.Resampling.LANCZOS)

    ico512 = make_icon(512)
    ico512.save(os.path.join(ROOT, "icon-512.png"), "PNG", optimize=True)
    ico512.resize((192, 192), Image.Resampling.LANCZOS).save(os.path.join(ROOT, "icon-192.png"), "PNG", optimize=True)
    ico512.resize((180, 180), Image.Resampling.LANCZOS).convert("RGB").save(os.path.join(ROOT, "apple-touch-icon.png"), "PNG", optimize=True)
    ico512.resize((48, 48), Image.Resampling.LANCZOS).save(
        os.path.join(ROOT, "favicon.ico"), format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
    )

    og = crop_to_aspect(night_pil, 1200.0 / 630.0, y_bias=0.45).resize((1200, 630), Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", (1200, 630), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(630):
        a = int(220 * ((y / 630.0) ** 1.5))
        od.line([(0, y), (1200, y)], fill=(11, 12, 16, a))
    og = Image.alpha_composite(og, overlay).convert("RGB")
    draw = ImageDraw.Draw(og)
    emblem = make_icon(88).convert("RGBA")
    og.paste(emblem, (64, 476), emblem)
    try:
        title_font = ImageFont.truetype(r"C:\Windows\Fonts\impact.ttf", 72)
        sub_font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)
    except Exception:
        title_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()
    draw.text((174, 466), "CALLE VIVA", font=title_font, fill=(244, 242, 238))
    draw.text((176, 546), "Cartagena al caer la noche · Plazuelas, música, destilados y posadas", font=sub_font, fill=(255, 180, 107))
    og.save(os.path.join(ROOT, "og-image.jpg"), "JPEG", quality=88, optimize=True)
    print("  Generated Calle Viva icons and og-image.jpg")


def main():
    print("1. Synthesizing 4 pixel-locked keyframes (f0 midday -> f1 sunset -> f2 dusk -> f3 neon night)...")
    f0_raw = Image.open(os.path.join(RAW, "v2-street-f0-day.jpg")).convert("RGB")
    f0_2048 = crop_to_aspect(f0_raw, 1.506, y_bias=0.48).resize((2048, 1360), Image.Resampling.LANCZOS)
    f0_2048 = f0_2048.filter(ImageFilter.UnsharpMask(radius=1.3, percent=95, threshold=3))
    f1_2048, f2_2048, f3_2048 = synthesize_keyframes(f0_2048)

    for idx, im in enumerate((f0_2048, f1_2048, f2_2048, f3_2048)):
        im.resize((1280, 850), Image.Resampling.LANCZOS).save(os.path.join(RAW, f"v2-f{idx}-preview.jpg"), "JPEG", quality=92)

    save_webp_variants(f0_2048, "street-f0", [(800, 86), (960, 88), (1280, 90), (1600, 90), (1920, 92), (2048, 92)])
    save_webp_variants(f1_2048, "street-f1", [(1280, 88), (1600, 90), (1920, 90), (2048, 92)])
    save_webp_variants(f2_2048, "street-f2", [(1280, 88), (1600, 90), (1920, 90), (2048, 92)])
    save_webp_variants(f3_2048, "street-f3", [(1280, 88), (1600, 90), (1920, 90), (2048, 92)])

    print("2. Processing terracotta/emerald facade...")
    fac = process_facade(Image.open(os.path.join(RAW, "v2-facade.jpg")).convert("RGB"))
    fac = fac.filter(ImageFilter.UnsharpMask(radius=1.1, percent=75, threshold=3))
    save_webp_variants(fac, "facade", [(720, 86), (960, 88), (1280, 90), (1600, 90), (1920, 92)])

    print("3. Processing coral-stone ledge...")
    ldg = process_ledge(Image.open(os.path.join(RAW, "v2-ledge.jpg")).convert("RGB"))
    ldg = ldg.filter(ImageFilter.UnsharpMask(radius=1.2, percent=80, threshold=3))
    save_webp_variants(ldg, "ledge", [(1280, 88), (1920, 92)])

    print("4. Generating icons & og-image...")
    generate_icons_and_og(f3_2048)
    print("Done!")


if __name__ == "__main__":
    main()
