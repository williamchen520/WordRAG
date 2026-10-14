    async function showNodeDetail(word) {
        const panel = document.getElementById('detailPanel');
        const title = document.getElementById('detailTitle');
        const content = document.getElementById('detailContent');
        title.textContent = word;
        content.innerHTML = '<div style="text-align:center;color:#999;padding:20px;">加载中...</div>';
        panel.classList.add('show');

        try {
            const response = await fetch(`${apiBase}/word/${encodeURIComponent(word)}`);
            const data = await response.json();
            let html = '';
            const metadata = data.metadata || {};
            const merged = metadata.merged || {};

            // 数据源
            const sources = Object.keys(metadata.sources || {});
            html += '<div class="detail-section"><h4>📚 数据源</h4>';
            sources.forEach(s => {
                const badgeClass = s === 'kaikki' ? 'kaikki' : (s === 'wordnet' ? 'wordnet' : 'etymology');
                html += `<span class="source-badge ${badgeClass}">${s}</span>`;
            });
            html += '</div>';

            // 词性
            if (merged.pos_list && merged.pos_list.length > 0) {
                html += '<div class="detail-section"><h4>🏷️ 词性</h4>';
                merged.pos_list.forEach(p => { html += `<span class="detail-tag">${p}</span>`; });
                html += '</div>';
            }

            // 音标
            if (merged.pronunciation && merged.pronunciation.length > 0) {
                html += '<div class="detail-section"><h4>🔊 音标</h4>';
                merged.pronunciation.forEach(p => { html += `<span class="detail-tag">${p}</span>`; });
                html += '</div>';
            }

            // 定义
            if (merged.definitions && merged.definitions.length > 0) {
                html += `<div class="detail-section"><h4>📖 定义（${merged.definitions.length}条）</h4>`;
                merged.definitions.slice(0, 8).forEach((d, i) => {
                    const pos = d.pos || '';
                    const text = d.text || d || '';
                    html += `<p><strong>${i+1}. [${pos}]</strong> ${text}</p>`;
                });
                if (merged.definitions.length > 8) {
                    html += `<p style="color:#999;font-size:12px;">...还有 ${merged.definitions.length - 8} 条</p>`;
                }
                html += '</div>';
            }

            // 例句
            if (merged.examples && merged.examples.length > 0) {
                html += `<div class="detail-section"><h4>💬 例句（${merged.examples.length}条）</h4>`;
                merged.examples.slice(0, 5).forEach((e, i) => {
                    const exText = typeof e === 'string' ? e : (e.text || '');
                    if (exText) {
                        html += `<p style="font-size:12px;color:#555;font-style:italic;padding:4px 8px;background:#f9f9f9;border-radius:4px;margin-bottom:4px;line-height:1.6;">${i+1}. ${exText}</p>`;
                    }
                });
                if (merged.examples.length > 5) {
                    html += `<p style="color:#999;font-size:12px;">...还有 ${merged.examples.length - 5} 条例句</p>`;
                }
                html += '</div>';
            }

            // 词源
            if (merged.etymology_text) {
                html += '<div class="detail-section"><h4>🌳 词源</h4>';
                html += `<p style="font-size:12px;line-height:1.8;">${merged.etymology_text.substring(0, 500)}${merged.etymology_text.length > 500 ? '...' : ''}</p>`;
                html += '</div>';
            }

            // 分类槽展示
            const relationsBySource = data.relations_by_source || {};
            if (Object.keys(relationsBySource).length > 0) {
                html += '<div class="detail-section"><h4>🗂️ 关系分类槽（按数据源分组）</h4>';
                let totalCount = 0;
                Object.entries(relationsBySource).forEach(([source, categories]) => {
                    let sourceCount = 0;
                    Object.values(categories).forEach(subCats => {
                        Object.values(subCats).forEach(detailCats => {
                            sourceCount += Object.values(detailCats).flat().length;
                        });
                    });
                    totalCount += sourceCount;
                    const badgeClass = source === 'kaikki' ? 'kaikki' : (source === 'wordnet' ? 'wordnet' : 'etymology');
                    html += `<div class="category-slot"><div class="category-header" onclick="toggleCategory(this)"><span><span class="source-badge ${badgeClass}">${source}</span> 关系分类</span><span class="category-count">${sourceCount} 个</span></div><div class="category-content">`;
                    Object.entries(categories).forEach(([cat, subCats]) => {
                        html += `<div class="sub-category"><div class="sub-category-title">${cat}</div><div class="related-words">`;
                        Object.values(subCats).forEach(detailCats => {
                            Object.values(detailCats).forEach(rels => {
                                rels.slice(0, 10).forEach(r => {
                                    html += `<span class="related-word" onclick="jumpToWord('${r.target}')">${r.target}</span>`;
                                });
                            });
                        });
                        html += '</div></div>';
                    });
                    html += '</div></div>';
                });
                html += `<p style="font-size:12px;color:#999;margin-top:8px;">总计 ${totalCount} 个关系</p></div>`;
            }

            content.innerHTML = html;
        } catch (err) {
            console.error('加载详情失败:', err);
            content.innerHTML = '<div style="text-align:center;color:#999;padding:20px;">加载失败，请检查后端服务</div>';
        }
    }

    function toggleCategory(header) { header.nextElementSibling.classList.toggle('show'); }
    function jumpToWord(word) { document.getElementById('searchInput').value = word; searchWord(); }
    function closeDetail() { document.getElementById('detailPanel').classList.remove('show'); }

    // 面包屑导航
    function updateBreadcrumb() {
        const breadcrumb = document.getElementById('breadcrumb');
        if (navigationHistory.length === 0) { breadcrumb.classList.remove('show'); return; }
        breadcrumb.classList.add('show');
        let html = '';
        navigationHistory.forEach((word, index) => {
            if (index > 0) html += '<span class="breadcrumb-separator">›</span>';
            const isCurrent = index === navigationHistory.length - 1;
            html += `<span class="breadcrumb-item ${isCurrent ? 'current' : ''}" onclick="${isCurrent ? '' : `navigateTo(${index})`}">${word}</span>`;
        });
        breadcrumb.innerHTML = html;
    }

    function navigateTo(index) {
        if (index < navigationHistory.length) {
            const word = navigationHistory[index];
            navigationHistory = navigationHistory.slice(0, index + 1);
            updateBreadcrumb();
            document.getElementById('searchInput').value = word;
            loadExploreNetwork(word);
        }
    }

    // 统计
    function updateStats(nodeCount, edgeCount) {
        document.getElementById('statNodes').textContent = nodeCount;
        document.getElementById('statEdges').textContent = edgeCount;
        const avgDegree = nodeCount > 0 ? (2 * edgeCount / nodeCount).toFixed(1) : 0;
        document.getElementById('statDegree').textContent = avgDegree;
        const maxEdges = nodeCount * (nodeCount - 1) / 2;
        const density = maxEdges > 0 ? (edgeCount / maxEdges).toFixed(4) : 0;
        document.getElementById('statDensity').textContent = density;
    }

    // ==================== 底部单词解释面板（中心词详细解释） ====================
    let explainPanelCollapsed = false;

    async function loadWordExplanation(word) {
        const panel = document.getElementById('wordExplainPanel');
        const body = document.getElementById('explainPanelBody');
        document.getElementById('explainPanelWord').textContent = word;
        document.getElementById('explainPanelPhonetic').textContent = '';
        updateVocabBtnState(word);
        body.innerHTML = '<div style="text-align:center;color:#999;padding:30px;">加载中...</div>';

        try {
            const response = await fetch(`${apiBase}/word/${encodeURIComponent(word)}`);
            const data = await response.json();
            const metadata = data.metadata || {};
            const merged = metadata.merged || {};

            // 音标
            if (merged.pronunciation && merged.pronunciation.length > 0) {
                document.getElementById('explainPanelPhonetic').textContent = merged.pronunciation[0];
            }

            let html = '<div class="explain-grid">';

            // ========== 左侧：定义 + 例句 ==========
            html += '<div>';
            if (merged.definitions && merged.definitions.length > 0) {
                html += '<div class="explain-section"><h4>📖 定义与例句</h4>';
                // 词性标签
                if (merged.pos_list && merged.pos_list.length > 0) {
                    html += '<div class="explain-pos-tags">';
                    merged.pos_list.forEach(p => {
                        html += `<span class="explain-pos-tag">${p}</span>`;
                    });
                    html += '</div>';
                }
                merged.definitions.slice(0, 6).forEach((d, i) => {
                    const pos = d.pos || '';
                    const text = d.text || d || '';
                    html += '<div class="explain-def-item">';
                    if (pos) html += `<span class="explain-def-pos">${pos}</span>`;
                    html += `<p class="explain-def-text">${i+1}. ${text}</p>`;
                    // 给这个定义配1-2个例句
                    if (merged.examples && merged.examples.length > 0) {
                        const startIdx = Math.min(i * 2, merged.examples.length - 1);
                        const examples = merged.examples.slice(startIdx, startIdx + 2);
                        examples.forEach(e => {
                            const exText = typeof e === 'string' ? e : (e.text || '');
                            if (exText) html += `<div class="explain-example">${exText}</div>`;
                        });
                    }
                    html += '</div>';
                });
                if (merged.definitions.length > 6) {
                    html += `<p style="color:#999;font-size:11px;text-align:center;">...还有 ${merged.definitions.length - 6} 条定义</p>`;
                }
                html += '</div>';
            }
            html += '</div>';

            // ========== 右侧：一级关系词 + 词源 ==========
            html += '<div>';
            const relationsFlat = data.relations_flat || {};
            if (Object.keys(relationsFlat).length > 0) {
                html += '<div class="explain-section"><h4>🔗 一级关系词</h4>';
                const relTypeMap = {
                    'derivation': '派生词',
                    'synonym': '同义词',
                    'antonym': '反义词',
                    'hypernym': '上位词',
                    'hyponym': '下位词',
                    'inflection': '屈折变化',
                    'related': '相关词',
                    'coordinate': '并列词',
                    'meronym': '部分词',
                    'etymology_relation': '词源关系',
                    'morphophonology': '形态音位',
                };
                // 关系类型颜色（和图谱节点颜色一致）
                const relColorMap = {
                    'derivation': '#8BC8EA',
                    'synonym': '#F4B393',
                    'antonym': '#EAA7B2',
                    'hypernym': '#C9A7E8',
                    'hyponym': '#BDE09A',
                    'inflection': '#94D8C3',
                    'related': '#E1B98F',
                    'coordinate': '#94D4D0',
                    'meronym': '#9BBBF4',
                    'etymology_relation': '#FFD54F',
                    'morphophonology': '#FFB74D',
                };
                const relOrder = ['derivation', 'synonym', 'antonym', 'hypernym', 'hyponym', 'inflection', 'related', 'coordinate', 'meronym', 'etymology_relation', 'morphophonology'];
                relOrder.forEach(relType => {
                    if (relationsFlat[relType] && relationsFlat[relType].length > 0) {
                        const relName = relTypeMap[relType] || relType;
                        const relColor = relColorMap[relType] || '#ccc';
                        const rels = relationsFlat[relType];
                        const groupId = `rel-group-${relType}`;
                        html += '<div class="explain-rel-group">';
                        html += `<div class="explain-rel-title"><span class="explain-rel-color-dot" style="background:${relColor}"></span>${relName} <span class="explain-rel-count">(${rels.length}个)</span></div>`;
                        // 默认显示前15个
                        html += `<div class="explain-rel-words" id="${groupId}-words">`;
                        rels.slice(0, 15).forEach(r => {
                            const target = r.target || r;
                            html += `<span class="explain-rel-word" style="background:${relColor}22;border-color:${relColor}66;color:#333;" onmouseover="this.style.background='${relColor}';this.style.color='#fff';" onmouseout="this.style.background='${relColor}22';this.style.color='#333';" onclick="searchWordFromExplain('${target}')">${target}</span>`;
                        });
                        html += '</div>';
                        // 如果超过15个，加展开/收起按钮
                        if (rels.length > 15) {
                            // 隐藏的额外关系词（默认不显示）
                            html += `<div class="explain-rel-words explain-rel-words-extra" id="${groupId}-extra" style="display:none;margin-top:4px;">`;
                            rels.slice(15).forEach(r => {
                                const target = r.target || r;
                                html += `<span class="explain-rel-word" style="background:${relColor}22;border-color:${relColor}66;color:#333;" onmouseover="this.style.background='${relColor}';this.style.color='#fff';" onmouseout="this.style.background='${relColor}22';this.style.color='#333';" onclick="searchWordFromExplain('${target}')">${target}</span>`;
                            });
                            html += '</div>';
                            // 展开/收起按钮
                            html += `<p class="explain-rel-toggle" id="${groupId}-toggle" onclick="toggleRelGroup('${groupId}')">▼ 展开全部（还有 ${rels.length - 15} 个）</p>`;
                        }
                        html += '</div>';
                    }
                });
                html += '</div>';
            }

            // 词源
            if (merged.etymology_text) {
                html += '<div class="explain-section"><h4>🌳 词源</h4>';
                html += `<div class="explain-etymology">${merged.etymology_text.substring(0, 300)}${merged.etymology_text.length > 300 ? '...' : ''}</div>`;
                html += '</div>';
            }
            html += '</div>';

            html += '</div>';  // explain-grid

            // 如果什么都没有
            if (!html || html === '<div class="explain-grid"></div>') {
                html = '<div class="explain-empty">未找到该单词的详细信息</div>';
            }

            body.innerHTML = html;
        } catch (err) {
            console.error('加载单词解释失败:', err);
            body.innerHTML = '<div style="text-align:center;color:#999;padding:30px;">加载失败，请检查后端服务</div>';
        }
    }

    function toggleExplainPanel() {
        const panel = document.getElementById('wordExplainPanel');
        explainPanelCollapsed = !explainPanelCollapsed;
        if (explainPanelCollapsed) {
            panel.classList.add('collapsed');
        } else {
            panel.classList.remove('collapsed');
        }
    }

    // ==================== 拖拽调整面板高度（整个头部都可拖拽） ====================
    let explainResizing = false;
    let explainResizeStartY = 0;
    let explainResizeStartHeight = 0;
    let explainResizeMoved = false;
    const EXPLAIN_RESIZE_THRESHOLD = 5;  // 移动超过5px才认为是拖拽

    function initExplainPanelResize() {
        const header = document.querySelector('.explain-panel-header');
        const body = document.getElementById('explainPanelBody');
        const toggleBtn = document.getElementById('explainPanelToggle');
        if (!header || !body) return;

        // toggle按钮点击只触发折叠，不触发拖拽
        if (toggleBtn) {
            toggleBtn.addEventListener('mousedown', (e) => {
                e.stopPropagation();
            });
            toggleBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                toggleExplainPanel();
            });
        }

        // 辅助函数：获取事件的Y坐标（兼容鼠标和触摸）
        function getEventY(e) {
            if (e.touches && e.touches.length > 0) return e.touches[0].clientY;
            if (e.changedTouches && e.changedTouches.length > 0) return e.changedTouches[0].clientY;
            return e.clientY;
        }

        // 开始拖拽（鼠标+触摸通用）
        function startExplainResize(e) {
            if (e.target === toggleBtn) return;
            e.preventDefault();
            explainResizing = true;
            explainResizeMoved = false;
            explainResizeStartY = getEventY(e);
            explainResizeStartHeight = body.offsetHeight;
            header.classList.add('dragging');
            document.body.style.userSelect = 'none';
        }

        // 拖拽中（鼠标+触摸通用）
        function moveExplainResize(e) {
            if (!explainResizing) return;
            e.preventDefault();
            const deltaY = explainResizeStartY - getEventY(e);
            if (Math.abs(deltaY) > EXPLAIN_RESIZE_THRESHOLD) {
                explainResizeMoved = true;
            }
            if (!explainResizeMoved) return;
            let newHeight = explainResizeStartHeight + deltaY;
            const minHeight = window.innerHeight * 0.15;
            const maxHeight = window.innerHeight * 0.8;
            newHeight = Math.max(minHeight, Math.min(maxHeight, newHeight));
            body.style.height = newHeight + 'px';
        }

        // 结束拖拽（鼠标+触摸通用）
        function endExplainResize(e) {
            if (!explainResizing) return;
            const wasDragging = explainResizeMoved;
            explainResizing = false;
            explainResizeMoved = false;
            header.classList.remove('dragging');
            document.body.style.userSelect = '';
            if (!wasDragging && e.target !== toggleBtn) {
                toggleExplainPanel();
            }
        }

        // 绑定鼠标事件
        header.addEventListener('mousedown', startExplainResize);
        document.addEventListener('mousemove', moveExplainResize);
        document.addEventListener('mouseup', endExplainResize);

        // 绑定触摸事件（手机端）
        header.addEventListener('touchstart', startExplainResize, { passive: false });
        document.addEventListener('touchmove', moveExplainResize, { passive: false });
        document.addEventListener('touchend', endExplainResize);
    }

    // 页面加载完成后初始化拖拽功能
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initExplainPanelResize);
    } else {
        initExplainPanelResize();
    }

    // 展开/收起关系词分组
    function toggleRelGroup(groupId) {
        const extraEl = document.getElementById(groupId + '-extra');
        const toggleEl = document.getElementById(groupId + '-toggle');
        if (!extraEl || !toggleEl) return;
        if (extraEl.style.display === 'none') {
            extraEl.style.display = 'flex';
            toggleEl.innerHTML = '▲ 收起';
        } else {
            extraEl.style.display = 'none';
            const count = extraEl.querySelectorAll('.explain-rel-word').length;
            toggleEl.innerHTML = `▼ 展开全部（还有 ${count} 个）`;
        }
    }

    function searchWordFromExplain(word) {
        document.getElementById('searchInput').value = word;
        searchWord();
    }

    // ==================== 导出功能 ====================
