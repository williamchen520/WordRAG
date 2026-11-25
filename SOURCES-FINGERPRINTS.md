# 全部九个源的下载回执（2026-11-25）

执行机：本机（Windows），落盘目录 `F:\WordNet\data\sources\`
执行依据：`REBUILD-DOWNLOAD.md` §1（五个主源）+ §2（另外四个源）。
文件名未改，压缩包未解压，`wheels/` 子目录按文档 §6 的位置。

**九个文件合计 3,969,430,990 B ≈ 3.70 GB**（文档预估 4.03 GB，差异原因见 §6）。

---

# 一、五个主源

## 1 字节数对账

| # | 文件 | 文档期望字节 | 实测字节 | 结果 |
| --- | --- | ---: | ---: | --- |
| 1 | kaikki.org-dictionary-English.jsonl | 3,431,211,190 | 3,431,211,190 | ✅ 完全一致 |
| 2 | ecdict.csv | 66,009,548 | 66,009,548 | ✅ 完全一致 |
| 3 | english-wordnet-2025.zip | 9,618,697 | 9,618,697 | ✅ 完全一致 |
| 4 | SentiWordNet_3.0.0.txt | 13,590,743 | 13,590,743 | ✅ 完全一致 |
| 5 | cmudict.dict | 3,618,488 | 3,618,488 | ✅ 完全一致 |

## 2 kaikki 版本锚点核对（关键）

本机实测响应头与文档记录**逐项一致**，拿到的就是文档实测的那一版构建：

| 项 | 文档记录 | 本机实测 |
| --- | --- | --- |
| Content-Length | 3,431,211,190 | 3,431,211,190 |
| Last-Modified | Fri, 30 Oct 2026 23:08:49 GMT | Fri, 30 Oct 2026 23:08:49 GMT |
| ETag | `6ae52381-cc8420b6` | `"6ae52381-cc8420b6"` |

kaikki 是 8 段并行分段下载（单流仅 0.77 MB/s），拼接后字节数与锚点完全一致。

## 3 内容完整性校验（不只是字节数）

| 检查 | 结果 |
| --- | --- |
| kaikki 行数 | **1,499,161 行**（全部以 `\n` 结尾，末字节 0x0A） |
| kaikki 全量 JSON 解析 | **1,499,161 行全部合法，0 行失败**（72 s） |
| 8 个分段拼接口两侧各取 3 行做 JSON 校验 | 42 行全部合法，排除分段错位 |
| english-wordnet-2025.zip | ZIP 可读，13 个条目（`oewn2025/data.noun` 等） |
| ecdict.csv | 表头 13 列，符合预期 |
| SentiWordNet_3.0.0.txt | 首行 `# SentiWordNet v3.0.0 (1 June 2010)` |
| cmudict.dict | 首行 `'bout B AW1 T`（ARPA 音素格式正常） |

---

# 二、另外四个源（搭配库与词频库）

## 4 字节数对账

| # | 文件 | 文档期望字节 | 实测字节 | 结果 |
| --- | --- | ---: | ---: | --- |
| 6 | OANC-1.0.1-UTF8.zip | 334,161,342 | 334,161,342 | ✅ 完全一致 |
| 7 | MASC-3.0.0.zip | 36,358,521 | 36,358,521 | ✅ 完全一致 |
| 8 | unimorph-eng.tsv | 18,022,905 | 18,022,905 | ✅ 完全一致 |
| 9 | wheels/wordfreq-3.1.1-py3-none-any.whl | 113,681,111 | **56,834,549** | ⚠️ 见 §7，文档数字是「wheel + sdist」之和 |

## 5 官方哈希校验（文档 §3 的那两个）

官方 `SHA256SUMS` 已一并下载（59 行，与文档记录一致）：
`https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/SHA256SUMS`

| 文件 | 官方 SHA-256 | 实测 SHA-256 | 结果 |
| --- | --- | --- | --- |
| OANC-1.0.1-UTF8.zip | `1a5c37b0…04d24f` | `1a5c37b0227c176d2c5a00f23721e70e7489782e31ba14e58e47f56eff04d24f` | ✅ **字节级通过官方校验** |
| MASC-3.0.0.zip | `0b300d96…228493` | `0b300d96016233c7c79b43559b477a6bb0ed16bb416d5c517eccb108a6228493` | ✅ **字节级通过官方校验** |

OANC 走 `https://www.anc.org/OANC/OANC-1.0.1-UTF8.zip` 跳转到 GitHub release `datasets-2026-09-25`，跳转链路正常，
拿到的确实是官方发布件，不是镜像改写版。

## 6 内容校验

| 检查 | 结果 |
| --- | --- |
| OANC-1.0.1-UTF8.zip | ZIP 可读，**62,149 个条目** |
| MASC-3.0.0.zip | ZIP 可读，**4,525 个条目** |
| unimorph-eng.tsv | **652,477 行**，三列 TSV（lemma / form / 形态特征），首行 `microtome → microtomes → N;PL` |
| wordfreq wheel | ZIP 可读，80 个条目，含 `wordfreq/data/*.msgpack.gz` 全套语种数据 |

