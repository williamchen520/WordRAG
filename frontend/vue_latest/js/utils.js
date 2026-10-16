/**
 * utils.js（V11.7 模块化拆分）
 *
 * 纯工具函数：不依赖 setup 闭包，直接以文件级全局函数提供。
 */

        var getTodayStr = function() {
            var d = new Date();
            return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
        };

        var addDays = function(dateStr, days) {
            var d = new Date(dateStr);
            d.setDate(d.getDate() + days);
            return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
        };

        var daysBetween = function(date1, date2) {
            var d1 = new Date(date1), d2 = new Date(date2);
            return Math.floor((d2 - d1) / (1000*60*60*24));
        };

        var extractWord = function(item) {
            if (!item) return '';
            if (typeof item === 'string') return item.trim();
            if (typeof item === 'object') {
                return (item.target || item.word || item.text || item.name || item.id || '').trim();
            }
            return '';
        };

        var extractRelationType = function(item) {
            if (!item) return 'related';
            if (typeof item === 'object') {
                return item.relation || item.type || item.rel_type || 'related';
            }
            return 'related';
        };

        var getNodeColor = function(type) {
            return NODE_COLORS[type] || NODE_COLORS.default;
        };

        var getNodeBorderColor = function(type) {
            return EDGE_COLORS[type] || EDGE_COLORS.default;
        };

        var getEdgeColor = function(type) {
            return EDGE_COLORS[type] || EDGE_COLORS.default;
        };

        var getNodeWidth = function(label) {
            if (!label) return GRAPH_CONFIG.nodeMinWidth;
            var charCount = label.length;
            var width = charCount * GRAPH_CONFIG.nodeCharWidth + 20;
            return Math.max(width, GRAPH_CONFIG.nodeMinWidth);
        };

        // V11.25：文件下载与文件名清洗 —— 图谱导出（V11.20）与词表导出共用，
        // 免得两处各写一份「哪些字符非法」的规则，迟早有一处漏掉某个字符。
        //
        // 非法字符表：Windows 禁止 \ / : * ? " < > |，另外空白会变成下划线
        // （文件名里带空格在命令行里很烦人）。
        var sanitizeFileName = function(name, fallback) {
            var s = String(name == null ? '' : name).replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^_+|_+$/g, '');
            return s.slice(0, 80) || (fallback || 'export');
        };

        // 把 URL（data: 或 blob:）挂到一个临时 <a> 上点一下，触发浏览器下载。
        // callback = 下载真正开始后要执行的清理（如 revokeObjectURL）。
        var triggerDownload = function(url, fileName, revoke) {
            var safe = sanitizeFileName(fileName);
            var link = document.createElement('a');
            link.download = safe;
            link.href = url;
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
            if (revoke) { try { URL.revokeObjectURL(url); } catch (e) {} }
            return safe;
        };

        // 文本内容 → 文件。mime 默认按 UTF-8 文本处理。
        var downloadTextFile = function(content, fileName, mime) {
            var blob = new Blob([content], { type: mime || 'text/plain;charset=utf-8' });
            var url = URL.createObjectURL(blob);
            return triggerDownload(url, fileName, true);
        };

        var fallbackCopy = function(text) {
            var textarea = document.createElement('textarea');
            textarea.value = text;
            textarea.style.position = 'fixed';
            textarea.style.opacity = '0';
            document.body.appendChild(textarea);
            textarea.select();
            try { document.execCommand('copy'); } catch (e) {}
            document.body.removeChild(textarea);
        };
