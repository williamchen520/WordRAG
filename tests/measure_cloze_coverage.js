/**
 * measure_cloze_coverage.js（V11.27）—— 挖空题「例句可用率」复现脚本
 *
 * 为什么要有它：cloze-module.js 的注释里写了覆盖率数字。写进代码/文档的统计如果
 * **没人能重跑**，就等于一句无法复核的话 —— V11.26 已经因此订正过两处旧统计。
 * 本脚本把数字变成可复现的：用**真模块**的纯函数，在**两个固定样本**上各跑两遍，打印绝对数。
 *
 * 用法（node 需要盘符路径）：
 *   node f:/etymology-rag/tests/measure_cloze_coverage.js
 *
 * 口径（改口径就要改这里，别只改注释）：
 *   · 一个词算「可用」= 它的例句里至少有一条能通过 full 过滤链（isUsableClozeSentence）
 *   · raw 策略   = 把 examples 里的每条原始字符串**整条**丢进过滤链（不切句）
 *   · split 策略 = 先 splitSentences() 切句，再逐句丢进过滤链
 *   · 两遍同一样本、同一套阈值，唯一变量就是「切不切句」
 *   · 两个样本都取固定窗口（不用 RANDOM()，随机就不可复现）：
 *       A 全库窗口  —— words 表里 examples 非空的词，ORDER BY rowid OFFSET 150000 LIMIT 1516
 *                      反映「库里这批原始例句本身好不好用」
 *       B 常用词窗口 —— word_family.db 的 word_freq（Brown 语料词频）按 freq 降序
 *                      OFFSET 2000 LIMIT 1516 取词，再去主库取例句
 *                      更接近「学习者真的会去查的那些词」
 *     A 明显低于 B：全库窗口里混着大量 kaikki 的生僻屈折形，例句往往残缺。
 */

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const REPO = path.resolve(__dirname, '..');
const MAIN_DB = path.join(REPO, 'data', 'unified_db', 'vocabulary.db');
const FAM_DB = path.join(REPO, 'data', 'word_family.db');
const LIMIT = 1516;

// ---------- 1. 取两个样本（交给项目 venv 的 python 读库，node 没有内置 sqlite） ----------
const py = path.join(REPO, 'venv_rag', 'Scripts', 'python.exe');

const dumpWindow = `
import sqlite3, json
main = sqlite3.connect(r"${MAIN_DB}")
rows = [{"word": w, "examples": e} for w, e in main.execute(
    "SELECT word, examples FROM words "
    "WHERE examples IS NOT NULL AND examples NOT IN ('','[]') "
    "ORDER BY rowid LIMIT ? OFFSET 150000", (${LIMIT},))]
main.close()
print(json.dumps(rows, ensure_ascii=False))
`;

const dumpCommon = `
import sqlite3, json
fam = sqlite3.connect(r"${FAM_DB}")
words = [r[0] for r in fam.execute(
    "SELECT word FROM word_freq ORDER BY freq DESC LIMIT ? OFFSET 2000", (${LIMIT},))]
fam.close()
main = sqlite3.connect(r"${MAIN_DB}")
q = ("SELECT examples FROM words WHERE word = ? "
     "AND examples IS NOT NULL AND examples NOT IN ('','[]') LIMIT 1")
out = []
for w in words:
    row = main.execute(q, (w,)).fetchone()
    out.append({"word": w, "examples": row[0] if row else None})
main.close()
print(json.dumps(out, ensure_ascii=False))
`;

const A = JSON.parse(execFileSync(py, ['-c', dumpWindow], { maxBuffer: 1 << 28 }).toString('utf8'));
const B = JSON.parse(execFileSync(py, ['-c', dumpCommon], { maxBuffer: 1 << 28 }).toString('utf8'));

// ---------- 2. 加载真模块（只用纯函数，ctx 给空桩） ----------
const SRC_PATH = path.join(REPO, 'frontend', 'vue_latest', 'js', 'cloze-module.js');
const src = fs.readFileSync(SRC_PATH, 'utf8');

function loadCloze(code) {
    const w = {};
    new Function('window', code)(w);
    return w.createClozeModule({});
}
const full = loadCloze(src);

// 「去掉最后四条过滤」的变体：读真实产物后补的 BRACKETS / VERSE_SEP /
// quotesBalanced / BLOCKED_CONTENT。用字符串替换掉它们的调用行（改不动就抛错，
// 免得脚本悄悄退化成"其实没去掉"）。
const LATE_FILTERS = [
    'if (BRACKETS.test(t)) return false;',
    'if (VERSE_SEP.test(t)) return false;',
    'if (!quotesBalanced(t)) return false;',
    'if (BLOCKED_CONTENT.test(t)) return false;'
];
let minus4src = src;
for (const frag of LATE_FILTERS) {
    if (minus4src.indexOf(frag) < 0) throw new Error('变体失败：源码里找不到片段 ' + frag);
    minus4src = minus4src.replace(frag, '/*removed*/;');
}
const minus4 = loadCloze(minus4src);

const examplesOf = function(w) {
    if (!w.examples) return [];
    try {
        const v = JSON.parse(w.examples);
        return Array.isArray(v) ? v : (typeof v === 'string' ? [v] : []);
    } catch (e) { return []; }
};

// ---------- 3. 两种策略 ----------
function measure(label, rows, mod) {
    mod = mod || full;
    const { splitSentences, isUsableClozeSentence } = mod;
    let rawOk = 0, splitOk = 0, noExample = 0, unusable = 0;
    for (const r of rows) {
        const exs = examplesOf(r);
        if (!exs.length) { noExample++; continue; }
        let a = false, b = false;
        for (const e of exs) { if (isUsableClozeSentence(e, r.word)) a = true; }
        for (const e of exs) {
            for (const s of splitSentences(e)) { if (isUsableClozeSentence(s, r.word)) { b = true; break; } }
            if (b) break;
        }
        if (a) rawOk++;
        if (b) splitOk++;
        if (!a && !b) unusable++;
    }
    const n = rows.length;
    const pct = x => (x * 100 / n).toFixed(1) + '%';
    console.log('【' + label + '】样本 ' + n + ' 个词'
        + (noExample ? '（其中无例句 ' + noExample + ' 个）' : ''));
    console.log('   raw   （整条不切句）: ' + rawOk + '/' + n + ' = ' + pct(rawOk));
    console.log('   split （先切句再筛）: ' + splitOk + '/' + n + ' = ' + pct(splitOk)
        + '   ← 切句提升 ' + ((splitOk - rawOk) * 100 / n).toFixed(1) + ' pp');
    console.log('   两种都不行的词: ' + unusable + '（' + pct(unusable) + '）');
    console.log('');
    return { n, rawOk, splitOk };
}

console.log('窗口: LIMIT ' + LIMIT + '（固定窗口，可复现）\n');
measure('A 全库窗口  words ORDER BY rowid OFFSET 150000', A);
measure('B 常用词窗口 word_freq ORDER BY freq DESC OFFSET 2000', B);

// 四条"后补"过滤值多少覆盖率（用于说明"测试全绿之后读真实产物"的取舍）
console.log('--- 后补四条过滤（方括号 / 诗句分隔 / 引号配对 / 露骨内容）的代价 ---');
const withAll = measure('B 常用词 · 全量过滤链', B, full).splitOk;
const without = measure('B 常用词 · 去掉后补四条', B, minus4).splitOk;
console.log('取舍：可用词从 ' + without + ' 降到 ' + withAll + '（'
    + (withAll - without) + ' 个 = ' + ((withAll - without) * 100 / B.length).toFixed(1)
    + ' pp），换来的是不出烂题。');
