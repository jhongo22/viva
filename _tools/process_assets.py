#!/usr/bin/env python3
"""
Process Noche Viva assets:
1. Crop/align street-day to exact 1.506 aspect ratio (2048x1360) and synthesize pixel-aligned street-night.
2. Clean & center colonial facade on exact #EBE1D7 stage background.
3. Crop & feather dark stone ledge band to exact #0b0b0c bottom transition.
4. Export responsive WebP variants for street-day, street-night, facade, ledge, and editorial cards.
5. Generate brand icons (favicon.svg, favicon.ico, apple-touch-icon.png, icon-192.png, icon-512.png) and og-image.jpg.
"""

import os
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageFont

ROOT = r"D:\Jhongo\COSAS DE GCRISK\demos-autonomek\noche-viva"
RAW = os.path.join(ROOT, "_raw")
IMG = os.path.join(ROOT, "img")
FONTS = os.path.join(ROOT, "fonts")
os.makedirs(IMG, exist_ok=True)


def crop_to_aspect(im: Image.Image, target_aspect: float, y_bias: float = 0.5) -> Image.Image:
    w, h = im.size
    cur = w / h
    if abs(cur - target_aspect) < 1e-4:
        return im
    if cur < target_aspect:
        # too tall -> crop height
        new_h = int(round(w / target_aspect))
        top = int(round((h - new_h) * y_bias))
        return im.crop((0, top, w, top + new_h))
    else:
        # too wide -> crop width
        new_w = int(round(h * target_aspect))
        left = int(round((w - new_w) * 0.5))
        return im.crop((left, 0, left + new_w, h))


def blur_np(arr: np.ndarray, radius: float) -> np.ndarray:
    """Gaussian blur on float32 2D or 3D [0..1] array via PIL."""
    if arr.ndim == 2:
        pil = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="L")
        pil = pil.filter(ImageFilter.GaussianBlur(radius=radius))
        return np.asarray(pil, dtype=np.float32) / 255.0
    pil = Image.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    pil = pil.filter(ImageFilter.GaussianBlur(radius=radius))
    return np.asarray(pil, dtype=np.float32) / 255.0


def build_sky_mask(rgb: np.ndarray) -> np.ndarray:
    """Flood-fill connected sky region from top center of street-day."""
    h, w, _ = rgb.shape
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    # Sky pixels: bright, bluish/white-cloud, high above horizon (y < 0.65 * h)
    # Exclude warm cream/yellow building facades where r > b + 0.04
    sky_cand = (lum > 0.56) & (b >= r - 0.025) & (b >= g - 0.03)
    sky_cand[int(h * 0.64):, :] = False

    visited = np.zeros((h, w), dtype=bool)
    q = deque()
    # Seed along top row in the central sky corridor (30%..70% width)
    for x in range(int(w * 0.25), int(w * 0.75)):
        if sky_cand[0, x]:
            visited[0, x] = True
            q.append((0, x))
        if sky_cand[5, x] and not visited[5, x]:
            visited[5, x] = True
            q.append((5, x))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and sky_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    mask = visited.astype(np.float32)
    # Slightly dilate by 1px and feather 2px for clean roofline anti-aliasing
    pil_m = Image.fromarray((mask * 255).astype(np.uint8), mode="L")
    pil_m = pil_m.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(pil_m, dtype=np.float32) / 255.0


