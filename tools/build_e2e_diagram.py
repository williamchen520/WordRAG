# -*- coding: utf-8 -*-
"""WordRAG 端到端架构图（数据源 → 离线构建 → 数据产物 → Flask 后端 → Vue 前端 → 交付）。

为什么单独一张图：
    architecture/architecture.png 画的是**代码分层与模块边**（codegraph 派生）；
    这张图回答的是另一个问题：**一份词库从原始语料一路走到浏览器，中间经过谁**。
    两者不互相替代：代码图用来审依赖，这张图用来审数据流与只读/可写边界。

输出：
    architecture/e2e_data_to_frontend.png
    docs/E2E_ARCHITECTURE.md（同一份事实的可编辑 Mermaid 版）

用法：
    python tools/build_e2e_diagram.py
"""
import os

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'architecture', 'e2e_data_to_frontend.png')

# 中文字体：优先用系统字体目录（不写死盘符，避免 check_paths §2 判红）。
# 找不到时退回字体族名；Windows 上一般都有微软雅黑。
def _font(bold=False):
    windir = os.environ.get('WINDIR') or os.environ.get('SystemRoot')
    if windir:
        name = 'msyhbd.ttc' if bold else 'msyh.ttc'
        path = os.path.join(windir, 'Fonts', name)
        if os.path.exists(path):
            return FontProperties(fname=path)
    return FontProperties(family='Microsoft YaHei',
                          weight=('bold' if bold else 'normal'))


FONT = _font(False)
FONT_B = _font(True)

# 颜色：底 / 边
C_SRC = ('#fdf1e6', '#d98a3c')
C_BUILD = ('#f9eef9', '#b26bb2')
C_DATA = ('#eaf3ff', '#4e9eff')
C_SIDE = ('#e8f7ef', '#2f9e6b')
C_BE = ('#e6f8f5', '#1f9e8f')
C_AI = ('#fff3e0', '#d9822b')
C_FE = ('#eef3fd', '#3f7fe0')
C_WRITE = ('#fdecec', '#d9534f')
C_GREY = ('#f2f4f7', '#8a94a6')

fig = plt.figure(figsize=(24, 15.6), dpi=180)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 120)
ax.set_ylim(0, 78)
ax.axis('off')
fig.patch.set_facecolor('white')


def txt(x, y, s, size=8, bold=False, color='#1f2937', ha='left', va='top'):
    ax.text(x, y, s, fontproperties=(FONT_B if bold else FONT),
            fontsize=size, color=color, ha=ha, va=va, zorder=6)


def box(x, y, w, h, title, lines=(), colors=C_DATA, dashed=False,
        tsize=8.4, lsize=7.4, title_bold=True):
    fc, ec = colors
    p = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.06,rounding_size=0.25',
                       linewidth=1.2, facecolor=fc, edgecolor=ec,
                       linestyle=('--' if dashed else '-'), zorder=3)
    ax.add_patch(p)
    txt(x + 0.55, y + h - 0.5, title, tsize, title_bold)
    yy = y + h - 1.55
    for line in lines:
        txt(x + 0.55, yy, line, lsize, False, '#475569')
        yy -= 1.02
    return (x, y, w, h)


def band(y0, y1, label, color='#f8fafc', edge='#e2e8f0', label_x=1.8):
    p = FancyBboxPatch((1.2, y0), 117.6, y1 - y0,
                       boxstyle='round,pad=0.02,rounding_size=0.5',
                       linewidth=1.0, facecolor=color, edgecolor=edge, zorder=0)
    ax.add_patch(p)
    txt(label_x, y1 - 0.55, label, 10.2, True, '#334155')


def arrow(x1, y1, x2, y2, color='#64748b', lw=1.6, dashed=False, label=None,
          lx=None, ly=None, lsize=7.0):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2),
                                 arrowstyle='-|>', mutation_scale=12,
                                 linewidth=lw, color=color, zorder=4,
                                 linestyle=('--' if dashed else '-'),
                                 shrinkA=0, shrinkB=0))
    if label:
        txt(lx if lx is not None else (x1 + x2) / 2,
            ly if ly is not None else (y1 + y2) / 2, label, lsize,
            False, color, ha='center', va='center')


# ---------------------------------------------------------------- 标题
txt(2, 76.6, 'WordRAG 端到端架构：从原始语料、离线构建、只读数据，到 Flask API 与 Vue 前端',
    16.5, True, '#0f172a')
