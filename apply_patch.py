#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Skelly Selest (骷髅圣徒) 简体中文汉化补丁工具
汉化：DragonRSTER

本脚本不包含任何游戏原始资源。运行时直接从玩家本地正版游戏的 data.win 中读取
原版英文字形与字节码结构，按需渲染像素风格中文字库并无损注入 data.win，
同时自动备份原始文件为 data.win.bak。
"""

import argparse
import bz2
import hashlib
import io
import json
import os
import re
import shutil
import struct
import sys
import time
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("[错误] 未检测到 Pillow 库，请先运行：pip install Pillow")
    sys.exit(1)

GAME_FOLDER_NAME = "Skelly Selest"

# 20 套游戏主字体配置：(全局变量名, 原精灵名, 字距sep, 字体族, 顶部RGB, 底部RGB, 是否黑色衬底)
FONT_SPECS = [
    ("fnPixel_BlackBack",     "iFnPixel_BlackBack",     -11, "pixel",    None,            None,            True),
    ("fnPixel_Beige",         "iFnPixel_Beige",          -2, "pixel",    (235, 220, 175), (225, 100, 85),  False),
    ("fnPixel_Yellow",        "iFnPixel_Yellow",         -2, "pixel",    (255, 255, 0),   (255, 95, 0),    False),
    ("fnPixel_Blue",          "iFnPixel_Blue",           -2, "pixel",    (20, 240, 255),  (0, 110, 80),    False),
    ("fnPixel_BlueBright",    "iFnPixel_BlueBright",     -2, "pixel",    (255, 255, 255), (60, 230, 215),  False),
    ("fnPixel_Red",           "iFnPixel_Red",            -2, "pixel",    (255, 0, 0),     (125, 0, 60),    False),
    ("fnPixel_RedBright",     "iFnPixel_RedBright",      -2, "pixel",    (255, 235, 0),   (255, 0, 0),     False),
    ("fnPixel_Green",         "iFnPixel_Green",          -2, "pixel",    (150, 245, 0),   (0, 115, 60),    False),
    ("fnPixel_PurpleBright",  "iFnPixel_PurpleBright",   -2, "pixel",    (245, 220, 250), (190, 0, 255),   False),
    ("fnYoshi_BlackBack",     "iFnYoshi_BlackBack",     -13, "yoshi",    None,            None,            True),
    ("fnYoshi_Beige",         "iFnYoshi_Beige",          -2, "yoshi",    (235, 220, 175), (225, 100, 85),  False),
    ("fnYoshi_Blue",          "iFnYoshi_Blue",           -2, "yoshi",    (20, 240, 255),  (0, 110, 80),    False),
    ("fnYoshi_BrightBlue",    "iFnYoshi_BrightBlue",     -2, "yoshi",    (235, 235, 235), (50, 215, 205),  False),
    ("fnYoshi_Yellow",        "iFnYoshi_Yellow",         -2, "yoshi",    (255, 255, 0),   (255, 95, 0),    False),
    ("fnYoshi_Red",           "iFnYoshi_Red",            -2, "yoshi",    (255, 0, 0),     (115, 0, 55),    False),
    ("fnYoshiBig_BlackBack",  "iFnYoshiBig_BlackBack",  -19, "yoshibig", None,            None,            True),
    ("fnYoshiBig_Yellow",     "iFnYoshiBig_Yellow",      -2, "yoshibig", (255, 255, 0),   (255, 95, 0),    False),
    ("fnYoshiBig_Red",        "iFnYoshiBig_Red",         -2, "yoshibig", (255, 0, 0),     (115, 0, 55),    False),
    ("fnYoshiBig_Green",      "iFnYoshiBig_Green",       -2, "yoshibig", (150, 245, 0),   (0, 115, 60),    False),
    ("fnYoshiBig_BlueBright", "iFnYoshiBig_BlueBright",  -2, "yoshibig", (255, 255, 255), (60, 230, 215),  False),
]

FAMILY_CFG = {
    "pixel":    {"sz": 17, "outline": 2, "target_y": 1,  "cell_h": 24, "bb_rx": 5, "bb_ry": 2, "bb_y": 2, "thresh": 124},
    "yoshi":    {"sz": 25, "outline": 2, "target_y": 8,  "cell_h": 44, "bb_rx": 6, "bb_ry": 3, "bb_y": 3, "thresh": 122},
    "yoshibig": {"sz": 34, "outline": 3, "target_y": 12, "cell_h": 60, "bb_rx": 9, "bb_ry": 4, "bb_y": 8, "thresh": 122},
}

DEFAULT_FONT_CANDIDATES = [
    # Windows 系统常见优质黑体/无衬线粗体
    r"C:\Windows\Fonts\Noto Sans SC Bold (TrueType).otf",
    r"C:\Windows\Fonts\NotoSansSC-Bold.otf",
    r"C:\Windows\Fonts\NotoSansSC-Bold.ttf",
    r"C:\Windows\Fonts\HarmonyOS_Sans_SC_Bold.ttf",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\Dengb.ttf",
    r"C:\Windows\Fonts\simhei.ttf",
    # Linux / SteamOS 常见中文字体
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/google-noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]

FALLBACK_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]


def read_u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def read_i32(d, o):
    return struct.unpack_from("<i", d, o)[0]


def read_gm_str(d, p):
    if p == 0 or p >= len(d):
        return ""
    end = d.find(b"\x00", p)
    if end == -1:
        end = len(d)
    return bytes(d[p:end]).decode("utf-8", errors="replace")


def decode_gm_qoi(data):
    """解码 GameMaker 专用的 QOI (fioq) 纹理流。"""
    if data[:4] != b"fioq":
        raise ValueError(f"不支持的纹理编码头：{data[:4]!r}")
    w, h, length = struct.unpack_from("<HHI", data, 4)
    pos = 12
    end = 12 + length
    index = [(0, 0, 0, 0)] * 64
    r = g = b = 0
    a = 255
    run = 0
    total = w * h * 4
    out = bytearray(total)
    out_pos = 0
    while out_pos < total:
        if run > 0:
            run -= 1
        elif pos < end:
            b1 = data[pos]
            pos += 1
            if (b1 & 0xC0) == 0x00:
                r, g, b, a = index[b1 & 0x3F]
            elif (b1 & 0xE0) == 0x40:
                run = b1 & 0x1F
            elif (b1 & 0xE0) == 0x60:
                b2 = data[pos]
                pos += 1
                run = (((b1 & 0x1F) << 8) | b2) + 32
            elif (b1 & 0xC0) == 0x80:
                r = (r + ((b1 >> 4) & 3) - 2) & 0xFF
                g = (g + ((b1 >> 2) & 3) - 2) & 0xFF
                b = (b + (b1 & 3) - 2) & 0xFF
            elif (b1 & 0xE0) == 0xC0:
                b2 = data[pos]
                pos += 1
                r = (r + (b1 & 0x1F) - 16) & 0xFF
                g = (g + (b2 >> 4) - 8) & 0xFF
                b = (b + (b2 & 0x0F) - 8) & 0xFF
            elif (b1 & 0xF0) == 0xE0:
                b2 = data[pos]
                b3 = data[pos + 1]
                pos += 2
                r = (r + (((b1 & 0x0F) << 1) | (b2 >> 7)) - 16) & 0xFF
                g = (g + ((b2 & 0x7C) >> 2) - 16) & 0xFF
                b = (b + (((b2 & 3) << 3) | (b3 >> 5)) - 16) & 0xFF
                a = (a + (b3 & 0x1F) - 16) & 0xFF
            elif (b1 & 0xF0) == 0xF0:
                if b1 & 8:
                    r = data[pos]
                    pos += 1
                if b1 & 4:
                    g = data[pos]
                    pos += 1
                if b1 & 2:
                    b = data[pos]
                    pos += 1
                if b1 & 1:
                    a = data[pos]
                    pos += 1
            index[(r ^ g ^ b ^ a) & 0x3F] = (r, g, b, a)
        out[out_pos:out_pos + 4] = bytes((r, g, b, a))
        out_pos += 4
    return Image.frombytes("RGBA", (w, h), bytes(out))


def decode_texture_blob(blob):
    """兼容解码 GameMaker 的 2zoq (BZ2+QOI)、fioq (QOI) 或 PNG 纹理块。"""
    if blob[:4] == b"2zoq":
        return decode_gm_qoi(bz2.decompress(blob[12:]))
    if blob[:4] == b"fioq":
        return decode_gm_qoi(blob)
    if blob[:8] == b"\x89PNG\r\n\x1a\n":
        return Image.open(io.BytesIO(blob)).convert("RGBA")
    raise ValueError(f"无法识别的纹理块格式：{blob[:8]!r}")


def parse_chunks(raw):
    magic, form_sz = struct.unpack_from("<4sI", raw, 0)
    if magic != b"FORM":
        raise ValueError("不是有效的 GameMaker data.win 文件（缺少 FORM 头）。")
    chunk_list = []
    chunks_last = {}
    pos = 8
    end = min(len(raw), 8 + form_sz)
    while pos + 8 <= end:
        cname = bytes(raw[pos:pos + 4]).decode("ascii", errors="replace")
        csize = read_u32(raw, pos + 4)
        entry = (pos, pos + 8, csize)
        chunk_list.append((cname, *entry))
        chunks_last[cname] = entry
        pos += 8 + csize
    return chunk_list, chunks_last


def is_already_patched(raw):
    """检查该 data.win 是否已应用过本汉化补丁（通过末尾是否存在扩展 FONT 与双 STRG 块）。"""
    chunk_list, _ = parse_chunks(raw)
    strg_count = sum(1 for c in chunk_list if c[0] == "STRG")
    font_count = sum(1 for c in chunk_list if c[0] == "FONT")
    return strg_count >= 2 and font_count >= 2


def find_game_dir(user_arg=None):
    """自动查找 Skelly Selest 游戏安装目录。"""
    candidates = []
    if user_arg:
        p = Path(user_arg)
        if p.is_file() and p.name.lower() in ("data.win", "data.win.bak", "skelly selest.exe"):
            return p.parent
        if p.is_dir():
            return p

    script_dir = Path(__file__).resolve().parent
    candidates.extend([Path.cwd(), script_dir, script_dir.parent])

    # 读取 Windows Steam 注册表与 libraryfolders.vdf
    if sys.platform == "win32":
        try:
            import winreg
            for hive, subkey in [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
            ]:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        steam_path, _ = winreg.QueryValueEx(key, "SteamPath")
                        steam_root = Path(steam_path)
                        candidates.append(steam_root / "steamapps" / "common" / GAME_FOLDER_NAME)
                        vdf = steam_root / "steamapps" / "libraryfolders.vdf"
                        if vdf.is_file():
                            txt = vdf.read_text(encoding="utf-8", errors="ignore")
                            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                                lib = Path(m.group(1).replace("\\\\", "\\"))
                                candidates.append(lib / "steamapps" / "common" / GAME_FOLDER_NAME)
                except OSError:
                    pass
        except ImportError:
            pass
        for drive in "CDEFGHIJK":
            candidates.append(Path(f"{drive}:\\SteamLibrary\\steamapps\\common\\{GAME_FOLDER_NAME}"))
            candidates.append(Path(f"{drive}:\\Program Files (x86)\\Steam\\steamapps\\common\\{GAME_FOLDER_NAME}"))
    else:
        home = Path.home()
        candidates.extend([
            home / ".local/share/Steam/steamapps/common" / GAME_FOLDER_NAME,
            home / ".steam/steam/steamapps/common" / GAME_FOLDER_NAME,
        ])

    for c in candidates:
        if (c / "data.win").is_file() or (c / "data.win.bak").is_file():
            return c
    return None


def resolve_fonts(custom_font=None):
    """选择主字体与回退字体。"""
    primary = None
    if custom_font:
        if not os.path.isfile(custom_font):
            raise FileNotFoundError(f"找不到指定的字体文件：{custom_font}")
        primary = custom_font
    else:
        for path in DEFAULT_FONT_CANDIDATES:
            if os.path.isfile(path):
                primary = path
                break
    if not primary:
        raise FileNotFoundError(
            "未在系统中找到可用的中文字体，请通过 --font 参数手动指定一个 TTF/OTF/TTC 中文字体路径。"
        )
    fallback = primary
    for path in FALLBACK_FONT_CANDIDATES:
        if os.path.isfile(path):
            fallback = path
            break
    return primary, fallback


def make_outline_offsets(radius):
    return [
        (dx, dy)
        for dy in range(-radius, radius + 1)
        for dx in range(-radius, radius + 1)
        if dx * dx + dy * dy <= radius * radius + 1
    ]


def render_indexed_template(ch, font_primary, font_fallback, thresh, outline_px):
    canvas_sz = int(font_primary.size * 2.4) + 12
    use_font = font_fallback if ch in "□△○×Ñ" else font_primary
    tmp = Image.new("L", (canvas_sz, canvas_sz), 0)
    d = ImageDraw.Draw(tmp)
    d.text((6, 6), ch, fill=255, font=use_font)
    bw = tmp.point(lambda p: 255 if p >= thresh else 0)
    bb = bw.getbbox()
    if not bb and use_font is not font_fallback:
        tmp = Image.new("L", (canvas_sz, canvas_sz), 0)
        d = ImageDraw.Draw(tmp)
        d.text((6, 6), ch, fill=255, font=font_fallback)
        bw = tmp.point(lambda p: 255 if p >= thresh else 0)
        bb = bw.getbbox()
    if not bb:
        raise ValueError(f"当前字体无法渲染字符 U+{ord(ch):04X} ({ch!r})，请更换支持完整简体中文的字体。")
    mask = bw.crop(bb)
    cw, ch_h = mask.size
    ow, oh = cw + outline_px * 2, ch_h + outline_px * 2
    tpl = Image.new("L", (ow, oh), 0)
    px_m = mask.load()
    px_t = tpl.load()
    offs = make_outline_offsets(outline_px)
    for y in range(ch_h):
        for x in range(cw):
            if px_m[x, y]:
                bx = x + outline_px
                by = y + outline_px
                for dx, dy in offs:
                    px_t[bx + dx, by + dy] = 1
    split_y = int(ch_h * 0.56)
    for y in range(ch_h):
        code = 2 if y < split_y else 3
        by = y + outline_px
        for x in range(cw):
            if px_m[x, y]:
                px_t[x + outline_px, by] = code
    return tpl, cw, ch_h


def recolor_template_atlas(tpl_atlas, top_col, bot_col):
    p_img = tpl_atlas.convert("P")
    pal = [0] * 768
    pal[0:3] = [0, 0, 0]
    pal[3:6] = [0, 0, 0]
    pal[6:9] = list(top_col)
    pal[9:12] = list(bot_col)
    p_img.putpalette(pal)
    rgb = p_img.convert("RGB")
    alpha = tpl_atlas.point(lambda v: 255 if v > 0 else 0)
    r, g, b = rgb.split()
    return Image.merge("RGBA", (r, g, b, alpha))


def style_cjk_blackback(colored_w, colored_h, rx, ry):
    gw = max(4, round(colored_w / 2))
    gh = max(4, round(colored_h / 2))
    w = gw + rx * 2
    h = gh + ry * 2
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=min(rx, ry) + 2, fill=(0, 0, 0, 255))
    return img


def pack_rects(rects, pad=2):
    non_empty = [(k, w, h) for k, w, h in rects if w > 0 and h > 0]
    non_empty.sort(key=lambda item: (-item[2], -item[1]))
    for atlas_w in (256, 512, 1024, 2048):
        x, y, row_h = pad, pad, 0
        pos_map = {}
        ok = True
        for k, gw, gh in non_empty:
            if x + gw + pad > atlas_w:
                x = pad
                y += row_h + pad
                row_h = 0
            if y + gh + pad > 2048:
                ok = False
                break
            pos_map[k] = (x, y)
            x += gw + pad
            row_h = max(row_h, gh)
        if ok:
            total_h = y + row_h + pad
            atlas_h = 1
            while atlas_h < total_h:
                atlas_h <<= 1
            return atlas_w, atlas_h, pos_map
    raise RuntimeError("字体图集超出 2048x2048 限制。")


def locate_font_init_slots(raw, chunks):
    """动态定位 gml_GlobalScript_sInit_Fonts 中每个 fn* 变量的 font_add_sprite 代码块偏移。"""
    vari_off, vari_sz = chunks["VARI"][1], chunks["VARI"][2]
    p = vari_off + 12
    addr_to_var = {}
    while p + 20 <= vari_off + vari_sz:
        nptr, _, _, occ, first = struct.unpack_from("<IiIII", raw, p)
        vname = read_gm_str(raw, nptr)
        p += 20
        addr = first
        for _ in range(occ):
            if addr == 0 or addr >= len(raw):
                break
            addr_to_var[addr] = vname
            delta = read_u32(raw, addr + 4) & 0x07FFFFFF
            if delta == 0:
                break
            addr += delta

    code_off = chunks["CODE"][1]
    bc_base = clen = None
    for i in range(read_u32(raw, code_off)):
        cptr = read_u32(raw, code_off + 4 + i * 4)
        if read_u32(raw, cptr + 16) != 0:
            continue
        if read_gm_str(raw, read_u32(raw, cptr)) == "gml_GlobalScript_sInit_Fonts":
            bc_base = cptr + 12 + read_i32(raw, cptr + 12)
            clen = read_u32(raw, cptr + 4)
            break
    if bc_base is None:
        raise RuntimeError("未在 data.win 中找到 gml_GlobalScript_sInit_Fonts。")

    # 每个 font_add_sprite 赋值语句占 0x30 字节，末尾 +0x28 为 POP.v.v fn*
    slots = {}
    p = bc_base
    end = bc_base + clen
    while p < end:
        w = read_u32(raw, p)
        op = (w >> 24) & 0xFF
        t1 = (w >> 16) & 0x0F
        t2 = (w >> 20) & 0x0F
        extra = w & 0xFFFF
        if op == 0x45 and not (t1 == 15 and t2 == 5):
            vname = addr_to_var.get(p, "")
            if vname.startswith("fn"):
                slot_start = p - 0x28
                if read_u32(raw, slot_start + 0x18) == 0xFF02FFF5:
                    slots[vname] = slot_start
            p += 8
        elif op == 0x45:
            p += 4
        elif op in (0xC0, 0xC1, 0xC2, 0xC3):
            p += 12 if t1 in (0, 3) else (8 if t1 in (1, 2, 4, 5, 6) else 4)
        elif op == 0xD9:
            p += 8
        elif op == 0xFF and extra in (0xFFF5, 0xFFF6):
            p += 8
        else:
            p += 4
    return slots


def verify_output(out_bytes, expected_glyph_count, expected_new_strings, orig_strg_cnt, orig_tpag_cnt, orig_txtr_cnt):
    magic, form_sz = struct.unpack_from("<4sI", out_bytes, 0)
    assert magic == b"FORM" and form_sz + 8 == len(out_bytes), "FORM 长度校验失败"
    chunk_list, _ = parse_chunks(out_bytes)
    font_off = [c for c in chunk_list if c[0] == "FONT"][-1][2]
    assert read_u32(out_bytes, font_off) == len(FONT_SPECS)
    for i in range(len(FONT_SPECS)):
        fp = read_u32(out_bytes, font_off + 4 + i * 4)
        gcnt = read_u32(out_bytes, fp + 0x38)
        assert gcnt == expected_glyph_count
    tpag_off = [c for c in chunk_list if c[0] == "TPAG"][-1][2]
    assert read_u32(out_bytes, tpag_off) == orig_tpag_cnt + len(FONT_SPECS)
    txtr_off = [c for c in chunk_list if c[0] == "TXTR"][-1][2]
    assert read_u32(out_bytes, txtr_off) == orig_txtr_cnt + len(FONT_SPECS)
    strg_off = [c for c in chunk_list if c[0] == "STRG"][-1][2]
    assert read_u32(out_bytes, strg_off) == orig_strg_cnt + expected_new_strings


def restore_backup(game_dir):
    data_win = game_dir / "data.win"
    bak = game_dir / "data.win.bak"
    if not bak.is_file():
        print(f"[错误] 未找到备份文件：{bak}")
        return 1
    shutil.copy2(bak, data_win)
    print(f"[完成] 已从 {bak.name} 还原英文原版 data.win。")
    return 0


def apply_patch(game_dir, trans_path, custom_font=None, check_only=False):
    t0 = time.time()
    data_win = game_dir / "data.win"
    bak_path = game_dir / "data.win.bak"

    # 始终以未汉化的原版 data.win 作为输入源
    if bak_path.is_file():
        src_path = bak_path
    elif data_win.is_file():
        raw_probe = data_win.read_bytes()
        if is_already_patched(raw_probe):
            print("[错误] 检测到 data.win 已经过汉化且缺少 data.win.bak，请在 Steam 验证游戏文件完整性后重试。")
            return 1
        src_path = data_win
    else:
        print(f"[错误] 在目录中找不到 data.win：{game_dir}")
        return 1

    with open(trans_path, "r", encoding="utf-8") as f:
        tdata = json.load(f)
    entries = tdata["entries"]

    print(f"游戏目录：{game_dir}")
    print(f"读取源数据：{src_path.name} ...")
    raw = bytearray(src_path.read_bytes())
    src_sha = hashlib.sha256(raw).hexdigest()
    exp_sha = tdata.get("original_data_win_sha256")
    if exp_sha and src_sha != exp_sha:
        print(f"[提示] 当前 data.win 校验和与目标版本 ({tdata.get('target_version', '')}) 不同，将逐条校验字节码锚点...")

    _, chunks = parse_chunks(raw)

    # 读取原始 STRG
    strg_off = chunks["STRG"][1]
    orig_strg_cnt = read_u32(raw, strg_off)
    orig_strg_ptrs = list(struct.unpack_from(f"<{orig_strg_cnt}I", raw, strg_off + 4))
    orig_strings = []
    for sp in orig_strg_ptrs:
        slen = read_u32(raw, sp)
        orig_strings.append(bytes(raw[sp + 4:sp + 4 + slen]).decode("utf-8", errors="replace"))

    # 建立 CODE 名称 -> bc_base 映射，校验所有 937 条翻译锚点
    code_off = chunks["CODE"][1]
    code_map = {}
    for i in range(read_u32(raw, code_off)):
        cptr = read_u32(raw, code_off + 4 + i * 4)
        if read_u32(raw, cptr + 16) != 0:
            continue
        cname = read_gm_str(raw, read_u32(raw, cptr))
        code_map[cname] = (cptr + 12 + read_i32(raw, cptr + 12), read_u32(raw, cptr + 4))

    resolved_patches = []
    mismatches = 0
    for e in entries:
        cn = e["code"]
        if cn not in code_map:
            mismatches += 1
            continue
        bc_base, clen = code_map[cn]
        addr = bc_base + e["rel"]
        if e["rel"] + 8 > clen:
            mismatches += 1
            continue
        w = read_u32(raw, addr)
        if ((w >> 24) & 0xFF) != 0xC0 or ((w >> 16) & 0x0F) != 6:
            mismatches += 1
            continue
        old_sid = read_u32(raw, addr + 4)
        if old_sid >= orig_strg_cnt:
            mismatches += 1
            continue
        h8 = hashlib.sha256(orig_strings[old_sid].encode("utf-8")).hexdigest()[:8]
        if h8 != e["h"]:
            mismatches += 1
            continue
        resolved_patches.append((addr, e["zh"]))

    if mismatches > 0:
        print(f"[错误] 有 {mismatches}/{len(entries)} 条字节码锚点未能匹配，游戏版本可能已更新，已中止写入以保护原文件。")
        return 1

    # 定位字体初始化槽位与原版精灵索引
    font_slots = locate_font_init_slots(raw, chunks)
    sprt_off = chunks["SPRT"][1]
    sprt_name_to_ptr = {}
    for i in range(read_u32(raw, sprt_off)):
        sptr = read_u32(raw, sprt_off + 4 + i * 4)
        sprt_name_to_ptr[read_gm_str(raw, read_u32(raw, sptr))] = sptr

    for var_name, spr_name, *_ in FONT_SPECS:
        if var_name not in font_slots:
            print(f"[错误] 未找到字体初始化槽位：{var_name}")
            return 1
        if spr_name not in sprt_name_to_ptr:
            print(f"[错误] 未找到原版字体精灵：{spr_name}")
            return 1

    print(f"[校验通过] 已匹配全部 {len(resolved_patches)} 处文本与 {len(FONT_SPECS)} 套字体。")
    if check_only:
        return 0

    # 选择中文字体
    primary_ttf, fallback_ttf = resolve_fonts(custom_font)
    print(f"使用主字体：{primary_ttf}")
    if fallback_ttf != primary_ttf:
        print(f"使用回退字体：{fallback_ttf}")

    # 解码原版字体所在的纹理页（动态读取每个字体精灵的 sheet_id）
    txtr_hdr, txtr_off, _ = chunks["TXTR"]
    orig_txtr_cnt = read_u32(raw, txtr_off)
    decoded_sheets = {}

    def get_sheet_img(sheet_id):
        if sheet_id not in decoded_sheets:
            tptr = read_u32(raw, txtr_off + 4 + sheet_id * 4)
            vals = struct.unpack_from("<7I", raw, tptr)
            blob = bytes(raw[vals[6]:vals[6] + vals[2]])
            decoded_sheets[sheet_id] = decode_texture_blob(blob)
        return decoded_sheets[sheet_id]

    extra_chars = sorted(set(ch for _, zh in resolved_patches for ch in zh if ord(ch) > 125))
    print(f"正在渲染 {len(extra_chars)} 个中文字形（3 套像素尺寸 × 20 种配色）...")

    # 按字体族一次性渲染索引模板
    cjk_templates = {}
    for fam, cfg in FAMILY_CFG.items():
        fp = ImageFont.truetype(primary_ttf, cfg["sz"])
        ff = ImageFont.truetype(fallback_ttf, cfg["sz"])
        cjk_templates[fam] = {}
        for ch in extra_chars:
            tpl, cw, ch_h = render_indexed_template(ch, fp, ff, cfg["thresh"], cfg["outline"])
            col_w, col_h = tpl.size
            if ch in "，。、；：":
                raw_shift, xoff_col = col_w + 4, 0
                yoff_col = cfg["target_y"] + max(0, cfg["sz"] - ch_h)
            elif ch in "！？":
                raw_shift, xoff_col = col_w + 2, 1
                yoff_col = cfg["target_y"] + max(0, (cfg["sz"] - ch_h) // 2)
            elif ch in "「【（《“":
                raw_shift, xoff_col = col_w + 1, 1
                yoff_col = cfg["target_y"] + max(0, (cfg["sz"] - ch_h) // 2)
            elif ch in "」】）》”":
                raw_shift, xoff_col = col_w + 2, 0
                yoff_col = cfg["target_y"] + max(0, (cfg["sz"] - ch_h) // 2)
            elif ch in "…—·":
                raw_shift, xoff_col = col_w + 2, 1
                yoff_col = cfg["target_y"] + max(0, (cfg["sz"] - ch_h) // 2)
            else:
                raw_shift, xoff_col = col_w - 2, 0
                yoff_col = cfg["target_y"] + max(0, (cfg["sz"] - ch_h) // 2)
            even_shift = max(8, ((raw_shift + 1) // 2) * 2)
            cjk_templates[fam][ch] = (tpl, cw, ch_h, col_w, col_h, even_shift, xoff_col, yoff_col)

    family_colored_pack = {}
    built_fonts = []
    for font_idx, (var_name, spr_name, sep, fam, top_col, bot_col, is_bb) in enumerate(FONT_SPECS):
        sptr = sprt_name_to_ptr[spr_name]
        _, h = struct.unpack_from("<II", raw, sptr + 4)
        ox, oy = struct.unpack_from("<ii", raw, sptr + 48)
        frame_cnt = read_u32(raw, sptr + 84)
        cfg = FAMILY_CFG[fam]

        ascii_glyphs = {}
        for k in range(frame_cnt):
            code = 32 + k
            tp = read_u32(raw, sptr + 88 + k * 4)
            sx, sy, sw, sh, tx, ty, tw, th, bw, bh, sid = struct.unpack_from("<11H", raw, tp)
            shift = sw + sep
            if code == 32:
                ascii_glyphs[32] = (None, 0, 0, shift, 0, 0)
            else:
                crop = get_sheet_img(sid).crop((sx, sy, sx + sw, sy + sh))
                ascii_glyphs[code] = (crop, sw, sh, shift, -ox, ty - oy)

        glyphs = []
        if is_bb:
            bb_cache = {}
            rects = [(code, info[1], info[2]) for code, info in ascii_glyphs.items()]
            cjk_bb_imgs = {}
            for ch in extra_chars:
                _, _, _, col_w, col_h, even_shift, _, _ = cjk_templates[fam][ch]
                key_sz = (col_w, col_h)
                if key_sz not in bb_cache:
                    bb_cache[key_sz] = style_cjk_blackback(col_w, col_h, cfg["bb_rx"], cfg["bb_ry"])
                im = bb_cache[key_sz]
                cjk_bb_imgs[ord(ch)] = (im, even_shift // 2, -cfg["bb_rx"], cfg["bb_y"])
                rects.append((ord(ch), im.width, im.height))
            aw, ah, pos_map = pack_rects(rects, pad=2)
            atlas = Image.new("RGBA", (aw, ah), (0, 0, 0, 0))
            for code, (crop, sw, sh, shift, xoff, yoff) in ascii_glyphs.items():
                if crop is not None:
                    gx, gy = pos_map[code]
                    atlas.paste(crop, (gx, gy))
                    glyphs.append({"char": code, "gx": gx, "gy": gy, "gw": sw, "gh": sh, "shift": shift, "xoff": xoff, "yoff": yoff})
                else:
                    glyphs.append({"char": code, "gx": 0, "gy": 0, "gw": 0, "gh": 0, "shift": shift, "xoff": 0, "yoff": 0})
            for code, (im, shift, xoff, yoff) in cjk_bb_imgs.items():
                gx, gy = pos_map[code]
                atlas.paste(im, (gx, gy))
                glyphs.append({"char": code, "gx": gx, "gy": gy, "gw": im.width, "gh": im.height, "shift": shift, "xoff": xoff, "yoff": yoff})
        else:
            if fam not in family_colored_pack:
                rects = [(code, info[1], info[2]) for code, info in ascii_glyphs.items()]
                for ch in extra_chars:
                    _, _, _, col_w, col_h, _, _, _ = cjk_templates[fam][ch]
                    rects.append((ord(ch), col_w, col_h))
                aw, ah, pos_map = pack_rects(rects, pad=2)
                cjk_tpl_atlas = Image.new("L", (aw, ah), 0)
                for ch in extra_chars:
                    tpl = cjk_templates[fam][ch][0]
                    gx, gy = pos_map[ord(ch)]
                    cjk_tpl_atlas.paste(tpl, (gx, gy))
                family_colored_pack[fam] = (aw, ah, pos_map, cjk_tpl_atlas)
            aw, ah, pos_map, cjk_tpl_atlas = family_colored_pack[fam]
            atlas = recolor_template_atlas(cjk_tpl_atlas, top_col, bot_col)
            for code, (crop, sw, sh, shift, xoff, yoff) in ascii_glyphs.items():
                if crop is not None:
                    gx, gy = pos_map[code]
                    atlas.paste(crop, (gx, gy))
                    glyphs.append({"char": code, "gx": gx, "gy": gy, "gw": sw, "gh": sh, "shift": shift, "xoff": xoff, "yoff": yoff})
                else:
                    glyphs.append({"char": code, "gx": 0, "gy": 0, "gw": 0, "gh": 0, "shift": shift, "xoff": 0, "yoff": 0})
            for ch in extra_chars:
                _, _, _, col_w, col_h, even_shift, xoff_col, yoff_col = cjk_templates[fam][ch]
                gx, gy = pos_map[ord(ch)]
                glyphs.append({"char": ord(ch), "gx": gx, "gy": gy, "gw": col_w, "gh": col_h, "shift": even_shift, "xoff": xoff_col, "yoff": yoff_col})

        glyphs.sort(key=lambda g: g["char"])
        buf = io.BytesIO()
        atlas.save(buf, format="PNG", compress_level=6)
        built_fonts.append({
            "idx": font_idx, "name": var_name, "block_off": font_slots[var_name],
            "line_height": h, "glyphs": glyphs, "atlas_w": aw, "atlas_h": ah,
            "png": buf.getvalue(), "sheet_id": orig_txtr_cnt + font_idx,
        })

    # 修改 sInit_Fonts 指向新的原生 FONT 资产
    for fobj in built_fonts:
        struct.pack_into("<III", raw, fobj["block_off"], 0xFF02FFF5, 0x06000000 | fobj["idx"], 0xB6000008)

    # 分配新中文字符串索引并修补字节码 PUSH.s
    zh_to_sid = {}
    new_strings = []
    for addr, zh in resolved_patches:
        if zh not in zh_to_sid:
            zh_to_sid[zh] = orig_strg_cnt + len(new_strings)
            new_strings.append(zh.encode("utf-8"))
        struct.pack_into("<I", raw, addr + 4, zh_to_sid[zh])

    def pad_to(buf, align):
        rem = len(buf) % align
        if rem:
            buf += b"\x00" * (align - rem)

    # 组装输出 data.win：原样保留 GEN8..STRG 偏移，在末尾追加 FONT -> TPAG -> TXTR -> STRG -> AUDO
    out = bytearray(raw[:txtr_hdr])

    # 1. FONT 块
    font_chunk_start = len(out)
    out += b"FONT\x00\x00\x00\x00"
    font_data_start = len(out)
    out += struct.pack("<I", len(built_fonts))
    font_ptr_table = len(out)
    out += b"\x00" * (len(built_fonts) * 4)

    new_tpag_ptrs = []
    for fobj in built_fonts:
        pad_to(out, 4)
        name_ptr = len(out)
        out += fobj["name"].encode("ascii") + b"\x00"
        pad_to(out, 4)
        tpag_ptr = len(out)
        new_tpag_ptrs.append(tpag_ptr)
        aw, ah = fobj["atlas_w"], fobj["atlas_h"]
        out += struct.pack("<11H", 0, 0, aw, ah, 0, 0, aw, ah, aw, ah, fobj["sheet_id"])
        pad_to(out, 4)
        glyph_ptrs = []
        for g in fobj["glyphs"]:
            glyph_ptrs.append(len(out))
            out += struct.pack(
                "<HHHhhhhhhH",
                g["char"], g["gx"], g["gy"], g["gw"], g["gh"],
                g["shift"], g["xoff"], g["yoff"], 0, 0,
            )
        pad_to(out, 4)
        struct.pack_into("<I", out, font_ptr_table + fobj["idx"] * 4, len(out))
        out += struct.pack(
            "<IIfIIIIIffiiIII",
            name_ptr, name_ptr, 12.0, 0, 0,
            32, 0xFFFF, tpag_ptr,
            1.0, 1.0, 0, 0,
            0, fobj["line_height"], len(glyph_ptrs),
        )
        out += struct.pack(f"<{len(glyph_ptrs)}I", *glyph_ptrs)
    pad_to(out, 4)
    struct.pack_into("<I", out, font_chunk_start + 4, len(out) - font_data_start)

    # 2. 扩展 TPAG 块（置于 TXTR 之前以便引擎自动重映射纹理页句柄）
    orig_tpag_off = chunks["TPAG"][1]
    orig_tpag_cnt = read_u32(raw, orig_tpag_off)
    orig_tpag_ptrs = list(struct.unpack_from(f"<{orig_tpag_cnt}I", raw, orig_tpag_off + 4))
    tpag2_chunk_start = len(out)
    out += b"TPAG\x00\x00\x00\x00"
    tpag2_data_start = len(out)
    all_tpag_ptrs = orig_tpag_ptrs + new_tpag_ptrs
    out += struct.pack("<I", len(all_tpag_ptrs))
    out += struct.pack(f"<{len(all_tpag_ptrs)}I", *all_tpag_ptrs)
    pad_to(out, 4)
    struct.pack_into("<I", out, tpag2_chunk_start + 4, len(out) - tpag2_data_start)

    # 3. 扩展 TXTR 块（原 15 张纹理 + 20 张中文字库 PNG）
    orig_txtr_entries = []
    for i in range(orig_txtr_cnt):
        tptr = read_u32(raw, txtr_off + 4 + i * 4)
        vals = list(struct.unpack_from("<7I", raw, tptr))
        blob = bytes(raw[vals[6]:vals[6] + vals[2]])
        orig_txtr_entries.append((vals, blob))

    total_txtr_cnt = orig_txtr_cnt + len(built_fonts)
    txtr_chunk_start = len(out)
    out += b"TXTR\x00\x00\x00\x00"
    txtr_data_start = len(out)
    out += struct.pack("<I", total_txtr_cnt)
    ptr_table_pos = len(out)
    out += b"\x00" * (total_txtr_cnt * 4)
    hdr_positions = []
    for i in range(orig_txtr_cnt):
        hdr_positions.append(len(out))
        out += struct.pack("<7I", *orig_txtr_entries[i][0])
    for fobj in built_fonts:
        hdr_positions.append(len(out))
        out += struct.pack("<7I", 1, 0, len(fobj["png"]), fobj["atlas_w"], fobj["atlas_h"], 0, 0)
    for i, hp in enumerate(hdr_positions):
        struct.pack_into("<I", out, ptr_table_pos + i * 4, hp)
    for i, (_, blob) in enumerate(orig_txtr_entries):
        pad_to(out, 128)
        bp = len(out)
        out += blob
        struct.pack_into("<I", out, hdr_positions[i] + 24, bp)
    for j, fobj in enumerate(built_fonts):
        pad_to(out, 128)
        bp = len(out)
        out += fobj["png"]
        struct.pack_into("<I", out, hdr_positions[orig_txtr_cnt + j] + 24, bp)
    pad_to(out, 4)
    struct.pack_into("<I", out, txtr_chunk_start + 4, len(out) - txtr_data_start)

    # 4. 扩展 STRG 块（保留全部原始字符串指针 + 追加 UTF-8 中文字符串）
    strg2_chunk_start = len(out)
    out += b"STRG\x00\x00\x00\x00"
    strg2_data_start = len(out)
    out += struct.pack("<I", orig_strg_cnt + len(new_strings))
    strg2_ptr_pos = len(out)
    out += struct.pack(f"<{orig_strg_cnt}I", *orig_strg_ptrs)
    out += b"\x00" * (len(new_strings) * 4)
    for k, sb in enumerate(new_strings):
        pad_to(out, 4)
        sp = len(out)
        struct.pack_into("<I", out, strg2_ptr_pos + (orig_strg_cnt + k) * 4, sp)
        out += struct.pack("<I", len(sb)) + sb + b"\x00"
    pad_to(out, 4)
    struct.pack_into("<I", out, strg2_chunk_start + 4, len(out) - strg2_data_start)

    # 5. 空 AUDO 块并回写 FORM 总长度
    out += b"AUDO\x04\x00\x00\x00\x00\x00\x00\x00"
    struct.pack_into("<I", out, 4, len(out) - 8)

    # 写入前执行完整性校验
    verify_output(out, 94 + len(extra_chars), len(new_strings), orig_strg_cnt, orig_tpag_cnt, orig_txtr_cnt)

    # 备份原始 data.win -> data.win.bak（仅首次）
    if not bak_path.is_file():
        shutil.copy2(data_win, bak_path)
        print(f"已自动备份原版文件：{bak_path.name}")

    tmp_out = game_dir / "data.win.tmp"
    tmp_out.write_bytes(out)
    os.replace(tmp_out, data_win)

    print(
        f"\n[汉化完成] 耗时 {time.time() - t0:.1f}s！"
        f"已修补 {len(resolved_patches)} 处文本（{len(new_strings)} 条译文），"
        f"生成 {len(built_fonts)} 套中文字库（每套 {94 + len(extra_chars)} 字形）。"
    )
    print(f"输出文件：{data_win} ({len(out) / 1024 / 1024:.2f} MB)")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Skelly Selest (骷髅圣徒) 简体中文汉化补丁工具")
    parser.add_argument("game_dir", nargs="?", help="游戏安装目录或 data.win 路径（留空则自动查找 Steam 目录）")
    parser.add_argument("--game-dir", "-d", dest="game_dir_opt", help="游戏安装目录或 data.win 路径（可选命名参数）")
    parser.add_argument("--font", "-f", help="自定义中文字体文件路径（TTF/OTF/TTC）")
    parser.add_argument("--translations", "-t", default=str(Path(__file__).resolve().parent / "translations.json"), help="翻译数据文件路径")
    parser.add_argument("--restore", "-r", action="store_true", help="从 data.win.bak 还原英文原版")
    parser.add_argument("--check", "-c", action="store_true", help="仅检测兼容性，不修改任何文件")
    args = parser.parse_args()

    game_dir = find_game_dir(args.game_dir_opt or args.game_dir)
    if not game_dir:
        print("[错误] 未能自动找到 Skelly Selest 安装目录。")
        print("请将本补丁放到游戏目录下运行，或使用：python apply_patch.py \"你的游戏路径\"")
        return 1

    if args.restore:
        return restore_backup(game_dir)
    return apply_patch(game_dir, args.translations, custom_font=args.font, check_only=args.check)


if __name__ == "__main__":
    sys.exit(main())
