# -*- coding: utf-8 -*-
"""
KARDS 4.6.5 locres -> 明文转换器  (9527-L)

彗星服 4.6.5 的 pak 是重打包的，里面的 locres 用了一套魔改格式，
标准 UE 工具（UnrealLocres / FModel / UAssetGUI）完全读不出来，会报 magic 错误或解析崩。
本脚本按实测结构扫描解析，导出 JSON / TXT / TSV 三种明文。

实测结构
--------
  [0]      u32  magic = 0x7574140E
  [4..16]  12B  固定前缀
  [16]     u8   version = 3
  [17]     i64  stringTableOffset      值表起点
  [25]     u32  条目总数
  [29]     u32  namespace 段数
  [33..]       记录区，条目按下面顺序平铺：
                  u32 段条数 | u32 段hash | FString 段名
                  × 若干条：FString key | u32 keyHash | u32 index | u32 srcHash
  [off-8]      记录区尾部 8B
  [off]        值表：u32 值数 | (FString 值 | u32 flag) × 值数

  FString: i32 len（含结尾 \\0）。len<0 -> UTF-16LE，占 -len*2 字节；len>0 -> UTF-8，占 len 字节。

  关键点：key 在前、3 个 u32 在后，index 是中间那个。很多旧脚本把 3 个 u32 当成头、
  key 当成尾，结果整表错位一条（"第 16 步兵旅"被认成"新西兰第 14 旅"）。
  本脚本用"FString + 后随 12B 且 index < 值数"的模式扫描，不依赖段边界，绕开段 0
  那条 GUID 命名空间里的脏数据。

用法
----
  python locres2text.py                      # 默认读 ./locres 或 ./zz_locres
  python locres2text.py -i zz_locres -o out
  python locres2text.py -i g1656.locres
"""
import argparse
import json
import os
import struct
import sys

MAGIC = 0x7574140E

LANG_MAP = {
    # DIY 卡名表（12 种，缺 zh-CN）
    1633: "diy-en", 1634: "diy-de", 1635: "diy-es", 1636: "diy-fr",
    1637: "diy-it", 1638: "diy-ja", 1639: "diy-ko", 1640: "diy-pl",
    1641: "diy-pt-BR", 1642: "diy-ru", 1643: "diy-zh-Hans", 1644: "diy-zh-Hant",
    # 主本地化表（13 种）
    1645: "de", 1646: "en", 1647: "es", 1648: "fr", 1649: "it",
    1650: "ja", 1651: "ko", 1652: "pl", 1653: "pt-BR", 1654: "ru",
    1655: "zh-CN", 1656: "zh-Hans", 1657: "zh-Hant",
}


def read_fstring(buf, pos):
    n, = struct.unpack_from("<i", buf, pos)
    pos += 4
    if n == 0:
        return "", pos
    if n < 0:
        s = buf[pos:pos + (-n) * 2].decode("utf-16-le", "replace")
        pos += (-n) * 2
        if s.endswith("\x00"):
            s = s[:-1]
    else:
        s = buf[pos:pos + n].decode("utf-8", "replace")
        pos += n
        if s.endswith("\x00"):
            s = s[:-1]
    return s, pos


def parse_values(buf, offset):
    """读值表，返回 (值列表, 结束位置)。"""
    count, = struct.unpack_from("<I", buf, offset)
    pos = offset + 4
    vals = []
    for _ in range(count):
        s, pos = read_fstring(buf, pos)
        _flag, = struct.unpack_from("<I", buf, pos)
        pos += 4
        vals.append(s)
    return vals, pos


def parse_entries(buf, start, limit, val_count):
    """
    扫描记录区：找 [FString key][u32 hash][u32 index][u32 srcHash] 三元组。
    命中后直接跳过 12 字节，避免从字符串中间重复匹配。
    """
    entries = []      # (key, index)
    seg_names = []    # 段名（尽力恢复）
    p = start
    while p <= limit - 12:
        n, = struct.unpack_from("<i", buf, p)
        if 2 <= n <= 400 and p + 4 + n <= limit:
            body = buf[p + 4:p + 4 + n - 1]
            if len(body) == n - 1 and buf[p + 4 + n - 1] == 0 and body:
                key = None
                if any(c >= 128 for c in body):
                    try:
                        key = body.decode("utf-8")
                    except UnicodeDecodeError:
                        key = None
                else:
                    key = body.decode("ascii", "replace")
                if key and "\x00" not in key:
                    q = p + 4 + n
                    if q + 12 <= limit:
                        _h, idx, _sh = struct.unpack_from("<III", buf, q)
                        if idx < val_count:
                            entries.append((key, idx))
                            p = q + 12
                            continue
                    # 段名候选：后面紧跟 [u32 条数][u32 hash] 8B
                    if q + 8 <= limit:
                        cnt, _h2 = struct.unpack_from("<II", buf, q)
                        nxt, = struct.unpack_from("<i", buf, q + 8) if q + 12 <= limit else (0,)
                        if 1 <= cnt <= 20000 and 2 <= nxt <= 400:
                            seg_names.append(key)
        p += 1
    return entries, seg_names


