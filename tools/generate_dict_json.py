# -*- coding: utf-8 -*-
r"""
从 D:\0音韻處理\Dangwind.dict.yaml 导出浏览器扩展专用的:
1. pinyin_dict.json: {"字": ["首选音", "低频音~", ...]}（末尾带 ~ 表示原词典权重为 4% 或无数字主权重）
2. zh_conv.json: {"s2t": {...}, "t2s": {...}} OpenCC 单字简繁映射表
"""

import json
import os
import re
from collections import defaultdict
from opencc import OpenCC
from fontTools.ttLib import TTFont

DICT_YAML_PATH = r"D:\0音韻處理\Dangwind.dict.yaml"
BASE_FONT_PATH = r"D:\0音韻處理\xhei square.ttf"

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(REPO_ROOT, "extension")
OUT_DICT_JSON = os.path.join(OUT_DIR, "pinyin_dict.json")
OUT_CONV_JSON = os.path.join(OUT_DIR, "zh_conv.json")

SCHEMA_XFORMS = [
    (re.compile(r"a(x|(m)p|(n)t)"), lambda m: "á" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"aqk"), "áŋ"),
    (re.compile(r"ao"), "áu"),
    (re.compile(r"a(h|(m)b|(n)d)"), lambda m: "à" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"aqg"), "àŋ"),
    (re.compile(r"ay"), "ày"),
    (re.compile(r"aw"), "àu"),
    (re.compile(r"e(x|(m)p|(n)t)"), lambda m: "é" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"eqk"), "éŋ"),
    (re.compile(r"ej"), "éi"),
    (re.compile(r"eo"), "éu"),
    (re.compile(r"e(h|(m)b|(n)d)"), lambda m: "è" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"eqg"), "èŋ"),
    (re.compile(r"eey"), "eèy"),
    (re.compile(r"([ivyw])ey"), r"\1èy"),
    (re.compile(r"([^ivyw])ey"), r"\1èi"),
    (re.compile(r"ew"), "èu"),
    (re.compile(r"i((m)p|(n)t)"), lambda m: "í" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"iqk"), "íŋ"),
    (re.compile(r"ix"), "í"),
    (re.compile(r"ij"), "íl"),
    (re.compile(r"i((m)b|(n)d)"), lambda m: "ì" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"iqg"), "ìŋ"),
    (re.compile(r"ih"), "ì"),
    (re.compile(r"iy"), "ìl"),
    (re.compile(r"o(x|(m)p|(n)t)"), lambda m: "ó" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"oqk"), "óŋ"),
    (re.compile(r"oj"), "ói"),
    (re.compile(r"o(h|(m)b|(n)d)"), lambda m: "ò" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"oqg"), "òŋ"),
    (re.compile(r"([iv])oy"), r"\1òy"),
    (re.compile(r"oy"), "òi"),
    (re.compile(r"u((m)p|(n)t)"), lambda m: "ú" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"uqk"), "úŋ"),
    (re.compile(r"uj"), "úi"),
    (re.compile(r"ux"), "ú"),
    (re.compile(r"u((m)b|(n)d)"), lambda m: "ù" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"uqg"), "ùŋ"),
    (re.compile(r"uy"), "ùi"),
    (re.compile(r"uh"), "ù"),
    (re.compile(r"v((m)p|(n)t)"), lambda m: "ǘ" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"vqk"), "ǘŋ"),
    (re.compile(r"vj"), "ǘi"),
    (re.compile(r"vx"), "ǘ"),
    (re.compile(r"v((m)b|(n)d)"), lambda m: "ǜ" + (m.group(2) or "") + (m.group(3) or "")),
    (re.compile(r"vqg"), "ǜŋ"),
    (re.compile(r"vy"), "ǜi"),
    (re.compile(r"vh"), "ǜ"),
    (re.compile(r"v"), "ü"),
    (re.compile(r"q"), "ŋ"),
    (re.compile(r"ph"), "ꝑ"),
    (re.compile(r"kh"), "x"),
    (re.compile(r"th"), "ŧ"),
    (re.compile(r"ch"), "ç"),
]


def to_display_pinyin(raw_code):
    s = raw_code.replace("'", "").replace("‘", "").replace("’", "")
    for pat, repl in SCHEMA_XFORMS:
        s = pat.sub(repl, s)
    return s


def parse_weight(w_str):
    w_str = w_str.strip()
    if not w_str:
        return (0, 0.0)
    if w_str.endswith("%"):
        try:
            return (1, float(w_str[:-1]))
        except ValueError:
            return (0, 0.0)
    try:
        return (2, float(w_str))
    except ValueError:
        return (0, 0.0)

# 这些简体字在原词典中直接存在（多为古异体/生僻义），插件中改用其对应繁体转换后的拼音
FORCE_S2T_SIMP_CHARS = set(
    "体洁秸厂广达圣几机虮虫吁庄坏极叶卤听医忧邮肮担柜据隶岭胜仇苹开洒适种唇敌赶袜烟样猎腊蜡蝎羡筑吨丑并台"
)
EXTRA_S2T_CANDIDATES = {
    "秸": ["稭"],
    "仇": ["讎"],
}


