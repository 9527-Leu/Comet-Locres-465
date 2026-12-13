# KARDS 4.6.5 本地化明文 / Localization Dump

从 KARDS **4.6.5**（彗星服客户端）的 pak 中解出全部 25 个 `.locres` 本地化表，转换为可直接阅读的 UTF-8 明文。

**199,670 条** / 13 种语言 / 12 套 DIY 卡表 / **1,940** 个官方简体卡名。

> 用途：卡组码转换工具补全卡名、查游戏内文案、跨语言对照、新版本 diff。

## 下载

| 方式 | 说明 |
|---|---|
| **浏览单个文件** | 直接点进下面目录，或 `git clone` 本仓库（111.9 MB） |
| **整包 zip** | [Releases → v1.0](https://github.com/9527-Leu/KARDS-Locres-465/releases/tag/v1.0) · `KARDS-4.6.5-locres-plaintext.zip`（38.5 MB） |

整包校验（见 [SHA256SUMS.txt](SHA256SUMS.txt)）：

```
9fd2c2ad56da5e10d81b15fb24a627050c2162a6b748ef2efcada36b8d6f2410
```

---

## 目录

| 路径 | 内容 | 条数 |
|---|---|---|
| `01-简体全量/zh-Hans.txt` `.json` | **游戏内实际显示的简体** ★ | 15,275 |
| `01-简体全量/zh-CN.txt` `.json` | 另一套简体（少量用语不同） | 15,274 |
| `01-简体全量/zh-Hant.txt` `.json` | 繁体 | 14,794 |
| `01-简体全量/diy-zh-Hans.txt` `.json` | DIY 卡表简体 | 531 |
| `02-卡名与对照/card_titles_zh_hans.txt` | **纯卡名 1,940 条**（`key<TAB>中文名`）★ | 1,940 |
| `02-卡名与对照/card_strings_zh_en.tsv` | 全部 `card_*` 条目中英对照 | 8,065 |
| `02-卡名与对照/说明.txt` | 技术说明 / 格式备忘 | — |
| `03-其他语言与DIY/` | 12 语言 + 12 套 DIY 表，共 42 个文件 | — |
| `04-合并总表/all_strings.tsv` | 全语言合并总表，Excel 可直接开 | 199,670 |
| `05-工具/locres2text.py` | 纯标准库解析器 | — |
| `05-工具/run.bat` | 拖文件夹即转（需 Python 3.8+） | — |

`.txt` 每行 `key<TAB>值`，UTF-8 无 BOM。
`.json` 结构：

```json
{
  "file": "g1656.locres",
  "lang": "zh-Hans",
  "count": 15275,
  "namespaces": ["...", "..."],
  "strings": { "<namespace>": { "<key>": "<value>" } },
  "values": ["..."]
}
```

---

## 验收

用已知的 1,940 个官方简体卡名逐条比对本次导出结果：

```
对照 1940 条 -> 一致 1940，不一致 0，缺失 0
```

这个全量对照是唯一可靠的验收手段。历史上曾因记录结构记错一位（`[12B 头][key]` 而非 `[key][hash][index][srcHash]`），导致整表错位一条——卡名依然是**合法卡名**，只是全部串到了隔壁（"第 16 步兵旅" 被读成 "新西兰第 14 旅"），肉眼极难发现。

---

## 为什么 4.5.6 能直接读、4.6.5 不能

差别**不在 locres，在 pak 容器**：

- **4.5.6**：`kards-Windows.pak`，原厂标准 UE4 pak。FModel / UnrealPak 直接列目录提取，`.locres` 随手可拿。
- **4.6.5**：`comet-Windows.pak`（8 GB）+ `zz_Comet5233_PC_Merged_172_P.pak`（317 MB），彗星服重打包。自定义 48 字节条目头 + 块表 + 按块 zlib，偏移相对条目起点。标准工具直接过不去，`.locres` 根本掏不出来。

而 locres 内容本身两版**完全一致**：4.5.6 的 `l0.locres` 与 4.6.5 的 `g1633.locres` 字节完全相同（120,627 B）。

### pak 条目结构（4.6.5 重打包）

```
[48B: i64 off | i64 size | i64 usize | u32 method | 20B hash]
[u32 块数][块表 16B × n][u8 加密标志 + u32 块大小][zlib 块 ...]

hlen = 48 + 4 + 16n + 5
步进 = pos + hlen + size
块偏移相对条目起点计算，method = 1 即 zlib，必须按块解
```

### locres 结构（两版相同，标准 UE 工具会读错）

```
u32  magic = 0x7574140E
12B  固定前缀
u8   版本 = 3
i64  stringTableOffset
u32  记录总数
u32  namespace 段数

记录区 = 每段 [u32 条数][u32 段 hash][FString 段名]
         段内每项 [FString key][u32 keyHash][u32 index][u32 srcHash]   ← key 在前
         记录区尾部 8B trailer

值表 = [u32 值数] + 每项 [FString 值][u32 flag]
```

段 0 是 GUID namespace（5,353 条），夹有长度异常条目，按段硬解会崩。`locres2text.py` 改用模式扫描：找到 FString 后检查紧跟 12 字节的 `index` 是否小于值总数，命中就跳过 12 字节，绕开段边界。

---

## 语言编号

| 编号 | 语言 | 编号 | 语言 |
|---|---|---|---|
| g1633–g1644 | DIY 表（12 种） | g1651 | ko |
| g1645 | de | g1652 | pl |
| g1646 | en | g1653 | pt-BR |
| g1647 | es | g1654 | ru |
| g1648 | fr | g1655 | zh-CN |
| g1649 | it | g1656 | **zh-Hans** ★ |
| g1650 | ja | g1657 | zh-Hant |

游戏内显示用 **zh-Hans（g1656）**，不是 zh-CN。

---

## 用法

**查某张卡中文名** — 在 `02-卡名与对照/card_titles_zh_hans.txt` 搜英文资产名：

```
card_unit_16th_infantry_brigade_title    第 16 步兵旅
card_unit_14th_brigade_nz_title          新西兰第 14 旅
```

**查任意游戏文本** — `01-简体全量/zh-Hans.txt` 搜 key 或中文；跨语言对照用 `04-合并总表/all_strings.tsv`。

**新版本 pak 重新导出** — 把 `.locres` 放进一个文件夹，拖到 `05-工具/run.bat` 上：

```bash
python locres2text.py -i <含 .locres 的目录> -o locres_text
```

纯标准库，无第三方依赖，25 个文件约 4 秒。

---

## 免责声明

文本版权归 **1939 Games** 所有。本仓库仅为个人研究、本地化分析与工具开发用途，不含游戏本体、可执行文件或任何规避授权的代码。请支持正版。

## License

代码部分（`locres2text.py`、`run.bat`）采用 [MIT](LICENSE)。导出的文本内容版权归原作者所有。
