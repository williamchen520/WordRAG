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
