# REBUILD-DOWNLOAD

# 重建 data/ 的下载清单（台式机执行）

> 用途：原 `data/`（4.2 GB）已不存在，重建只能从语料重算。
> 本文件给出**每个源的精确地址、精确字节数、可核验的哈希**，以及落盘文件名。
> 生成于 2026-11-25，全部字节数由本机 HEAD 实测，不是抄文档。

## 0 三条硬要求

1. **文件名不许改。** 建库脚本按固定名字找文件，改名等于没有。
2. **压缩包不要解压。** 构建脚本自己解，提前解开反而会把目录结构搞成两套。
3. **下完先对字节数。** 数字对不上就是换了版本，不要硬往下走——这就是旧库「说不清从哪来」的病根。

## 1 五个主源（缺任何一个都建不出主库）

| # | 源 | 地址 | 精确字节 | 许可 |
| --- | --- | --- | --- | --- |
| 1 | **kaikki 英语 Wiktionary** | `https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl` | **3,431,211,190** | CC BY-SA 3.0 |
| 2 | **ECDICT** | `https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv` | **66,009,548** | MIT |
| 3 | **OEWN 2025** | `https://github.com/globalwordnet/english-wordnet/releases/download/2025-edition/english-wordnet-2025.zip` | **9,618,697** | CC BY 4.0 |
| 4 | **SentiWordNet 3.0** | `https://raw.githubusercontent.com/aesuli/SentiWordNet/master/data/SentiWordNet_3.0.0.txt` | **13,590,743** | CC BY-SA 4.0 |
| 5 | **CMUdict** | `https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict` | **3,618,488** | BSD-style |

**kaikki 是唯一有时效压力的**：kaikki.org 只保留最新构建，没有历史档。本次实测的锚点是
`Last-Modified: Fri, 30 Oct 2026 23:08:49 GMT`、`ETag: 6ae52381-cc8420b6`、`Content-Length: 3431211190`。
**它随时可能被重新生成**，一旦重建，3.43 GB 的字节数和行数都会变，而对账表里的
`words 2,380,743 / 1,492,836 行 / 1,787,236 义项` 是按旧的某一版算的。
→ 所以这一份**优先下**，下完立刻算 sha256 回填。

## 2 另外四个源（搭配库与词频库要用）

| # | 源 | 地址 | 精确字节 | 许可 |
| --- | --- | --- | --- | --- |
| 6 | **OANC 1.0.1** | `https://www.anc.org/OANC/OANC-1.0.1-UTF8.zip`（跳转到 GitHub release `datasets-2026-09-25`） | **334,161,342** | 开放（含商用） |
| 7 | **MASC 3.0.0** | `https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/MASC-3.0.0.zip` | **36,358,521** | CC BY 3.0 US |
| 8 | **UniMorph eng** | `https://raw.githubusercontent.com/unimorph/eng/master/eng` | **18,022,905** | CC BY-SA 3.0 |
| 9 | **wordfreq 3.1.1** | `pip download --no-deps --only-binary=:all: -d wheels wordfreq==3.1.1` | **113,681,111** | Apache-2.0 / CC BY-SA |

合计约 **4.03 GB**。

## 3 两个能离线校验的哈希（官方发布，不是我算的）

`https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/SHA256SUMS`
（59 行，覆盖全部 ANC 数据集）中与本项目相关的两行：

```
1a5c37b0227c176d2c5a00f23721e70e7489782e31ba14e58e47f56eff04d24f  OANC-1.0.1-UTF8.zip
0b300d96016233c7c79b43559b477a6bb0ed16bb416d5c517eccb108a6228493  MASC-3.0.0.zip
```

只有这两个有权威哈希。其余源没有官方校验值，\*\*只能靠「字节数 + 下载当日的 sha256」\*\*钉版本。

## 4 一键下载（Windows，复制成 `get-sources.bat` 双击即可）