---

# 三、指纹清单（可直接落 sources.lock.json）

```
# sha256                                                            bytes        file
ce2b80e5ad1132f14cedd2f531a606e1f0c6aeab422d50515e88db13a16a59a7  3431211190   kaikki.org-dictionary-English.jsonl
d1ecbdf9ee2b920afb6f430ca6b6bb9f559588cf0dff86e04bd255f9390843cc    66009548   ecdict.csv
73355e48f8117a24ca9ebc23ed75b35434e6cd21cc9dd3984e80aff5a5f63636     9618697   english-wordnet-2025.zip
4fc9b253a45a691f3264d6a5063861a6dfa82dc8c2f254802334650b7728762e    13590743   SentiWordNet_3.0.0.txt
81917843c7f44ce2b094ac63873c2c7a4cf802040792c455ba3ca406891c3d22     3618488   cmudict.dict
1a5c37b0227c176d2c5a00f23721e70e7489782e31ba14e58e47f56eff04d24f   334161342   OANC-1.0.1-UTF8.zip          ← 官方哈希，双向吻合
0b300d96016233c7c79b43559b477a6bb0ed16bb416d5c517eccb108a6228493    36358521   MASC-3.0.0.zip               ← 官方哈希，双向吻合
20a191cefdc7cad6fa74b00f49d6f658684f17b14541aae372e5a3d5a8c15c67    18022905   unimorph-eng.tsv
4b1c6ecffc6198be3396d5cf871c4423ca71c907c231348d352dd54d62b97473    56834549   wheels/wordfreq-3.1.1-py3-none-any.whl
```

## 下载时间

| 文件 | 完成时间（2026-11-25） |
| --- | --- |
| ecdict.csv | 08:33:13 |
| english-wordnet-2025.zip | 08:33:16 |
| SentiWordNet_3.0.0.txt | 08:33:17 |
| cmudict.dict | 08:33:18 |
| kaikki.org-dictionary-English.jsonl | 08:52:45 |
| unimorph-eng.tsv | 09:10:10 |
| MASC-3.0.0.zip | 09:10:13 |
| OANC-1.0.1-UTF8.zip | 09:10:36 |
| wheels/wordfreq-3.1.1-py3-none-any.whl | 09:10:36 |

---

# 四、与文档的三处对账差异（需要回填）

| # | 项 | 文档值 | 本次实测 | 结论 |
| --- | --- | --- | --- | --- |
| 1 | kaikki 行数 | 1,492,836 行 | **1,499,161 行** | 文档 §1 已预警对账表行数来自更早归档。本次 Content-Length / Last-Modified / ETag 三项锚点全中，文件确为同一构建，**行数应改为 1,499,161**。 |
| 2 | ECDICT 行数 | 770,611（标注"不再是保证值"） | **770,612 行（含表头）= 770,611 数据行** | 与旧记录相符；字节数与 §1 一致，§7 提到的 76,120 B 差异在本版不存在。 |
| 3 | wordfreq 3.1.1 字节数 | 113,681,111 | **56,834,549**（wheel 本体） | 113,681,111 = wheel 56,834,549 + sdist 56,846,562（PyPI 官方元数据，两者相加**分毫不差**）。文档 §2 的命令是 `--only-binary=:all:`，只会拿到 wheel，**数字应改为 56,834,549**；合计 GB 数也应由 4.03 GB 修正为 3.70 GB。 |

附带实测：SentiWordNet 117,686 行、CMUdict 135,166 行、UniMorph 652,477 行、OANC ZIP 62,149 条目、MASC ZIP 4,525 条目（文档均未记录，可一并回填）。

---

# 五、还差什么

九个文件已全部到位。仍未解决的是 `REBUILD-DOWNLOAD.md` §7 已经点明的三个结构性缺口，与下载无关：

| 缺口 | 影响 |
| --- | --- |
| `morphelex` 来源无记录 | 主库那条支链仍无法逐字节重建 |
| WordNet relations 走 nltk 语料而非 HTTP | 需额外记录 `nltk_data` 版本 |
| `SentiWordNet_3.0.0.txt` 引自 `aesuli/SentiWordNet` 仓库 `master` | 无官方校验值，只能靠本回执的 sha256 钉版本 |

下一步可以跑文档 §6 的两条命令（需先有 `tools/fetch_sources.py`，当前工作区里还没有这个脚本）：

```bash
python tools/fetch_sources.py --lock --all      # 只算指纹，不下载
python tools/fetch_sources.py --check           # 以后随时校验是否被换过
```

文件名、字节数、sha256 都已在上表，`architecture/sources.lock.json` 可以直接手写落地。