def fix_motel_to_hotel(rgb: np.ndarray) -> np.ndarray:
    """Subtly retouch the tiny 'M' on the inner-right blue sign (0.605..0.620, 0.512..0.602) toward 'H'."""
    out = rgb.copy()
    h, w, _ = out.shape
    # The 'M' sits at roughly top letter slot of (0.605..0.620, 0.512..0.602)
    x0, x1 = int(w * 0.6075), int(w * 0.6185)
    y0, y1 = int(h * 0.520), int(h * 0.535)
    patch = out[y0:y1, x0:x1]
    if patch.size == 0:
        return out
    ph, pw, _ = patch.shape
    # Sample blue sign background color from corners of patch
    bg = np.median(patch[:, :2], axis=(0, 1))
    # Clear center V of M and draw crisp H crossbar matching vertical stems
    lum = patch.mean(axis=2)
    bright_col = np.percentile(patch[lum > lum.mean() + 0.08], 85, axis=0) if np.any(lum > lum.mean() + 0.08) else np.array([0.85, 0.82, 0.75], dtype=np.float32)
    cx0, cx1 = int(pw * 0.30), int(pw * 0.70)
    cy_mid = ph // 2
    # Fill interior between left and right vertical stems with blue bg
    patch[int(ph * 0.12):int(ph * 0.88), cx0:cx1] = bg
    # Draw horizontal crossbar of 'H'
    bar_h = max(1, ph // 7)
    patch[cy_mid - bar_h // 2 : cy_mid + (bar_h + 1) // 2, cx0 - 1 : cx1 + 1] = bright_col
    out[y0:y1, x0:x1] = patch
    return out


def synthesize_street_night(day_pil: Image.Image) -> Image.Image:
    """Create pixel-aligned nocturnal neon version from daylight street."""
    rgb = np.asarray(day_pil, dtype=np.float32) / 255.0
    h, w, _ = rgb.shape

    sky_mask = build_sky_mask(rgb)

    # 1. Slate-blue night sky gradient modulated by subtle cloud texture
    yy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    zenith = np.array([0.055, 0.095, 0.165], dtype=np.float32)   # #0e182a
    horizon = np.array([0.135, 0.215, 0.310], dtype=np.float32)  # #22374f
    sky_grad = zenith[None, None, :] * (1.0 - np.clip(yy / 0.62, 0.0, 1.0))[:, :, None] + \
               horizon[None, None, :] * np.clip(yy / 0.62, 0.0, 1.0)[:, :, None]
    cloud_luma = np.clip((rgb.mean(axis=2) - 0.75) * 0.35, -0.04, 0.06)[:, :, None]
    night_sky = np.clip(sky_grad + cloud_luma * np.array([0.4, 0.55, 0.75], dtype=np.float32), 0.0, 1.0)

    # 2. Nocturnal architecture & cobblestones (deep slate-blue shadows, preserved detail)
    # Softly compress harsh daytime sunlight patches on the cobblestone street (y > 0.65)
    luma = (0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2])[:, :, None]
    road_zone = np.clip((yy - 0.65) / 0.18, 0.0, 1.0)[:, :, None]
    sun_patch = np.clip((luma - 0.42) / 0.40, 0.0, 1.0) * road_zone
    rgb_even = rgb * (1.0 - sun_patch * 0.48)
    luma_even = (0.299 * rgb_even[:, :, 0] + 0.587 * rgb_even[:, :, 1] + 0.114 * rgb_even[:, :, 2])[:, :, None]
    cool_base = rgb_even * 0.62 + luma_even * 0.38
    dark_street = np.power(np.clip(cool_base, 0.0, 1.0), 1.65)
    dark_street = dark_street * np.array([0.23, 0.29, 0.43], dtype=np.float32) + \
                  np.array([0.012, 0.018, 0.032], dtype=np.float32)

    night = dark_street * (1.0 - sky_mask[:, :, None]) + night_sky * sky_mask[:, :, None]

    # 3. Extract crisp neon tube masks for every vintage blade sign
    # Format: (x0, y0, x1, y1, mode, housing_darken, boost)
    signs = [
        (0.086, 0.075, 0.140, 0.460, "bodega",  0.48, 1.15),
        (0.224, 0.330, 0.391, 0.392, "warm",    0.42, 0.92),  # LA HABANERA
        (0.308, 0.396, 0.331, 0.553, "bright",  0.48, 1.15),  # SALSA
        (0.365, 0.501, 0.381, 0.587, "bright",  0.48, 1.15),  # CAFÉ
        (0.398, 0.502, 0.413, 0.592, "bright",  0.48, 1.15),  # CINE
        (0.430, 0.531, 0.443, 0.614, "bright",  0.48, 1.15),  # TABACOS
        (0.569, 0.556, 0.580, 0.612, "bright",  0.48, 1.05),  # BAR
        (0.582, 0.546, 0.594, 0.608, "bright",  0.48, 1.05),  # PAN
        (0.605, 0.512, 0.620, 0.602, "bright",  0.48, 1.15),  # HOTEL
        (0.700, 0.400, 0.727, 0.555, "bright",  0.48, 1.15),  # RUMBA
        (0.870, 0.102, 0.922, 0.476, "paladar", 0.45, 1.25),  # PALADAR
    ]

    tube_mask = np.zeros((h, w), dtype=np.float32)

    for (fx0, fy0, fx1, fy1, mode, h_dark, boost) in signs:
        x0, x1 = int(w * fx0), int(w * fx1)
        y0, y1 = int(h * fy0), int(h * fy1)
        patch = rgb[y0:y1, x0:x1]
        pluma = 0.299 * patch[:, :, 0] + 0.587 * patch[:, :, 1] + 0.114 * patch[:, :, 2]

        # Smooth edge fade inside bounding box so no hard rectangular seams
        ph, pw = pluma.shape
        wx = np.maximum(np.sin(np.linspace(0, np.pi, pw, dtype=np.float32)), 0.0) ** 0.35
        wy = np.maximum(np.sin(np.linspace(0, np.pi, ph, dtype=np.float32)), 0.0) ** 0.35
        win = wy[:, None] * wx[None, :]

        if mode == "paladar":
            # Coral-orange letters & border on blue background
            warm_sig = patch[:, :, 0] - 0.55 * patch[:, :, 2] - 0.25 * patch[:, :, 1]
            # Also capture bright highlights on letters
            raw_m = np.clip((warm_sig - 0.04) / 0.24, 0.0, 1.0)
        elif mode == "warm":
            # LA HABANERA: warm terracotta letters & rim on dark slate background
            warm_sig = patch[:, :, 0] - 0.75 * patch[:, :, 2]
            hi_sig = pluma - np.percentile(pluma, 45)
            raw_m = np.clip(np.maximum((warm_sig - 0.05) / 0.22, (hi_sig - 0.09) / 0.20), 0.0, 1.0)
        elif mode == "bodega":
            # BODEGA: raised brass/cream letters with dark outline on sage-grey housing
            local_med = blur_np(pluma, radius=max(3.0, pw * 0.12))
            # Letters have bright cream faces and rim relative to housing
            diff = pluma - local_med
            warmth = patch[:, :, 0] - patch[:, :, 2]
            raw_m = np.clip((diff - 0.025) / 0.14 + np.clip((warmth - 0.05) * 2.0, 0.0, 0.6), 0.0, 1.0)
        else:
            # Dark housing with bright cream/white letters
            local_med = blur_np(pluma, radius=max(2.0, pw * 0.22))
            diff = pluma - local_med
            raw_m = np.clip((diff - 0.05) / 0.19, 0.0, 1.0)

        # Darken the sign housing background slightly so neon pops cleanly
        housing_mask = win * (1.0 - raw_m)
        night[y0:y1, x0:x1] *= (1.0 - housing_mask[:, :, None] * (1.0 - h_dark))

        tube_mask[y0:y1, x0:x1] = np.maximum(tube_mask[y0:y1, x0:x1], np.clip(raw_m * win * boost, 0.0, 1.25))

    # 4. Multi-scale burnt-orange neon glow from tube_mask
    tight = blur_np(np.clip(tube_mask, 0.0, 1.0), radius=2.8)
    med   = blur_np(np.clip(tube_mask, 0.0, 1.0), radius=12.0)
    wide  = blur_np(np.clip(tube_mask, 0.0, 1.0), radius=48.0)

    core_col  = np.array([1.00, 0.91, 0.72], dtype=np.float32)  # hot amber-white tube
    tight_col = np.array([1.00, 0.56, 0.18], dtype=np.float32)  # vivid burnt-orange
    med_col   = np.array([0.98, 0.38, 0.08], dtype=np.float32)  # rich neon orange halo
    wide_col  = np.array([0.75, 0.24, 0.04], dtype=np.float32)  # ambient wall bounce

    neon_light = (
        np.clip(tube_mask, 0, 1.2)[:, :, None] * core_col[None, None, :] * 0.92
        + tight[:, :, None] * tight_col[None, None, :] * 0.85
        + med[:, :, None]   * med_col[None, None, :]   * 0.65
        + wide[:, :, None]  * wide_col[None, None, :]  * 0.55
    )

    # 5. Subtle warm amber doorway/interior glows & cobblestone reflections
    yy_grid, xx_grid = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy_grid / h
    xn = xx_grid / w
    warm_pools = np.zeros((h, w), dtype=np.float32)
    # (cx, cy, rx, ry, strength)
    pools = [
        (0.205, 0.55, 0.035, 0.14, 0.38),   # left arched doorway
        (0.268, 0.65, 0.022, 0.08, 0.25),   # left lower window
        (0.840, 0.56, 0.030, 0.14, 0.34),   # right arched doorway
        (0.922, 0.64, 0.035, 0.15, 0.38),   # right shop doorway
        (0.500, 0.62, 0.035, 0.05, 0.32),   # vanishing point horizon glow
        (0.180, 0.82, 0.14,  0.14, 0.22),   # cobblestone bounce left (below BODEGA/HABANERA)
        (0.820, 0.82, 0.14,  0.14, 0.22),   # cobblestone bounce right (below RUMBA/PALADAR)
        (0.500, 0.78, 0.18,  0.16, 0.15),   # central cobble warm sheen
    ]
    for cx, cy, rx, ry, st in pools:
        d2 = ((xn - cx) / rx) ** 2 + ((yn - cy) / ry) ** 2
        warm_pools += st * np.exp(-d2 * 1.4)

    pool_col = np.array([0.92, 0.42, 0.12], dtype=np.float32)
    # Modulate pools by underlying street albedo so dark shadows keep texture
    albedo = np.clip(rgb.mean(axis=2) + 0.15, 0.15, 1.0)[:, :, None]
    warm_bounce = warm_pools[:, :, None] * pool_col[None, None, :] * albedo * (1.0 - sky_mask[:, :, None])

    # Screen-like additive blend with soft highlight roll-off (Reinhard-like)
    combined = night + neon_light * (1.0 - night * 0.45) + warm_bounce
    # Soft highlight compression above 0.92 so neon cores stay lush without harsh clipping
    over = np.maximum(combined - 0.90, 0.0)
    combined = np.where(combined > 0.90, 0.90 + over / (1.0 + over * 2.5), combined)
    combined = np.clip(combined, 0.0, 1.0)

    return Image.fromarray((combined * 255.0).astype(np.uint8), mode="RGB")


def process_facade(facade_pil: Image.Image) -> Image.Image:
    """
    Center facade cleanly on solid #EBE1D7 stage background, remove horizontal ground line
    beyond building walls, and scale building so it spans ~31%..69% width with seam at 50.00%.
    """
    arr = np.asarray(facade_pil, dtype=np.float32)
    h, w, _ = arr.shape
    stage_col = np.array([235.0, 225.0, 215.0], dtype=np.float32)  # #EBE1D7

    # Measure background color at top-left
    bg = arr[15, 15]
    diff = np.abs(arr - bg[None, None, :]).max(axis=2)

    # Find horizontal bounds of the main building (ignoring 1-3px ground line at y > 0.90)
    upper_body = diff[: int(h * 0.89), :] > 20.0
    col_counts = upper_body.sum(axis=0)
    b_cols = np.where(col_counts > 20)[0]
    bx0, bx1 = int(b_cols[0]), int(b_cols[-1])

    row_counts = (diff[:, bx0:bx1] > 20.0).sum(axis=1)
    b_rows = np.where(row_counts > 20)[0]
    by0, by1 = int(b_rows[0]), int(b_rows[-1])

    # Erase anything outside [bx0-1 .. bx1+1] (removes the stray thin horizontal line!)
    # and match flat background inside outer margins to #EBE1D7
    building = arr[by0:by1 + 1, bx0:bx1 + 1].copy()
    bh, bw, _ = building.shape

    # Softly harmonize building edge pixels against #EBE1D7
    # Build alpha mask where flat outer background pixels outside cornice/walls fade to stage_col
    b_diff = np.abs(building - bg[None, None, :]).max(axis=2)
    fg_mask = np.clip((b_diff - 10.0) / 14.0, 0.0, 1.0)
    # Keep solid interior of building 100% opaque
    fg_mask[int(bh * 0.06):int(bh * 0.97), int(bw * 0.04):int(bw * 0.96)] = 1.0
    fg_mask_pil = Image.fromarray((fg_mask * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.0))
    fg_mask = np.asarray(fg_mask_pil, dtype=np.float32) / 255.0

    # Slight tint shift on cream stucco only where near bg brightness? Keep warm cream intact, only blend outer edge
    comp_building = building * fg_mask[:, :, None] + stage_col[None, None, :] * (1.0 - fg_mask[:, :, None])
    b_pil = Image.fromarray(np.clip(comp_building, 0, 255).astype(np.uint8), mode="RGB")

    # Target canvas: 1920 x 1280 (exact 3:2)
    # Spec: building spans 30.7–70.0% of width (~39.3% width), vertical seam at 50%
    cw, ch = 1920, 1280
    target_bw = int(round(cw * 0.390))
    target_bh = int(round(bh * (target_bw / bw)))
    b_resized = b_pil.resize((target_bw, target_bh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGB", (cw, ch), (235, 225, 215))
    paste_x = (cw - target_bw) // 2
    # Center vertically slightly biased to match ground line around ~82% height
    paste_y = int(round((ch - target_bh) * 0.56))
    canvas.paste(b_resized, (paste_x, paste_y))
    return canvas


def process_ledge(ledge_pil: Image.Image) -> Image.Image:
    """Crop top ~3% black bar so rough stone curb starts at y=0, resize to 1920x818, fade bottom to #0b0b0c."""
    arr = np.asarray(ledge_pil, dtype=np.float32)
    row_mean = arr.mean(axis=(1, 2))
    lit = np.where(row_mean > 15.0)[0]
    y_start = int(lit[0]) + 1 if len(lit) else 0
    cropped = ledge_pil.crop((0, y_start, ledge_pil.width, ledge_pil.height))

    # Target aspect 3120/1328 = 2.3494 -> 1920 x 818
    cropped = crop_to_aspect(cropped, 3120.0 / 1328.0, y_bias=0.0)
    out = cropped.resize((1920, 818), Image.Resampling.LANCZOS)

    # Feather bottom 14% smoothly into #0b0b0c (11, 11, 12)
    o_arr = np.asarray(out, dtype=np.float32)
    oh = o_arr.shape[0]
    fade_start = int(oh * 0.86)
    alpha = np.ones((oh, 1, 1), dtype=np.float32)
    alpha[fade_start:, 0, 0] = np.linspace(1.0, 0.0, oh - fade_start, dtype=np.float32) ** 1.4
    band_col = np.array([11.0, 11.0, 12.0], dtype=np.float32)
    blended = o_arr * alpha + band_col[None, None, :] * (1.0 - alpha)
    return Image.fromarray(np.clip(blended, 0, 255).astype(np.uint8), mode="RGB")


def save_webp_variants(im: Image.Image, prefix: str, widths_and_q: list):
    w0, h0 = im.size
    for w, q in widths_and_q:
        h = int(round(h0 * (w / w0)))
        resized = im.resize((w, h), Image.Resampling.LANCZOS) if w != w0 else im
        out_path = os.path.join(IMG, f"{prefix}-{w}.webp")
        resized.save(out_path, "WEBP", quality=q, method=6)
        kb = os.path.getsize(out_path) / 1024.0
        print(f"  {prefix}-{w}.webp: {w}x{h} -> {kb:.1f} KB (q={q})")


def generate_icons_and_og(night_pil: Image.Image):
    # Exact Noche Viva arched doorway + sun disc SVG
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="#0b0b0c"/>
  <g transform="translate(10,7)">
    <path d="M4 50V20C4 9 12 2 22 2s18 7 18 18v30h-7V20c0-6.6-4.9-11-11-11S11 13.4 11 20v30z" fill="#f4f2ee"/>
    <circle cx="22" cy="24" r="5.5" fill="#ff7a33"/>
    <path d="M16 50V36h12v14h-4.5v-9.5h-3V50z" fill="#f4f2ee"/>
  </g>
</svg>
"""
    with open(os.path.join(ROOT, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(svg)

    # Render high-res raster icon using Pillow geometry matching the exact SVG paths
    def make_icon(size: int) -> Image.Image:
        ss = 4  # supersample
        S = size * ss
        im = Image.new("RGBA", (S, S), (11, 11, 12, 255))
        draw = ImageDraw.Draw(im)

        # Rounded background for larger sizes? Solid #0b0b0c works great for maskable/apple-touch-icon too
        # Transform from 44x50 doorway box centered inside 64x64
        scale = S / 64.0
        ox, oy = 10.0 * scale, 7.0 * scale

        def pt(x, y):
            return (ox + x * scale, oy + y * scale)

        # Outer arch top + legs
        # Outer: cx=22, cy=20, rx=18, ry=18; inner hole: cx=22, cy=20, rx=11, ry=11
        cream = (244, 242, 238, 255)
        neon = (255, 122, 51, 255)
        dark = (11, 11, 12, 255)

        draw.pieslice([pt(4, 2), pt(40, 38)], 180, 360, fill=cream)
        draw.rectangle([pt(4, 20), pt(40, 50)], fill=cream)
        draw.pieslice([pt(11, 9), pt(33, 31)], 180, 360, fill=dark)
        draw.rectangle([pt(11, 20), pt(33, 50)], fill=dark)

        # Sun disc
        draw.ellipse([pt(16.5, 18.5), pt(27.5, 29.5)], fill=neon)

        # Inner small doorway
        draw.rectangle([pt(16, 36), pt(28, 50)], fill=cream)
        draw.rectangle([pt(20.5, 40.5), pt(23.5, 50)], fill=dark)

        return im.resize((size, size), Image.Resampling.LANCZOS)

    ico512 = make_icon(512)
    ico512.save(os.path.join(ROOT, "icon-512.png"), "PNG", optimize=True)
    ico512.resize((192, 192), Image.Resampling.LANCZOS).save(os.path.join(ROOT, "icon-192.png"), "PNG", optimize=True)
    ico512.resize((180, 180), Image.Resampling.LANCZOS).convert("RGB").save(os.path.join(ROOT, "apple-touch-icon.png"), "PNG", optimize=True)
    ico512.resize((48, 48), Image.Resampling.LANCZOS).save(
        os.path.join(ROOT, "favicon.ico"), format="ICO", sizes=[(16, 16), (32, 32), (48, 48)]
    )
    print("  Generated favicon.svg, favicon.ico, apple-touch-icon.png, icon-192.png, icon-512.png")

    # Generate og-image.jpg (1200x630)
    og = crop_to_aspect(night_pil, 1200.0 / 630.0, y_bias=0.45).resize((1200, 630), Image.Resampling.LANCZOS).convert("RGBA")
    overlay = Image.new("RGBA", (1200, 630), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for y in range(630):
        a = int(215 * ((y / 630.0) ** 1.55))
        od.line([(0, y), (1200, y)], fill=(11, 11, 12, a))
    og = Image.alpha_composite(og, overlay).convert("RGB")
    draw = ImageDraw.Draw(og)

    # Paste small arch emblem bottom-left
    emblem = make_icon(88).convert("RGBA")
    og.paste(emblem, (64, 476), emblem)

    font_path = os.path.join(FONTS, "black-ops-one.woff2")
    # PIL can't load woff2 directly without brotli; use default/system or clean fallback if needed
    try:
        title_font = ImageFont.truetype(r"C:\Windows\Fonts\impact.ttf", 72)
        sub_font = ImageFont.truetype(r"C:\Windows\Fonts\segoeui.ttf", 26)
    except Exception:
        title_font = ImageFont.load_default()
        sub_font = ImageFont.load_default()

    draw.text((174, 466), "NOCHE VIVA", font=title_font, fill=(244, 242, 238))
    draw.text((176, 546), "La Habana al caer la noche · Plazas, música, ron y estancias", font=sub_font, fill=(255, 160, 102))
    og.save(os.path.join(ROOT, "og-image.jpg"), "JPEG", quality=88, optimize=True)
    print("  Generated og-image.jpg (1200x630)")


def main():
    print("1. Processing street-day & synthesizing street-night...")
    day_raw = Image.open(os.path.join(RAW, "street-day.jpg")).convert("RGB")
    day_cropped = crop_to_aspect(day_raw, 1.506, y_bias=0.48)
    day_arr = np.asarray(day_cropped, dtype=np.float32) / 255.0
    day_arr = fix_motel_to_hotel(day_arr)
    day_2048 = Image.fromarray((day_arr * 255.0).astype(np.uint8), mode="RGB").resize((2048, 1360), Image.Resampling.LANCZOS)
    day_2048.save(os.path.join(RAW, "street-day.png"), "PNG")

    night_2048 = synthesize_street_night(day_2048)
    night_2048.save(os.path.join(RAW, "street-night.png"), "PNG")
    # Save quick preview jpg for visual check
    night_2048.resize((1280, 850), Image.Resampling.LANCZOS).save(os.path.join(RAW, "street-night-preview.jpg"), "JPEG", quality=88)

    save_webp_variants(day_2048, "street-day", [(1280, 68), (1600, 72), (1920, 74), (2048, 76)])
    save_webp_variants(night_2048, "street-night", [(1280, 76), (1600, 78), (1920, 80), (2048, 82)])

    print("2. Processing facade...")
    facade_raw = Image.open(os.path.join(RAW, "facade.jpg")).convert("RGB")
    facade_1920 = process_facade(facade_raw)
    facade_1920.save(os.path.join(RAW, "facade.png"), "PNG")
    save_webp_variants(facade_1920, "facade", [(960, 78), (1280, 80), (1600, 82), (1920, 82)])

    print("3. Processing ledge...")
    ledge_raw = Image.open(os.path.join(RAW, "ledge.jpg")).convert("RGB")
    ledge_1920 = process_ledge(ledge_raw)
    ledge_1920.save(os.path.join(RAW, "ledge.png"), "PNG")
    save_webp_variants(ledge_1920, "ledge", [(1280, 78), (1920, 80)])

    print("4. Processing editorial cards (800x600 & 480x360 WebP)...")
    for name in ("exp-paladar", "exp-musica", "exp-ron", "exp-estancia"):
        im = Image.open(os.path.join(RAW, f"{name}.jpg")).convert("RGB")
        im800 = crop_to_aspect(im, 4.0 / 3.0, y_bias=0.5).resize((800, 600), Image.Resampling.LANCZOS)
        out_p = os.path.join(IMG, f"{name}.webp")
        im800.save(out_p, "WEBP", quality=78, method=6)
        im480 = im800.resize((480, 360), Image.Resampling.LANCZOS)
        out_p480 = os.path.join(IMG, f"{name}-480.webp")
        im480.save(out_p480, "WEBP", quality=78, method=6)
        print(f"  {name}.webp: 800x600 -> {os.path.getsize(out_p)/1024.0:.1f} KB | 480x360 -> {os.path.getsize(out_p480)/1024.0:.1f} KB")

    print("5. Generating icons & og-image...")
    generate_icons_and_og(night_2048)
    print("Done!")


if __name__ == "__main__":
    main()