def extract_opencc_map(mode, all_chars):
    cc = OpenCC(mode)
    mapping = {}
    for ch in all_chars:
        conv = cc.convert(ch)
        if conv and conv != ch:
            mapping[ch] = conv
    return mapping


VARIANT_OA_RE = re.compile(r"(?:i|v|w)(o|a)(?:n|nt|nd|t|m|mp|mb|p|y)$")


def detect_oa_tag(raw_code):
    clean = raw_code.replace("'", "").replace("‘", "").replace("’", "")
    m = VARIANT_OA_RE.search(clean)
    return m.group(1) if m else ""


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    font = TTFont(BASE_FONT_PATH)
    font_cmap = font.getBestCmap()

    raw_map = defaultdict(list)
    in_body = False
    with open(DICT_YAML_PATH, "r", encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s == "...":
                in_body = True
                continue
            if not in_body or not s or s.startswith("#"):
                continue
            parts = line.rstrip("\r\n").split("\t")
            if len(parts) < 2:
                continue
            ch = parts[0].strip()
            code = parts[1].strip()
            weight = parts[2].strip() if len(parts) >= 3 else ""
            if len(ch) != 1 or " " in code:
                continue
            py = to_display_pinyin(code)
            w_tuple = parse_weight(weight)
            is_low_freq = (weight == "4%" or w_tuple[0] <= 1)
            oa_tag = detect_oa_tag(code)
            raw_map[ch].append((w_tuple, py, is_low_freq, oa_tag))

    # 过滤指定简体字原有的直接词条，改由繁体映射生成简体拼音
    orig_removed = {}
    for ch in FORCE_S2T_SIMP_CHARS:
        if ch in raw_map:
            orig_removed[ch] = raw_map.pop(ch)

    # 利用 OpenCC s2t 补充词典未收录（及上述强制重映射）的简体字
    cc_s2t = OpenCC("s2t")
    st_dict = {}
    for step in getattr(cc_s2t, "_dict_chain", []):
        if hasattr(step, "_dict"):
            for k, v in step._dict.items():
                if len(k) == 1:
                    st_dict[k] = v

    target_chars = {chr(cp) for cp in font_cmap} | FORCE_S2T_SIMP_CHARS
    for ch in target_chars:
        if ch in raw_map:
            continue
        trad_candidates = []
        if ch in EXTRA_S2T_CANDIDATES:
            trad_candidates.extend(EXTRA_S2T_CANDIDATES[ch])
        if ch in st_dict:
            val = st_dict[ch]
            if isinstance(val, (list, tuple, set)):
                trad_candidates.extend(val)
            elif isinstance(val, str):
                trad_candidates.extend(val.split())
        else:
            conv = cc_s2t.convert(ch)
            if conv != ch:
                trad_candidates.append(conv)

        merged_items = []
        for t_ch in trad_candidates:
            if t_ch in raw_map:
                merged_items.extend(raw_map[t_ch])
        if merged_items:
            raw_map[ch].extend(merged_items)
        elif ch in orig_removed:
            raw_map[ch].extend(orig_removed[ch])

    char_pinyins = {}
    for ch, items in raw_map.items():
        items.sort(key=lambda x: x[0], reverse=True)
        seen = {}
        dedup = []
        for w_tuple, py, is_low, oa_tag in items:
            if py not in seen:
                seen[py] = [is_low, oa_tag]
                dedup.append(py)
            else:
                if not is_low:
                    seen[py][0] = False
                if not seen[py][1] and oa_tag:
                    seen[py][1] = oa_tag
        formatted = []
        for py in dedup:
            low, oa = seen[py]
            s = py
            if oa:
                s += f"@{oa}"
            if low:
                s += "~"
            formatted.append(s)
        char_pinyins[ch] = formatted

    with open(OUT_DICT_JSON, "w", encoding="utf-8") as f:
        json.dump(char_pinyins, f, ensure_ascii=False, separators=(",", ":"))

    all_chars = set(char_pinyins.keys()) | {chr(cp) for cp in font_cmap}
    conv_data = {
        "s2t": extract_opencc_map("s2t", all_chars),
        "t2s": extract_opencc_map("t2s", all_chars),
    }
    with open(OUT_CONV_JSON, "w", encoding="utf-8") as f:
        json.dump(conv_data, f, ensure_ascii=False, separators=(",", ":"))

    print(f"Generated {OUT_DICT_JSON}: {len(char_pinyins)} chars, {os.path.getsize(OUT_DICT_JSON)/1024:.1f} KB")
    print(f"Generated {OUT_CONV_JSON}: s2t={len(conv_data['s2t'])}, t2s={len(conv_data['t2s'])}, {os.path.getsize(OUT_CONV_JSON)/1024:.1f} KB")


if __name__ == "__main__":
    main()
