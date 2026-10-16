# -*- coding: utf-8 -*-
"""V11.27 假绿检验：把例句挖空里的每处关键判断逐个改坏，确认第 19 节**真的会失败**。

「测试通过」本身不构成证据 —— 所以每处修复都要证明：
改坏它 -> 断言立刻红 -> 还原后 md5 与改坏前逐字节一致。

驱动器与文件表复用 _falsify_v1126.py（run_checks / FILES），不抄第二份。

用法：python tests/_falsify_v1127.py
"""
import sys

from _falsify_v1126 import FILES, run_checks

CHECKS = [
    (
        'A 撤掉「缩写词后的点不算句末」',
        'cloze',
        """                if (isAbbreviation(tail)) continue;      // St. / Mr. / etc. 不是句末
""",
        """                // （假绿检验：故意把 St. 当成句末）
""",
        'FAIL St. 被误当句末',
    ),
    (
        'B 把整词匹配退化成子串匹配',
        'cloze',
        """    var wordPattern = function(word) {
        return '(^|[^A-Za-z]*)(' + escapeRe(word) + ')(?![A-Za-z])';
    };
""",
        """    var wordPattern = function(word) {
        // （假绿检验：故意退化成子串匹配 —— port 会匹配上 important）
        return '()(' + escapeRe(word) + ')';
    };
""",
        'FAIL port 不该匹配 important',
    ),
    (
        'C 空结果不置失败态（等于说「这组词没问题」）',
        'quiz',
        """            if (!qs.length) {
                clozeMsg.value = ctx.clozeEmptyReason(res);
                clozeErr.value = true;
""",
        """            if (!qs.length) {
                clozeMsg.value = ctx.clozeEmptyReason(res);
                // （假绿检验：故意不报错）
                clozeErr.value = false;
""",
        'FAIL 空结果必须给出可读原因并置失败态',
    ),
    (
        'D Anki 挖空卡文件头去掉 #notetype:Cloze',
        'anki',
        """        out.push('#notetype:Cloze');
""",
        """        // （假绿检验：故意不声明笔记类型，Anki 会当成 Basic 建卡）
""",
        'FAIL 挖空卡缺 #notetype:Cloze',
    ),
    (
        'E 撤掉挖空卡的导入守卫',
        'anki',
        """        if (isCloze) rows = [];
""",
        """        // （假绿检验：故意让挖空卡也解析成词，看它会不会被导进词表）
""",
        'FAIL 挖空卡不该解析出任何词',
    ),
    (
        'F 空导出谎报成功（第一层守卫）',
        'cloze',
        """        if (!items.length) {
            setMsg('⚠️ 还没有挖空题可以导出 —— 先跑一组「例句挖空」。', true);
            return false;
        }
""",
        """        if (!items.length) {
            setMsg('⚠️ 还没有挖空题可以导出 —— 先跑一组「例句挖空」。', true);
            // （假绿检验：故意返回 true，把失败说成成功）
            return true;
        }
""",
        'FAIL 没有挖空题时导出应返回 false',
    ),
    (
        'H 撤掉露骨内容的过滤',
        'cloze',
        """        if (BLOCKED_CONTENT.test(t)) return false;       // 露骨内容
""",
        """        // （假绿检验：故意不过滤露骨内容，学习者会看到不该看的东西）
""",
        'FAIL 过滤[露骨内容] 应为 false',
    ),
    # 空导出是**两层**防线：调用方拦一次（F），格式层再拦一次（G）。
    # 两道都要单独钉住 —— 只测其中一道的话，删掉另一道不会被发现。
    (
        'G 格式层也放行空内容（第二层守卫）',
        'anki',
        """        if (!rows.length) return '';       // 没有可导出的内容 -> 空串，由调用方决定不产文件
""",
        """        // （假绿检验：故意去掉，产出「只有表头」的空文件）
""",
        'FAIL 无内容的挖空卡不该产出只有表头的文件',
    ),
]


def main():
    return run_checks(CHECKS, FILES, 'V11.27 ')


if __name__ == '__main__':
    sys.exit(main())
