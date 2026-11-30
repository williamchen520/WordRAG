# 已归档的 v1 数据脚本（2026-11-30 / WO-23）

这些脚本是 **v1 历史实现**，已被 v2 取代，**不要在新流程里运行**：

- `build_unified_index.py`：v1 索引构建器；两个历史 P0 未修（占位符入索引、relation_types 重复计数）。
- `build_vocabulary_db.py`：v1 主库构建器；存在悬空 word_id 与三处静默异常。
- `integrate_etymology_db.py`：依赖生产者从未写入的 `has_etymology` 键，复跑输出恒为 0。
- `extract_wiktionary_english.py`：iterparse 只 clear page、不 clear root，大 dump 内存线性泄漏。

当前入口：

- 索引：`data_processing/build_unified_index_v2.py`
- 主库：`data_processing/build_unified_db.py`
- OEWN / 词源 / 其它源：见 `docs/REBUILD-DOWNLOAD.md`

归档依据：`WORK-ORDER-2026-11-30.md` WO-23（Q6 选 A）。