txt(2, 74.9, 'V11.134 实测：主库 230 万词 / 467 万关系；独立小库 8 个；前端 29 个模块 + 10 个 composable、45 条路由；构建物全部可重建',
    9.2, False, '#64748b')

# 图例
lx = 73
txt(lx, 73.4, '图例', 8.6, True, '#334155')
for i, (c, label) in enumerate([
        ('#4e9eff', '构建产物 / 只读数据'),
        ('#1f9e8f', '运行期只读查询'),
        ('#d9534f', '运行期可写（用户目录）'),
        ('#d9822b', '可选 / 外部 AI')]):
    ax.add_patch(FancyBboxPatch((lx + 6.5 + i * 12.2, 72.6), 1.6, 0.55,
                                boxstyle='round,pad=0.02,rounding_size=0.1',
                                facecolor=c, edgecolor=c, zorder=5))
    txt(lx + 8.4 + i * 12.2, 73.1, label, 7.2, False, '#475569')

# ---------------------------------------------------------------- ① 原始数据源
band(63.4, 71.9, '① 原始数据源（只读；下载后放 data/sources/，不进 git）')
src = [
    ('kaikki.org 英语词典', ['JSONL 全量', '词源 / 词素 / 屈折'], C_SRC),
    ('Open English WordNet 2025', ['OEWN ZIP', '义项 / 同反义 / 例句'], C_SRC),
    ('UniMorph 英语', ['TSV / JSONL', '屈折形态'], C_SRC),
    ('OANC 1.0.1', ['XCES ZIP', '13.68M token / 8,824 文档'], C_SRC),
    ('ECDICT', ['CSV', '中英释义 / 考试标签'], C_SRC),
    ('CMUdict', ['发音词典', 'ARPAbet → IPA'], C_SRC),
    ('wordfreq', ['当代词频', 'Zipf 排名'], C_SRC),
    ('极性词典', ['NRC / MPQA 等', '词级极性'], C_SRC),
    ('Degree scale', ['scalar_adjs / wheels', '等级形容词'], C_SRC),
    ('MorphoLex（可选）', ['xlsx；CC BY-NC-SA', '派生切分 / PRS'], C_AI),
    ('Brown（可选）', ['brown.zip', '1961 书面语'], C_GREY),
]
for i, (title, lines, colors) in enumerate(src):
    col = i % 6
    row = i // 6
    x = 2.0 + col * 19.4
    y = 67.3 - row * 3.55
    box(x, y, 18.2, 3.25, title, lines, colors, dashed=(colors in (C_AI, C_GREY)))

# ---------------------------------------------------------------- ② 离线构建
band(44.9, 62.8, '② 离线构建（build-time；只产出数据，不参与线上请求）')
adapters = [
    ('build_etymology_db_from_kaikki', ['kaikki → etymology_db.jsonl']),
    ('convert_oewn_to_wordnet_jsonl', ['OEWN → wordnet.jsonl']),
    ('convert_unimorph_to_jsonl', ['UniMorph → 关系 JSONL']),
    ('build_collocations', ['OANC → collocations.db']),
    ('build_ecdict / build_cmudict', ['→ ecdict.db / cmudict.db']),
    ('build_wordfreq / build_polarity', ['→ wordfreq.db / polarity.db']),
    ('build_degree_scale', ['→ degree_scale.db']),
    ('（可选）convert_morpholex', ['→ morpholex_morphemes.jsonl']),
]
for i, (title, lines) in enumerate(adapters):
    col = i % 4
    row = i // 4
    x = 2.0 + col * 29.1
    y = 55.7 - row * 3.7
    box(x, y, 27.6, 3.25, title, lines, C_BUILD,
        dashed=(title.startswith('（可选）')), tsize=7.7, lsize=7.0)

builders = [
    ('build_unified_index_v2', ['四源联合 → unified_index_v2/', '4,671,564 关系 / 908,290 词'], 2.0, 25.7),
    ('build_unified_db', ['index + 源 JSONL → vocabulary.db', '2,300,362 词 / 4,869,308 分类'], 28.0, 25.7),
    ('backfill_sense_tags / antonym', ['义项标签 106.8 万行', '反义分类槽 25,570 行'], 54.0, 25.7),
    ('word_family.py --build', ['主库 + OANC → word_family.db', '192,616 词干 / 913,037 对'], 80.0, 25.7),
]
for title, lines, x, w in builders:
    box(x, 46.4, w, 6.1, title, lines, C_BUILD, tsize=8.0, lsize=7.1)

