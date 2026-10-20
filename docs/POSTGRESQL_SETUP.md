# 词汇大网络数据库 v1.1（多数据库后端）

支持 SQLite 和 PostgreSQL 两种数据库后端，从 JSON 数据直接构建。

---

## 文件说明

| 文件 | 功能 |
|---|---|
| `build_vocabulary_db_multi.py` | 数据库构建器（支持 SQLite + PostgreSQL） |
| `vocabulary_db_query_multi.py` | 查询接口（支持 SQLite + PostgreSQL） |
| `POSTGRESQL_SETUP.md` | PostgreSQL 安装和配置说明（本文件） |

---

## 方式一：Docker 安装 PostgreSQL（推荐，最简单）

### 1. 安装 Docker

如果还没安装 Docker：

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install docker.io docker-compose
sudo systemctl start docker
sudo systemctl enable docker

# 把当前用户加入 docker 组（避免每次 sudo）
sudo usermod -aG docker $USER
# 重新登录或执行以下命令生效
newgrp docker
```

### 2. 启动 PostgreSQL 容器

```bash
docker run -d \
  --name postgres-vocabulary \
  -e POSTGRES_PASSWORD=your_password \
  -e POSTGRES_DB=vocabulary \
  -p 5432:5432 \
  -v postgres_data:/var/lib/postgresql/data \
  postgres:15
```

参数说明：
- `POSTGRES_PASSWORD`：设置 postgres 用户的密码（改成你自己的密码）
- `POSTGRES_DB`：自动创建的数据库名
- `-p 5432:5432`：映射端口
- `-v postgres_data`：数据持久化（容器删除后数据不丢失）

### 3. 验证容器运行

```bash
docker ps
# 应该能看到 postgres-vocabulary 容器正在运行
```

### 4. 停止/启动/删除容器

```bash
# 停止
docker stop postgres-vocabulary

# 启动
docker start postgres-vocabulary

# 删除（数据还在 volume 里）
docker rm postgres-vocabulary

# 完全删除（包括数据）
docker rm -v postgres-vocabulary
```

---

## 方式二：直接安装 PostgreSQL（Ubuntu/Debian）

### 1. 安装 PostgreSQL

```bash
sudo apt update
sudo apt install postgresql postgresql-contrib
```

### 2. 启动服务

```bash
sudo systemctl start postgresql
sudo systemctl enable postgresql
```

### 3. 设置 postgres 用户密码

```bash
sudo -u postgres psql

# 在 psql 里执行：
ALTER USER postgres PASSWORD 'your_password';
\q
```

### 4. 创建数据库

```bash
sudo -u postgres createdb vocabulary
```

### 5. 配置远程访问（可选，如果需要从其他机器连接）

编辑配置文件：

```bash
sudo nano /etc/postgresql/15/main/postgresql.conf
# 找到 listen_addresses，改成：
listen_addresses = '*'

sudo nano /etc/postgresql/15/main/pg_hba.conf
# 在文件末尾添加：
host    all             all             0.0.0.0/0               md5
```

重启服务：

```bash
sudo systemctl restart postgresql
```

---

## 安装 Python 依赖

### 激活 conda 环境

```bash
conda activate etymology_v3_local
```

### 安装 psycopg2（PostgreSQL Python 驱动）

```bash
# 方式一：安装二进制版本（推荐，不需要编译）
pip install psycopg2-binary

# 方式二：安装源码版本（需要系统依赖）
# sudo apt install libpq-dev python3-dev
# pip install psycopg2
```

---

## 使用方法

### 1. 构建 SQLite 数据库（开发用）

```bash
python3 data_processing/build_vocabulary_db_multi.py \
  --db-type sqlite \
  --db-path ./data/unified_db/vocabulary.db \
  --metadata ./data/kaikki_metadata_v1.3.jsonl \
  --relations ./data/kaikki_relations_v1.3.jsonl \
  --output-dir ./data/vocabulary_db/