```bat
@echo off
setlocal
set DEST=D:\etymology-sources
if not exist "%DEST%" mkdir "%DEST%"
cd /d "%DEST%"

echo [1/5] kaikki 3.43 GB ...
curl -L -C - --retry 5 --retry-delay 3 -o kaikki.org-dictionary-English.jsonl ^
  "https://kaikki.org/dictionary/English/kaikki.org-dictionary-English.jsonl"

echo [2/5] ECDICT ...
curl -L -C - --retry 5 -o ecdict.csv ^
  "https://raw.githubusercontent.com/skywind3000/ECDICT/master/ecdict.csv"

echo [3/5] OEWN 2025 ...
curl -L -C - --retry 5 -o english-wordnet-2025.zip ^
  "https://github.com/globalwordnet/english-wordnet/releases/download/2025-edition/english-wordnet-2025.zip"

echo [4/5] SentiWordNet ...
curl -L -C - --retry 5 -o SentiWordNet_3.0.0.txt ^
  "https://raw.githubusercontent.com/aesuli/SentiWordNet/master/data/SentiWordNet_3.0.0.txt"

echo [5/5] CMUdict ...
curl -L -C - --retry 5 -o cmudict.dict ^
  "https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict"

echo --- 另外四个 ---
curl -L -C - --retry 5 -o OANC-1.0.1-UTF8.zip "https://www.anc.org/OANC/OANC-1.0.1-UTF8.zip"
curl -L -C - --retry 5 -o MASC-3.0.0.zip ^
  "https://github.com/nancyide/anc-website/releases/download/datasets-2026-09-25/MASC-3.0.0.zip"
curl -L -C - --retry 5 -o unimorph-eng.tsv "https://raw.githubusercontent.com/unimorph/eng/master/eng"
pip download --no-deps --only-binary=:all: -d wheels wordfreq==3.1.1

echo.
echo ==== 字节数对账 ====
dir /-c "%DEST%"
echo 期望：kaikki 3431211190 / ecdict 66009548 / oewn 9618697
echo       senti 13590743 / cmudict 3618488 / OANC 334161342
echo       MASC 36358521 / unimorph 18022905
pause
```

`curl -C -` 是断点续传，网断了重跑同一条命令就行。

## 5 下完要回传什么

只要三样，不用传 4 GB：

1. **每个文件的字节数**（上面 `dir /-c` 的输出截图即可）
2. **每个文件的 sha256**（下面这条命令，或者把整个文件夹拷回来由我统一算）
3. **下载时间**

```bat
certutil -hashfile kaikki.org-dictionary-English.jsonl SHA256
certutil -hashfile ecdict.csv SHA256
certutil -hashfile english-wordnet-2025.zip SHA256
certutil -hashfile SentiWordNet_3.0.0.txt SHA256
certutil -hashfile cmudict.dict SHA256
```

拿到这九个指纹之后，`architecture/sources.lock.json` 就能落地，从此**每个库都能说出自己是用哪份文件、哪一天、多少字节建出来的**。

## 6 数据最终要放哪

重建机上的路径固定为：

```
etymology-rag/data/sources/
    kaikki.org-dictionary-English.jsonl
    ecdict.csv
    english-wordnet-2025.zip
    SentiWordNet_3.0.0.txt
    cmudict.dict
    OANC-1.0.1-UTF8.zip
    MASC-3.0.0.zip
    unimorph-eng.tsv
    wheels/wordfreq-3.1.1-*.whl
```

`data/` 已被 `.gitignore` 挡住，**永不入库**；入库的只有 `architecture/sources.lock.json`。
文件放到位后跑：

```bash
python tools/fetch_sources.py --lock --all      # 只算指纹，不下载
python tools/fetch_sources.py --check           # 以后随时校验是否被换过
```

## 7 已知缺口（先说清，免得下完对不上时互相猜）

| 缺口 | 影响 |
| --- | --- |
| `morphelex` 来源无记录（`convert_morphelex_to_jsonl.py` 连 `--input` 参数都没有） | 主库那条支链无法逐字节重建，只能重建出「无 morphelex 部分」的版本 |
| `WordNet relations` 走 nltk 语料而非 HTTP | 版本由 nltk 数据包决定，需在下游记 `nltk_data` 版本 |
| ECDICT 实测 66,009,548 B，文档记 65,933,428 B（差 76,120 B） | `master` 已变动；行数 770,611 不再是保证值，需重新对账 |
| kaikki 无历史档 | 上面的字节数只能管到它下次重新生成，所以**优先下、立刻算哈希** |