# 源 → 适配器 / 聚合器的组级箭头
for x in (11, 40, 69, 98):
    arrow(x, 63.4, x, 61.9, '#94a3b8', 1.2, label='原始数据', ly=62.7, lsize=6.6)
arrow(15, 55.6, 15, 52.7, '#b26bb2', 1.3)
arrow(44, 55.6, 44, 52.7, '#b26bb2', 1.3)
arrow(73, 55.6, 73, 52.7, '#b26bb2', 1.3)
arrow(102, 55.6, 102, 52.7, '#b26bb2', 1.3)

# ---------------------------------------------------------------- ③ 数据产物
band(29.6, 44.7, '③ 数据产物（data/；运行期只读，唯一可重建）')
box(2.0, 35.4, 27.0, 6.2, '源级 JSONL', [
    'etymology_db.jsonl  476,144 条 / 196 万关系',
    'wordnet.jsonl  135,282 行',
    'unimorph_relations.jsonl  192,829 关系',
    '（可选）morpholex_morphemes.jsonl',
], C_DATA, tsize=8.0, lsize=7.2)
box(30.2, 35.4, 22.8, 6.2, '统一索引', [
    'unified_index_v2/',
    '4,671,564 关系 / 908,290 词',
    'forward / inverted / bitmap / category',
], C_DATA, tsize=8.0, lsize=7.2)
box(54.2, 35.4, 27.4, 6.2, '主库 vocabulary.db（只读）', [
    '2,300,362 词 / 4,671,564 关系',
    '4,869,308 分类槽',
    'word_sense_tags 1,071,820 行',
], C_DATA, tsize=8.0, lsize=7.2)

box(83.4, 31.0, 34.6, 10.4, '独立小库（按需加载；缺库 → db-missing）', [
    'collocations.db   343.9 万行 / OANC',
    'ecdict.db   中英释义 / 屈折 / 考试标签',
    'oewn.db   OEWN 2025 义项',
    'cmudict.db   美式读音 → IPA',
    'wordfreq.db   当代词频（Zipf）',
    'polarity.db   词级极性 / 语义韵',
    'degree_scale.db   等级形容词链',
    'word_family.db   词族反查（19.2 万词干）',
], C_SIDE, tsize=8.0, lsize=6.8)

box(2.0, 30.6, 79.6, 2.4, 'DATA_VERSION.json', [
    '9 个库的 sha256 + 字节数；启动时 datacheck 对账；数据包与程序包分开构建'
], C_GREY, tsize=8.0, lsize=7.1)

# 产物之间的箭头
arrow(29.0, 38.5, 30.2, 38.5, '#4e9eff', 1.5)
arrow(53.0, 38.5, 54.2, 38.5, '#4e9eff', 1.5)
arrow(29.0, 38.0, 30.2, 38.0, '#4e9eff', 1.5)
arrow(40.0, 46.4, 40.0, 43.4, '#4e9eff', 1.8, label='构建产物', lx=44.0, ly=44.7)
arrow(108.0, 46.4, 108.0, 41.4, '#2f9e6b', 1.5, label='小库直写', lx=112.2, ly=43.8)
arrow(40.0, 33.0, 40.0, 31.8, '#8a94a6', 1.0, dashed=True)

# ---------------------------------------------------------------- ④ 运行时后端
band(16.8, 29.4, '④ 运行时后端（Flask；主库/小库只读，用户库可写）')
box(2.0, 20.2, 27.2, 6.4, '入口 + 5 个蓝图', [
    'web_api.py / flask_app.py',
    'routes/word.py  routes/graph.py',
    'routes/translate.py  routes/ai_routes.py',
    'routes/app.py（stats / sysinfo / data-status）',
], C_BE, tsize=8.1, lsize=7.1)
box(30.4, 20.2, 39.0, 6.4, '查询层（只读 SQL / 纯函数）', [
    '主库：query_word_metadata / query_relations_flat',
    '      query_graph / query_shortest_path',
    '小库：ecdict / oewn / collocation / cooccurrence',
    '      polarity / zipf / us_pron / confusables',
    '      degree_scale / word_family / prefix_search',
], C_BE, tsize=8.1, lsize=7.1)
box(72.0, 20.2, 25.0, 6.4, 'AI / 翻译层', [
    'ai_helper（上下文中台）',
    'ai/providers（Off / Ollama / Online）',
    'def_template / glossary（受控层）',
    'tm_store / translate_ledger（缓存/账本）',
], C_AI, tsize=8.1, lsize=7.1)
box(98.8, 20.2, 19.4, 6.4, '数据访问 / 安全', [
    'db_guard / opendb',
    'db_switch / dbkey',
    'datacheck / DATA_VERSION',
    'SQLite 只读 URI',
], C_GREY, tsize=8.1, lsize=7.1)

