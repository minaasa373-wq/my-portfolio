#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ホロカード v2
  - イラストを 90% に縮小してカード内に配置
  - トレカ風ネームプレート（キャラクター名）
  - 金の唐草フレーム素材を2か所に配置
  - キャラクターを背景から切り抜き、カード面より手前の3Dレイヤーに置いて
    視差・落ち影・リムライトで立体的に浮き上がらせる
元画像のピクセルは描き直さず、縮小・切り抜き・合成のみで加工する。

  python3 holo_card_v2.py source.png frame.png -o holo_card_v2.gif --name "白雪 しろね"
"""
import argparse
import math
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont

import holo_card as hc
from holo_card import smooth, screen, rainbow, TAU

rng = np.random.default_rng(11)
FONT = "/usr/share/fonts/opentype/ipafont-gothic/ipagp.ttf"


def lum_of(img):
    return (0.299 * img[..., 0] + 0.587 * img[..., 1] + 0.114 * img[..., 2]).astype(np.float32)


def char_alpha_from(img_u8, tol=5):
    """白背景との差分 → クロージング → 穴埋めでキャラクターのシルエットを作る"""
    H, W = img_u8.shape[:2]
    f = img_u8.astype(np.float32)
    bgc = np.median(np.concatenate([f[:6].reshape(-1, 3), f[-6:].reshape(-1, 3)]), 0)
    diff = np.abs(f - bgc).max(2)
    fg = (cv2.GaussianBlur(diff, (0, 0), 0.8) > 16).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE,
                          cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    # 外周から到達できる背景だけを残し、閉じた内部（白い肌・ファー）は前景に
    pad = np.pad(1 - fg, 1, constant_values=1).astype(np.uint8)
    ff = np.zeros((H + 4, W + 4), np.uint8)
    cv2.floodFill(pad, ff, (0, 0), 2)
    outside = (pad[1:-1, 1:-1] == 2)
    a = (~outside).astype(np.float32)
    # 小さなゴミを除去
    n, lab, st, _ = cv2.connectedComponentsWithStats(a.astype(np.uint8), 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] > 60
    a = keep[lab].astype(np.float32)
    a = cv2.erode(a, np.ones((2, 2), np.uint8))
    return np.clip(cv2.GaussianBlur(a, (0, 0), 0.8), 0, 1)


def paste_rgba(dst_rgb, dst_a, src_rgba, x, y):
    """float RGBA を (x,y) に over 合成（範囲外はクリップ）"""
    H, W = dst_rgb.shape[:2]
    h, w = src_rgba.shape[:2]
    xa, ya = max(x, 0), max(y, 0)
    xb, yb = min(x + w, W), min(y + h, H)
    if xa >= xb or ya >= yb:
        return
    s = src_rgba[ya - y:yb - y, xa - x:xb - x]
    a = s[..., 3:4]
    dst_rgb[ya:yb, xa:xb] = s[..., :3] * a + dst_rgb[ya:yb, xa:xb] * (1 - a)
    if dst_a is not None:
        dst_a[ya:yb, xa:xb] = a[..., 0] + dst_a[ya:yb, xa:xb] * (1 - a[..., 0])


def make_plate(TW, TH, name, main_c, gold):
    """トレカ風ネームプレート（4倍で描いて縮小）"""
    SSP = 4
    W, H = TW * SSP, TH * SSP
    x0, x1 = int(0.045 * W), int(0.955 * W)
    y0, y1 = int(0.020 * H), int(0.080 * H)
    ph = y1 - y0
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    # 本体：メインカラーの濃紺グラデーション
    body = np.zeros((ph, x1 - x0, 4), np.float32)
    g = np.linspace(0, 1, ph)[:, None, None]
    dark = main_c / (main_c.max() + 1e-6)
    c_top = np.clip(dark * 0.42 + 0.04, 0, 1)
    c_bot = np.clip(dark * 0.16 + 0.02, 0, 1)
    body[..., :3] = c_top * (1 - g) + c_bot * g
    hx = np.linspace(0, 1, x1 - x0)[None, :, None]
    body[..., :3] += 0.10 * np.exp(-((hx - 0.25) / 0.25) ** 2)       # 左側にツヤ
    body[..., 3] = 0.90
    mask = Image.new("L", (x1 - x0, ph), 0)
    r = ph // 2
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, x1 - x0 - 1, ph - 1], r, fill=255)
    m = np.asarray(mask, np.float32)[..., None] / 255.0
    body[..., 3:4] *= m
    img.alpha_composite(Image.fromarray((np.clip(body, 0, 1) * 255).astype(np.uint8)), (x0, y0))

    d = ImageDraw.Draw(img)
    gold_u8 = tuple(int(v * 255) for v in gold)
    gold_dk = tuple(int(v * 255 * 0.55) for v in gold)
    d.rounded_rectangle([x0, y0, x1, y1], r, outline=gold_dk + (255,), width=int(2.6 * SSP))
    d.rounded_rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], r - 3, outline=gold_u8 + (255,),
                        width=int(1.4 * SSP))
    inset = int(3.6 * SSP)
    d.rounded_rectangle([x0 + inset, y0 + inset, x1 - inset, y1 - inset], r - inset,
                        outline=(255, 255, 255, 110), width=max(1, SSP // 2))

    # キャラクター名：白→アイスブルーのメタルグラデーション文字 + 濃紺の縁取り
    fsize = int(ph * 0.60)
    font = ImageFont.truetype(FONT, fsize)
    tx, ty = x0 + int(ph * 0.55), y0 + ph // 2
    stroke = int(fsize * 0.10)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((tx + SSP * 2, ty + SSP * 2), name, font=font, anchor="lm",
                            fill=(0, 0, 0, 170), stroke_width=stroke, stroke_fill=(0, 0, 0, 170))
    sh = sh.filter(__import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(SSP * 2))
    img.alpha_composite(sh)
    d.text((tx, ty), name, font=font, anchor="lm", fill=(20, 24, 60, 255),
           stroke_width=stroke, stroke_fill=gold_dk + (255,))
    tmask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(tmask).text((tx, ty), name, font=font, anchor="lm", fill=255,
                               stroke_width=max(1, stroke // 4), stroke_fill=255)
    bbox = tmask.getbbox()
    grad = np.zeros((H, W, 3), np.float32)
    if bbox:
        gy = np.clip((np.arange(H) - bbox[1]) / max(1, bbox[3] - bbox[1]), 0, 1)[:, None]
        top = np.array([1.0, 1.0, 1.0]); mid = np.array([0.80, 0.88, 1.0]); bot = np.array([1.0, 0.95, 0.80])
        gyy = gy[..., None]
        grad[:] = np.where(gyy < 0.55, top * (1 - gyy / 0.55) + mid * (gyy / 0.55),
                           mid * (1 - (gyy - 0.55) / 0.45) + bot * ((gyy - 0.55) / 0.45))
    gimg = Image.fromarray((grad * 255).astype(np.uint8)).convert("RGBA")
    gimg.putalpha(tmask)
    img.alpha_composite(gimg)

    # 右側：レアリティマーク
    f2 = ImageFont.truetype(FONT, int(ph * 0.40))
    d.text((x1 - int(ph * 0.55), ty), "SAR", font=f2, anchor="rm", fill=gold_u8 + (255,),
           stroke_width=int(SSP * 1.2), stroke_fill=(30, 26, 50, 255))
    # 名前とSARの間に小さな菱形
    cxm = x1 - int(ph * 2.25)
    s = int(ph * 0.13)
    d.polygon([(cxm, ty - s), (cxm + s, ty), (cxm, ty + s), (cxm - s, ty)], fill=gold_u8 + (255,))

    arr = np.asarray(img.resize((TW, TH), Image.LANCZOS), np.float32) / 255.0
    return arr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("frame")
    ap.add_argument("-o", "--out", default="holo_card_v2.gif")
    ap.add_argument("--name", default="白雪 しろね")
    ap.add_argument("--scale", type=float, default=0.90)
    ap.add_argument("--pattern", default="auto", choices=["auto", "sunburst", "silk", "cosmos"])
    ap.add_argument("--metal", default="auto", choices=["auto", "gold", "ice", "aurora"])
    ap.add_argument("--frames", type=int, default=48)
    ap.add_argument("--fps", type=float, default=22)
    ap.add_argument("--width", type=int, default=460)
    ap.add_argument("--preview", default=None)
    args = ap.parse_args()

    SS = 2
    OW = args.width
    src = np.asarray(Image.open(args.src).convert("RGB")).astype(np.float32) / 255.0
    frame_src = np.asarray(Image.open(args.frame).convert("RGBA")).astype(np.float32) / 255.0
    sh_, sw_ = src.shape[:2]
    aspect = sh_ / sw_

    CW = OW * SS
    card_w_canvas = CW * 0.66
    card_h_canvas = card_w_canvas * aspect
    CH = int(round((card_h_canvas / 0.70) / 2) * 2)
    OH = CH // SS
    TW = int(round(card_w_canvas * 1.04))
    TH = int(round(TW * aspect))

    # ---------------- 解析（色味・地紋・金属） ----------------
    tex_full = np.clip(cv2.resize(src, (TW, TH), interpolation=cv2.INTER_AREA), 0, 1)
    info_full = hc.analyze(tex_full)
    pattern_kind = hc.choose_pattern(info_full, args.pattern)
    metal_opt = args.metal
    if metal_opt == "auto":
        # 金の唐草フレームを使うので、縁と箔押しもゴールドで統一
        fr_rgb = frame_src[..., :3][frame_src[..., 3] > 0.5].mean(0)
        warm = fr_rgb[0] > fr_rgb[2] + 0.15
        metal_opt = "gold" if warm else "auto"
    metal_name, metal = hc.choose_metal(info_full, metal_opt)
    main_c = info_full["main"]
    palette = np.clip(info_full["palette"], 0, 1)
    gold = np.array([1.00, 0.82, 0.40], np.float32)
    print(f"texture {TW}x{TH} canvas {OW}x{OH} hue {info_full['hue']:.0f} "
          f"pattern={pattern_kind} metal={metal_name}")

    # ---------------- イラスト 90% 縮小・キャラ切り抜き ----------------
    iw, ih = int(round(TW * args.scale)), int(round(TH * args.scale))
    ill = np.clip(cv2.resize(src, (iw, ih), interpolation=cv2.INTER_AREA), 0, 1)
    ill_info = hc.analyze(ill)
    ill_a = char_alpha_from((ill * 255).astype(np.uint8))
    ix0 = (TW - iw) // 2
    iy0 = min(int(0.085 * TH), TH - ih - 2)

    def place(arr, fill=0.0):
        out = np.full((TH, TW) + arr.shape[2:], fill, np.float32)
        out[iy0:iy0 + ih, ix0:ix0 + iw] = arr
        return out

    char_rgb = place(ill, 1.0)
    char_a = place(ill_a)
    c_lum = place(ill_info["lum"], 1.0)
    c_illus = place(ill_info["illus_mask"])
    c_foil = place(np.clip(ill_info["foil_mask"] - (1 - ill_a), 0, 1))
    c_dark = place(np.clip((0.24 - smooth(ill_info["lum"], 2)) / 0.12, 0, 1))

    # ---------------- カード面（背景＋唐草フレーム） ----------------
    bg_col = np.median(src[:24].reshape(-1, 3), 0)
    plane = np.ones((TH, TW, 3), np.float32) * bg_col
    orn_a = np.zeros((TH, TW), np.float32)
    fh, fw = frame_src.shape[:2]
    # 右下：大
    w1 = int(0.56 * TW); h1 = int(w1 * fh / fw)
    f1 = cv2.resize(frame_src, (w1, h1), interpolation=cv2.INTER_AREA)
    paste_rgba(plane, orn_a, f1, TW - w1 - int(0.030 * TW), TH - h1 - int(0.022 * TH))
    # 左上：180°回転（ネームプレートの下に重ねる）
    w2 = int(0.46 * TW); h2 = int(w2 * fh / fw)
    f2 = cv2.resize(frame_src[::-1, ::-1].copy(), (w2, h2), interpolation=cv2.INTER_AREA)
    paste_rgba(plane, orn_a, f2, int(0.030 * TW), int(0.060 * TH))
    plane = np.clip(plane, 0, 1)

    # ネームプレート（別レイヤー：カードより少し手前に浮かせる）
    plate = make_plate(TW, TH, args.name, main_c, gold)

    # 地紋
    pat = hc.make_pattern(pattern_kind, TW, TH)

    # 角丸・ベベル
    radius = 0.048 * TW
    sdf = hc.rounded_rect_sdf(TW, TH, radius)
    alpha = np.clip(0.5 - sdf, 0, 1).astype(np.float32)
    gy_sdf, gx_sdf = np.gradient(sdf)
    gn = np.sqrt(gx_sdf ** 2 + gy_sdf ** 2) + 1e-6
    nx, ny = gx_sdf / gn, gy_sdf / gn
    inner = -sdf
    BEV = 0.011 * TW
    bevel = np.clip(1.0 - inner / BEV, 0, 1) * (inner > -0.5)
    bevel_inner_line = np.exp(-((inner - BEV) / 0.8) ** 2)
    edge_d = np.maximum(inner, 0)
    frame_band = np.clip(1.0 - (edge_d - 0.022 * TW) / (0.008 * TW), 0, 1)

    # 勾配（エンボス用）
    def grads(L):
        gx = cv2.Sobel(L, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(L, cv2.CV_32F, 0, 1, ksize=3)
        s = np.percentile(np.hypot(gx, gy), 99.3) + 1e-6
        return gx / s, gy / s
    p_lum = lum_of(plane)
    pgx, pgy = grads(p_lum)
    cgx, cgy = grads(c_lum)
    cgx *= char_a; cgy *= char_a
    # キャラ外周のリムライト用（アルファの勾配）
    a_bl = smooth(char_a, 2.0)
    agx = cv2.Sobel(a_bl, cv2.CV_32F, 1, 0, ksize=3)
    agy = cv2.Sobel(a_bl, cv2.CV_32F, 0, 1, ksize=3)
    an = np.sqrt(agx ** 2 + agy ** 2) + 1e-6
    rim_band = np.clip(an / np.percentile(an[char_a > 0.05], 98), 0, 1) * char_a
    rnx, rny = -agx / an, -agy / an        # キャラの外向き法線

    # マスク
    p_bg = np.clip(1 - orn_a, 0, 1)
    p_foil = np.clip(np.maximum(orn_a, frame_band), 0, 1)
    p_metal = orn_a[..., None] * gold + (1 - orn_a[..., None]) * metal

    yy, xx = np.mgrid[0:TH, 0:TW].astype(np.float32)
    xn, yn = xx / TW, yy / TH
    diag_u = xn * 0.55 + yn * 0.45
    diag_u = (diag_u - diag_u.min()) / (diag_u.max() - diag_u.min())

    # キラ星（キャラのハイライト + フレームの先端付近）
    sp_list = []
    sps = hc.find_sparkle_points(ill, ill_info, n=8)
    smax = max([s[2] for s in sps] + [1e-6])
    for i, (px_, py_, sc) in enumerate(sps):
        X, Y = px_ + ix0, py_ + iy0
        sp_list.append(dict(x=X, y=Y, u=diag_u[int(Y), int(X)], layer="char",
                            k=hc.star_kernel(TW * (0.040 + 0.035 * sc / smax)),
                            pulse=(i == 0), phase=rng.uniform(0, 1)))
    for (fx, fy) in [(0.93, 0.56), (0.30, 0.95), (0.08, 0.30), (0.62, 0.11)]:
        X, Y = fx * TW, fy * TH
        sp_list.append(dict(x=X, y=Y, u=diag_u[int(Y), int(X)], layer="plane",
                            k=hc.star_kernel(TW * 0.04), pulse=False, phase=rng.uniform(0, 1)))

    def stars(layer, band_c, t):
        out = np.zeros((TH, TW), np.float32)
        for s in sp_list:
            if s["layer"] != layer:
                continue
            peak = math.exp(-((s["u"] - band_c) / 0.09) ** 2)
            I = 0.18 + 1.25 * peak
            if s["pulse"]:
                I = max(I, 0.35 + 0.45 * (0.5 + 0.5 * math.sin(TAU * (3 * t + s["phase"]))))
            else:
                I *= 0.8 + 0.2 * math.sin(TAU * (2 * t + s["phase"]))
            k = s["k"]; r = k.shape[0] // 2
            x0, y0 = int(s["x"]) - r, int(s["y"]) - r
            xa, ya = max(x0, 0), max(y0, 0)
            xb, yb = min(x0 + k.shape[1], TW), min(y0 + k.shape[0], TH)
            out[ya:yb, xa:xb] += k[ya - y0:yb - y0, xa - x0:xb - x0] * I
        return out

    # 厚み用ヘアライン
    hair = np.repeat(rng.normal(0, 1, (TH, 1)).astype(np.float32), TW, 1) + \
        0.35 * rng.normal(0, 1, (TH, TW)).astype(np.float32)
    hair = cv2.GaussianBlur(hair, (0, 0), sigmaX=12, sigmaY=0.6)
    hair = (hair - hair.mean()) / (hair.std() + 1e-6)
    hair_tex = np.clip(metal[None, None] * (0.72 + 0.10 * hair[..., None]), 0, 1)

    # 背景
    cy_, cx_ = np.mgrid[0:CH, 0:CW].astype(np.float32)
    cxn, cyn = cx_ / CW - 0.5, cy_ / CH - 0.45
    rr = np.sqrt(cxn ** 2 + (cyn * CW / CH) ** 2)
    dark_main = main_c / (main_c.max() + 1e-6)
    top = dark_main * 0.30
    bot = dark_main * 0.07 + np.array([0.02, 0.02, 0.04])
    vgrad = (cy_ / CH)[..., None]
    background = top * (1 - vgrad) + bot * vgrad
    background += (dark_main * 0.22) * np.exp(-(rr / 0.38) ** 2)[..., None]
    vign = np.clip(1.0 - 0.85 * (rr / 0.75) ** 2.2, 0.15, 1.0)
    background = np.clip(background * vign[..., None], 0, 1).astype(np.float32)
    aura_col = np.clip(screen(dark_main * 0.6, np.array([0.42, 0.40, 0.62])), 0, 1)

    part_cols = [np.clip(screen(c, 0.45), 0, 1) for c in palette[:3]] + \
        [np.array([1, 1, 1.0]), np.clip(screen(gold, 0.3), 0, 1)]

    def make_particles(n, rmin, rmax):
        return [dict(x=rng.uniform(0, CW), y=rng.uniform(0, CH),
                     ax=rng.uniform(10, 40) * SS, ay=rng.uniform(15, 45) * SS,
                     fx=int(rng.integers(1, 3)), fy=int(rng.integers(1, 3)),
                     px=rng.uniform(0, 1), py=rng.uniform(0, 1),
                     tw=int(rng.integers(1, 4)), pt=rng.uniform(0, 1),
                     r=rng.uniform(rmin, rmax) * SS,
                     c=part_cols[int(rng.integers(0, len(part_cols)))]) for _ in range(n)]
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
            cv2.circle(layer, (int(x * 4), int(y * 4)), int(p["r"] * 12), col, -1, cv2.LINE_AA, shift=2)
            cv2.circle(core, (int(x * 4), int(y * 4)), int(p["r"] * 4), col, -1, cv2.LINE_AA, shift=2)
        glow = cv2.GaussianBlur(layer, (0, 0), blur_s)
        return np.clip((glow * 0.9 + cv2.GaussianBlur(core, (0, 0), 1.0) * 1.2) * gain, 0, 1)

    # 投影
    F = card_h_canvas * 2.8
    S3 = card_w_canvas / TW
    THICK = 0.030 * TW
    POP = 0.075 * TW          # キャラクターの浮き上がり量（カード面より手前）
    PLATE_POP = 0.040 * TW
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

    def over(canvas, rgb, a, pts):
        prem = np.concatenate([rgb * a[..., None], a[..., None]], 2).astype(np.float32)
        w = warp(prem, pts)
        return w[..., :3] + canvas * (1 - w[..., 3:4])

    frames = []
    N = args.frames
    for fi in range(N):
        t = fi / N
        ry_d = 17.5 * math.sin(TAU * t)
        rx_d = 10.5 * math.cos(TAU * t)
        rz_d = 2.2 * math.sin(TAU * t + 0.8)
        ryn, rxn = ry_d / 17.5, rx_d / 10.5
        R = hc.rot_matrix(math.radians(rx_d), math.radians(ry_d), math.radians(rz_d))
        float_y = -9 * SS * math.sin(TAU * 2 * t + 0.5)

        lx = -0.55 - 0.9 * ryn
        ly = -0.75 + 0.7 * rxn
        ln = math.hypot(lx, ly); lx /= ln; ly /= ln

        band_c = 0.5 + 0.85 * math.sin(TAU * t + 0.35)
        band = np.exp(-((diag_u - band_c) / 0.075) ** 2) + \
            0.45 * np.exp(-((diag_u - band_c - 0.11) / 0.018) ** 2)
        spot_x, spot_y = 0.5 - 0.42 * ryn, 0.45 + 0.35 * rxn
        spot = np.exp(-(((xn - spot_x) / 0.42) ** 2 + ((yn - spot_y) / 0.42) ** 2))
        ph1 = 0.95 * ryn + 0.45 * rxn
        ph2 = -0.75 * ryn + 0.6 * rxn
        rb1 = rainbow(1.7 * (xn * 0.8 + yn * 0.6) + ph1 + 0.12 * pat)
        rb2 = rainbow(2.9 * (-xn * 0.5 + yn * 0.85) + ph2 + 0.3 * diag_u)
        rb = rb1 * 0.6 + rb2 * 0.4
        sheen = 0.55 + 0.45 * np.cos(TAU * (diag_u - band_c) * 0.8)
        b3, s3, p3, sh3 = band[..., None], spot[..., None], pat[..., None], sheen[..., None]

        def emboss(out, gx, gy, area, k_hl, k_sh, metal_map):
            e = gx * lx + gy * ly
            hl = np.clip(e, 0, 1.5)[..., None]
            sd = np.clip(-e, 0, 1.5)[..., None]
            a = area[..., None]
            out = out + hl * a * (k_hl + 0.22 * b3) * np.clip(screen(metal_map, 0.5), 0, 1)
            return out - sd * a * k_sh * out

        def holo_bg(out, L, w):
            w = w[..., None]
            mult = out * (0.60 + 0.45 * rb)
            scr = screen(out, rb * 0.85)
            Lx = L[..., None]
            holo = mult * Lx + scr * (1 - Lx)
            return out * (1 - w) + holo * w

        def foil(out, fm, metal_map, k):
            fm = fm[..., None]
            shade = metal_map * (0.68 + 0.22 * sh3) * (0.85 + 0.25 * rb)
            w = fm * k * (0.75 + 0.6 * p3)
            out = out * (1 - w) + out * shade * w
            return out + fm * (b3 * 0.55 + s3 * 0.12) * np.clip(screen(metal_map, rb * 0.5), 0, 1) * (0.5 + 0.5 * p3)

        # ===== カード面 =====
        P = plane.copy()
        P = emboss(P, pgx, pgy, np.clip(orn_a * 1.0 + 0.3, 0, 1), 0.20, 0.10, p_metal)
        P = holo_bg(P, p_lum, p_bg * (0.40 + 0.60 * pat) * (0.45 + 0.55 * sheen) * 0.85)
        P = foil(P, p_foil, p_metal, 0.30)
        # キャラクターの落ち影（光と逆方向へ）
        sdx = int(round(-lx * 0.030 * TW))
        sdy = int(round(-ly * 0.030 * TW))
        Msh = np.float32([[1, 0, sdx], [0, 1, sdy]])
        cshadow = cv2.warpAffine(char_a, Msh, (TW, TH))
        cshadow = smooth(cshadow, 0.016 * TW) * 0.30
        P = P * (1 - cshadow[..., None] * np.array([0.95, 0.92, 0.80]))
        # キャラの背後に淡い後光
        halo = smooth(char_a, 0.035 * TW)
        P = screen(np.clip(P, 0, 1), (halo * (0.10 + 0.12 * band))[..., None] * np.clip(screen(metal, 0.4), 0, 1))
        P = screen(np.clip(P, 0, 1), (b3 * 0.30 * (0.75 + 0.25 * p3) + s3 * 0.10))
        P = screen(np.clip(P, 0, 1), np.clip(stars("plane", band_c, t)[..., None] * screen(gold, 0.55), 0, 1))
        lit = np.clip(nx * lx + ny * ly, 0, 1) ** 1.4
        bev_col = metal * (0.30 + 1.10 * lit[..., None] + 0.6 * b3)
        bw = (bevel ** 1.3)[..., None] * 0.85
        P = P * (1 - bw) + np.clip(bev_col, 0, 1.3) * bw
        P = np.clip(P * (1 - 0.18 * bevel_inner_line[..., None]), 0, 1)

        # ===== キャラクターレイヤー =====
        C = char_rgb.copy()
        C = emboss(C, cgx, cgy, np.ones_like(char_a), 0.16, 0.07, metal)
        C = holo_bg(C, c_lum, c_dark * (0.40 + 0.60 * pat) * 0.6)
        wi = (c_illus * pat * (0.10 + 0.18 * band) * sheen)[..., None]
        C = C * (1 - wi) + screen(C, rb * 0.7) * wi
        C = foil(C, c_foil, metal, 0.22)
        C = screen(np.clip(C, 0, 1), (b3 * 0.26 * (0.75 + 0.25 * p3) + s3 * 0.08))
        # リムライト：光源側の輪郭が光る
        rl = np.clip(rnx * lx + rny * ly, 0, 1) * rim_band
        C = screen(np.clip(C, 0, 1), (rl * (0.45 + 0.4 * band))[..., None] * np.clip(screen(metal, 0.6), 0, 1))
        C = screen(np.clip(C, 0, 1), np.clip(stars("char", band_c, t)[..., None] * np.clip(screen(metal, 0.55), 0, 1), 0, 1))
        C = np.clip(C, 0, 1)
        C_a = char_a * alpha

        # ===== ネームプレート =====
        PL = plate[..., :3].copy()
        PL = screen(PL, (b3 * 0.45 + s3 * 0.08) * plate[..., 3:4])
        PL = np.clip(PL, 0, 1)

        # ===== 3D 合成 =====
        canvas = background.copy()
        ox, oy = 0.0, float_y
        face = project(R, 0.0, ox, oy)

        lift = 0.5 + 0.5 * math.sin(TAU * 2 * t + 0.5)
        shift = np.float32([-ryn * 34 * SS, 26 * SS + rxn * 10 * SS + lift * 8 * SS])
        sh_pts = (face - face.mean(0)) * 0.96 + face.mean(0) + shift
        sh_mask = cv2.GaussianBlur(warp(alpha, sh_pts), (0, 0), (18 + 10 * lift) * SS)
        canvas *= (1 - (0.62 - 0.12 * lift) * sh_mask)[..., None]

        breathe = 0.55 + 0.45 * math.sin(TAU * 2 * t)
        a_mask = warp(alpha, face)
        aura = cv2.GaussianBlur(a_mask, (0, 0), 26 * SS) + cv2.GaussianBlur(a_mask, (0, 0), 9 * SS) * 0.5
        canvas = screen(canvas, np.clip(aura[..., None] * aura_col * (0.14 + 0.26 * breathe), 0, 1))
        canvas = screen(canvas, render_particles(back_parts, t, 2.5 * SS, 0.9))

        side_light = 0.55 + 0.35 * abs(ryn) + 0.1 * abs(rxn)
        for k in range(NSLICE, 0, -1):
            pts = project(R, THICK * k / NSLICE, ox, oy)
            col = hair_tex * side_light * (0.62 + 0.38 * (1 - k / NSLICE))
            if k == NSLICE:
                col = col * 0.6
            canvas = over(canvas, np.clip(col, 0, 1), alpha, pts)

        canvas = over(canvas, P, alpha, face)                       # カード面
        canvas = over(canvas, C, C_a, project(R, -POP, ox, oy))     # 浮き上がるキャラ
        canvas = over(canvas, PL, plate[..., 3], project(R, -PLATE_POP, ox, oy))  # 名前
        canvas = screen(canvas, render_particles(front_parts, t, 5.0 * SS, 0.75))

        canvas = np.clip(canvas, 0, 1)
        small = cv2.resize(canvas, (OW, OH), interpolation=cv2.INTER_AREA)
        frames.append((small * 255 + 0.5).astype(np.uint8))
        print(f"frame {fi + 1}/{N}", end="\r", flush=True)
    print()

    if args.preview:
        Image.fromarray(frames[N // 8]).save(args.preview)

    pil_frames = []
    for f in frames:
        im = Image.fromarray(f)
        pal = im.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pil_frames.append(im.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG))
    dur = int(round(1000 / args.fps))
    pil_frames[0].save(args.out, save_all=True, append_images=pil_frames[1:],
                       duration=dur, loop=0, optimize=False, disposal=1)
    print(f"saved {args.out} ({OW}x{OH}, {N} frames, {dur} ms/frame)")


if __name__ == "__main__":
    main()
