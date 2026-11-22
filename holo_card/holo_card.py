#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ポケモンカード SAR / UR 級ホロ風 3D浮遊ループGIF ジェネレーター
  - 元画像はピクセルを描き直さず、そのまま加工（ホロ・光は合成レイヤーとして重ねるだけ）
  - OpenCV / NumPy / Pillow のみ使用

使い方:
  python3 holo_card.py source.png -o holo_card.gif
  オプション:
    --pattern  auto|sunburst|silk|cosmos       ホロ地紋
    --metal    auto|gold|ice|aurora            金属縁・箔押しの色味
    --frames 48 --fps 22 --width 460
"""
import argparse
import math
import numpy as np
import cv2
from PIL import Image

TAU = 2.0 * math.pi
rng = np.random.default_rng(7)


# ----------------------------------------------------------------------------
# 汎用ユーティリティ
# ----------------------------------------------------------------------------
def smooth(x, s):
    return cv2.GaussianBlur(x.astype(np.float32), (0, 0), s)


def screen(a, b):
    return 1.0 - (1.0 - a) * (1.0 - b)


def rainbow(h):
    """色相 h (0..1 周期) → 虹色 RGB（コサインパレット）"""
    h = h[..., None]
    off = np.array([0.0, 1.0 / 3.0, 2.0 / 3.0], np.float32)
    return 0.5 + 0.5 * np.cos(TAU * (h - off))


def rounded_rect_sdf(w, h, r):
    """角丸長方形の符号付き距離場（内側が負）"""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    px = np.abs(x + 0.5 - w / 2.0)
    py = np.abs(y + 0.5 - h / 2.0)
    qx = px - (w / 2.0 - r)
    qy = py - (h / 2.0 - r)
    outside = np.sqrt(np.maximum(qx, 0) ** 2 + np.maximum(qy, 0) ** 2)
    inside = np.minimum(np.maximum(qx, qy), 0)
    return outside + inside - r


def rot_matrix(rx, ry, rz):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Rz @ Rx @ Ry


# ----------------------------------------------------------------------------
# 画像解析（メインカラー・エリアマスク・地紋の自動選択）
# ----------------------------------------------------------------------------
def analyze(img):
    """img: float32 RGB 0..1"""
    H, W = img.shape[:2]
    u8 = (img * 255).astype(np.uint8)
    hsv = cv2.cvtColor(u8, cv2.COLOR_RGB2HSV).astype(np.float32)
    lum = (0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2]).astype(np.float32)
    sat = hsv[..., 1] / 255.0

    # --- 背景エリア：外周から色の近い平坦領域をフラッドフィル + 暗部
    blur = cv2.GaussianBlur(u8, (0, 0), 1.5)
    ffmask = np.zeros((H + 2, W + 2), np.uint8)
    seeds = [(0, 0), (W - 1, 0), (0, H - 1), (W - 1, H - 1),
             (W // 2, 0), (W // 2, H - 1), (0, H // 2), (W - 1, H // 2)]
    for sx, sy in seeds:
        if ffmask[sy + 1, sx + 1] == 0:
            cv2.floodFill(blur.copy(), ffmask, (sx, sy), 0, (12, 12, 12), (12, 12, 12),
                          cv2.FLOODFILL_MASK_ONLY | (255 << 8) | 4)
    bg_flat = (ffmask[1:-1, 1:-1] > 0).astype(np.float32)
    bg_flat = cv2.morphologyEx(bg_flat, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    dark = np.clip((0.24 - smooth(lum, 2)) / 0.12, 0, 1)
    bg_mask = np.clip(smooth(np.maximum(bg_flat, dark), 6), 0, 1)

    # --- 箔押しエリア：明部（低彩度の白）＋ カード枠帯
    edge_d = np.minimum.reduce([np.arange(W)[None, :].repeat(H, 0),
                                (W - 1 - np.arange(W))[None, :].repeat(H, 0),
                                np.arange(H)[:, None].repeat(W, 1),
                                (H - 1 - np.arange(H))[:, None].repeat(W, 1)]).astype(np.float32)
    frame_band = np.clip(1.0 - (edge_d - 0.025 * W) / (0.01 * W), 0, 1)
    bright = np.clip((lum - 0.78) / 0.12, 0, 1) * np.clip((0.35 - sat) / 0.2, 0, 1)
    foil_mask = np.clip(smooth(np.maximum(bright * (1 - bg_flat), frame_band), 1.5), 0, 1)

    # --- メインイラストエリア
    illus_mask = np.clip(1.0 - np.maximum(bg_mask, foil_mask * 0.8), 0, 1)

    # --- メインカラー（背景を除いた彩度のある画素の k-means）
    sel = (bg_flat < 0.5) & (sat > 0.10) & (lum > 0.12)
    px = img[sel].reshape(-1, 3)
    if len(px) < 200:
        px = img.reshape(-1, 3)
    px = px[rng.choice(len(px), min(len(px), 40000), replace=False)].astype(np.float32)
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    _, labels, centers = cv2.kmeans(px, 5, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=5)
    order = np.argsort(-counts)
    palette = centers[order]
    main = palette[0]
    main_hsv = cv2.cvtColor((main[None, None] * 255).astype(np.uint8), cv2.COLOR_RGB2HSV)[0, 0]
    hue_deg = float(main_hsv[0]) * 2.0
    mean_sat = float(sat[sel].mean()) if sel.any() else 0.0
    return dict(lum=lum, sat=sat, bg_mask=bg_mask, bg_flat=bg_flat, foil_mask=foil_mask,
                illus_mask=illus_mask, palette=palette, main=main, hue=hue_deg,
                mean_sat=mean_sat)


def choose_pattern(info, opt):
    if opt != "auto":
        return opt
    h = info["hue"]
    if 170 <= h <= 290:          # 青〜紫：氷・夜・宇宙 → コスモス星柄
        return "cosmos"
    if h < 60 or h > 330:        # 赤〜橙〜黄：炎・太陽 → 放射状サンバースト
        return "sunburst"
    return "silk"                # 緑〜シアン：水・風 → 水波・シルク紋


def choose_metal(info, opt):
    table = {
        "gold":   np.array([1.00, 0.80, 0.42], np.float32),
        "ice":    np.array([0.80, 0.90, 1.00], np.float32),
        "aurora": np.array([0.92, 0.76, 1.00], np.float32),
    }
    if opt == "auto":
        h = info["hue"]
        if 170 <= h <= 250:
            opt = "ice"
        elif 250 < h <= 330:
            opt = "aurora"
        else:
            opt = "gold"
    return opt, table[opt]


# ----------------------------------------------------------------------------
# 地紋（エッチングパターン）
# ----------------------------------------------------------------------------
def make_pattern(kind, W, H):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.5, H * 0.42
    if kind == "sunburst":
        ang = np.arctan2(y - cy, x - cx)
        rad = np.hypot(x - cx, y - cy)
        p = 0.5 + 0.5 * np.cos(ang * 64) * (0.6 + 0.4 * np.cos(rad * 0.09))
    elif kind == "silk":
        w1 = np.sin(x * 0.045 + 3.0 * np.sin(y * 0.012))
        w2 = np.sin(y * 0.06 + 2.5 * np.sin(x * 0.018 + 1.3))
        p = 0.5 + 0.25 * w1 + 0.25 * w2
    else:  # cosmos：大小の円・星が散るコスモスホロ風
        p = np.zeros((H, W), np.float32)
        n = int(W * H / 900)
        for _ in range(n):
            px_, py_ = rng.uniform(0, W), rng.uniform(0, H)
            r = rng.choice([1.2, 2, 3, 4.5, 7, 10], p=[.35, .25, .18, .12, .06, .04])
            v = rng.uniform(0.5, 1.0)
            if r >= 4.5 and rng.random() < 0.5:
                cv2.circle(p, (int(px_), int(py_)), int(r), v, 1, cv2.LINE_AA)  # リング
            else:
                cv2.circle(p, (int(px_), int(py_)), int(max(r, 1)), v, -1, cv2.LINE_AA)
        p = np.clip(0.30 + 0.85 * smooth(p, 0.7), 0, 1)
    # 斜めの微細格子
    grid = (0.5 + 0.5 * np.cos(TAU * (x + y) / 6.0)) * (0.5 + 0.5 * np.cos(TAU * (x - y) / 6.0))
    p = np.clip(0.78 * p + 0.22 * grid, 0, 1)
    return p.astype(np.float32)


# ----------------------------------------------------------------------------
# キラ星
# ----------------------------------------------------------------------------
def find_sparkle_points(img, info, n=8):
    lum = info["lum"]
    H, W = lum.shape
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))
    tophat = cv2.morphologyEx(lum, cv2.MORPH_TOPHAT, ker)
    score = tophat * (1.0 - info["bg_flat"]) * (lum > 0.55)
    margin = int(0.06 * W)
    score[:margin] = 0; score[-margin:] = 0; score[:, :margin] = 0; score[:, -margin:] = 0
    pts = cv2.goodFeaturesToTrack(score.astype(np.float32), n, 0.05, int(0.12 * W))
    out = []
    if pts is not None:
        for p in pts.reshape(-1, 2):
            out.append((float(p[0]), float(p[1]), float(score[int(p[1]), int(p[0])])))
    return out


def star_kernel(size):
    """4方向十字キラ星 + 細い斜め光芒 + コアグロー"""
    R = int(size * 1.2) + 2
    y, x = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    ax, ay = np.abs(x), np.abs(y)
    w = 0.9
    cross = np.exp(-ay / w) * np.clip(1 - ax / size, 0, 1) ** 2 + \
            np.exp(-ax / w) * np.clip(1 - ay / size, 0, 1) ** 2
    d1, d2 = np.abs(x - y) / 1.414, np.abs(x + y) / 1.414
    rr = np.hypot(x, y)
    diag = (np.exp(-d1 / 0.7) + np.exp(-d2 / 0.7)) * np.clip(1 - rr / (size * 0.45), 0, 1) ** 2 * 0.45
    core = np.exp(-(rr / (size * 0.12)) ** 2) * 1.2 + np.exp(-(rr / (size * 0.35)) ** 2) * 0.35
    return np.clip(cross + diag + core, 0, 2.0)


# ----------------------------------------------------------------------------
# メイン
# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("-o", "--out", default="holo_card.gif")
    ap.add_argument("--pattern", default="auto", choices=["auto", "sunburst", "silk", "cosmos"])
    ap.add_argument("--metal", default="auto", choices=["auto", "gold", "ice", "aurora"])
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--fps", type=float, default=22)
    ap.add_argument("--width", type=int, default=460)
    ap.add_argument("--preview", default=None, help="確認用の静止フレームPNG")
    args = ap.parse_args()

    SS = 2                                     # スーパーサンプリング倍率
    OW = args.width
    src = np.asarray(Image.open(args.src).convert("RGB")).astype(np.float32) / 255.0
    sh, sw = src.shape[:2]
    aspect = sh / sw

    # キャンバス（2倍で描いて最後に縮小）
    CW = OW * SS
    card_w_canvas = CW * 0.66
    card_h_canvas = card_w_canvas * aspect
    CH = int(round((card_h_canvas / 0.70) / 2) * 2)
    OH = CH // SS

    # カードテクスチャ（元画像を縦横比維持で縮小。描き直しはしない）
    TW = int(round(card_w_canvas * 1.04))
    TH = int(round(TW * aspect))
    tex = cv2.resize(src, (TW, TH), interpolation=cv2.INTER_AREA)
    tex = np.clip(tex, 0, 1)

    info = analyze(tex)
    pattern_kind = choose_pattern(info, args.pattern)
    metal_name, metal = choose_metal(info, args.metal)
    pat = make_pattern(pattern_kind, TW, TH)
    palette = np.clip(info["palette"], 0, 1)
    main_c = info["main"]
    print(f"texture {TW}x{TH}  canvas {OW}x{OH}  main hue {info['hue']:.0f}°  "
          f"pattern={pattern_kind}  metal={metal_name}")

    # 角丸アルファ（SDFでアンチエイリアス）
    radius = 0.048 * TW
    sdf = rounded_rect_sdf(TW, TH, radius)
    alpha = np.clip(0.5 - sdf, 0, 1).astype(np.float32)
    gy_sdf, gx_sdf = np.gradient(sdf)
    gn = np.sqrt(gx_sdf ** 2 + gy_sdf ** 2) + 1e-6
    nx, ny = gx_sdf / gn, gy_sdf / gn          # 外向き法線
    inner = -sdf
    BEV = 0.011 * TW
    bevel = np.clip(1.0 - inner / BEV, 0, 1) * (inner > -0.5)
    bevel_inner_line = np.exp(-((inner - BEV) / 0.8) ** 2)

    # SAR線画マイクロエンボス用勾配
    lum = info["lum"]
    gx = cv2.Sobel(lum, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(lum, cv2.CV_32F, 0, 1, ksize=3)
    gscale = np.percentile(np.hypot(gx, gy), 99.3) + 1e-6
    gx /= gscale; gy /= gscale
    emboss_area = np.clip(1.0 - info["bg_flat"] * 0.85, 0, 1)

    # テクスチャ座標
    yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
    xn, yn = xx / TW, yy / TH
    diag_u = xn * 0.55 + yn * 0.45 * aspect / 1.5 * 1.0
    diag_u = (diag_u - diag_u.min()) / (diag_u.max() - diag_u.min())

    # キラ星の配置
    sparkles = find_sparkle_points(tex, info, n=8)
    smax = max([s[2] for s in sparkles] + [1e-6])
    sp_list = []
    for i, (px_, py_, sc) in enumerate(sparkles):
        u = diag_u[int(py_), int(px_)]
        size = TW * (0.040 + 0.035 * (sc / smax))
        sp_list.append(dict(x=px_, y=py_, u=u, k=star_kernel(size),
                            pulse=(i == 0), phase=rng.uniform(0, 1)))
    # 星の追加（カード外周の角付近に固定キラ）
    for (fx, fy) in [(0.12, 0.08), (0.88, 0.93)]:
        px_, py_ = fx * TW, fy * TH
        sp_list.append(dict(x=px_, y=py_, u=diag_u[int(py_), int(px_)],
                            k=star_kernel(TW * 0.035), pulse=False, phase=rng.uniform(0, 1)))

    # 厚みスライス用：金属ヘアラインテクスチャ
    hair = rng.normal(0, 1, (TH, 1)).astype(np.float32)
    hair = np.repeat(hair, TW, 1) + 0.35 * rng.normal(0, 1, (TH, TW)).astype(np.float32)
    hair = cv2.GaussianBlur(hair, (0, 0), sigmaX=12, sigmaY=0.6)
    hair = (hair - hair.mean()) / (hair.std() + 1e-6)
    hair_tex = np.clip(metal[None, None] * (0.72 + 0.10 * hair[..., None]), 0, 1)

    # 背景（メインカラーから暗めのグラデーション＋周辺減光）
    cy_, cx_ = np.mgrid[0:CH, 0:CW].astype(np.float32)
    cxn, cyn = cx_ / CW - 0.5, cy_ / CH - 0.45
    rr = np.sqrt(cxn ** 2 + (cyn * CW / CH) ** 2 * 1.0)
    dark_main = main_c / (main_c.max() + 1e-6)
    top = dark_main * 0.30
    bot = dark_main * 0.07 + np.array([0.02, 0.02, 0.04])
    vgrad = (cy_ / CH)[..., None]
    background = top[None, None] * (1 - vgrad) + bot[None, None] * vgrad
    background += (dark_main * 0.22)[None, None] * np.exp(-(rr / 0.38) ** 2)[..., None]
    vign = np.clip(1.0 - 0.85 * (rr / 0.75) ** 2.2, 0.15, 1.0)
    background = np.clip(background * vign[..., None], 0, 1).astype(np.float32)
    aura_col = np.clip(screen(dark_main * 0.6, np.array([0.30, 0.42, 0.75])), 0, 1)

    # 空間パーティクル（奥・手前）
    part_cols = [np.clip(screen(c, 0.45), 0, 1) for c in palette[:4]] + [np.array([1, 1, 1.0])]

    def make_particles(n, rmin, rmax):
        ps = []
        for _ in range(n):
            ps.append(dict(x=rng.uniform(0, CW), y=rng.uniform(0, CH),
                           ax=rng.uniform(10, 40) * SS, ay=rng.uniform(15, 45) * SS,
                           fx=int(rng.integers(1, 3)), fy=int(rng.integers(1, 3)),
                           px=rng.uniform(0, 1), py=rng.uniform(0, 1),
                           tw=int(rng.integers(1, 4)), pt=rng.uniform(0, 1),
                           r=rng.uniform(rmin, rmax) * SS,
                           c=part_cols[int(rng.integers(0, len(part_cols)))]))
        return ps
    back_parts = make_particles(46, 0.8, 2.2)
    front_parts = make_particles(14, 2.0, 4.5)

    def render_particles(ps, t, blur_s, gain):
        layer = np.zeros((CH, CW, 3), np.float32)
        core = np.zeros((CH, CW, 3), np.float32)
        for p in ps:
            x = p["x"] + p["ax"] * math.sin(TAU * (p["fx"] * t + p["px"]))
            y = p["y"] + p["ay"] * math.sin(TAU * (p["fy"] * t + p["py"]))
            a = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(TAU * (p["tw"] * t + p["pt"])))
            col = tuple(float(v) for v in (p["c"] * a))
            cv2.circle(layer, (int(x * 4), int(y * 4)), int(p["r"] * 3 * 4), col, -1,
                       cv2.LINE_AA, shift=2)
            cv2.circle(core, (int(x * 4), int(y * 4)), int(p["r"] * 4), col, -1,
                       cv2.LINE_AA, shift=2)
        glow = cv2.GaussianBlur(layer, (0, 0), blur_s)
        return np.clip((glow * 0.9 + cv2.GaussianBlur(core, (0, 0), 1.0) * 1.2) * gain, 0, 1)

    # 投影
    F = card_h_canvas * 2.8
    S3 = card_w_canvas / TW
    THICK = 0.030 * TW
    NSLICE = 8
    tex_corners = np.float32([[0, 0], [TW, 0], [TW, TH], [0, TH]])

    def project(R, z, ox, oy):
        pts = []
        for (x, y) in tex_corners:
            P = R @ np.array([(x - TW / 2) * S3, (y - TH / 2) * S3, z * S3])
            k = F / (F + P[2])
            pts.append([CW / 2 + ox + P[0] * k, CH / 2 + oy + P[1] * k])
        return np.float32(pts)

    def warp(img, dst):
        M = cv2.getPerspectiveTransform(tex_corners, dst)
        return cv2.warpPerspective(img, M, (CW, CH), flags=cv2.INTER_LINEAR,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=0)

    frames = []
    N = args.frames
    for fi in range(N):
        t = fi / N
        ry_d = 17.5 * math.sin(TAU * t)
        rx_d = 10.5 * math.cos(TAU * t)
        rz_d = 2.2 * math.sin(TAU * t + 0.8)
        ryn, rxn = ry_d / 17.5, rx_d / 10.5
        R = rot_matrix(math.radians(rx_d), math.radians(ry_d), math.radians(rz_d))
        float_y = -9 * SS * math.sin(TAU * 2 * t + 0.5)

        # ---------------- ホロシェーダー（テクスチャ空間） ----------------
        # 光源方向（傾きに追従）
        lx = -0.55 - 0.9 * ryn
        ly = -0.75 + 0.7 * rxn
        ln = math.hypot(lx, ly); lx /= ln; ly /= ln

        band_c = 0.5 + 0.85 * math.sin(TAU * t + 0.35)
        band = np.exp(-((diag_u - band_c) / 0.075) ** 2) + \
            0.45 * np.exp(-((diag_u - band_c - 0.11) / 0.018) ** 2)
        spot_x, spot_y = 0.5 - 0.42 * ryn, 0.45 + 0.35 * rxn
        spot = np.exp(-(((xn - spot_x) / 0.42) ** 2 + ((yn - spot_y) * aspect / 0.42 / 1.5) ** 2))

        ph1 = 0.95 * ryn + 0.45 * rxn
        ph2 = -0.75 * ryn + 0.6 * rxn
        rb1 = rainbow(1.7 * (xn * 0.8 + yn * 0.6) + ph1 + 0.12 * pat)
        rb2 = rainbow(2.9 * (-xn * 0.5 + yn * 0.85) + ph2 + 0.3 * diag_u)
        rb = rb1 * 0.6 + rb2 * 0.4
        sheen = 0.55 + 0.45 * np.cos(TAU * (diag_u - band_c) * 0.8)

        out = tex.copy()

        # (1) SAR 線画マイクロエンボス
        e = (gx * lx + gy * ly)
        hl = np.clip(e, 0, 1.5)[..., None]
        shd = np.clip(-e, 0, 1.5)[..., None]
        ea = emboss_area[..., None]
        out = out + hl * ea * (0.16 + 0.22 * band[..., None]) * np.clip(screen(metal, 0.5), 0, 1)
        out = out - shd * ea * 0.07 * out

        # (2) 背景／暗部：2層虹色回折
        w_bg = (info["bg_mask"] * (0.40 + 0.60 * pat) * (0.45 + 0.55 * sheen))[..., None] * 0.80
        mult = out * (0.60 + 0.45 * rb)                       # 明るい地では乗算で色を乗せる
        scr = screen(out, rb * 0.85)                          # 暗い地ではスクリーンで光らせる
        L = lum[..., None]
        holo = mult * L + scr * (1 - L)
        out = out * (1 - w_bg) + holo * w_bg

        # (3) メインイラスト：控えめなホロ（ディテール保持）
        w_il = (info["illus_mask"] * pat * (0.10 + 0.18 * band) * sheen)[..., None]
        out = out * (1 - w_il) + screen(out, rb * 0.7) * w_il

        # (4) 枠・明部：金属箔押し
        fm = info["foil_mask"][..., None]
        metal_shade = metal[None, None] * (0.68 + 0.22 * sheen[..., None]) * (0.85 + 0.25 * rb)
        foil_col = out * metal_shade
        w_foil = fm * (0.22 + 0.20 * pat[..., None])
        out = out * (1 - w_foil) + foil_col * w_foil
        out = out + fm * (band[..., None] * 0.55 + spot[..., None] * 0.12) * \
            np.clip(screen(metal, rb * 0.5), 0, 1) * (0.5 + 0.5 * pat[..., None])

        # (5) ガラスの鏡面ハイライト帯 + 移動スポットライト（全体）
        glare = (band * 0.30 * (0.75 + 0.25 * pat) + spot * 0.10)[..., None]
        out = screen(np.clip(out, 0, 1), glare * np.array([1.0, 1.0, 1.0]))

        # (6) キラ星（スイープ帯の通過でピーク）
        sp_layer = np.zeros((TH, TW), np.float32)
        for s in sp_list:
            peak = math.exp(-((s["u"] - band_c) / 0.09) ** 2)
            I = 0.18 + 1.25 * peak
            if s["pulse"]:   # 光源パルス：最も強いハイライトに脈動キラ
                I = max(I, 0.35 + 0.45 * (0.5 + 0.5 * math.sin(TAU * (3 * t + s["phase"]))))
            else:
                I *= 0.8 + 0.2 * math.sin(TAU * (2 * t + s["phase"]))
            k = s["k"]
            r = k.shape[0] // 2
            x0, y0 = int(s["x"]) - r, int(s["y"]) - r
            xa, ya = max(x0, 0), max(y0, 0)
            xb, yb = min(x0 + k.shape[1], TW), min(y0 + k.shape[0], TH)
            sp_layer[ya:yb, xa:xb] += k[ya - y0:yb - y0, xa - x0:xb - x0] * I
        star_tint = np.clip(screen(metal, 0.55), 0, 1)
        out = screen(np.clip(out, 0, 1), np.clip(sp_layer[..., None] * star_tint, 0, 1))

        # (7) 外周の金属ベベル（角度で光る）
        lit = np.clip(nx * lx + ny * ly, 0, 1) ** 1.4
        bev_col = metal[None, None] * (0.30 + 1.10 * lit[..., None] + 0.6 * band[..., None])
        bw = (bevel ** 1.3)[..., None] * 0.85
        out = out * (1 - bw) + np.clip(bev_col, 0, 1.3) * bw
        out = out * (1 - 0.18 * bevel_inner_line[..., None])
        out = np.clip(out, 0, 1).astype(np.float32)

        # ---------------- 3D 合成（キャンバス空間） ----------------
        canvas = background.copy()
        ox, oy = 0.0, float_y
        face = project(R, 0.0, ox, oy)

        # 浮遊影：傾きと逆方向にずれる
        lift = 0.5 + 0.5 * math.sin(TAU * 2 * t + 0.5)
        shift = np.float32([-ryn * 34 * SS, 26 * SS + rxn * 10 * SS + lift * 8 * SS])
        sh_pts = (face - face.mean(0)) * 0.96 + face.mean(0) + shift
        sh_mask = warp(alpha, sh_pts)
        sh_mask = cv2.GaussianBlur(sh_mask, (0, 0), (18 + 10 * lift) * SS)
        canvas *= (1 - (0.62 - 0.12 * lift) * sh_mask)[..., None]

        # 呼吸するオーラ光
        breathe = 0.55 + 0.45 * math.sin(TAU * 2 * t)
        a_mask = warp(alpha, face)
        aura = cv2.GaussianBlur(a_mask, (0, 0), 26 * SS) * 1.0 + \
            cv2.GaussianBlur(a_mask, (0, 0), 9 * SS) * 0.5
        canvas = screen(canvas, np.clip(aura[..., None] * aura_col * (0.14 + 0.26 * breathe), 0, 1))

        # 奥の粒子
        canvas = screen(canvas, render_particles(back_parts, t, 2.5 * SS, 0.9))

        # 物理的な厚み：金属ヘアラインスライス8層（奥→手前）
        side_light = 0.55 + 0.35 * abs(ryn) + 0.1 * abs(rxn)
        for k in range(NSLICE, 0, -1):
            z = THICK * k / NSLICE
            pts = project(R, z, ox, oy)
            shade = side_light * (0.62 + 0.38 * (1 - k / NSLICE))
            col = np.clip(hair_tex * shade, 0, 1)
            if k == NSLICE:
                col = col * 0.6
            prem = np.concatenate([col * alpha[..., None], alpha[..., None]], 2)
            w = warp(prem, pts)
            canvas = w[..., :3] + canvas * (1 - w[..., 3:4])

        # カード表面
        prem = np.concatenate([out * alpha[..., None], alpha[..., None]], 2)
        w = warp(prem, face)
        canvas = w[..., :3] + canvas * (1 - w[..., 3:4])

        # 手前の粒子
        canvas = screen(canvas, render_particles(front_parts, t, 5.0 * SS, 0.75))

        canvas = np.clip(canvas, 0, 1)
        small = cv2.resize(canvas, (OW, OH), interpolation=cv2.INTER_AREA)
        frames.append((small * 255 + 0.5).astype(np.uint8))
        print(f"frame {fi + 1}/{N}", end="\r", flush=True)
    print()

    if args.preview:
        Image.fromarray(frames[N // 8]).save(args.preview)

    # ---------------- GIF 書き出し（Median Cut 256色 + Floyd–Steinberg） ----------------
    pil_frames = []
    for f in frames:
        im = Image.fromarray(f)
        pal = im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        q = im.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG)
        pil_frames.append(q)
    dur = int(round(1000 / args.fps))
    pil_frames[0].save(args.out, save_all=True, append_images=pil_frames[1:],
                       duration=dur, loop=0, optimize=False, disposal=1)
    print(f"saved {args.out}  ({OW}x{OH}, {N} frames, {dur} ms/frame)")


if __name__ == "__main__":
    main()