box(72.0, 17.2, 46.2, 2.4, '运行期可写（用户目录）', [
    'vocab_user.db（单词本） / translation_tm.db（翻译记忆） / logs / feedback / consent'
], C_WRITE, tsize=8.0, lsize=7.0)

# DB → 查询层
arrow(40.0, 29.6, 40.0, 26.8, '#1f9e8f', 1.6, label='只读打开', lx=44.0, ly=28.2)
arrow(92.0, 29.6, 92.0, 26.8, '#1f9e8f', 1.4, label='可选小库', lx=96.0, ly=28.2)
# 查询层 → 入口
arrow(30.4, 23.4, 29.2, 23.4, '#1f9e8f', 1.5)
# 入口 → AI：从查询层上方绕过，别穿查询层的文字
ax.plot([29.2, 72.0], [27.2, 27.2], color='#d9822b', lw=1.2,
        linestyle='--', zorder=4)
arrow(72.0, 27.2, 72.0, 26.6, '#d9822b', 1.2)
txt(50.5, 27.55, '/api/translate  ·  /api/ask', 6.8, False, '#b45309',
    ha='center', va='bottom')

# ---------------------------------------------------------------- ⑤ 前端
band(5.6, 16.6, '⑤ 前端（Vue 3 + 本地 vendor + Cytoscape；无构建步骤）', label_x=26.0)
box(2.0, 7.6, 22.4, 7.0, 'API 客户端 / 工具', [
    'api.js  Http 唯一出口',
    'utils.js（票据 / 格式化）',
    'constants.js（颜色 / 布局）',
    'app.js  setup + 编排（无领域 ref）',
    'index.html  加载顺序唯一来源',
], C_FE, tsize=8.1, lsize=7.1)
box(26.4, 7.6, 52.0, 7.0, '业务模块 + 状态 composable（29 + 10）', [
    '查词/呈现：word · morphology · relation · sense-tag · collocation · ecdict',
    '           wordnet · uspron · degree-scale · confusables · origin · etymology-tree',
    '图谱/词族：graph（含径向） · family · path',
    '学习/复习：vocab · anki · speech · cloze · quiz · report · plan · ai-advice · vocab-sync',
    '翻译/AI：translation · ai · ai-settings    系统：consent · help',
    '状态层：use-*.js composable ×10（搜索/AI/外壳/图谱/单词本/测验/面板/同步/详情/本地UI）',
], C_FE, tsize=8.1, lsize=7.1)
box(80.4, 7.6, 37.8, 7.0, '渲染 / 交互', [
    'Vue 3.5 + Cytoscape 3.28（vendor 固定副本）',
    '详情页 / 图谱 / 词族 / 测验 / 报告 / 计划',
    '翻译 / AI 建议 / 设置 / 帮助 / 免责声明',
    '空态与降级：db-missing / db-off / no-data 分开显示',
], C_FE, tsize=8.1, lsize=7.1)

arrow(15.0, 20.2, 15.0, 14.6, '#3f7fe0', 1.8, label='REST JSON /api/*', lx=19.0, ly=17.4, lsize=7.2)
arrow(24.4, 11.1, 26.4, 11.1, '#3f7fe0', 1.4)

# 写路径：前端 → 后端 → 用户库
arrow(110.0, 7.6, 110.0, 5.6, '#d9534f', 1.2, dashed=True)
# 这条线在视觉上落到交付带上方，文字说明即可

# ---------------------------------------------------------------- ⑥ 交付
band(0.8, 4.8, '⑥ 交付 / 运行')
box(2.0, 1.2, 37.0, 2.3, '桌面程序', [
    'launcher.py → PyInstaller exe → MSIX / Setup'
], C_GREY, tsize=8.0, lsize=7.0)
box(41.0, 1.2, 37.0, 2.3, '数据包', [
    '9 个只读库 + DATA_VERSION.json（与程序包分开）'
], C_GREY, tsize=8.0, lsize=7.0)
box(80.0, 1.2, 37.8, 2.3, '运行期', [
    '127.0.0.1:5000；用户目录写单词本 / 翻译记忆 / 日志'
], C_GREY, tsize=8.0, lsize=7.0)

plt.savefig(OUT, dpi=180, bbox_inches='tight', facecolor='white')
print('已渲染', OUT)