```

### 2. 构建 PostgreSQL 数据库（高并发用）

```bash
python3 morpheme/build_vocabulary_db_multi.py \
  --db-type postgresql \
  --db-host localhost \
  --db-port 5432 \
  --db-user postgres \
  --db-password your_password \
  --db-name vocabulary \
  --metadata ./data/kaikki_metadata_v1.3.jsonl \
  --relations ./data/kaikki_relations_v1.3.jsonl \
  --output-dir ./data/vocabulary_db/
```

注意：`--output-dir` 用于保存位图索引文件，数据库本身存在 PostgreSQL 里。

### 3. 查询 SQLite 数据库

```bash
python3 archive/query_engine/vocabulary_db_query_multi.py \
  --db-type sqlite \
  --db-path ./data/unified_db/vocabulary.db \
  --bitmap ./data/vocabulary_db/relation_bitmaps.json \
  --word happy
```

### 4. 查询 PostgreSQL 数据库

```bash
python3 morpheme/vocabulary_db_query_multi.py \
  --db-type postgresql \
  --db-host localhost \
  --db-port 5432 \
  --db-user postgres \
  --db-password your_password \
  --db-name vocabulary \
  --bitmap ./data/vocabulary_db/relation_bitmaps.json \
  --word happy
```

---

## 在代码中使用查询接口

```python
from vocabulary_db_query_multi import VocabularyDBQueryMulti

# SQLite
query = VocabularyDBQueryMulti(
    'sqlite',
    bitmap_path='./data/vocabulary_db/relation_bitmaps.json',
    db_path='./data/unified_db/vocabulary.db'
)

# PostgreSQL
query = VocabularyDBQueryMulti(
    'postgresql',
    bitmap_path='./data/vocabulary_db/relation_bitmaps.json',
    host='localhost',
    port=5432,
    user='postgres',
    password='your_password',
    dbname='vocabulary'
)

# 查单词详情
detail = query.get_word_detail('happy')

# 查特定关系
synonyms = query.get_relations('happy', relation_type='synonym')

# 并行查所有关系
all_relations = query.get_relations_parallel('happy')

# 模糊搜索
results = query.search_words('happ', limit=10)

# 查单词网络（用于可视化）
network = query.get_word_network('happy', depth=1, max_nodes=50)

# 位图交集查询
intersection = query.query_intersection('happy', 'glad', relation_type='synonym')

query.close()
```

---

## 性能对比

| 操作 | SQLite | PostgreSQL |
|---|---|---|
| 单条查询 | ~1ms | ~2ms |
| 并发 10 用户 | 可能卡顿 | 流畅 |
| 并发 100 用户 | 严重卡顿 | 流畅 |
| 全文搜索 | FTS5 | tsvector + GIN |
| 部署复杂度 | 低（单文件） | 中（需要服务） |

**建议**：
- 开发阶段、单机使用：SQLite
- 生产环境、多用户访问：PostgreSQL + Redis 缓存

---

## 常见问题

### Q: 连接 PostgreSQL 报错 "could not connect to server"
A: 检查 PostgreSQL 服务是否启动，端口是否正确，防火墙是否开放 5432 端口。

### Q: 报错 "password authentication failed"
A: 检查密码是否正确，或者重新设置密码：
```bash
sudo -u postgres psql
ALTER USER postgres PASSWORD 'new_password';
```

### Q: Docker 容器启动后连不上
A: 等待几秒钟让 PostgreSQL 完全启动，或者查看日志：
```bash
docker logs postgres-vocabulary
```

### Q: 构建数据库很慢
A: 正常，149万单词 + 156万关系，大概需要 5-10 分钟。可以看进度输出。

### Q: 想清空数据库重新构建
A: 
```bash
# Docker 方式
docker exec -it postgres-vocabulary psql -U postgres -d vocabulary -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"

# 或者直接删除容器和数据卷重新来
docker rm -v postgres-vocabulary
```
