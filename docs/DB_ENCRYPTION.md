# 词库加密（V11.83）

> 一句话：交付给用户的词库做成 SQLCipher 密文，密钥不进仓库；
> **代价是先量过的** —— 索引查询无损失，全表扫描 2～3×，构建期多 145 秒。

## 0. 为什么做

代码全在这个仓库里，词库（主库 4.53 GB + 八个小库）是唯一不公开的资产。
不加密时，任何人拿到安装包 `innoextract` 一下就是一份完整数据库 —— 78 个形态分类槽（25 组前缀/后缀同化规则）、
494 万条关系，全在里面。

但要把话说清楚：**这不是防破解，只是防「随手拿走」。** 密钥必须随程序走，
运行时必须明文可读（SQLCipher 在进程内解密每一页），所以有心人 dump 内存照样能拿。
加密把「拷走」变成「解一次再拷走」，真正抬高门槛的是签名（防篡改 + 信任）与协议。

## 1. 数字（`tests/measure_sqlcipher.py`，Win10 19045 / SSD）

| 问题 | 数字 | 说明 |
|---|---|---|
| 连接一次 | 明文 0.4 ms / **raw key 0.6 ms** / 口令 **240 ms** | 本工程**每请求一个连接**，所以口令模式不可用 |
| 全量加密 | 4.53 GB → **144.8 s**（21.7–29.9 MB/s） | 构建期一次；装机期不落地明文，安装时间不变 |
| 索引查询 | 精确词条 0.16 vs 0.22 ms；关系联表 1.53 vs 1.69 ms | 倍数 0.83–1.03 |
| 全表扫描 | `COUNT(*)` 418 vs 148 ms | **2.3–3×**，只在启动校验与统计里用到 |
| 前缀搜索 | 现状 `LIKE 'ru%'` 495 vs 254 ms | **这 2× 是 SQL 的锅**：见下 |
| 内容一致 | 四表行数全等（238 万 / 494 万 / 515 万 / 106 万）+ 5 词逐字节 | 加密不失真 |

### 前缀搜索：换成区间扫描就没有加密代价

```
现状：SELECT DISTINCT word FROM words WHERE word LIKE 'ru%' LIMIT 10
      计划 SCAN words USING COVERING INDEX idx_words_word    明文 254 ms / 密文 495 ms
改成：SELECT DISTINCT word FROM words WHERE word >= 'ru' AND word < 'rv' LIMIT 10
      计划 SEARCH words USING COVERING INDEX (word>? AND word<?)  明文 0.08 ms / 密文 0.09 ms
```

`LIKE 'ru%'` 理论上能走索引，但 `DISTINCT` 让它退化成**整索引扫描**（每个词平均 13 行，
一行 = 一个词条）。加密代价与「扫过多少页」成正比，所以这条被放大。
改成区间扫描后页数塌下来，**加密几乎不再有代价**。

> 本版**没有**改业务 SQL（那是独立的一次改动，要重跑搜索相关的契约）。

## 2. 结构

```
web_service/dbkey.py    密钥从哪来（环境变量 → 程序目录 → 用户目录），只报来源不报值
web_service/opendb.py   唯一连接入口：看头 16 字节决定 sqlite3 / sqlcipher3
build/windows/encrypt_data.py  构建期导出密文（ATTACH ... KEY '' + sqlcipher_export）
```

三个不显然的决定：

1. **判据是文件头，不是配置。** `b'SQLite format 3\x00'` 就是明文。配置开关一旦与
   文件不符，就会出现「同一个库在两台机器上行为不同」——最难查的一类故障。
2. **异常并成元组**（`opendb.Error`）。`sqlcipher3.dbapi2.Error` 不是 `sqlite3.Error`
   的子类，只捕一家的后果是「表不存在」这种正常降级被当成崩溃上报。
3. **只用 raw key**（`PRAGMA key = "x'<64 hex>'"`）。口令模式每次连接重跑 25.6 万次
   迭代 —— 每请求 +240 ms，而且上线后查不出来。

## 3. 打一个加密包

```bash
# 1) 生成密钥（**只做一次**；已有就不覆盖）
./venv_rag/Scripts/python.exe build/windows/encrypt_data.py --genkey
#    → build/private/dbkey.hex（已被 .gitignore 挡住）
#    ⚠️ 立刻备份。丢了它 = 打不出能读老用户词库的更新包。

# 2) 导出密文（默认九个只读库，不含 vocab_user.db / translation_tm.db）
./venv_rag/Scripts/python.exe build/windows/encrypt_data.py --out build/windows/_data_enc

# 3) 把 dbkey.hex 收进产物（PyInstaller datas → _internal\dbkey.hex）
```

用户机器上：`dbkey.hex` 在 `_internal\`；要换库/换密钥时，把新文件放到用户目录即可，
不必重装（`dbkey.py` 的三级查找）。

## 4. 排障：三行就够

`EtymologyRAG.exe --selftest` 会打：

```
db_kind       plain | encrypted
db_key        env | resource | user | missing
db_driver     4.12.0 community | none
```

- `encrypted` + `missing` → 装的是加密版但没拿到密钥（放 `dbkey.hex` 回去）
- `encrypted` + `resource` 但打不开 → 密钥与词库不配对（换过密钥 / 换过词库）
- `plain` → 装的是源码版或旧包

`/api/sysinfo` 的 `db` 段是同样的信息（`key` 里**只有** `present` / `source`）。

## 5. 守卫

- `tests/check_dbkey.py`：39 条（密钥不进仓库 / 判据 / 打开行为 / 出口收口 / 不泄密）
- `tests/_falsify_v1183.py`：10 个变异，每个都必须让守卫变红并打中预期断言
- `tests/measure_sqlcipher.py`：本文所有数字的唯一来源（`--skip-big` 只跑中库）