def parse_locres(path):
    with open(path, "rb") as f:
        buf = f.read()

    magic, = struct.unpack_from("<I", buf, 0)
    if magic != MAGIC:
        raise ValueError("不是彗星重打包的 locres（magic=%#x）" % magic)
    version = buf[16]
    table_off, = struct.unpack_from("<q", buf, 17)
    declared, = struct.unpack_from("<I", buf, 25)
    ns_count, = struct.unpack_from("<I", buf, 29)

    limit = table_off - 8
    vals, v_end = parse_values(buf, table_off)

    # 记录区起点在 41~42 之间浮动，两种都扫一遍取命中多的
    best = ([], [], 0)
    for start in (41, 42, 33, 37, 45):
        ents, segs = parse_entries(buf, start, limit, len(vals))
        if len(ents) > len(best[0]):
            best = (ents, segs, start)
    entries, seg_names, start = best

    strings = {}
    for key, idx in entries:
        val = vals[idx]
        if key in strings and strings[key] != val:
            strings["%s#%d" % (key, idx)] = val
        else:
            strings[key] = val

    return {
        "file": os.path.basename(path),
        "version": version,
        "seg_start": start,
        "declared_count": declared,
        "value_count": len(vals),
        "namespaces": seg_names,
        "value_table_end_ok": v_end == len(buf),
        "strings": strings,
    }


def detect_lang(path, strings):
    digits = "".join(c for c in os.path.basename(path) if c.isdigit())
    tag = LANG_MAP.get(int(digits), digits) if digits else "unknown"
    if tag.startswith("diy-"):
        return tag

    vals = [v for v in strings.values() if v]
    s = "".join(vals)
    han = sum(1 for c in s if 0x4e00 <= ord(c) <= 0x9fff)
    kana = sum(1 for c in s if 0x3040 <= ord(c) <= 0x30ff)
    hang = sum(1 for c in s if 0xac00 <= ord(c) <= 0xd7af)
    cyr = sum(1 for c in s if 0x0400 <= ord(c) <= 0x04ff)

    if hang > 1000:
        return "ko"
    if kana > 1000:
        return "ja"
    if cyr > 1000:
        return "ru"
    if han > 1000:
        trad = sum(s.count(c) for c in "對敵總點擊術彈國這們個為與機車體發開關戰")
        simp = sum(s.count(c) for c in "对敌总点击术弹国这们个为与机车体发开关战")
        if trad > simp:
            return "zh-Hant"
        return "zh-CN" if tag == "zh-CN" else "zh-Hans"
    return tag


def sanitize(name):
    return name.replace("?", "_").replace(":", "_").replace("*", "_")


def main():
    ap = argparse.ArgumentParser(description="KARDS 魔改 locres -> 明文")
    ap.add_argument("-i", "--input", nargs="*", default=None, help="文件或目录")
    ap.add_argument("-o", "--output", default="locres_text", help="输出目录")
    ap.add_argument("--tsv-only", action="store_true", help="只输出合并 TSV")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    inputs = args.input
    if not inputs:
        for cand in ("locres", "zz_locres"):
            if os.path.isdir(cand):
                inputs = [cand]
                break
    if not inputs:
        print("找不到 locres 目录，用 -i 指定")
        return 1

    files = []
    for item in inputs:
        if os.path.isdir(item):
            files += [os.path.join(item, n) for n in sorted(os.listdir(item))
                      if n.lower().endswith(".locres")]
        elif os.path.isfile(item):
            files.append(item)
    if not files:
        print("没有 .locres 文件")
        return 1

    os.makedirs(args.output, exist_ok=True)
    flat = []

    for path in files:
        try:
            res = parse_locres(path)
        except Exception as e:
            print("[FAIL] %-14s %s" % (os.path.basename(path), e))
            continue

        lang = sanitize(detect_lang(path, res["strings"]))
        strings = res["strings"]

        if not args.tsv_only:
            with open(os.path.join(args.output, "%s.json" % lang), "w", encoding="utf-8") as f:
                json.dump({
                    "source": res["file"],
                    "lang": lang,
                    "version": res["version"],
                    "entry_count": len(strings),
                    "declared_count": res["declared_count"],
                    "value_count": res["value_count"],
                    "strings": strings,
                }, f, ensure_ascii=False, indent=1)

            with open(os.path.join(args.output, "%s.txt" % lang), "w", encoding="utf-8") as f:
                for k, v in strings.items():
                    f.write("%s\t%s\n" % (k, v.replace("\n", "\\n")))

        for k, v in strings.items():
            flat.append((lang, k, v))

        if not args.quiet:
            print("[OK] %-14s -> %-10s 条目 %6d 值 %6d 起 %d%s"
                  % (res["file"], lang, len(strings), res["value_count"],
                     res["seg_start"], "" if res["value_table_end_ok"] else "  [值表尾未对齐]"))

    with open(os.path.join(args.output, "all_strings.tsv"), "w",
              encoding="utf-8-sig", newline="") as f:
        f.write("lang\tkey\tvalue\n")
        for lang, k, v in flat:
            f.write("%s\t%s\t%s\n" % (lang, k,
                                      v.replace("\t", " ").replace("\r", "").replace("\n", "\\n")))

    print("\n合计 %d 条 -> %s" % (len(flat), os.path.abspath(args.output)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
