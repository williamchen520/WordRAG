    function exportPNG() {
        if (!graph || graph.nodes().length === 0) {
            showTooltip('图谱为空，无法导出');
            return;
        }
        try {
            const pngData = graph.png({ full: true, scale: 2, background: '#ffffff' });
            const link = document.createElement('a');
            link.download = `知识图谱_${currentWord || 'export'}_${new Date().toISOString().slice(0,10)}.png`;
            link.href = pngData;
            link.click();
            showTooltip('图片导出成功');
        } catch (err) {
            console.error('导出图片失败:', err);
            showTooltip('导出图片失败：' + err.message);
        }
    }

    function exportJSON() {
        if (Object.keys(allNodes).length === 0) {
            showTooltip('图谱为空，无法导出');
            return;
        }
        try {
            const exportData = {
                word: currentWord,
                export_time: new Date().toISOString(),
                node_count: Object.keys(allNodes).length,
                edge_count: allEdges.length,
                nodes: Object.values(allNodes),
                edges: allEdges,
            };
            const blob = new Blob([JSON.stringify(exportData, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const link = document.createElement('a');
            link.download = `知识图谱_${currentWord || 'export'}_${new Date().toISOString().slice(0,10)}.json`;
            link.href = url;
            link.click();
            URL.revokeObjectURL(url);
            showTooltip('数据导出成功');
        } catch (err) {
            console.error('导出数据失败:', err);
            showTooltip('导出数据失败：' + err.message);
        }
    }

    // ==================== 搜索历史记录 ====================
    const SEARCH_HISTORY_KEY = 'etymology_rag_search_history';
    const MAX_SEARCH_HISTORY = 20;

    function loadSearchHistory() {
        try {
            const history = JSON.parse(localStorage.getItem(SEARCH_HISTORY_KEY) || '[]');
            const listEl = document.getElementById('searchHistoryList');
            const historyEl = document.getElementById('searchHistory');
            if (!listEl || !historyEl) return;
            if (history.length === 0) {
                historyEl.style.display = 'none';
                return;
            }
            historyEl.style.display = 'block';
            listEl.innerHTML = history.map(word =>
                `<span class="search-history-item" onclick="searchFromHistory('${word}')">${word}</span>`
            ).join('');
        } catch (err) {
            console.error('加载搜索历史失败:', err);
        }
    }

    function saveSearchHistory(word) {
        try {
            let history = JSON.parse(localStorage.getItem(SEARCH_HISTORY_KEY) || '[]');
            // 去重：如果已经存在，先删掉
            history = history.filter(w => w !== word);
            // 加到最前面
            history.unshift(word);
            // 限制数量
            if (history.length > MAX_SEARCH_HISTORY) {
                history = history.slice(0, MAX_SEARCH_HISTORY);
            }
            localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(history));
            loadSearchHistory();
        } catch (err) {
            console.error('保存搜索历史失败:', err);
        }
    }

    function searchFromHistory(word) {
        document.getElementById('searchInput').value = word;
        searchWord();
    }

    function clearSearchHistory() {
        localStorage.removeItem(SEARCH_HISTORY_KEY);
        loadSearchHistory();
        showTooltip('搜索历史已清除');
    }

    // 页面加载完成后加载搜索历史
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', loadSearchHistory);
    } else {
        loadSearchHistory();
    }

    // 图谱操作（Cytoscape.js 版本）
    function zoomIn() { if (graph) graph.zoom(graph.zoom() * 1.2); }
    function zoomOut() { if (graph) graph.zoom(graph.zoom() * 0.8); }
    function fitView() { if (graph) graph.fit(undefined, 40); }
    function relayout() {
        if (!graph || Object.keys(allNodes).length === 0) {
            showTooltip('图谱为空，无法重新布局');
            return;
        }
        showTooltip('正在重新布局，请稍候...');

        // 后端聚类布局：重新调用后端计算坐标
        if (currentLayout === 'networkx') {
            const layoutNodes = Object.values(allNodes).map(n => ({
                id: n.id,
                type: n.nodeType,
                depth: n.depth || 1,
                is_center: n.is_center
            }));
            const layoutEdges = allEdges.map(e => ({
                source: e.source,
                target: e.target
            }));

            fetch('/api/layout', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    nodes: layoutNodes,
                    edges: layoutEdges,
                    layout_type: 'cluster'
                })
            })
            .then(response => response.json())
            .then(data => {
                if (data.error) {
                    console.error('[后端布局] 错误:', data.error);
                    runLocalLayout('cluster', true);
                    showTooltip('后端布局失败，已降级到本地聚类');
                    return;
                }
                const positions = data.positions;
                const layoutConfig = {
                    name: 'preset',
                    animate: true,
                    animationDuration: 600,
                    positions: function(node) {
                        const pos = positions[node.id()];
                        return pos ? { x: pos.x, y: pos.y } : { x: 0, y: 0 };
                    }
                };
                const layout = graph.layout(layoutConfig);
                layout.on('stop', () => {
                    resolveNodeOverlap();
                });
                layout.run();
                setTimeout(() => {
                    graph.fit(undefined, 40);
                    showTooltip('重新布局完成');
                }, 800);
            })
            .catch(error => {
                console.error('[后端布局] 请求失败:', error);
                runLocalLayout('cluster', true);
                showTooltip('后端布局失败，已降级到本地聚类');
            });
            return;
        }

        // 本地布局
        runLocalLayout(currentLayout, true);
        setTimeout(() => {
            showTooltip('重新布局完成');
        }, 800);
    }
    function clearGraph() {
        if (graph) {
            allNodes = {}; allEdges = []; navigationHistory = [];
            updateBreadcrumb();
            graph.elements().remove();
            updateStats(0, 0);
            closeDetail();
            showTooltip('图谱已清空');
        }
    }

    // 工具函数
    function showLoading(show) { document.getElementById('loading').style.display = show ? 'block' : 'none'; }
    function showTooltip(message) {
        const tooltip = document.getElementById('tooltip');
        tooltip.textContent = message;
        tooltip.classList.add('show');
        setTimeout(() => { tooltip.classList.remove('show'); }, 3000);
    }

    // 初始化
    // ========== 响应式适配相关函数 ==========

    // 判断是否是移动设备（竖屏手机）
    function isMobile() {
        return window.innerWidth <= 640;
    }

    // 判断是否是平板（横屏手机或小平板）
    function isTablet() {
        return window.innerWidth > 640 && window.innerWidth <= 1024;
    }

    // 切换侧边栏（移动端抽屉）
    function toggleSidebar() {
        const sidebar = document.getElementById('sidebar');
        const overlay = document.getElementById('sidebarOverlay');
        if (!sidebar || !overlay) return;
        sidebar.classList.toggle('open');
        overlay.classList.toggle('show');
    }

    // 关闭侧边栏
    function closeSidebar() {
        const sidebar = document.getElementById('sidebar');
        const overlay = document.getElementById('sidebarOverlay');
        if (sidebar) sidebar.classList.remove('open');
        if (overlay) overlay.classList.remove('show');
    }

    // 获取图谱配置（根据屏幕尺寸自适应）
    function getResponsiveGraphConfig() {
        const width = window.innerWidth;
        if (width <= 480) {
            // 超小屏手机
            return {
                nodeFontSize: 10,
                nodeMinWidth: 50,
                nodeMaxWidth: 120,
                nodeHeight: 24,
                maxNodes: 30,
                animationDuration: 300,
                edgeFontSize: 8,
                zoomLevel: 0.8
            };
        } else if (width <= 768) {
            // 手机
            return {
                nodeFontSize: 11,
                nodeMinWidth: 60,
                nodeMaxWidth: 140,
                nodeHeight: 26,
                maxNodes: 50,
                animationDuration: 400,
                edgeFontSize: 9,
                zoomLevel: 0.9
            };
        } else if (width <= 1024) {
            // 平板
            return {
                nodeFontSize: 12,
                nodeMinWidth: 70,
                nodeMaxWidth: 160,
                nodeHeight: 28,
                maxNodes: 80,
                animationDuration: 500,
                edgeFontSize: 10,
                zoomLevel: 1.0
            };
        } else {
            // 电脑
            return {
                nodeFontSize: 13,
                nodeMinWidth: 80,
                nodeMaxWidth: 200,
                nodeHeight: 30,
                maxNodes: 100,
                animationDuration: 600,
                edgeFontSize: 11,
                zoomLevel: 1.0
            };
        }
    }

    // 初始化响应式
    function initResponsive() {
        // 移动端点击侧边栏里的搜索按钮后自动关闭侧边栏
        if (isMobile()) {
            const searchBtn = document.querySelector('.btn-search');
            const fullBtn = document.querySelector('.btn-full');
            if (searchBtn) {
                searchBtn.addEventListener('click', function() {
                    setTimeout(closeSidebar, 300);
                });
            }
            if (fullBtn) {
                fullBtn.addEventListener('click', function() {
                    setTimeout(closeSidebar, 300);
                });
            }
        }

        // 窗口大小变化时重新适配
        let resizeTimer;
        window.addEventListener('resize', function() {
            clearTimeout(resizeTimer);
            resizeTimer = setTimeout(function() {
                // 如果从移动端切到PC端，确保侧边栏正常显示
                if (!isMobile()) {
                    closeSidebar();
                }
            }, 200);
        });
    }

    window.onload = function() {
        initGraph();
        initResponsive();
        showTooltip('欢迎使用词源智能RAG！输入单词开始探索知识网络');
    };
