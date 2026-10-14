    // 全局状态
    let graph = null;
    let currentMode = 'explore';
    let currentLayout = 'networkx';
    let currentWord = '';
    let selectedNode = null;
    let navigationHistory = [];
    let apiBase = '/api';
    let allNodes = {};
    let allEdges = [];

    // 节点类型颜色映射（词素和词源区分开）
    const typeColors = {
        word: '#9EACEA',           // 中心词：紫色
        synonym: '#F4B393',        // 同义词：橙粉色
        antonym: '#EAA7B2',        // 反义词：粉色
        derivation: '#8BC8EA',     // 派生词：蓝色
        inflection: '#94D8C3',     // 屈折变化：青绿色
        morphophonology: '#FFB74D',// 形态音位/词素：橙色
        hypernym: '#C9A7E8',       // 上位词：浅紫色
        hyponym: '#BDE09A',        // 下位词：浅绿色
        meronym: '#E1B98F',        // 部分词：棕色
        coordinate: '#BA68C8',     // 并列词：深紫色
        related: '#A3D5E8',        // 相关词：浅蓝色
        etymology_relation: '#FFD54F', // 词源关系：金黄色
        etymology: '#FFD54F',      // 词源：金黄色
        pie_root: '#FF8A65',       // PIE词根：琥珀色
        root: '#FF8A65',           // 词根：琥珀色
        prefix: '#FFB74D',         // 前缀：橙色（词素）
        suffix: '#BA68C8',         // 后缀：深紫色（词素）
        cognate: '#FFD54F',        // 同源词：金黄色（词源）
        morpheme: '#FFB74D',       // 词素：橙色
        phrase_part: '#999999',    // 短语包含关系：灰色（虚线）
    };

    const typeNames = {
        word: '单词', synonym: '同义词', antonym: '反义词', derivation: '派生词',
        inflection: '屈折变化', morphophonology: '形态音位', hypernym: '上位词',
        hyponym: '下位词', meronym: '部分词', coordinate: '并列词', related: '相关词',
        etymology_relation: '词源关系', etymology: '词源', morpheme: '词素',
        prefix: '前缀', suffix: '后缀', root: '词根', cognate: '同源词', pie_root: 'PIE词根',
        phrase_part: '短语包含',
    };

    // Combo 分组配置：哪些 nodeType 属于哪个 combo
    const comboTypeMap = {
        derivation: 'derivation',           // 派生词
        synonym: 'synonym',                 // 同义词
        antonym: 'antonym',                 // 反义词
        hypernym: 'hypernym',               // 上位词
        hyponym: 'hyponym',                 // 下位词
        related: 'related',                 // 相关词
        inflection: 'inflection',           // 屈折变化
        meronym: 'meronym',                 // 部分词
        coordinate: 'coordinate',           // 并列词
        // 词素组
        morphophonology: 'morpheme',        // 形态音位
        prefix: 'morpheme',                 // 前缀
        suffix: 'morpheme',                 // 后缀
        morpheme: 'morpheme',               // 词素
        // 词源组
        etymology: 'etymology',             // 词源
        etymology_relation: 'etymology',   // 词源关系
        cognate: 'etymology',               // 同源词
        root: 'etymology',                  // 词根
        pie_root: 'etymology',              // PIE词根
        // word（中心词）不属于任何 combo，在最外层
    };

    // Combo 样式配置
    const comboStyles = {
        derivation: { label: '派生词', fill: 'rgba(139,200,234,0.08)', stroke: '#8BC8EA' },
        synonym: { label: '同义词', fill: 'rgba(244,179,147,0.08)', stroke: '#F4B393' },
        antonym: { label: '反义词', fill: 'rgba(234,167,178,0.08)', stroke: '#EAA7B2' },
        hypernym: { label: '上位词', fill: 'rgba(201,167,232,0.08)', stroke: '#C9A7E8' },
        hyponym: { label: '下位词', fill: 'rgba(189,224,154,0.08)', stroke: '#BDE09A' },
        related: { label: '相关词', fill: 'rgba(225,185,143,0.08)', stroke: '#E1B98F' },
        inflection: { label: '屈折变化', fill: 'rgba(148,216,195,0.08)', stroke: '#94D8C3' },
        morpheme: { label: '词素', fill: 'rgba(255,183,77,0.08)', stroke: '#FFB74D' },
        etymology: { label: '词源', fill: 'rgba(255,213,79,0.08)', stroke: '#FFD54F' },
        meronym: { label: '部分词', fill: 'rgba(225,185,143,0.08)', stroke: '#E1B98F' },
        coordinate: { label: '并列词', fill: 'rgba(186,104,200,0.08)', stroke: '#BA68C8' },
    };

    // 图谱初始化（Cytoscape.js 版本）
    function initGraph() {
        const container = document.getElementById('graph');

        // 手动注册 fcose 布局（防止 CDN 加载顺序问题导致注册失败）
        try {
            // fcose 库可能暴露的全局变量名
            const fcoseLib = window.cytoscapeFcose || window.fcose || window.cytoscapeFcos;
            if (fcoseLib && typeof cytoscape !== 'undefined' && typeof cytoscape.use === 'function') {
                cytoscape.use(fcoseLib);
                console.log('[init] fcose 手动注册成功');
            } else {
                console.warn('[init] fcose 库未找到，自组织布局将不可用');
            }
        } catch (e) {
            console.warn('[init] fcose 注册失败:', e);
        }

        // 检查 fcose 布局是否真的可用
        let fcoseAvailable = false;
        try {
            // 创建一个临时的 cytoscape 实例来测试布局
            const testCy = cytoscape({ headless: true, elements: [] });
            const testLayout = testCy.layout({ name: 'fcose' });
            if (testLayout && typeof testLayout.run === 'function') {
                fcoseAvailable = true;
                console.log('[init] fcose 布局可用');
            }
            testCy.destroy();
        } catch (e) {
            console.warn('[init] fcose 布局不可用:', e);
        }

        // 如果 fcose 不可用，把"自组织"按钮改成"力导向"（用内置的 cose 布局）
        if (!fcoseAvailable) {
            const fcoseBtn = document.querySelector('.layout-tab[data-layout="fcose"]');
            if (fcoseBtn) {
                fcoseBtn.textContent = '力导向';
                fcoseBtn.dataset.layout = 'force';  // 改成内置的 force 布局
                console.log('[init] 自组织按钮已改为力导向布局（内置 cose）');
            }
        }

        graph = cytoscape({
            container: container,
            elements: [],
            style: [
                // 默认节点样式
                {
                    selector: 'node',
                    style: {
                        'shape': 'round-rectangle',
                        'background-color': '#9EACEA',
                        'border-width': '2px',
                        'border-color': '#fff',
                        'label': 'data(label)',
                        'color': '#fff',
                        'text-valign': 'center',
                        'text-halign': 'center',
                        'font-size': '14px',
                        'font-weight': '500',
                        'width': '80px',
                        'height': '28px',
                        'padding': '4px',
                        'text-wrap': 'wrap',
                        'text-max-width': '180px',
                    }
                },
                // 中心词样式
                {
                    selector: 'node[is_center = "true"]',
                    style: {
                        'background-color': '#667eea',
                        'border-width': '4px',
                        'border-color': '#667eea',
                        'font-size': '16px',
                        'font-weight': '700',
                        'width': '100px',
                        'height': '36px',
                    }
                },
                // 选中状态
                {
                    selector: 'node:selected',
                    style: {
                        'border-color': '#ff4d4f',
                        'border-width': '5px',
                        'shadow-color': 'rgba(255,77,79,0.4)',
                        'shadow-blur': '8px',
                        'shadow-opacity': '1',
                    }
                },
                // 默认边样式
                {
                    selector: 'edge',
                    style: {
                        'curve-style': 'bezier',
                        'line-color': '#ccc',
                        'width': '1px',
                        'target-arrow-shape': 'triangle',
                        'target-arrow-color': '#ccc',
                        'label': 'data(label)',
                        'font-size': '9px',
                        'color': '#999',
                        'text-background-color': '#fff',
                        'text-background-opacity': '0.85',
                        'text-background-padding': '2px',
                        'text-background-shape': 'roundrectangle',
                        'opacity': '0.7',
                    }
                },
                // 悬停样式
                {
                    selector: 'node:hover',
                    style: {
                        'border-color': '#1890ff',
                        'border-width': '3px',
                    }
                },
            ],
            layout: {
                name: 'cose',
                animate: true,
                animationDuration: 600,
                nodeRepulsion: 20000,
                idealEdgeLength: 150,
                edgeElasticity: 80,
                gravity: 1.2,
                numIter: 2000,
                initialTemp: 200,
                coolingFactor: 0.95,
                minTemp: 1.0,
                nodeOverlap: 20,
            },
            wheelSensitivity: 0.2,
            minZoom: 0.05,
            maxZoom: 5,
            selectionType: 'single',
            // ==================== 渲染性能优化（大规模图不卡） ====================
            hideEdgesOnViewport: true,      // 拖动/缩放时隐藏边，只显示节点，大幅提升性能
            hideLabelsOnViewport: true,     // 拖动/缩放时隐藏标签，只显示节点轮廓
            textureOnViewport: true,         // 拖动/缩放时使用静态纹理，代替实时重绘
            motionBlur: true,                // 拖动时使用运动模糊，更流畅
            motionBlurOpacity: 0.2,          // 运动模糊透明度
            // ====================================================================
        });

        // 自动性能模式：根据节点数量动态调整渲染配置
        function updatePerformanceMode() {
            if (!graph) return;
            const nodeCount = graph.nodes().length;

            if (nodeCount > 500) {
                // 大规模：强性能模式
                graph.style()
                    .selector('edge')
                    .style({
                        'opacity': 0.3,  // 降低边的透明度，减少渲染负载
                        'width': 1,
                    })
                    .update();
            } else if (nodeCount > 200) {
                // 中等规模：平衡模式
                graph.style()
                    .selector('edge')
                    .style({
                        'opacity': 0.5,
                        'width': 1.5,
                    })
                    .update();
            } else {
                // 小规模：高质量模式
                graph.style()
                    .selector('edge')
                    .style({
                        'opacity': 0.7,
                        'width': 2,
                    })
                    .update();
            }
        }

        // 节点点击事件
        graph.on('tap', 'node', (evt) => {
            const node = evt.target;
            const data = node.data();
            selectedNode = data;
            // 清除所有选中，再选中当前节点
            graph.elements().unselect();
            node.select();
            showNodeDetail(data.id);
        });

        // 节点双击事件（扩展节点）
        graph.on('dbltap', 'node', (evt) => {
            const node = evt.target;
            const data = node.data();
            if (currentMode === 'explore') expandNode(data.id);
        });

        // ==================== 物理模式（连锁碰撞） ====================
        let physicsModeEnabled = false;  // 物理模式开关，默认关闭
        let physicsAnimationId = null;    // requestAnimationFrame 的 ID
        let physicsDraggingNodeId = null; // 当前正在拖动的节点 ID

        // 切换物理模式
        function togglePhysicsMode() {
            physicsModeEnabled = !physicsModeEnabled;
            const btn = document.getElementById('physicsBtn');
            if (physicsModeEnabled) {
                btn.style.background = '#667eea';
                btn.style.color = '#fff';
                btn.style.borderColor = '#667eea';
                showTooltip('物理模式已开启：节点会自动产生连锁碰撞，始终保持不重叠');
                // 启动持续碰撞检测循环
                startPhysicsLoop();
            } else {
                btn.style.background = '#f0f0f0';
                btn.style.color = '#333';
                btn.style.borderColor = '#ddd';
                // 停止碰撞检测循环
                stopPhysicsLoop();
                showTooltip('物理模式已关闭');
            }
        }

        // 启动物理碰撞循环
        function startPhysicsLoop() {
            if (physicsAnimationId) return;  // 已经在运行了

            function loop() {
                if (!physicsModeEnabled) return;
                runPhysicsCollision();
                physicsAnimationId = requestAnimationFrame(loop);
            }
            physicsAnimationId = requestAnimationFrame(loop);
        }

        // 停止物理碰撞循环
        function stopPhysicsLoop() {
            if (physicsAnimationId) {
                cancelAnimationFrame(physicsAnimationId);
                physicsAnimationId = null;
            }
        }

        // 运行一次连锁碰撞检测（核心函数）
        function runPhysicsCollision() {
            const allNodes = graph.nodes();
            if (allNodes.length < 2) return;

            // 收集所有节点的位置和尺寸
            const nodeData = allNodes.map(n => ({
                id: n.id(),
                x: n.position('x'),
                y: n.position('y'),
                w: n.width() || 80,
                h: n.height() || 30,
                isDragging: n.id() === physicsDraggingNodeId,
            }));

            // 用队列实现连锁碰撞
            // 先找出所有重叠的节点对，然后逐步推开
            const maxIterations = 30;  // 最大迭代次数
            let moved = false;

            for (let iter = 0; iter < maxIterations; iter++) {
                let iterMoved = false;

                // 遍历所有节点对，检测重叠
                for (let i = 0; i < nodeData.length; i++) {
                    for (let j = i + 1; j < nodeData.length; j++) {
                        const a = nodeData[i];
                        const b = nodeData[j];

                        // 计算重叠
                        const dx = b.x - a.x;
                        const dy = b.y - a.y;
                        const minDistX = (a.w + b.w) / 2 + 8;  // 8px 间距
                        const minDistY = (a.h + b.h) / 2 + 8;
                        const overlapX = minDistX - Math.abs(dx);
                        const overlapY = minDistY - Math.abs(dy);

                        if (overlapX > 0 && overlapY > 0) {
                            // 有重叠，推开
                            iterMoved = true;
                            moved = true;

                            // 计算推开方向
                            let dirX = dx;
                            let dirY = dy;
                            const len = Math.sqrt(dirX * dirX + dirY * dirY);
                            if (len < 0.001) {
                                // 完全重合，随机方向
                                dirX = Math.random() - 0.5;
                                dirY = Math.random() - 0.5;
                            } else {
                                dirX /= len;
                                dirY /= len;
                            }

                            // 推开距离（取较小的重叠量，确保沿最短路径推开）
                            const pushDist = Math.min(overlapX, overlapY) * 0.5;  // 每个节点移动一半

                            // 拖动中的节点不移动，另一个节点移动全部距离
                            if (a.isDragging && !b.isDragging) {
                                b.x += dirX * pushDist * 2;
                                b.y += dirY * pushDist * 2;
                            } else if (!a.isDragging && b.isDragging) {
                                a.x -= dirX * pushDist * 2;
                                a.y -= dirY * pushDist * 2;
                            } else if (!a.isDragging && !b.isDragging) {
                                // 两个都不是拖动节点，各移动一半
                                a.x -= dirX * pushDist;
                                a.y -= dirY * pushDist;
                                b.x += dirX * pushDist;
                                b.y += dirY * pushDist;
                            }
                            // 如果两个都是拖动节点（不可能），都不移动
                        }
                    }
                }

                if (!iterMoved) break;  // 这一轮没有移动，说明没有重叠了
            }

            // 应用新位置到图中
            if (moved) {
                nodeData.forEach(nd => {
                    if (nd.isDragging) return;  // 拖动中的节点不更新位置（由 Cytoscape 控制）
                    const node = graph.getElementById(nd.id);
                    if (node) {
                        node.position({ x: nd.x, y: nd.y });
                    }
                });
            }
        }

        // 记录正在拖动的节点
        graph.on('grab', 'node', (evt) => {
            if (!physicsModeEnabled) return;
            physicsDraggingNodeId = evt.target.id();
        });

        graph.on('free', 'node', (evt) => {
            physicsDraggingNodeId = null;
        });

        // 暴露到全局作用域，让 HTML 的 onclick 可以调用
        window.togglePhysicsMode = togglePhysicsMode;
        // ==================== 物理模式结束 ====================

        // 节点悬停事件（显示完整短语 tooltip）
        const nodeTooltip = document.getElementById('nodeTooltip');
        graph.on('mouseover', 'node', (evt) => {
            const node = evt.target;
            const label = node.data('label');
            const nodeType = node.data('nodeType');
            const typeName = typeNames[nodeType] || nodeType || '';
            nodeTooltip.innerHTML = `<div style="font-weight:600;margin-bottom:4px;">${label}</div><div style="opacity:0.7;font-size:11px;">类型：${typeName}</div>`;
            nodeTooltip.classList.add('show');
        });
        graph.on('mouseout', 'node', () => {
            nodeTooltip.classList.remove('show');
        });
        graph.on('mousemove', 'node', (evt) => {
            const rect = document.getElementById('graph').getBoundingClientRect();
            const x = evt.originalEvent.clientX - rect.left + 12;
            const y = evt.originalEvent.clientY - rect.top + 12;
            nodeTooltip.style.left = x + 'px';
            nodeTooltip.style.top = y + 'px';
        });

        // 窗口大小变化
        window.addEventListener('resize', () => {
            if (!graph || graph.destroyed()) return;
            graph.resize();
            graph.fit(undefined, 40);
        });
    }

    // Cytoscape.js 布局配置
    function getLayoutConfig(layout) {
        switch (layout) {
            case 'force':
                return {
                    name: 'cose',
                    animate: true,
                    animationDuration: 800,
                    randomize: false,              // 关键：使用节点的初始位置（聚类初始位置）
                    nodeRepulsion: 20000,          // 节点斥力（增大，让同区域内节点散开）
                    idealEdgeLength: 150,           // 边的理想长度（增大，让节点更散开）
                    edgeElasticity: 100,            // 边的弹性（增大，让边更短）
                    gravity: 1.2,                   // 重力（稍微减小，让整体更散开）
                    numIter: 2000,                  // 迭代次数（增大，布局更稳定）
                    initialTemp: 200,
                    coolingFactor: 0.95,
                    minTemp: 1.0,
                    nodeOverlap: 20,                // 节点重叠防止（增大，防重叠）
                };
            case 'fcose':
                // fcose 布局：快速力导向，内置自组织聚类+防重叠
                return {
                    name: 'fcose',
                    animate: true,
                    animationDuration: 1000,
                    quality: 'draft',  // 用 draft 质量，避免谱布局(spectral layout)报错
                    randomize: true,
                    // 力导向参数（调大斥力和边长度，减少重叠）
                    nodeRepulsion: function(node) { return 12000; },  // 增大节点斥力
                    idealEdgeLength: function(edge) { return 120; },   // 增大边的理想长度
                    edgeElasticity: function(edge) { return 0.45; },
                    nestingFactor: 0.1,
                    gravity: 0.25,
                    numIter: 800,  // 迭代次数
                    tile: true,
                    tilingPaddingVertical: 15,
                    tilingPaddingHorizontal: 15,
                    gravityRange: 3.8,
                    gravityCompound: 1,
                    gravityRangeCompound: 1.5,
                    initialEnergyOnIncremental: 0.3,
                    nodeSeparation: 100,  // 增大节点间距
                    piTol: 1e-7,
                };
            case 'cluster':
                // 聚类布局：直接用预设位置，同类型节点整整齐齐聚在一起
                return {
                    name: 'preset',
                    animate: true,
                    animationDuration: 600,
                    // 从节点的 data 里取预设位置（存在 presetX/presetY 里，不会被其他布局改变）
                    positions: function(node) {
                        return {
                            x: node.data('presetX') || 0,
                            y: node.data('presetY') || 0
                        };
                    },
                };
            case 'tree':
                return {
                    name: 'breadthfirst',
                    directed: true,
                    padding: 30,
                    spacingFactor: 1.2,
                    animate: true,
                    animationDuration: 500,
                    roots: undefined,
                };
            case 'mindmap':
                return {
                    name: 'breadthfirst',
                    directed: true,
                    padding: 30,
                    spacingFactor: 1.5,
                    animate: true,
                    animationDuration: 500,
                    circle: false,
                    grid: false,
                };
            case 'circular':
                return {
                    name: 'circle',
                    padding: 30,
                    spacingFactor: 1,
                    animate: true,
                    animationDuration: 500,
                    sort: (a, b) => {
                        const aType = a.data('nodeType') || '';
                        const bType = b.data('nodeType') || '';
                        return aType.localeCompare(bType);
                    },
                };
            default:
                return { name: 'cose' };
        }
    }

    // 模式切换
    function switchMode(mode) {
        currentMode = mode;
        document.querySelectorAll('.mode-tab').forEach(tab => {
            tab.classList.toggle('active', tab.dataset.mode === mode);
        });
        showTooltip(mode === 'explore' ? '探索模式：点击节点查看详情，双击节点扩展' : '全图模式：一键生成完整知识网络');
    }

    // 布局切换（Cytoscape.js 版本）
    function switchLayout(layout) {
        currentLayout = layout;
        document.querySelectorAll('.layout-tab').forEach(tab => {
            tab.classList.toggle('active', tab.dataset.layout === layout);
        });
        if (graph && Object.keys(allNodes).length > 0) {
            // 走统一的布局函数，处理降级和错误
            if (layout === 'networkx') {
                // networkx 布局需要重新调用后端，走 renderGraph
                renderGraph(true);
            } else {
                runLocalLayout(layout, true);
            }
        }
    }

    // 控制参数
    function updateDepth() { document.getElementById('depthValue').textContent = document.getElementById('depthSlider').value; }
    function updateBreadth() { document.getElementById('breadthValue').textContent = document.getElementById('breadthSlider').value; }
    function updateMaxNodes() { document.getElementById('maxNodesValue').textContent = document.getElementById('maxNodesSlider').value; }

    // 节点筛选（Cytoscape.js 版本）
    function updateFilters() {
        if (!graph) return;
        const filters = {
            word: document.getElementById('filter_word').checked,
            synonym: document.getElementById('filter_synonym').checked,
            antonym: document.getElementById('filter_antonym').checked,
            derivation: document.getElementById('filter_derivation').checked,
            inflection: document.getElementById('filter_inflection').checked,
            hypernym: document.getElementById('filter_hypernym').checked,
            hyponym: document.getElementById('filter_hyponym').checked,
            related: document.getElementById('filter_related').checked,
            morpheme: document.getElementById('filter_morpheme').checked,
            etymology: document.getElementById('filter_etymology').checked,
        };

        // 词素类型列表
        const morphemeTypes = ['morphophonology', 'prefix', 'suffix', 'morpheme'];
        // 词源类型列表
        const etymologyTypes = ['etymology', 'etymology_relation', 'cognate', 'root', 'pie_root'];

        // Cytoscape.js 用 nodes() 获取所有节点，然后逐个显示/隐藏
        graph.nodes().forEach(node => {
            const type = node.data('nodeType') || 'word';
            const isCenter = node.data('is_center');
            let visible = false;
            if (type === 'word' || isCenter) visible = filters.word;
            else if (type === 'synonym') visible = filters.synonym;
            else if (type === 'antonym') visible = filters.antonym;
            else if (type === 'derivation') visible = filters.derivation;
            else if (type === 'inflection') visible = filters.inflection;
            else if (type === 'hypernym') visible = filters.hypernym;
            else if (type === 'hyponym') visible = filters.hyponym;
            else if (type === 'related') visible = filters.related;
            else if (morphemeTypes.includes(type)) visible = filters.morpheme;
            else if (etymologyTypes.includes(type)) visible = filters.etymology;
            else visible = true;

            if (visible) {
                node.show();
                // 同时显示连接的边
                node.connectedEdges().show();
            } else {
                node.hide();
                // 隐藏连接的边（如果另一端也隐藏了）
                node.connectedEdges().forEach(edge => {
                    const source = edge.source();
                    const target = edge.target();
                    if (source.hidden() || target.hidden()) {
                        edge.hide();
                    }
                });
            }
        });
    }

    // 全选/全不选所有筛选
    function selectAllFilters(checked) {
        const filterIds = [
            'filter_word', 'filter_synonym', 'filter_antonym', 'filter_derivation',
            'filter_inflection', 'filter_hypernym', 'filter_hyponym', 'filter_related',
            'filter_morpheme', 'filter_etymology'
        ];
        filterIds.forEach(id => {
            const checkbox = document.getElementById(id);
            if (checkbox) checkbox.checked = checked;
        });
        updateFilters();
    }

    // 语音输入功能
    let recognition = null;
    let isRecording = false;
    let finalTranscript = '';  // 保存最终的识别结果

    // 初始化语音识别
    function initVoiceRecognition() {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            console.warn('当前浏览器不支持语音识别');
            const voiceBtn = document.getElementById('voiceBtn');
            if (voiceBtn) {
                voiceBtn.style.opacity = '0.3';
                voiceBtn.title = '当前浏览器不支持语音识别，请使用 Chrome、Edge 或 Safari';
            }
            return false;
        }
        recognition = new SpeechRecognition();
        recognition.lang = 'en-US';  // 英语识别（因为要输入英语单词）
        recognition.continuous = true;  // 连续识别，不自动停止
        recognition.interimResults = true;  // 返回中间结果，实时显示
        recognition.maxAlternatives = 1;

        recognition.onresult = function(event) {
            let interimTranscript = '';
            for (let i = event.resultIndex; i < event.results.length; i++) {
                const transcript = event.results[i][0].transcript;
                if (event.results[i].isFinal) {
                    finalTranscript += transcript + ' ';
                } else {
                    interimTranscript += transcript;
                }
            }
            // 实时显示在搜索框里（最终结果 + 中间结果）
            const displayText = (finalTranscript + interimTranscript).trim();
            document.getElementById('searchInput').value = displayText;
        };

        recognition.onerror = function(event) {
            console.error('语音识别错误:', event.error);
            stopVoiceInput();
            if (event.error === 'not-allowed') {
                showTooltip('请允许浏览器使用麦克风');
            } else if (event.error === 'no-speech') {
                showTooltip('没有检测到语音，请再试一次');
            } else if (event.error === 'audio-capture') {
                showTooltip('没有检测到麦克风设备');
            } else {
                showTooltip('语音识别失败，请再试一次');
            }
        };

        recognition.onend = function() {
            // 如果还在录音状态，自动重启（连续识别模式下，浏览器可能会自动停止，需要重启）
            if (isRecording) {
                try {
                    recognition.start();
                } catch (e) {}
            } else {
                // 用户手动停止了，处理最终结果
                processSearchVoiceResult();
            }
        };

        return true;
    }

    // 处理搜索框语音识别结果
    function processSearchVoiceResult() {
        let transcript = finalTranscript.trim();
        console.log('语音识别最终结果:', transcript);
        if (!transcript) {
            showTooltip('没有识别到语音内容');
            return;
        }
        // 去掉末尾的标点符号（句号、问号、感叹号、逗号、顿号等）
        transcript = transcript.replace(/[。？！，、；：,.!?;:]+$/g, '');
        // 去掉所有标点符号，只保留字母、数字、空格、连字符和撇号（英语单词）
        transcript = transcript.replace(/[^\w\s\-']/g, '');
        // 去掉首尾空格，合并多个空格
        transcript = transcript.replace(/\s+/g, ' ').trim();
        console.log('语音识别处理后:', transcript);
        // 填入搜索框
        document.getElementById('searchInput').value = transcript;
        // 自动搜索
        setTimeout(() => {
            searchWord();
        }, 300);
    }

    // 切换语音输入
    function toggleVoiceInput() {
        if (!recognition) {
            const supported = initVoiceRecognition();
            if (!supported) {
                showTooltip('当前浏览器不支持语音识别，请使用 Chrome、Edge 或 Safari');
                return;
            }
        }
        if (isRecording) {
            stopVoiceInput();
        } else {
            startVoiceInput();
        }
    }

    // 开始语音输入
    function startVoiceInput() {
        if (!recognition) return;
        try {
            finalTranscript = '';  // 清空之前的结果
            document.getElementById('searchInput').value = '';  // 清空搜索框
            recognition.start();
            isRecording = true;
            const voiceBtn = document.getElementById('voiceBtn');
            const voiceHint = document.getElementById('voiceHint');
            if (voiceBtn) voiceBtn.classList.add('recording');
            if (voiceHint) {
                voiceHint.style.display = 'block';
                voiceHint.textContent = '🎙️ 正在聆听... 说完后再次点击按钮停止';
            }
        } catch (e) {
            console.error('启动语音识别失败:', e);
            showTooltip('启动语音识别失败，请再试一次');
        }
    }

    // 停止语音输入
    function stopVoiceInput() {
        if (recognition && isRecording) {
            try {
                recognition.stop();
            } catch (e) {}
        }
        isRecording = false;
        const voiceBtn = document.getElementById('voiceBtn');
        const voiceHint = document.getElementById('voiceHint');
        if (voiceBtn) voiceBtn.classList.remove('recording');
        if (voiceHint) voiceHint.style.display = 'none';
    }

    // 页面加载完成后初始化语音识别
    document.addEventListener('DOMContentLoaded', function() {
        initVoiceRecognition();
    });

    // 搜索
    function searchWord() {
        const word = document.getElementById('searchInput').value.trim().toLowerCase();
        if (!word) { showTooltip('请输入单词'); return; }
        currentWord = word;
        navigationHistory = [word];
        updateBreadcrumb();
        saveSearchHistory(word);  // 保存搜索历史
        if (currentMode === 'explore') loadExploreNetwork(word);
        else loadFullNetwork(word);
        // 搜索后更新底部解释面板（中心词详细解释）
        setTimeout(() => loadWordExplanation(word), 300);
    }

    function searchFullNetwork() {
        const word = document.getElementById('searchInput').value.trim().toLowerCase();
        if (!word) { showTooltip('请输入单词'); return; }
        currentWord = word;
        navigationHistory = [word];
        updateBreadcrumb();
        loadFullNetwork(word);
    }

    // 探索模式：加载1跳网络
    async function loadExploreNetwork(word) {
        showLoading(true);
        try {
            const maxNodes = document.getElementById('breadthSlider').value;
            const response = await fetch(`${apiBase}/word/${encodeURIComponent(word)}/network?max_nodes=${maxNodes}`);
            const data = await response.json();
            allNodes = {};
            allEdges = [];
            data.nodes.forEach(n => { allNodes[n.id] = n; });
            allEdges = data.edges;
            renderGraph();
            updateStats(data.node_count, data.edge_count);
            showLoading(false);
            showTooltip(`已加载 ${data.node_count} 个节点，${data.edge_count} 条边。双击节点可继续扩展`);
        } catch (err) {
            console.error('加载网络失败:', err);
            showLoading(false);
            showTooltip('加载失败，请检查后端服务是否启动');
        }
    }

    // 全图模式：BFS多跳扩展
    async function loadFullNetwork(word) {
        showLoading(true);
        const startTime = Date.now();
        try {
            const maxDepth = document.getElementById('depthSlider').value;
            const maxBreadth = document.getElementById('breadthSlider').value;
            const maxNodes = document.getElementById('maxNodesSlider').value;
            const response = await fetch(`${apiBase}/word/${encodeURIComponent(word)}/full_network?max_depth=${maxDepth}&max_breadth=${maxBreadth}&max_nodes=${maxNodes}`);
            const data = await response.json();
            allNodes = {};
            allEdges = [];
            data.nodes.forEach(n => { allNodes[n.id] = n; });
            allEdges = data.edges;
            renderGraph(true);  // 自动适应视图
            updateStats(data.node_count, data.edge_count);
            showLoading(false);
            const elapsed = ((Date.now() - startTime) / 1000).toFixed(1);
            if (data.truncated) {
                showTooltip(`全图生成完成：${data.node_count} 个节点（已达上限，部分节点未显示，可调大"全图最大节点数"），耗时 ${elapsed}s`);
            } else {
                showTooltip(`全图生成完成：${data.node_count} 个节点，${data.edge_count} 条边（深度${maxDepth}，广度${maxBreadth}），耗时 ${elapsed}s`);
            }
            // 全图模式：延迟再做一次视图适应，确保布局稳定后能看到完整的图
            setTimeout(() => {
                if (graph) graph.fit(undefined, 50);
            }, 1500);
        } catch (err) {
            console.error('加载全图失败:', err);
            showLoading(false);
            showTooltip('加载失败，请检查后端服务是否启动');
        }
    }

    // 探索模式：扩展节点（增量添加）
    async function expandNode(word) {
        if (currentMode !== 'explore') { showTooltip('当前是全图模式，请切换到探索模式'); return; }
        showLoading(true);
        try {
            // 保存被点击节点的位置（新节点围绕它展开）
            const clickedNode = graph.getElementById(word);
            if (!clickedNode || clickedNode.length === 0) {
                showLoading(false);
                showTooltip('找不到被点击的节点');
                return;
            }
            const clickedPos = clickedNode.position();
            const clickedDepth = clickedNode.data('depth') || 1;

            const maxNodesPerNode = document.getElementById('breadthSlider').value;
            const maxTotalNodes = parseInt(document.getElementById('maxNodesSlider').value);
            const response = await fetch(`${apiBase}/word/${encodeURIComponent(word)}/network?max_nodes=${maxNodesPerNode}`);
            const data = await response.json();

            // 三级熔断：检查全局节点上限
            const currentCount = Object.keys(allNodes).length;
            const availableSlots = maxTotalNodes - currentCount;
            let truncated = false;
            if (availableSlots <= 0) {
                showLoading(false);
                showTooltip(`已达全局节点上限（${maxTotalNodes}个），无法继续扩展。请手动清空部分节点或调大"全图最大节点数"。`);
                return;
            }

            // 收集新节点（还没在图里的）
            const newNodes = [];
            let newNodeCount = 0;
            for (const n of data.nodes) {
                if (!allNodes[n.id]) {
                    if (newNodeCount >= availableSlots) {
                        truncated = true;
                        break;
                    }
                    allNodes[n.id] = n;
                    newNodes.push(n);
                    newNodeCount++;
                }
            }

            // 收集新边（包括连接已存在节点的边，这样从两个方向扩展到同一个词时也能看到连接）
            const newEdges = [];
            let newEdgeCount = 0;
            data.edges.forEach(e => {
                const exists = allEdges.some(ae => ae.source === e.source && ae.target === e.target);
                // 只要边不存在，且 source 和 target 都在图里（或即将在图里），就添加
                if (!exists && allNodes[e.source] && allNodes[e.target]) {
                    allEdges.push(e);
                    newEdges.push(e);
                    newEdgeCount++;
                }
            });

            if (!navigationHistory.includes(word)) {
                navigationHistory.push(word);
                updateBreadcrumb();
            }

            // === 短语拆分处理：如果点击的是短语，后端自动用核心词查询 ===
            let isPhraseFallback = data.is_phrase_fallback || false;
            let originalPhrase = data.original_word || word;
            let usedWord = data.used_word || word;
            let phraseCenterNode = null;  // 短语拆分后的核心词节点

            if (isPhraseFallback && usedWord !== originalPhrase) {
                // 检查核心词节点是否已经在图里
                if (!allNodes[usedWord]) {
                    // 核心词节点不在图里，把它加进去，位置在原始短语节点的右下方
                    const originalNode = graph.getElementById(originalPhrase);
                    let baseX = clickedPos.x + 80;  // 默认在原始节点右边
                    let baseY = clickedPos.y + 60;  // 默认在原始节点下边
                    if (originalNode && originalNode.length > 0) {
                        baseX = originalNode.position('x') + 80;
                        baseY = originalNode.position('y') + 60;
                    }

                    const phraseNode = {
                        id: usedWord,
                        label: usedWord,
                        type: 'word',
                        is_center: false,
                        depth: (clickedNode.data('depth') || 1) + 1,
                        sources: [],
                        is_phrase_core: true,  // 标记为短语核心词
                        original_phrase: originalPhrase,
                    };
                    allNodes[usedWord] = phraseNode;
                    newNodes.push(phraseNode);
                    newNodeCount++;
                    phraseCenterNode = phraseNode;

                    // 在原始短语和核心词之间加一条边（表示短语包含这个词）
                    const phraseEdge = {
                        source: originalPhrase,
                        target: usedWord,
                        relation_type: 'phrase_part',
                        sources: ['auto'],
                    };
                    allEdges.push(phraseEdge);
                    newEdges.push(phraseEdge);
                    newEdgeCount++;
                } else {
                    // 核心词节点已经在图里了
                    phraseCenterNode = allNodes[usedWord];
                }

                // 提示用户
                showTooltip(`"${originalPhrase}" 是短语，已自动用核心词 "${usedWord}" 继续扩展`);
            }

            // === 雪花式增量生长：旧节点位置不动，新节点围绕被点击节点展开 ===
            // 如果触发了短语拆分，新节点围绕核心词节点展开，而不是原始短语节点
            let expandCenterPos = clickedPos;
            let expandCenterId = word;
            if (isPhraseFallback && phraseCenterNode) {
                // 核心词节点的位置（如果是新加的，用它的预设位置；如果已存在，用它的当前位置）
                const coreNode = graph.getElementById(usedWord);
                if (coreNode && coreNode.length > 0) {
                    expandCenterPos = coreNode.position();
                } else {
                    // 核心词节点还没加到图里，用计算的位置
                    expandCenterPos = { x: clickedPos.x + 80, y: clickedPos.y + 60 };
                }
                expandCenterId = usedWord;
            }

            if (newNodes.length > 0) {
                // 按关系类型给新节点分组（不同类型分配不同角度范围）
                const typeGroups = {};
                newNodes.forEach(n => {
                    // 短语核心词节点不参与分组展开（它是中心，不是关系节点）
                    if (n.is_phrase_core) return;
                    const relType = n.relation_type || n.type || 'other';
                    if (!typeGroups[relType]) typeGroups[relType] = [];
                    typeGroups[relType].push(n);
                });

                // 计算每个类型组的角度范围（围绕中心均匀分配）
                const typeNames = Object.keys(typeGroups);
                const anglePerType = (2 * Math.PI) / typeNames.length;
                const baseRadius = 180;  // 第一层半径（增大，离中心更远）
                const layerRadiusStep = 130;  // 每层半径增量（增大，层与层之间更分散）

                // 收集所有已存在节点的位置和尺寸（用于碰撞检测）
                const existingNodes = graph.nodes().map(n => ({
                    x: n.position('x'),
                    y: n.position('y'),
                    w: n.width() || 80,
                    h: n.height() || 30,
                }));

                // 碰撞检测函数：检查位置 (x,y) 尺寸 (w,h) 是否和已有节点重叠
                function checkOverlap(x, y, w, h, padding = 10) {
                    for (const en of existingNodes) {
                        const dx = Math.abs(x - en.x);
                        const dy = Math.abs(y - en.y);
                        const minDistX = (w + en.w) / 2 + padding;
                        const minDistY = (h + en.h) / 2 + padding;
                        if (dx < minDistX && dy < minDistY) {
                            return true;  // 重叠
                        }
                    }
                    return false;  // 不重叠
                }

                // 给每个新节点计算位置
                const newNodeElements = [];
                typeNames.forEach((typeName, typeIndex) => {
                    const group = typeGroups[typeName];
                    const groupCenterAngle = typeIndex * anglePerType;  // 这一组的中心角度
                    const angleSpread = anglePerType * 0.7;  // 每组占70%的角度范围，组与组之间留更多空隙

                    group.forEach((n, nodeIndex) => {
                        // 计算这个节点在组内的角度
                        const angleInGroup = group.length > 1
                            ? (nodeIndex / (group.length - 1) - 0.5) * angleSpread
                            : 0;
                        const angle = groupCenterAngle + angleInGroup;

                        // 计算层级（节点太多时分多层，每层更少节点，更稀疏）
                        const nodesPerLayer = 6;  // 每层最多6个节点（减少，每层更稀疏）
                        const layer = Math.floor(nodeIndex / nodesPerLayer);
                        let radius = baseRadius + layer * layerRadiusStep;

                        // 计算初始位置（相对于展开中心节点：被点击节点，或短语拆分后的核心词节点）
                        let posX = expandCenterPos.x + radius * Math.cos(angle);
                        let posY = expandCenterPos.y + radius * Math.sin(angle);

                        // 节点样式（和 renderGraph 里保持一致）
                        const nodeType = n.type || 'word';
                        const typeColors = {
                            word: '#9EACEA', derivation: '#A3D5E8', synonym: '#94D8C3',
                            antonym: '#F4B393', hypernym: '#E1B98F', hyponym: '#C9A7E8',
                            prefix: '#EAA7B2', suffix: '#DEBEF8', root: '#8BC8EA',
                            etymology: '#9BBBF4', inflection: '#A2DDAA', related: '#E4D48F',
                            coordinate: '#94D4D0', meronym: '#BDE09A', other: '#ccc'
                        };
                        const bgColor = typeColors[nodeType] || '#9EACEA';
                        const isCenter = n.is_center || false;
                        const label = n.label || n.id;

                        // 计算节点尺寸（和 renderGraph 里的 calcNodeSize 保持一致）
                        const fontSize = isCenter ? 16 : 14;
                        const lineHeight = fontSize * 1.2;
                        const paddingY = 4;
                        const paddingX = 6;  // 和 calcNodeSize 一致
                        const charWidth = fontSize * 0.55;  // 和 calcNodeSize 一致
                        const textWidth = label.length * charWidth;
                        const maxWidth = 500;  // 和 calcNodeSize 一致，设大一点不换行
                        const minWidth = isCenter ? 60 : 40;  // 和 calcNodeSize 一致
                        const nodeW = Math.min(Math.max(textWidth + paddingX * 2, minWidth), maxWidth);
                        const nodeH = isCenter ? 34 : 26;  // 始终单行，高度不变

                        // 碰撞检测：如果初始位置和旧节点重叠，就沿着角度往外移动，直到不重叠
                        const maxRadius = 800;  // 最大半径，避免无限往外
                        let overlapChecks = 0;
                        while (checkOverlap(posX, posY, nodeW, nodeH, 15) && radius < maxRadius && overlapChecks < 20) {
                            radius += 40;  // 每次往外移动40px
                            posX = expandCenterPos.x + radius * Math.cos(angle);
                            posY = expandCenterPos.y + radius * Math.sin(angle);
                            overlapChecks++;
                        }

                        // 如果沿着角度往外还是重叠，就尝试小角度偏移
                        if (checkOverlap(posX, posY, nodeW, nodeH, 15)) {
                            for (let offsetAngle = 0.1; offsetAngle < Math.PI; offsetAngle += 0.1) {
                                // 尝试正方向偏移
                                let tryX = expandCenterPos.x + radius * Math.cos(angle + offsetAngle);
                                let tryY = expandCenterPos.y + radius * Math.sin(angle + offsetAngle);
                                if (!checkOverlap(tryX, tryY, nodeW, nodeH, 15)) {
                                    posX = tryX;
                                    posY = tryY;
                                    break;
                                }
                                // 尝试负方向偏移
                                tryX = expandCenterPos.x + radius * Math.cos(angle - offsetAngle);
                                tryY = expandCenterPos.y + radius * Math.sin(angle - offsetAngle);
                                if (!checkOverlap(tryX, tryY, nodeW, nodeH, 15)) {
                                    posX = tryX;
                                    posY = tryY;
                                    break;
                                }
                            }
                        }

                        newNodeElements.push({
                            group: 'nodes',
                            data: {
                                id: n.id,
                                label: label,
                                nodeType: nodeType,
                                is_center: isCenter,
                                depth: clickedDepth + 1,  // 新节点深度+1
                                sources: n.sources || [],
                                presetX: posX,
                                presetY: posY,
                            },
                            position: { x: posX, y: posY },
                            style: {
                                'background-color': bgColor,
                                'width': nodeW + 'px',
                                'height': nodeH + 'px',
                                'font-size': fontSize + 'px',
                                'font-weight': isCenter ? 700 : 500,
                                'border-width': (isCenter ? 4 : 2) + 'px',
                                'border-color': isCenter ? '#667eea' : '#fff',
                            }
                        });
                    });
                });

                // 生成新边的元素
                const typeNamesEdge = {
                    derivation: '派生', synonym: '同义', antonym: '反义',
                    hypernym: '上位', hyponym: '下位', prefix: '前缀',
                    suffix: '后缀', root: '词根', etymology: '词源',
                    inflection: '屈折', related: '相关', coordinate: '并列',
                    meronym: '部分', phrase_part: '短语包含', other: '其他'
                };
                const newEdgeElements = newEdges.map((e, i) => {
                    const edgeColor = typeColors[e.relation_type] || '#ccc';
                    const isPhrasePart = e.relation_type === 'phrase_part';
                    return {
                        group: 'edges',
                        data: {
                            id: 'edge_new_' + i + '_' + e.source + '_' + e.target,
                            source: e.source,
                            target: e.target,
                            label: typeNamesEdge[e.relation_type] || e.relation_type || '',
                            relation_type: e.relation_type,
                        },
                        style: {
                            'line-color': edgeColor,
                            'target-arrow-color': edgeColor,
                            'width': isPhrasePart ? '2px' : '1px',
                            'opacity': isPhrasePart ? '0.8' : '0.7',
                            'line-style': isPhrasePart ? 'dashed' : 'solid',  // 短语包含用虚线
                        }
                    };
                });

                // 增量添加到图里（旧节点位置完全不动！）
                graph.add([...newNodeElements, ...newEdgeElements]);

                // 添加后重新应用筛选，确保新节点也符合筛选条件
                setTimeout(() => {
                    updateFilters();
                }, 100);

                // 对新节点做一次局部防重叠（只移动新节点，不碰旧节点）
                setTimeout(() => {
                    resolveNewNodeOverlap(newNodes.map(n => n.id), expandCenterPos);
                }, 200);
            }

            updateStats(Object.keys(allNodes).length, allEdges.length);
            showLoading(false);
            updatePerformanceMode();  // 自动性能模式（节点数量变化后调整）
            if (truncated) {
                showTooltip(`扩展完成：新增 ${newNodeCount} 个节点（已达全局上限，部分节点未显示）`);
            } else {
                showTooltip(`扩展完成：新增 ${newNodeCount} 个节点，${newEdgeCount} 条边（旧节点位置保持不变）`);
            }
        } catch (err) {
            console.error('扩展节点失败:', err);
            showLoading(false);
            showTooltip('扩展失败：' + err.message);
        }
    }

    function expandSelectedNode() { if (selectedNode) expandNode(selectedNode.id); }

    // 渲染图谱（Cytoscape.js 版本）
    // doFitView: 是否自动适应视图
    function renderGraph(doFitView = true) {
        // 计算节点尺寸（紧凑设计：高度刚好框住文字，宽度紧密跟随文字长度）
        function calcNodeSize(label, isCenter) {
            const fontSize = isCenter ? 16 : 14;  // 字体调大一号
            const lineHeight = fontSize * 1.2;   // 紧凑行高
            const paddingY = 4;                    // 上下内边距（很小，刚好框住）
            const paddingX = 6;                    // 左右内边距（减小，更紧凑）
            const minWidth = isCenter ? 60 : 40;  // 最小宽度（很小，让短单词也能很窄）
            const maxWidth = 500;                   // 最大宽度（设大一点，让长单词不换行）
            const minHeight = isCenter ? 34 : 26; // 最小高度（紧凑）

            // 估算字符宽度（更精确：英文平均约 0.55 倍字体宽度，中文约 1 倍）
            const isChinese = /[\u4e00-\u9fa5]/.test(label);
            const charWidth = isChinese ? fontSize : fontSize * 0.55;

            // 不换行，宽度完全随文字长度
            const textWidth = label.length * charWidth;
            const lines = 1;  // 始终单行，不换行

            // 计算最终尺寸（宽度紧密跟随文字长度 = 文字宽度 + 很小的左右边距）
            const width = Math.max(minWidth, Math.min(maxWidth, textWidth + paddingX * 2));
            const height = Math.max(minHeight, lines * lineHeight + paddingY * 2);

            return { width, height, lines };
        }

        // 聚类位置映射：每种类型的节点初始位置区域（力导向布局后自然聚在一起）
        const clusterPositions = {
            'word': { x: 0, y: 0 },                // 中心词 - 正中心
            'derivation': { x: -400, y: 0 },        // 派生词 - 左侧
            'synonym': { x: 0, y: -350 },           // 同义词 - 上方
            'antonym': { x: 350, y: -300 },         // 反义词 - 右上方
            'hypernym': { x: 300, y: -150 },        // 上位词 - 右上部
            'hyponym': { x: 300, y: 150 },          // 下位词 - 右下部
            'related': { x: 400, y: 250 },          // 相关词 - 右下方
            'inflection': { x: -300, y: 250 },      // 屈折变化 - 左下方
            'morphophonology': { x: 0, y: 350 },    // 形态音位 - 下方
            'prefix': { x: -150, y: 350 },          // 前缀 - 左下方
            'suffix': { x: 150, y: 350 },           // 后缀 - 右下方
            'morpheme': { x: 0, y: 400 },           // 词素 - 更下方
            'etymology': { x: 450, y: 0 },          // 词源 - 右侧
            'etymology_relation': { x: 500, y: 80 }, // 词源关系 - 右侧
            'cognate': { x: 450, y: -120 },         // 同源词 - 右上方
            'root': { x: 500, y: -60 },             // 词根 - 右侧
            'pie_root': { x: 550, y: 0 },           // PIE词根 - 更右侧
            'meronym': { x: -350, y: -250 },        // 部分词 - 左上方
            'coordinate': { x: -250, y: -350 },     // 并列词 - 左上部
        };

        // 同类型节点计数，用于网格排列
        const typeCounts = {};
        // 记录每种类型的最大节点尺寸，用于动态计算间距
        const typeMaxSizes = {};
        // 记录每种类型的总节点数，用于计算列数
        const typeTotalCounts = {};

        // 第一步：先计算所有节点尺寸，确定每种类型的最大宽高和总数量
        const nodeSizes = {};
        Object.values(allNodes).forEach(n => {
            const label = n.label || n.id;
            const isCenter = n.is_center || false;
            const size = calcNodeSize(label, isCenter);
            nodeSizes[n.id] = size;
            const nodeType = n.type || 'word';
            typeTotalCounts[nodeType] = (typeTotalCounts[nodeType] || 0) + 1;
            if (!typeMaxSizes[nodeType]) {
                typeMaxSizes[nodeType] = { width: 0, height: 0 };
            }
            typeMaxSizes[nodeType].width = Math.max(typeMaxSizes[nodeType].width, size.width);
            typeMaxSizes[nodeType].height = Math.max(typeMaxSizes[nodeType].height, size.height);
        });

        // 第一步：生成节点数据（Cytoscape 格式，带聚类初始位置）
        const cyNodes = Object.values(allNodes).map(n => {
            const label = n.label || n.id;
            const isCenter = n.is_center || false;
            const size = nodeSizes[n.id];
            const nodeType = n.type || 'word';
            const bgColor = typeColors[nodeType] || '#9EACEA';

            // 计算聚类初始位置：同类型节点在该区域内网格排列，按深度分层（深度越大离中心越远）
            const clusterPos = clusterPositions[nodeType] || { x: 0, y: 0 };
            const count = typeCounts[nodeType] || 0;
            typeCounts[nodeType] = count + 1;
            // 网格排列：列数根据该类型总节点数计算，所有节点用相同列数，排列均匀
            const totalOfType = typeTotalCounts[nodeType] || 1;
            const cols = Math.max(2, Math.ceil(Math.sqrt(totalOfType) * 1.5));  // 列数更多，更横向展开
            const row = Math.floor(count / cols);
            const col = count % cols;
            // 动态间距：根据该类型最大节点尺寸 + 额外间距（增大间隔防重叠）
            const maxSize = typeMaxSizes[nodeType] || { width: 80, height: 30 };
            const spacingX = maxSize.width + 60;  // 水平间距 = 最大节点宽度 + 60px 间隔
            const spacingY = maxSize.height + 50;  // 垂直间距 = 最大节点高度 + 50px 间隔
            const offsetX = (col - (cols - 1) / 2) * spacingX;
            const offsetY = (row - (cols - 1) / 2) * spacingY;

            // 按深度分层：深度越大，离中心越远（径向偏移）
            const depth = n.depth || 0;
            const depthOffsetPerLayer = 180;  // 每增加一层，往外偏移 180px
            // 计算从中心指向聚类位置的方向（径向）
            const distFromCenter = Math.sqrt(clusterPos.x * clusterPos.x + clusterPos.y * clusterPos.y);
            const dirX = distFromCenter > 0 ? clusterPos.x / distFromCenter : 0;
            const dirY = distFromCenter > 0 ? clusterPos.y / distFromCenter : 0;
            const depthOffset = (depth - 1) * depthOffsetPerLayer;  // 深度1在基础位置，深度2往外180，深度3往外360...

            const posX = isCenter ? 0 : clusterPos.x + dirX * depthOffset + offsetX;
            const posY = isCenter ? 0 : clusterPos.y + dirY * depthOffset + offsetY;

            return {
                group: 'nodes',
                data: {
                    id: n.id,
                    label: label,
                    nodeType: nodeType,
                    is_center: isCenter,
                    depth: n.depth || 0,
                    sources: n.sources || [],
                    // 把聚类布局的预设位置存到 data 里，切换布局时不会丢失
                    presetX: posX,
                    presetY: posY,
                },
                position: { x: posX, y: posY },
                style: {
                    'background-color': bgColor,
                    'width': size.width + 'px',
                    'height': size.height + 'px',
                    'font-size': (isCenter ? 16 : 14) + 'px',
                    'font-weight': isCenter ? 700 : 500,
                    'border-width': (isCenter ? 4 : 2) + 'px',
                    'border-color': isCenter ? '#667eea' : '#fff',
                }
            };
        });

        // 第二步：生成边数据（Cytoscape 格式）
        const cyEdges = allEdges.map((e, i) => {
            const edgeColor = typeColors[e.relation_type] || '#ccc';
            return {
                group: 'edges',
                data: {
                    id: 'edge_' + i + '_' + e.source + '_' + e.target,
                    source: e.source,
                    target: e.target,
                    label: typeNames[e.relation_type] || e.relation_type || '',
                    relation_type: e.relation_type,
                },
                style: {
                    'line-color': edgeColor,
                    'target-arrow-color': edgeColor,
                    'width': '1px',
                    'opacity': '0.7',
                }
            };
        });

        // 第三步：清空并添加元素，然后运行布局
        if (graph) {
            graph.elements().remove();
            graph.add(cyNodes.concat(cyEdges));

            // 添加后立即应用筛选，确保所有节点都符合筛选条件
            updateFilters();

            // 后端聚类布局：调用后端 NetworkX 计算坐标
            if (currentLayout === 'networkx') {
                // 准备发送给后端的数据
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

                // 调用后端布局接口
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
                        // 降级到手动聚类布局
                        runLocalLayout('cluster', doFitView);
                        return;
                    }
                    console.log('[后端布局] 计算完成，耗时:', data.elapsed_ms, 'ms');
                    // 用后端返回的坐标，preset 布局显示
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
                        resolveNodeOverlap();  // 防重叠后处理
                        updatePerformanceMode();  // 自动性能模式
                    });
                    layout.run();
                    if (doFitView) {
                        setTimeout(() => {
                            graph.fit(undefined, 40);
                        }, 800);
                    }
                })
                .catch(error => {
                    console.error('[后端布局] 请求失败:', error);
                    // 降级到手动聚类布局
                    runLocalLayout('cluster', doFitView);
                });
                return;  // 异步布局，直接返回
            }

            // 本地布局（其他布局类型）
            runLocalLayout(currentLayout, doFitView);
        }
    }

    // 本地布局函数（抽取出来，供降级调用）
    function runLocalLayout(layoutName, doFitView) {
        if (!graph) return;

        // fcose 特殊处理：检查是否可用，不可用就降级
        let actualLayout = layoutName;
        if (layoutName === 'fcose') {
            try {
                // 检查 fcose 是否注册成功
                const testLayout = graph.layout({ name: 'fcose' });
                if (!testLayout || typeof testLayout.run !== 'function') {
                    console.warn('[fcose] 不可用，自动降级到力导向布局');
                    actualLayout = 'force';
                }
            } catch (e) {
                console.warn('[fcose] 初始化失败，自动降级到力导向布局:', e);
                actualLayout = 'force';
            }
        }

        const layoutConfig = getLayoutConfig(actualLayout);
        // 如果是树状/脑图布局，设置根节点为中心词
        if (actualLayout === 'tree' || actualLayout === 'mindmap') {
            const centerNode = Object.values(allNodes).find(n => n.is_center);
            if (centerNode) layoutConfig.roots = '#' + centerNode.id;
        }

        // 运行布局，完成后自动执行防重叠后处理和性能模式调整
        const layout = graph.layout(layoutConfig);
        layout.on('stop', () => {
            resolveNodeOverlap();  // 防重叠后处理
            updatePerformanceMode();  // 自动性能模式
        });

        // 运行布局，加 try-catch，失败时自动降级到力导向布局
        try {
            layout.run();
        } catch (e) {
            console.error('[布局] 运行失败，自动降级到力导向布局:', e);
            if (actualLayout === 'fcose') {
                // fcose 失败，降级到内置的 force 布局（cose）
                const fallbackConfig = getLayoutConfig('force');
                const fallbackLayout = graph.layout(fallbackConfig);
                fallbackLayout.on('stop', () => {
                    resolveNodeOverlap();
                });
                fallbackLayout.run();
                showTooltip('自组织布局运行失败，已自动降级到力导向布局');
            }
        }

        if (doFitView) {
            setTimeout(() => {
                graph.fit(undefined, 40);
            }, 1000);  // fcose 布局计算慢，等久一点再适应视图
        }
    }

    // 防重叠后处理：检测重叠节点，把它们轻轻推开，直到不重叠
    function resolveNodeOverlap() {
        if (!graph) return;
        const nodes = graph.nodes();
        if (nodes.length < 2) return;

        // 根据节点数量自适应参数（节点越多，迭代越多，间距越大）
        const nodeCount = nodes.length;
        let maxIterations, nodePadding, moveScale;
        if (nodeCount <= 100) {
            maxIterations = 80;
            nodePadding = 25;
            moveScale = 0.9;
        } else if (nodeCount <= 300) {
            maxIterations = 120;
            nodePadding = 35;
            moveScale = 0.93;
        } else {
            // 大规模（全图模式）：更强的防重叠
            maxIterations = 200;
            nodePadding = 50;
            moveScale = 0.95;
        }

        for (let iter = 0; iter < maxIterations; iter++) {
            let moved = false;
            // 收集所有节点的位置和尺寸
            const nodeData = nodes.map(n => ({
                id: n.id(),
                x: n.position('x'),
                y: n.position('y'),
                w: n.width() || 80,
                h: n.height() || 30,
            }));

            // 遍历每对节点，检测重叠
            for (let i = 0; i < nodeData.length; i++) {
                for (let j = i + 1; j < nodeData.length; j++) {
                    const a = nodeData[i];
                    const b = nodeData[j];

                    // 计算边界框重叠
                    const dx = b.x - a.x;
                    const dy = b.y - a.y;
                    const minDistX = (a.w + b.w) / 2 + nodePadding;
                    const minDistY = (a.h + b.h) / 2 + nodePadding;
                    const overlapX = minDistX - Math.abs(dx);
                    const overlapY = minDistY - Math.abs(dy);

                    if (overlapX > 0 && overlapY > 0) {
                        // 有重叠，往重叠量小的方向推开
                        moved = true;
                        if (overlapX < overlapY) {
                            // 水平方向重叠更少，水平推开
                            const shift = overlapX * moveScale;
                            const dir = dx >= 0 ? 1 : -1;
                            a.x -= dir * shift;
                            b.x += dir * shift;
                        } else {
                            // 垂直方向重叠更少，垂直推开
                            const shift = overlapY * moveScale;
                            const dir = dy >= 0 ? 1 : -1;
                            a.y -= dir * shift;
                            b.y += dir * shift;
                        }
                    }
                }
            }

            // 应用新位置
            if (moved) {
                nodeData.forEach(nd => {
                    const node = graph.getElementById(nd.id);
                    if (node) node.position({ x: nd.x, y: nd.y });
                });
            } else {
                break;  // 没有移动了，说明没有重叠了
            }
        }
    }

    // 新节点局部防重叠：只移动新节点，不碰旧节点（雪花式增量生长专用）
    function resolveNewNodeOverlap(newNodeIds, centerPos) {
        if (!graph || newNodeIds.length === 0) return;

        const maxIterations = 80;   // 增加迭代次数
        const nodePadding = 25;      // 增加节点间距
        const moveScale = 0.9;       // 增加每次移动的比例

        // 收集所有节点的位置和尺寸
        const allNodeData = graph.nodes().map(n => ({
            id: n.id(),
            x: n.position('x'),
            y: n.position('y'),
            w: n.width() || 80,
            h: n.height() || 30,
            isNew: newNodeIds.includes(n.id()),
        }));

        const newNodeData = allNodeData.filter(n => n.isNew);
        const oldNodeData = allNodeData.filter(n => !n.isNew);

        for (let iter = 0; iter < maxIterations; iter++) {
            let moved = false;

            // 1. 新节点之间的重叠检测
            for (let i = 0; i < newNodeData.length; i++) {
                for (let j = i + 1; j < newNodeData.length; j++) {
                    const a = newNodeData[i];
                    const b = newNodeData[j];
                    const dx = b.x - a.x;
                    const dy = b.y - a.y;
                    const minDistX = (a.w + b.w) / 2 + nodePadding;
                    const minDistY = (a.h + b.h) / 2 + nodePadding;
                    const overlapX = minDistX - Math.abs(dx);
                    const overlapY = minDistY - Math.abs(dy);

                    if (overlapX > 0 && overlapY > 0) {
                        moved = true;
                        // 两个都是新节点，都可以移动，但优先保持离中心远的方向
                        if (overlapX < overlapY) {
                            const shift = overlapX * moveScale / 2;
                            const dir = dx >= 0 ? 1 : -1;
                            a.x -= dir * shift;
                            b.x += dir * shift;
                        } else {
                            const shift = overlapY * moveScale / 2;
                            const dir = dy >= 0 ? 1 : -1;
                            a.y -= dir * shift;
                            b.y += dir * shift;
                        }
                    }
                }
            }

            // 2. 新节点和旧节点的重叠检测（只移动新节点）
            for (let i = 0; i < newNodeData.length; i++) {
                const a = newNodeData[i];
                for (let j = 0; j < oldNodeData.length; j++) {
                    const b = oldNodeData[j];
                    const dx = b.x - a.x;
                    const dy = b.y - a.y;
                    const minDistX = (a.w + b.w) / 2 + nodePadding;
                    const minDistY = (a.h + b.h) / 2 + nodePadding;
                    const overlapX = minDistX - Math.abs(dx);
                    const overlapY = minDistY - Math.abs(dy);

                    if (overlapX > 0 && overlapY > 0) {
                        moved = true;
                        // 旧节点不动，只把新节点往远离旧节点、同时远离中心的方向推
                        if (overlapX < overlapY) {
                            const shift = overlapX * moveScale;
                            const dir = dx >= 0 ? 1 : -1;
                            a.x -= dir * shift;  // 新节点往反方向移
                        } else {
                            const shift = overlapY * moveScale;
                            const dir = dy >= 0 ? 1 : -1;
                            a.y -= dir * shift;
                        }
                    }
                }
            }

            // 应用新位置（只更新新节点）
            if (moved) {
                newNodeData.forEach(nd => {
                    const node = graph.getElementById(nd.id);
                    if (node) node.position({ x: nd.x, y: nd.y });
                });
            } else {
                break;
            }
        }
    }

    // 节点详情
