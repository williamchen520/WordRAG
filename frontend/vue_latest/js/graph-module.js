/**
 * graph-module.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createGraphModule = function(ctx) {
    var displayDepth = ctx.displayDepth;
    var edgeFocusMode = ctx.edgeFocusMode;
    var edgeStyle = ctx.edgeStyle;
    var error = ctx.error;
    var filterRelationType = ctx.filterRelationType;
    var fisheyeEnabled = ctx.fisheyeEnabled;
    var fullNetworkMode = ctx.fullNetworkMode;
    var graphReady = ctx.graphReady;
    var graphExportMsg = ctx.graphExportMsg;   // V11.20：导出提示
    var graphExportErr = ctx.graphExportErr;   // V11.20：导出提示是否为失败
    var loading = ctx.loading;
    var nodeInfoLoading = ctx.nodeInfoLoading;
    var nodeInfoVisible = ctx.nodeInfoVisible;
    var physicsEnabled = ctx.physicsEnabled;
    var searchWord = ctx.searchWord;           // V11.20：导出文件名用当前搜索词
    var selectedRelationTypes = ctx.selectedRelationTypes;
    var filterActive = ctx.filterActive;   // V11.106：false = 还没筛（全显示）；true = 按选中项筛
    var wordInfo = ctx.wordInfo;
    // V11.111：径向模式（开关 / 返回可用性 / 面包屑）
    var radialMode = ctx.radialMode;
    var radialCanGoBack = ctx.radialCanGoBack;
    var radialCrumb = ctx.radialCrumb;

    // V11.31：图谱悬停提示的 DOM 元素。
    // 放在模块级而不是 initGraph 里 —— 建图可能重入（换词、重建），这个 div 只该存在一个。
    // 样式在 css/style.css 的 `.cy-tooltip`（position:absolute + pointer-events:none）。
    var tooltipEl = null;

    // V11.135：节点展开的独立 loading —— 不再复用搜索主链路的 `loading`，
    // 否则双击节点会把左侧详情整块顶成“正在查询单词”。
    var expanding = Vue.ref(false);

    // 悬停提示的内容（V11.101+：结构化卡片，实现见 utils.js 的 buildHoverTipHtml）。
    // 节点与边共用这一份，由悬停事件调用；返回 HTML（标签已转义）。
    var buildHoverTip = function(ele) {
        return buildHoverTipHtml(ele, ctx.relationTypeName);
    };

        var initGraph = function() {
            if (typeof cytoscape === 'undefined') {
                console.error('Cytoscape.js 未加载');
                return;
            }

            // 容器元素：cytoscape 的渲染画布挂在这里；悬停提示的 div 也挂在同一层
            // （.graph-container 是 position:relative，所以 div 的 left/top 直接可用）
            var containerEl = document.getElementById('cy-graph');
            if (!containerEl) {
                // 少了容器就别往下走：cytoscape 会退化成 headless 实例，后面的事件/提示全落空，
                // 而界面上看起来只是「图谱空白」—— 那是把失败伪装成成功。
                console.error('找不到图谱容器 #cy-graph');
                return;
            }

            ctx.cy = cytoscape({
                container: containerEl,
                pixelRatio: 'auto',  // 自动适配设备像素比，高分屏更清晰
                elements: [],
                style: [
                    // 节点样式：方框、随单词长度变宽、按类型着色、黑色文字更清晰
                    {
                        selector: 'node',
                        style: {
                            'shape': 'round-rectangle',
                            'background-color': function(ele) {
                                return getNodeColor(ele.data('type') || 'default');
                            },
                            'label': 'data(label)',
                            'color': '#000000',
                            'font-size': (GRAPH_CONFIG.fontSize + 1) + 'px',
                            'font-weight': 'bolder',
                            'text-valign': 'center',
                            'text-halign': 'center',
                            'width': function(ele) {
                                return getNodeWidth(ele.data('label')) + 'px';
                            },
                            'height': GRAPH_CONFIG.nodeHeight + 'px',
                            'border-width': 0,
                            'border-color': 'transparent',
                            'text-outline-width': 1.5,
                            'text-outline-color': '#ffffff',
                            'padding': '3px',
                            'transition-property': 'background-color, border-color, width, height',
                            'transition-duration': '0.3s'
                            // V11.31：这里原本还有一个 'tooltip' 属性 —— 它**不是** cytoscape 的样式属性
                            // （3.28.1 的整个 bundle 里 `tooltip` 出现 0 次），只会换来一条控制台告警，
                            // 而且从来没生效过。悬停提示已改为 initGraph 里的事件 + HTML div 实现
                            // （见 `buildHoverTip`，节点与边共用那一份）。
                        }
                    },
                    // 中心词特殊样式（更大、更亮、更突出）
                    {
                        selector: 'node[type = "center"]',
                        style: {
                            'background-color': NODE_COLORS.center,
                            'border-width': 0,
                            'border-color': 'transparent',
                            'font-size': (GRAPH_CONFIG.fontSize + 5) + 'px',
                            'font-weight': 'bolder',
                            'color': '#000000',
                            'text-outline-width': 2,
                            'text-outline-color': '#ffffff',
                            'width': function(ele) {
                                return (getNodeWidth(ele.data('label')) + 20) + 'px';
                            },
                            'height': (GRAPH_CONFIG.nodeHeight + 10) + 'px',
                            'z-index': 9999
                        }
                    },
                    // 已展开节点样式（绿色边框）
                    // V11.112：径向模式「类别方框」—— 三级拓扑的中间那一级。
                    // 视觉上必须和具体词分开：底色是类别组色、白字、略高、白描边，
                    // 一眼看出「这是个类别，不是一个词」（用户明确要求用带标签的方框表示）。
                    {
                        selector: 'node[kind = "hub"]',
                        style: {
                            'shape': 'round-rectangle',
                            'background-color': function(ele) {
                                return getNodeColor(ele.data('type') || 'default');
                            },
                            'background-opacity': 0.95,
                            'border-width': 2,
                            'border-color': '#ffffff',
                            'font-size': (GRAPH_CONFIG.fontSize + 1) + 'px',
                            'font-weight': 'bolder',
                            'color': '#ffffff',
                            'text-outline-width': 0,
                            'height': (GRAPH_CONFIG.nodeHeight + 6) + 'px',
                            'padding': '6px',
                            'z-index': 50
                        }
                    },
                    // 中心 → 方框 是主链（粗一点），方框 → 词 是扇区内的细分（细一点）
                    {
                        selector: 'edge[kind = "hubedge"]',
                        style: { 'width': 2.4, 'opacity': 0.8 }
                    },
                    {
                        selector: 'edge[kind = "leafedge"]',
                        style: { 'width': 1.1, 'opacity': 0.4 }
                    },
                    {
                        selector: 'node.expanded',
                        style: {
                            'border-width': 0,
                            'border-color': 'transparent'
                        }
                    },
                    // 选中节点样式（金色边框+放大，不变白色！）
                    {
                        selector: 'node.selected',
                        style: {
                            'border-width': 0,
                            'border-color': 'transparent',
                            'width': function(ele) {
                                return (getNodeWidth(ele.data('label')) + 10) + 'px';
                            },
                            'height': (GRAPH_CONFIG.nodeHeight + 6) + 'px',
                            'font-size': (GRAPH_CONFIG.fontSize + 1) + 'px',
                            'z-index': 999
                        }
                    },
                    // 分层显示：超过层数的节点半透明
                    {
                        selector: 'node.dimmed',
                        style: {
                            'opacity': 0.2,
                            'text-opacity': 0.1
                        }
                    },
                    // 边样式（默认淡化；词源链 = 主链，加粗提亮，一眼看出「从哪来」）
                    {
                        selector: 'edge',
                        style: {
                            'width': function(ele) {
                                return typeGroup(ele.data('relation') || 'default') === 'etymology' ? 2.5 : 1.2;
                            },
                            'line-color': function(ele) {
                                return getEdgeColor(ele.data('relation') || 'default');
                            },
                            'target-arrow-color': function(ele) {
                                return getEdgeColor(ele.data('relation') || 'default');
                            },
                            'target-arrow-shape': 'triangle',
                            'curve-style': 'bezier',
                            'opacity': function(ele) {
                                return typeGroup(ele.data('relation') || 'default') === 'etymology' ? 0.85 : 0.3;
                            }
                            // V11.31：同上，'tooltip' 已删（关系类型的提示走 initGraph 的悬停实现）
                        }
                    },
                    // 边聚焦模式：选中节点的相邻边高亮
                    {
                        selector: 'edge.highlighted',
                        style: {
                            'width': 2.5,
                            'opacity': 1.0,
                            'z-index': 500
                        }
                    },
                    // 边聚焦模式：非选中节点的边进一步淡化
                    {
                        selector: 'edge.dimmed-edge',
                        style: {
                            'opacity': 0.1
                        }
                    },
                    // 悬停样式（V11.31 重写）
                    // ⚠️ 原写法是 `node:hover` / `edge:hover` —— cytoscape **没有 `:hover` 伪类**，
                    //    而且它遇到非法选择器**不是忽略、是静默降级**：`:hover` 被砍掉，选择器退化成
                    //    `node` / `edge`、命中**全部**元素。于是排在 `edge{1.2,0.35}`、`.highlighted`、
                    //    `.dimmed-edge` 之后的 `edge:hover{width:3,opacity:1}` 把它们**全盖掉** ——
                    //    「边默认淡化」和「点节点→其他边淡化」这两个设计**从 V11.7 起从未生效**。
                    //    现在改成事件切 class（见 initGraph 里的 mouseover / mouseout），
                    //    规则只对加了 `.hovering` 的那一个元素生效。
                    {
                        selector: 'node.hovering',
                        style: {
                            // 用文字色（#000）加一圈细边：在所有浅色节点上都看得见，
                            // 不引入新配色。⚠️ 别再写成函数取「节点自己的颜色」—— 测出来的
                            // border-color 会落成 transparent（和底层的 border-color 撞上），
                            // 白忙一场还看不出来。
                            'border-width': 2,
                            'border-color': '#000000',
                            // ⚠️ 必须比中心词的 9999 还高：cytoscape 同特异度时**后写的规则整体获胜**，
                            // 写 1000 会把中心词从 9999 压到 1000（悬停时反而沉到别的节点下面）。
                            'z-index': 10000
                        }
                    },
                    {
                        selector: 'edge.hovering',
                        style: {
                            'width': 3,
                            'opacity': 1,
                            'z-index': 600
                        }
                    },
                    // 隐藏状态（关系类型筛选时用）
                    {
                        selector: '.hidden',
                        style: {
                            'display': 'none'
                        }
                    }
                ],
                layout: {
                    name: 'cose',
                    padding: GRAPH_CONFIG.layoutPadding,
                    idealEdgeLength: 150,           // 调大：边更长，节点更分散
                    nodeRepulsion: 12000,          // 调大：斥力更强，减少重叠
                    gravity: 0.05,                  // 调小：重力更弱，节点更分散
                    animate: true,
                    animationDuration: 600,
                    randomize: false,
                    componentSpacing: 150,          // 调大：不同连通分量间距更大
                    nodeOverlap: 20,                 // 调大：节点重叠惩罚更大
                    edgeElasticity: 80,              // 调小：边更软，更容易拉伸
                    nestingFactor: 5,
                    gravityRangeCompound: 1.5,
                    fit: true,
                    tile: true,
                    numIter: 1000                    // 增加迭代次数，布局更充分
                },
                wheelSensitivity: 0.2,
                minZoom: 0.1,
                maxZoom: 5
            });

            // 节点单击事件：选中 + 显示简要信息框（不展开）
            ctx.cy.on('tap', 'node', function(evt) {
                var node = evt.target;
                var nodeId = node.id();

                // V11.112：径向模式下点「类别方框」= 折叠/展开这一类。
                // 方框不是词，既不能查释义、也不能当中心，所以在这里就返回。
                if (node.data('kind') === 'hub') {
                    toggleRadialCategory(node.data('hubKey'));
                    return;
                }

                // 切换选中状态
                ctx.cy.nodes().removeClass('selected');
                node.addClass('selected');

                // 更新边高亮（边聚焦模式）
                updateEdgeHighlight();

                // 显示简要信息框
                showNodeInfo(nodeId, node);
            });

            // 点击空白处：取消选中 + 隐藏信息框
            ctx.cy.on('tap', function(evt) {
                if (evt.target === ctx.cy) {
                    ctx.cy.nodes().removeClass('selected');
                    hideNodeInfo();
                    updateEdgeHighlight();
                }
            });

            // 节点双击事件：展开下一级关系点
            ctx.cy.on('dbltap', 'node', function(evt) {
                var node = evt.target;
                var nodeId = node.id();

                // 双击时先选中
                ctx.cy.nodes().removeClass('selected');
                node.addClass('selected');

                // 更新边高亮
                updateEdgeHighlight();

                // V11.112：方框双击 = 折叠/展开（与单击一致），不当中心
                if (node.data('kind') === 'hub') {
                    toggleRadialCategory(node.data('hubKey'));
                    return;
                }
                // V11.111：径向模式下双击具体词 = 以它为中心（此时「展开」会把扇区摆乱，不做）
                if (radialMode && radialMode.value) {
                    setRadialCenter(nodeId);
                    return;
                }

                // 展开下一级
                expandNode(nodeId);

                // 更新信息框（如果正在显示这个节点）
                if (nodeInfoVisible.value && ctx.nodeInfoData.word === nodeId) {
                    showNodeInfo(nodeId, node);
                }
            });

            // 开始拖动节点：记录拖动节点，隐藏信息框
            ctx.cy.on('dragstart', 'node', function(evt) {
                ctx.draggingNode = evt.target;
                hideNodeInfo();
            });

            // 拖动节点过程中：实时碰撞检测，碰到其他节点自动弹开
            ctx.cy.on('drag', 'node', function(evt) {
                var node = evt.target;
                if (!node) return;

                // 限制碰撞检测频率（约60fps，每16ms一次）
                var now = Date.now();
                if (now - ctx.lastCollisionTime < 16) return;
                ctx.lastCollisionTime = now;

                // 执行实时碰撞（只检测被拖动节点与其他节点的碰撞）
                runRealtimeCollision(node);
            });

            // 拖动结束：做一次完整碰撞优化，清除拖动节点记录
            ctx.cy.on('dragend', 'node', function() {
                ctx.draggingNode = null;
                // 延迟一点再做完整碰撞，让节点位置稳定
                setTimeout(function() {
                    if (physicsEnabled.value) {
                        runCollisionFull();
                    }
                }, 100);
            });

            // 窗口大小变化时，自动适应
            window.addEventListener('resize', function() {
                if (ctx.cy) {
                    setTimeout(function() {
                        ctx.cy.resize();
                        ctx.cy.fit(undefined, 20);
                    }, 100);
                }
            });

            // 鱼眼效果：鼠标移动时更新节点大小
            var lastFisheyeTime = 0;
            ctx.cy.on('mousemove', function(evt) {
                if (!fisheyeEnabled.value) return;

                // 限制更新频率（约30fps）
                var now = Date.now();
                if (now - lastFisheyeTime < 33) return;
                lastFisheyeTime = now;

                ctx.fisheyeMousePos = {
                    x: evt.renderedPosition.x,
                    y: evt.renderedPosition.y
                };
                updateFisheye();
            });

            // ==================== 悬停：class + 光标 + 提示（V11.31）====================
            // 三件旧事一次说清（都是「CSS 直觉在 cytoscape 上不成立」那一类）：
            //  ① 样式表里的 `node:hover` / `edge:hover` 是**无效选择器**（cytoscape 没有 :hover），
            //     而且会被**静默降级**成 `node` / `edge` —— 见样式表里那段注释。现在改成切 class。
            //  ② `cursor` **不是** cytoscape 的样式属性，只能改容器元素的 style。
            //  ③ `tooltip` **不是** cytoscape 的样式属性，提示得自己挂一个 div（不引 cytoscape-popper）。
            if (!tooltipEl) {
                tooltipEl = document.createElement('div');
                tooltipEl.className = 'cy-tooltip';
                containerEl.appendChild(tooltipEl);
            }

            // 模型坐标 → 渲染坐标（cytoscape 自己的 pan/zoom 换算）
            var toRendered = function(p) {
                var zoom = ctx.cy.zoom(), pan = ctx.cy.pan();
                return { x: p.x * zoom + pan.x, y: p.y * zoom + pan.y };
            };
            // 提示该挂在哪儿。优先级：
            //   ① 真实鼠标事件的 renderedPosition（core 的 mousemove 就是这么用的，见下）
            //   ② 事件的模型坐标（cytoscape 内部会把 renderedPosition 换算成 position，反之亦然）
            //   ③ 合成事件（测试里手动 emit 的）没有坐标 —— 退回元素自身：节点用
            //      renderedPosition()，**边没有 position()，只有 midpoint()**。
            //      ⚠️ 少了「边」这一条，悬停边时这里是 null → 提示根本不更新（第一版就踩了）。
            var hoverPoint = function(evt, ele) {
                if (evt && evt.renderedPosition) return evt.renderedPosition;
                if (evt && evt.position) return toRendered(evt.position);
                if (ele.isNode && ele.isNode() && ele.renderedPosition) return ele.renderedPosition();
                if (ele.isEdge && ele.isEdge() && ele.midpoint) return toRendered(ele.midpoint());
                return null;
            };
            var showHoverTip = function(evt, ele) {
                // 文案先写：定位只是次要信息，拿不到坐标也**不许**连带把内容吞掉
                // （失败不许伪装成成功 —— 什么都不显示比位置不准更糟）。
                tooltipEl.innerHTML = buildHoverTip(ele);
                tooltipEl.style.display = 'block';
                var pos = hoverPoint(evt, ele);
                if (pos) {
                    tooltipEl.style.left = (pos.x + 12) + 'px';
                    tooltipEl.style.top = (pos.y + 12) + 'px';
                }
            };
            var hideHoverTip = function() {
                tooltipEl.style.display = 'none';
            };
            var onHoverIn = function(evt) {
                var ele = evt.target;
                if (!ele) return;
                ele.addClass('hovering');
                containerEl.style.cursor = 'pointer';
                showHoverTip(evt, ele);
            };
            var onHoverOut = function(evt) {
                var ele = evt.target;
                if (ele) ele.removeClass('hovering');
                containerEl.style.cursor = '';
                hideHoverTip();
            };
            ctx.cy.on('mouseover', 'node', onHoverIn);
            ctx.cy.on('mouseover', 'edge', onHoverIn);
            ctx.cy.on('mouseout', 'node', onHoverOut);
            ctx.cy.on('mouseout', 'edge', onHoverOut);

            // 提示跟着鼠标走（只在正在显示时更新，省掉无谓的 DOM 写）
            ctx.cy.on('mousemove', function(evt) {
                var pos = (evt && evt.renderedPosition) || (evt && evt.position && toRendered(evt.position));
                if (tooltipEl.style.display === 'block' && pos) {
                    tooltipEl.style.left = (evt.renderedPosition.x + 12) + 'px';
                    tooltipEl.style.top = (evt.renderedPosition.y + 12) + 'px';
                }
            });
            // 拖节点 / 平移 / 缩放时别让提示僵在原地
            ctx.cy.on('dragstart', 'node', hideHoverTip);
            ctx.cy.on('pan zoom', hideHoverTip);

            // 鼠标离开整张图：收起提示，并关掉鱼眼效果的临时状态。
            // ⚠️ 原写法是 `ctx.cy.on('mouseleave', …)` —— cytoscape **没有 mouseleave 事件**
            //    （3.28.1 bundle 里 `mouseleave` 出现 0 次），那段鱼眼复位**从来没触发过**。
            //    改成容器上的 DOM mouseleave：标准事件，语义正是「离开这个元素（不含子元素）」。
            containerEl.addEventListener('mouseleave', function() {
                hideHoverTip();
                containerEl.style.cursor = '';
                if (fisheyeEnabled.value) {
                    ctx.fisheyeMousePos = null;
                    // 恢复所有节点大小
                    ctx.cy.nodes().style('width', '');
                    ctx.cy.nodes().style('height', '');
                    ctx.cy.nodes().style('font-size', '');
                }
            });

            console.log('Cytoscape 图谱初始化完成');
        };
        var showNodeInfo = function(nodeId, nodeEle) {
            if (!nodeId) return;

            // 先显示加载状态和基本信息
            nodeInfoVisible.value = true;
            nodeInfoLoading.value = true;
            ctx.nodeInfoData.word = nodeId;
            ctx.nodeInfoData.phonetic = '';
            ctx.nodeInfoData.pos = '';
            ctx.nodeInfoData.definition = '加载中...';
            ctx.nodeInfoData.relationType = nodeEle ? (nodeEle.data('type') || 'related') : 'related';
            ctx.nodeInfoData.depth = nodeEle ? (nodeEle.data('depth') || 0) : 0;
            ctx.nodeInfoData.expanded = ctx.expandedNodeSet.has(nodeId);

            // 计算信息框位置（显示在节点右下方）
            if (nodeEle) {
                var renderPos = nodeEle.renderedPosition();
                var graphContainer = document.getElementById('cy-graph');
                if (graphContainer) {
                    var containerRect = graphContainer.getBoundingClientRect();
                    ctx.nodeInfoPosition.x = renderPos.x + 20;
                    ctx.nodeInfoPosition.y = renderPos.y + 20;

                    // 防止信息框超出右边界
                    var infoWidth = 260;
                    if (ctx.nodeInfoPosition.x + infoWidth > containerRect.width - 10) {
                        ctx.nodeInfoPosition.x = renderPos.x - infoWidth - 20;
                    }
                    // 防止超出下边界
                    var infoHeight = 180;
                    if (ctx.nodeInfoPosition.y + infoHeight > containerRect.height - 10) {
                        ctx.nodeInfoPosition.y = renderPos.y - infoHeight - 10;
                    }
                }
            }

            // 调用API获取单词详细信息
            WordAPI.getWordInfo(nodeId)
                .then(function(data) {
                    if (!nodeInfoVisible.value || ctx.nodeInfoData.word !== nodeId) return;

                    // 提取音标
                    var phonetic = '';
                    if (data && data.metadata && data.metadata.merged) {
                        var pron = data.metadata.merged.pronunciation;
                        if (Array.isArray(pron) && pron.length > 0) {
                            var firstPron = pron[0];
                            if (typeof firstPron === 'string') phonetic = firstPron;
                            else if (typeof firstPron === 'object' && firstPron) {
                                phonetic = firstPron.text || firstPron.ipa || firstPron.value || '';
                            }
                        }
                    }

                    // 提取词性
                    var pos = '';
                    if (data && data.metadata && data.metadata.merged) {
                        var posList = data.metadata.merged.pos_list;
                        if (Array.isArray(posList) && posList.length > 0) {
                            var firstPos = posList[0];
                            if (typeof firstPos === 'string') pos = firstPos;
                            else if (typeof firstPos === 'object' && firstPos) {
                                pos = firstPos.pos || firstPos.partOfSpeech || firstPos.type || '';
                            }
                        }
                    }

                    // 提取第一条释义
                    var definition = '';
                    if (data && data.metadata && data.metadata.merged) {
                        var defs = data.metadata.merged.definitions;
                        if (Array.isArray(defs) && defs.length > 0) {
                            var firstDef = defs[0];
                            if (typeof firstDef === 'string') definition = firstDef;
                            else if (typeof firstDef === 'object' && firstDef) {
                                definition = firstDef.text || firstDef.definition || firstDef.gloss || firstDef.meaning || '';
                            }
                        }
                    }

                    // 截断过长的释义
                    if (definition.length > 80) {
                        definition = definition.substring(0, 80) + '...';
                    }

                    ctx.nodeInfoData.phonetic = phonetic;
                    ctx.nodeInfoData.pos = pos;
                    ctx.nodeInfoData.definition = definition || '暂无释义';
                    nodeInfoLoading.value = false;
                })
                .catch(function() {
                    if (nodeInfoVisible.value && ctx.nodeInfoData.word === nodeId) {
                        ctx.nodeInfoData.definition = '查询失败';
                        nodeInfoLoading.value = false;
                    }
                });
        };
        var hideNodeInfo = function() {
            nodeInfoVisible.value = false;
            nodeInfoLoading.value = false;
        };
        var viewNodeDetail = function() {
            if (!ctx.nodeInfoData.word) return;
            ctx.quickSearch(ctx.nodeInfoData.word);
            hideNodeInfo();
        };
        var renderGraph = function(word, data) {
            if (!ctx.cy) return;

            // 清空图谱
            ctx.cy.elements().remove();
            ctx.expandedNodeSet.clear();
            ctx.nodeDepthMap = {};
            resetVariants();
            // V11.106：换词 = 全新视图，筛选状态一并复位（否则上一词的勾选会盖住新词）
            selectedRelationTypes.value = [];
            if (filterActive) filterActive.value = false;
            ctx.currentCenterWord = word;
            lastGraphData = data || null;   // V11.111：re-root 回退时用它，不重新请求

            // 添加中心词节点
            addGraphNode(word, word, 'center', 0);

            // 从单词信息中提取关系词并添加
            if (data && data.relations_flat) {
                var relationTypes = Object.keys(data.relations_flat);
                var addedCount = 0;

                for (var i = 0; i < relationTypes.length; i++) {
                    var relType = relationTypes[i];
                    var relWords = data.relations_flat[relType];
                    if (!Array.isArray(relWords)) continue;

                    for (var j = 0; j < relWords.length; j++) {
                        if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                        var relWord = extractWord(relWords[j]);
                        if (!relWord || relWord === word) continue;
                        if (ctx.cy.getElementById(relWord).length > 0) continue;

                        addGraphNode(relWord, relWord, relType, 1);
                        addGraphEdge(word, relWord, relType);
                        addedCount++;
                    }
                    if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                }
            }

            // 标记中心词为已展开
            ctx.expandedNodeSet.add(word);
            ctx.nodeDepthMap[word] = 0;

            // 运行布局
            runLayout();
            graphReady.value = true;
            updateGraphStats();
            updateDisplayDepth();
            updateEdgeStyle();
        };
        // V11.100+（D 同形归一）：key → 规范节点 id；id → 该节点收录的全部写法。
        // 只归一书写的差异（附标 / 希腊转写），不做语言学判断（见 utils.js variantKey 的说明）。
        var variantKeyMap = {};
        var nodeVariants = {};
        var resetVariants = function() {
            variantKeyMap = {};
            nodeVariants = {};
        };
        var mergeVariantInto = function(canonId, label) {
            var list = nodeVariants[canonId];
            if (!list) { list = nodeVariants[canonId] = [canonId]; }
            if (list.indexOf(label) !== -1) return;
            list.push(label);
            var ele = ctx.cy && ctx.cy.getElementById(canonId);
            if (ele && ele.length > 0) {
                // 角标：主写法 +N（N = 另外收录的写法数）
                ele.data('label', canonId + ' +' + (list.length - 1));
                ele.data('variants', list.slice());
            }
        };

        var addGraphNode = function(id, label, type, depth) {
            if (!ctx.cy) return false;
            if (ctx.cy.getElementById(id).length > 0) return false;

            // 三级熔断：全局节点数限制
            if (ctx.cy.nodes().length >= GRAPH_CONFIG.maxTotalNodes) {
                console.warn('已达到全局节点上限 ' + GRAPH_CONFIG.maxTotalNodes);
                return false;
            }

            // 同形归一：键已存在 → 不新建，只把写法记到规范节点上（中心词例外，它必须保留自己的 id）
            var key = variantKey(label);
            var canon = variantKeyMap[key];
            if (type !== 'center' && canon && canon !== id && ctx.cy.getElementById(canon).length > 0) {
                mergeVariantInto(canon, label);
                return false;
            }

            ctx.cy.add({
                group: 'nodes',
                data: {
                    id: id,
                    label: label,
                    type: type,
                    depth: depth
                }
            });
            ctx.nodeDepthMap[id] = depth;
            variantKeyMap[key] = id;
            nodeVariants[id] = [label];
            return true;
        };
        // 同形归一：把端点解析到规范节点 id（源/目标都可能是某个变体）
        var resolveVariant = function(label) {
            var canon = variantKeyMap[variantKey(label)];
            return (canon && ctx.cy && ctx.cy.getElementById(canon).length > 0) ? canon : label;
        };
        var addGraphEdge = function(source, target, relation) {
            if (!ctx.cy) return;
            var s = resolveVariant(source);
            var t = resolveVariant(target);
            if (s === t) return;                       // 合并后成了自环 → 不画（否则一根从节点指向自己的线）
            var edgeId = s + '->' + t;
            if (ctx.cy.getElementById(edgeId).length > 0) return;

            ctx.cy.add({
                group: 'edges',
                data: {
                    id: edgeId,
                    source: s,
                    target: t,
                    relation: relation
                }
            });
        };
        var expandNode = function(nodeId) {
            if (!ctx.cy) return;

            // 已展开的节点不再重复展开
            if (ctx.expandedNodeSet.has(nodeId)) {
                console.log('节点 ' + nodeId + ' 已展开');
                return;
            }

            var currentDepth = ctx.nodeDepthMap[nodeId] || 0;

            // 三级熔断：深度限制
            if (currentDepth >= GRAPH_CONFIG.maxDepth) {
                console.warn('已达到最大深度 ' + GRAPH_CONFIG.maxDepth);
                return;
            }

            // 标记为已展开
            ctx.expandedNodeSet.add(nodeId);
            var nodeEle = ctx.cy.getElementById(nodeId);
            if (nodeEle.length > 0) nodeEle.addClass('expanded');

            var addedCount = 0;
            var newDepth = currentDepth + 1;

            // ========== 短语拆分功能 ==========
            // 如果节点是短语（包含空格），按空格拆分，最多3个单词，作为"部分词"节点
            if (nodeId.indexOf(' ') !== -1) {
                var parts = nodeId.split(' ');
                var maxParts = Math.min(parts.length, 3); // 最多拆3个单词
                for (var p = 0; p < maxParts; p++) {
                    var partWord = parts[p].trim();
                    // 跳过空字符串、单字符、和原短语相同的
                    if (!partWord || partWord.length <= 1 || partWord === nodeId) continue;

                    var partAdded = addGraphNode(partWord, partWord, 'part', newDepth);
                    if (partAdded) {
                        addGraphEdge(nodeId, partWord, 'part');
                        addedCount++;
                        console.log('短语拆分: ' + nodeId + ' -> ' + partWord);
                    } else {
                        // 节点已存在，只加边（如果边不存在）
                        var existingEdge = ctx.cy.getElementById(nodeId + '-' + partWord);
                        if (existingEdge.length === 0) {
                            addGraphEdge(nodeId, partWord, 'part');
                        }
                    }
                }
            }
            // ========== 短语拆分功能结束 ==========

            // 调用API获取该节点的网络数据
            expanding.value = true;
            WordAPI.getNetwork(nodeId, GRAPH_CONFIG.maxNodesPerExpand)
                .then(function(data) {
                    // 解析节点
                    if (data && data.nodes && Array.isArray(data.nodes)) {
                        for (var i = 0; i < data.nodes.length; i++) {
                            if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                            var n = data.nodes[i];
                            var nId = extractWord(n);
                            if (!nId || nId === nodeId) continue;

                            var nType = extractRelationType(n);
                            var added = addGraphNode(nId, nId, nType, newDepth);
                            if (added) {
                                addGraphEdge(nodeId, nId, nType);
                                addedCount++;
                            }
                        }
                    }
                    // 如果API没有返回nodes，尝试从relations_flat解析
                    else if (data && data.relations_flat) {
                        var relTypes = Object.keys(data.relations_flat);
                        for (var i = 0; i < relTypes.length; i++) {
                            if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                            var relType = relTypes[i];
                            var relWords = data.relations_flat[relType];
                            if (!Array.isArray(relWords)) continue;

                            for (var j = 0; j < relWords.length; j++) {
                                if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                                var relWord = extractWord(relWords[j]);
                                if (!relWord || relWord === nodeId) continue;

                                var added = addGraphNode(relWord, relWord, relType, newDepth);
                                if (added) {
                                    addGraphEdge(nodeId, relWord, relType);
                                    addedCount++;
                                }
                            }
                        }
                    }

                    // 增量布局（只对新节点布局，保持原有节点位置）
                    runIncrementalLayout();
                    updateGraphStats();

                    if (addedCount === 0) {
                        console.log('节点 ' + nodeId + ' 没有新的关系词');
                    }
                })
                .catch(function(err) {
                    console.error('展开节点失败:', err);
                    // 展开失败，移除已展开标记
                    ctx.expandedNodeSet.delete(nodeId);
                    if (nodeEle.length > 0) nodeEle.removeClass('expanded');
                })
                .finally(function() {
                    expanding.value = false;
                });
        };
        // ===== V11.48：星形图改用「椭圆环」布局，不再交给力导向 =====
        //
        // 实测（同一张 take 图：51 个节点、平均 143×32、最宽 440 是习语）：
        //   cose 收敛出 820×2056 的**竖条**（长宽比 0.40），面板 761×411（1.85），
        //   fit 之后 zoom 0.171、字号 ≈2.9px，**横向只用了 15.8%**。
        // 排除掉的三个猜测（都量过，别再重做）：
        //   ① 不是起点/随机性：起点改成全 (0,0)、半径 300 圆环、横条、竖条，五种都收敛到
        //      0.36–0.41；randomize:true 前后 51 个节点全动，仍 0.382。
        //      headless 合成星图（51 个 120px 节点、同一套参数）是 0.998 —— 引擎不背锅。
        //   ② 不是间距：idealEdgeLength 150→90→70、nodeRepulsion 12000→3000，
        //      zoom 只从 0.171 走到 0.180，等于没动。
        //   ③ **是节点太宽**：把宽度强制成 200/120/60，同一套参数下长宽比
        //      0.392 / 0.582 / 0.816 —— 力导向解横向碰撞最省事的办法就是把宽盒子往竖里堆。
        //
        // 所以星形图（中心词 + 一圈叶子）直接按**容器长宽比**摆椭圆环，k 取「放得下的最大个数」。
        // 放不下的不删、只 display:none，并在顶栏如实报数（见 updateGraphStats）。
        //
        // ⚠️ 这个函数是**纯几何**（不碰 cytoscape），无头回归可直接调它算 k，
        //    否则「哪个 k 不重叠」就只能靠浏览器里肉眼看 —— 那是不可复现的证据。
        var computeRingLayout = function(spec) {
            spec = spec || {};
            var leaves = spec.leaves || [];
            // 环的半径按**比例**内缩，不按固定像素：固定 pad 会把
            // (w-2p)/(h-2p) 抬得比 w/h 大（701/351=2.00 vs 761/411=1.85），
            // 椭圆就比面板更扁 —— 而那正是这次要修的东西。
            var inset = (typeof spec.inset === 'number') ? spec.inset : GRAPH_CONFIG.ringInset;
            var gap = (typeof spec.gap === 'number') ? spec.gap : GRAPH_CONFIG.ringGap;
            var nodeH = (typeof spec.nodeHeight === 'number') ? spec.nodeHeight : GRAPH_CONFIG.nodeHeight;
            var minW = (typeof spec.minWidth === 'number') ? spec.minWidth : GRAPH_CONFIG.nodeMinWidth;
            var hubW = (spec.hub && spec.hub.width) || 0;
            var hubH = (spec.hub && spec.hub.height) || nodeH;
            var w = Math.max(60, spec.width || 0);
            var h = Math.max(60, spec.height || 0);
            var a = Math.max(24, (w / 2) * (1 - inset));
            var b = Math.max(24, (h / 2) * (1 - inset));

            var place = function(k) {
                var out = [];
                for (var i = 0; i < k; i++) {
                    // 从正上方开始顺时针：视觉上和「中心往四周发散」一致
                    var t = -Math.PI / 2 + (2 * Math.PI * i) / k;
                    out.push({ id: leaves[i].id, x: a * Math.cos(t), y: b * Math.sin(t) });
                }
                return out;
            };
            var countOverlaps = function(placed) {
                var boxes = [{ x: 0, y: 0, w: hubW, h: hubH }];
                for (var i = 0; i < placed.length; i++) {
                    boxes.push({
                        x: placed[i].x, y: placed[i].y,
                        w: leaves[i].width || minW, h: nodeH
                    });
                }
                var n = 0;
                for (var p = 0; p < boxes.length; p++) {
                    for (var q = p + 1; q < boxes.length; q++) {
                        var A = boxes[p], B = boxes[q];
                        if (Math.abs(A.x - B.x) < (A.w + B.w) / 2 + gap
                            && Math.abs(A.y - B.y) < (A.h + B.h) / 2 + gap) n++;
                    }
                }
                return n;
            };

            var chosen = null;
            for (var k = leaves.length; k >= 1; k--) {
                var placed = place(k);
                if (countOverlaps(placed) === 0) { chosen = placed; break; }
            }
            if (!chosen) {
                // 容器小到连 1 个叶子都躲不开中心词（真会发生：面板被拖到很窄）。
                // 至少画 1 个 —— 画白板比略微重叠更糟，重叠数量照样会体现在 hidden 的账上。
                chosen = place(leaves.length > 0 ? 1 : 0);
            }
            return {
                a: a, b: b,
                k: chosen.length,
                positions: chosen,
                hidden: leaves.length - chosen.length
            };
        };

        // ===== V11.99+（C 第一刀）：分层布局 —— depth 当「时间轴」 =====
        //
        // 词源边方向是「现代 → 祖先」（depth 越大越老），力导向（cose）把这条方向揉掉了，
        // 用户读不出「谁来自谁」。所以非星形图改成**确定性分层**：每个 depth 一列，
        // 左 = 老（depth 大，PIE 重建形）、右 = 新（depth 0，中心词）；同列节点垂直堆叠、居中。
        //
        // 为什么不用 cytoscape 自带的 breadthfirst：它一样是黑盒、无头测不了「列对不对、
        // 重不重叠」，而本项目「布局判定必须能复算」（见 computeRingLayout 的教训）。纯几何，
        // 无头可直接调它断言「每个节点落在自己 depth 的列、同列不重叠」。
        var computeLayeredLayout = function(spec) {
            spec = spec || {};
            var nodes = spec.nodes || [];
            var colGap = (typeof spec.colGap === 'number') ? spec.colGap : GRAPH_CONFIG.layerColGap;
            var rowGap = (typeof spec.rowGap === 'number') ? spec.rowGap : GRAPH_CONFIG.layerRowGap;
            var nodeH = (typeof spec.nodeHeight === 'number') ? spec.nodeHeight : GRAPH_CONFIG.nodeHeight;
            // V11.109：目标长宽比（默认跟着面板走）。
            // 只按「单列高度上限」换列不够 —— 158 个 140px 宽的标签会被切成 20 列，得到 5510×492（11:1）的横条。
            // 正解是**按面板长宽比反解「每列行数」**（V11.48 椭圆环那条教训的同一件事）。
            var targetAspect = (typeof spec.targetAspect === 'number' && spec.targetAspect > 0)
                ? spec.targetAspect : (GRAPH_CONFIG.layerTargetAspect || 1.7);

            // ① 按 depth 分组
            var byDepth = {};
            var maxDepth = 0;
            for (var i = 0; i < nodes.length; i++) {
                var d = nodes[i].depth || 0;
                if (d > maxDepth) maxDepth = d;
                (byDepth[d] = byDepth[d] || []).push(nodes[i]);
            }

            // ② 同层按「语义组 → 标签」排序：同色聚成块
            var GROUP_RANK = { center: -1, etymology: 0, morphology: 1, semantic: 2, related: 3 };
            var rankOf = function(n) {
                var g = (typeof typeGroup === 'function') ? typeGroup(n.group || 'related') : 'related';
                var r = GROUP_RANK[g];
                return (r === undefined) ? 3 : r;
            };

            var layers = [];
            var maxN = 0;
            for (var d2 = 0; d2 <= maxDepth; d2++) {
                var col = (byDepth[d2] || []).slice();
                col.sort(function(a, b) {
                    var ra = rankOf(a), rb = rankOf(b);
                    if (ra !== rb) return ra - rb;
                    return String(a.label || a.id).localeCompare(String(b.label || b.id));
                });
                var wMax = 0;
                for (var wi = 0; wi < col.length; wi++) {
                    if ((col[wi].width || 0) > wMax) wMax = col[wi].width;
                }
                layers.push({ depth: d2, nodes: col, wMax: wMax });
                if (col.length > maxN) maxN = col.length;
            }

            // ③ 全局选一个「每列行数 rows」，让整体长宽比最接近 targetAspect
            var hUnit = nodeH + rowGap;
            var bestRows = 1, bestScore = Infinity;
            for (var rowsCand = 1; rowsCand <= maxN; rowsCand++) {
                var hCand = rowsCand * hUnit - rowGap;
                var wCand = 0;
                for (var li0 = 0; li0 < layers.length; li0++) {
                    var L0 = layers[li0];
                    var k0 = Math.max(1, Math.ceil(L0.nodes.length / rowsCand));
                    wCand += k0 * (L0.wMax + colGap);
                }
                wCand -= colGap;
                if (hCand <= 0 || wCand <= 0) continue;
                var score = Math.abs(Math.log((wCand / hCand) / targetAspect));
                if (score < bestScore) { bestScore = score; bestRows = rowsCand; }
            }

            // ④ 按选定的 rows 切列
            var totalW = 0;
            for (var li1 = 0; li1 < layers.length; li1++) {
                var L1 = layers[li1];
                var k1 = Math.max(1, Math.ceil(L1.nodes.length / bestRows));
                var cols1 = [];
                for (var ci = 0; ci < k1; ci++) {
                    var chunk = L1.nodes.slice(ci * bestRows, (ci + 1) * bestRows);
                    if (!chunk.length) continue;
                    var cw = 0;
                    for (var q = 0; q < chunk.length; q++) {
                        if ((chunk[q].width || 0) > cw) cw = chunk[q].width;
                    }
                    cols1.push({ nodes: chunk, width: cw });
                }
                L1.cols = cols1;
                var lw = 0;
                for (var cj = 0; cj < cols1.length; cj++) lw += cols1[cj].width;
                lw += Math.max(0, cols1.length - 1) * colGap;
                L1.width = lw;
                totalW += lw + colGap;
            }
            totalW -= colGap;

            // ⑤ 左老右新：从右往左排层（层内子列从左往右）
            var positions = [];
            var maxH = 0;
            var xCursor = totalW;
            for (var li2 = 0; li2 < layers.length; li2++) {
                var L = layers[li2];
                var left = xCursor - L.width;
                var x = left;
                for (var ck = 0; ck < L.cols.length; ck++) {
                    var C = L.cols[ck];
                    var h = C.nodes.length ? (C.nodes.length - 1) * hUnit + nodeH : 0;
                    var y0 = -h / 2;
                    for (var ni = 0; ni < C.nodes.length; ni++) {
                        positions.push({
                            id: C.nodes[ni].id,
                            depth: L.depth,
                            x: x,
                            y: y0 + ni * hUnit
                        });
                    }
                    if (h > maxH) maxH = h;
                    x += C.width + colGap;
                }
                xCursor = left - colGap;
            }

            return { positions: positions, width: totalW, height: maxH, rows: bestRows, layers: layers.length };
        };

        // 把 computeLayeredLayout 的坐标落到图上，并 fit。
        var applyLayeredLayout = function() {
            if (!ctx.cy) return false;
            var specNodes = [];
            ctx.cy.nodes().forEach(function(n) {
                specNodes.push({
                    id: n.id(),
                    depth: n.data('depth') || 0,
                    width: n.width(),
                    group: n.data('type')   // V11.109：同层按组排序用（同色聚块）
                });
            });
            // 目标长宽比跟着面板走（面板宽扁就多切列、面板高窄就少切列）
            var container = (typeof ctx.cy.container === 'function') ? ctx.cy.container() : null;
            var aspect = (container && container.clientWidth && container.clientHeight)
                ? (container.clientWidth / container.clientHeight)
                : (GRAPH_CONFIG.layerTargetAspect || 1.7);
            var res = computeLayeredLayout({ nodes: specNodes, targetAspect: Math.max(0.5, Math.min(aspect, 8)) });
            var posMap = {};
            for (var i = 0; i < res.positions.length; i++) {
                posMap[res.positions[i].id] = res.positions[i];
            }
            ctx.cy.nodes().forEach(function(n) {
                var p = posMap[n.id()];
                if (p) n.position({ x: p.x, y: p.y });
            });
            ctx.cy.fit(ctx.cy.elements(), GRAPH_CONFIG.layoutPadding);
            return true;
        };

        // 星形图判定：必须恰好一个 type=center，且其它每个节点都只连到它（度 1、邻居就是它）。
        // 展开过第二层、或过滤后出现孤立点 → 不是星形，交回 cose（那条路径没被这次改动碰过）。
        // ==================== V11.111 / V11.112：径向模式（**三级**拓扑） ====================
        // 拓扑是三段：中心词 → 类别方框（方框上写关系类别名）→ 扇形分叉的具体词。
        // V11.111 那版是两段（叶子直连圆心），需求里被明确否掉了 —— 本版重做。
        //
        // 做法：径向模式**自己建一套元素**（中心 + 方框 + 词 + 两级边），退出时用
        // `renderGraph(word, lastGraphData)` 重建标准图。这样已经验收过的标准建图逻辑
        // 一行都不用改，两套图也不会互相污染。
        var radialHistory = [];     // [{word, data}]；data 是缓存，返回时不重新请求
        var radialReqToken = 0;     // 连点两个节点时作废先发后到的响应
        var lastGraphData = null;   // 当前中心词那份 relations（径向建元素要用）
        var radialCollapsed = {};   // {关系类型: true} —— 该类别折叠（方框还在，叶子不画）
        // V11.117：这一轮视口是**为哪个中心词** fit 的。折叠/筛选只重排坐标，不许动视口 ——
        // 否则用户刚放大到 1.0 读完一个类别，点一下折叠就被弹回全图（实测 1.0 → 0.589）。
        var radialFittedWord = null;
        var radialSig = '';         // 元素签名：变了才重建（换词 / 折叠变化 / 筛选变化）

        var syncRadialUi = function() {
            if (radialCanGoBack) radialCanGoBack.value = radialHistory.length > 0;
            if (radialCrumb) {
                var path = radialHistory.map(function(h) { return h.word; });
                if (ctx.currentCenterWord) path.push(ctx.currentCenterWord);
                radialCrumb.value = path.join(' → ');
            }
        };

        var resetRadialHistory = function() {
            radialHistory = [];
            radialCollapsed = {};
            radialSig = '';
            radialFittedWord = null;      // 换词 = 新的一轮，视口重新 fit
            radialReqToken++;
            syncRadialUi();
        };

        // 筛选在径向模式下 = 「只看这几类」。两个入口都要认：
        //   · 多选面板（filterActive + selectedRelationTypes）
        //   · 侧栏单选 chip（filterRelationType ≠ 'all'）
        // 空数组（显式全不选）→ 一个类别都不画，这是有意的。
        var radialFilterTypes = function() {
            if (filterActive && filterActive.value) {
                var sel = (selectedRelationTypes && selectedRelationTypes.value) || [];
                return sel.slice();
            }
            var single = filterRelationType && filterRelationType.value;
            if (single && single !== 'all') return [single];
            return null;
        };

        // 建三级元素：中心 → 方框（hub）→ 词（leaf）
        var buildRadialElements = function(cats, word) {
            var els = [{
                group: 'nodes',
                data: { id: word, label: word, type: 'center', kind: 'center', depth: 0 },
                position: { x: 0, y: 0 }
            }];
            for (var i = 0; i < cats.length; i++) {
                var c = cats[i];
                var hubId = '__hub__' + c.key;
                // 方框上的字：类别名 + 画了几个 + 还有几个没画（用户选的「+N」表示法）
                var label = c.label + ' ' + c.nodes.length + (c.folded ? ' +' + c.folded : '');
                els.push({
                    group: 'nodes',
                    data: {
                        id: hubId, label: label, type: c.key, kind: 'hub',
                        depth: 1, hubKey: c.key, folded: c.folded, total: c.total
                    },
                    position: { x: 0, y: 0 }
                });
                els.push({
                    group: 'edges',
                    // `relation` 与标准图的边同名同义（V11.114 补上）：
                    // 少了它，`updateGraphStats` 从边上收不到关系类型，
                    // 多选面板的选项会被清空 —— 而且再也勾不回来。
                    data: { id: 'e|' + c.key, source: word, target: hubId,
                            type: c.key, relation: c.key, kind: 'hubedge' }
                });
                for (var j = 0; j < c.nodes.length; j++) {
                    var n = c.nodes[j];
                    els.push({
                        group: 'nodes',
                        data: { id: n.id, label: n.label, type: c.key, kind: 'leaf', depth: 2, hubKey: c.key },
                        position: { x: 0, y: 0 }
                    });
                    els.push({
                        group: 'edges',
                        data: { id: 'e|' + c.key + '|' + n.id, source: hubId, target: n.id,
                                type: c.key, relation: c.key, kind: 'leafedge' }
                    });
                }
            }
            ctx.cy.elements().remove();
            ctx.cy.add(els);
        };

        // 把画布摆成三级径向。返回 false = 没摆（调用方走回原布局）。
        var applyRadialLayout = function() {
            if (!ctx.cy) return false;
            var word = ctx.currentCenterWord;
            // 数据优先用 renderGraph 存下来的那份（换中心后它才是对的）；
            // 还没画过图时退回 wordInfo —— 两者是同一个 /api/word 响应，形状一致。
            // 不这么兜底的话，这条路径就只能靠「先 renderGraph 一次」才能走，无头里根本调不到。
            var data = lastGraphData || (ctx.wordInfo && ctx.wordInfo.value) || null;
            if (!word || !data) return false;
            if (typeof buildRadialCategories !== 'function' || typeof computeRadialTreeLayout !== 'function') return false;

            var built = buildRadialCategories(data.relations_flat || {}, {
                labelOf: ctx.relationTypeName,
                onlyTypes: radialFilterTypes(),
                collapsed: radialCollapsed
            });
            if (!built.categories.length) return false;

            var sig = word + '|' + JSON.stringify(radialCollapsed) + '|' +
                built.categories.map(function(c) { return c.key + ':' + c.nodes.length; }).join(',');
            if (sig !== radialSig) {
                buildRadialElements(built.categories, word);
                radialSig = sig;
            }

            var res = computeRadialTreeLayout({
                center: { id: word, label: word, width: 110 },
                categories: built.categories
            });
            if (!res.hubs.length) return false;

            var centerEl = ctx.cy.getElementById(word);
            if (centerEl && centerEl.length) centerEl.position({ x: 0, y: 0 });
            res.hubs.forEach(function(h) {
                var el = ctx.cy.getElementById(h.id);
                if (el && el.length) el.position({ x: h.x, y: h.y });
            });
            res.leaves.forEach(function(lf) {
                var el = ctx.cy.getElementById(lf.id);
                if (el && el.length) el.position({ x: lf.x, y: lf.y });
            });

            // 环里放不下的：**藏起来并报数**。这些元素建过了（它们属于这一类），
            // 但不藏的话坐标还停在 (0,0) —— 会全部叠在圆心，看着像一团毛球。
            res.overflow.forEach(function(o) {
                var el = ctx.cy.getElementById(o.id);
                if (el && el.length) el.style('display', 'none');
            });

            if (ctx.graphStats) {
                ctx.graphStats.ringHidden = res.overflow.length;
                // 「画了几个」必须是**真的落到画布上**的叶子数（`res.leaves`），不是
                // `built.stats.drawn`（那是「进入类别的词数」）。差别就在于环容量不够时
                // 会有一批进 `overflow` 被藏起来 —— 实测 biology：进入 48 个、落位 34 个。
                // 直接上报 48 就是「数字和画面打架」，正是 V11.48 那条规矩要防的。
                var stR = {};
                for (var sk in built.stats) stR[sk] = built.stats[sk];
                stR.drawn = res.leaves.length;
                stR.folded = Math.max(0, built.stats.totalWords - res.leaves.length);
                stR.overflow = res.overflow.length;
                ctx.graphStats.radial = stR;           // 顶栏径向口径（几类 / 画了几个 / 折了几个）
                // 节点/边数必须按**径向实际画出来的**算：标准图 biology 有上百个节点，
                // 径向只剩 1 + 类别数 + 每类前 6 个。沿用旧数字 = 顶栏和画面打架，
                // 正是 V11.48 立下「只数画出来的」那条规矩要防的事。
                ctx.graphStats.nodes = 1 + res.hubs.length + res.leaves.length;
                ctx.graphStats.edges = res.hubs.length + res.leaves.length;
                ctx.graphStats.depth = 2;              // 三级拓扑 = depth 0 / 1 / 2
            }
            // V11.117：**只有中心词变了（或首次进入）才 fit**。
            // 折叠 / 展开类别、改筛选都会走到这里，但那时坐标只是**重排**，
            // 视口该留在用户手上 —— 实测「放大到 1.0 后点一次折叠」会被 fit 打回 0.589。
            // 而换中心词**必须** fit：新词的图可能整个在屏幕外。
            if (ctx.currentCenterWord !== radialFittedWord) {
                ctx.cy.fit(ctx.cy.elements(), 40);
                radialFittedWord = ctx.currentCenterWord;
            }
            return true;
        };

        // 点方框 = 折叠 / 展开这一类（方框自己不动，只是它下面的扇形收起来）
        var toggleRadialCategory = function(key) {
            if (!key) return;
            radialCollapsed[key] = !radialCollapsed[key];
            radialSig = '';                       // 强制重建（方框上的数字要跟着变）
            if (ctx.cy) runLayout();
        };

        var toggleRadialMode = function() {
            if (!radialMode) return;
            radialMode.value = !radialMode.value;
            radialCollapsed = {};
            radialSig = '';
            radialFittedWord = null;      // 下次进径向要重新 fit（别沿用上一轮的判断）
            if (!radialMode.value) radialHistory = [];   // 关掉 = 结束这一轮下钻
            syncRadialUi();
            if (!ctx.cy) return;
            if (radialMode.value) {
                runLayout();                             // 径向自己建元素
            } else if (ctx.currentCenterWord) {
                renderGraph(ctx.currentCenterWord, lastGraphData);  // 回标准图（不重新查库）
            }
        };

        // 换中心：压历史 → 取新中心的关系词 → 重画（会走 runLayout 里的径向分支）
        var setRadialCenter = function(nodeId) {
            if (!radialMode || !radialMode.value) return;
            if (!nodeId || nodeId === ctx.currentCenterWord) return;
            if (String(nodeId).indexOf('__hub__') === 0) return;   // 方框不是词，不能当中心
            var token = ++radialReqToken;
            var prevWord = ctx.currentCenterWord;
            var prevData = lastGraphData;
            hideNodeInfo();
            WordAPI.getWordInfo(nodeId).then(function(data) {
                if (token !== radialReqToken) return;    // 先发后到的作废
                if (prevWord) radialHistory.push({ word: prevWord, data: prevData });
                radialCollapsed = {};                    // 新中心 = 新的一套类别
                radialSig = '';
                renderGraph(nodeId, data);
                syncRadialUi();
            }).catch(function() {
                if (token !== radialReqToken) return;
                error.value = '换中心失败：取不到「' + nodeId + '」的关系词';
            });
        };

        var radialBack = function() {
            if (!radialHistory.length) return;
            radialReqToken++;                            // 让飞行中的换中心请求作废
            var prev = radialHistory.pop();
            radialCollapsed = {};
            radialSig = '';
            renderGraph(prev.word, prev.data);           // 数据在历史里，不重新请求
            syncRadialUi();
        };

        var starHubId = function() {
            if (!ctx.cy) return null;
            var nodes = ctx.cy.nodes();
            if (nodes.length < 3) return null;
            var hubId = null;
            nodes.forEach(function(n) {
                if (!hubId && n.data('type') === 'center') hubId = n.id();
            });
            if (!hubId) return null;
            var isStar = true;
            nodes.forEach(function(n) {
                if (!isStar || n.id() === hubId) return;
                var nb = n.neighborhood('node');
                if (nb.length !== 1 || nb[0].id() !== hubId) isStar = false;
            });
            return isStar ? hubId : null;
        };

        var applyStarRingLayout = function(hubId) {
            var container = (typeof ctx.cy.container === 'function') ? ctx.cy.container() : null;
            var width = (container && container.clientWidth) || 800;
            var height = (container && container.clientHeight) || 420;
            var hubNode = ctx.cy.getElementById(hubId);
            if (hubNode.length === 0) return false;

            var leaves = [];
            ctx.cy.nodes().forEach(function(n) {
                if (n.id() === hubId) return;
                leaves.push({ id: n.id(), width: n.width() });
            });

            var res = computeRingLayout({
                width: width,
                height: height,
                pad: GRAPH_CONFIG.layoutPadding,
                hub: { id: hubId, width: hubNode.width(), height: hubNode.height() },
                leaves: leaves
            });

            hubNode.position({ x: 0, y: 0 });
            var shown = {};
            for (var i = 0; i < res.positions.length; i++) {
                var p = res.positions[i];
                var ele = ctx.cy.getElementById(p.id);
                if (ele.length === 0) continue;
                ele.position({ x: p.x, y: p.y });
                ele.style('display', 'element');
                shown[p.id] = true;
            }
            for (var j = 0; j < leaves.length; j++) {
                if (shown[leaves[j].id]) continue;
                ctx.cy.getElementById(leaves[j].id).style('display', 'none');
            }

            ctx.graphStats.ringHidden = res.hidden;
            ctx.cy.fit(ctx.cy.elements(':visible'), GRAPH_CONFIG.layoutPadding);
            return true;
        };

        var runLayout = function() {
            if (!ctx.cy) return;
            // V11.48：上一轮星形布局可能把放不下的节点设成了 display:none。
            // 换词/展开/重建前必须复位 —— 否则那些节点「还在图里、却谁也不显示」，
            // 而且没人报数（正是本项目最忌讳的静默隐藏）。
            ctx.cy.nodes().style('display', 'element');
            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;

            // V11.114：径向统计**每一轮先清空**。布局可能因为「没数据 / 筛到一类不剩」
            // 退回标准图，那时顶栏还挂着上一轮的「类别: 10」就是纯假数字 ——
            // 清空后模板自动回落到标准口径（节点/边/深度），不会两边都写。
            if (ctx.graphStats) ctx.graphStats.radial = null;

            // V11.111：径向模式优先 —— 中心在圆心、同类聚成扇区，不交给任何力导向
            if (radialMode && radialMode.value) {
                if (applyRadialLayout()) return;
            }

            var hubId = starHubId();
            if (hubId && applyStarRingLayout(hubId)) return;

            // V11.99+（C 第一刀）：非星形图走分层布局（depth = 时间轴，左老右新），
            // 不再交给力导向 —— 力导向把「谁来自谁」的方向揉掉了。
            if (applyLayeredLayout()) return;

            var layout = ctx.cy.layout({
                name: 'cose',
                padding: GRAPH_CONFIG.layoutPadding,
                idealEdgeLength: GRAPH_CONFIG.idealEdgeLength,
                nodeRepulsion: GRAPH_CONFIG.nodeRepulsion,
                gravity: GRAPH_CONFIG.gravity,
                animate: true,
                animationDuration: 600,
                randomize: false,
                fit: true,
                componentSpacing: 100,
                nodeOverlap: 10,
                edgeElasticity: 100,
                nestingFactor: 5
            });
            layout.run();
        };
        var runIncrementalLayout = function() {
            if (!ctx.cy) return;

            // V11.48：展开后图不再是星形，会走回 cose —— 必须先把上一轮环布局藏起来的
            // 节点放出来，否则「双击展开」看起来像什么都没多。
            ctx.cy.nodes().style('display', 'element');
            if (ctx.graphStats) ctx.graphStats.ringHidden = 0;

            // V11.99+（C）：展开后非星形 → 也走分层布局（确定性、一致的方向感），
            // 不再用 cose + 恢复旧坐标那套 —— 分层布局本身是确定性的，整图重排不漂。
            if (applyLayeredLayout()) return;

            // 兜底：万一分层布局没成（例如 cy 不存在），退回 cose。
            var layout = ctx.cy.layout({
                name: 'cose',
                padding: GRAPH_CONFIG.layoutPadding,
                idealEdgeLength: 100,
                nodeRepulsion: 6000,
                gravity: 0.03,
                animate: true,
                animationDuration: 500,
                randomize: false,
                fit: false,
                componentSpacing: 80,
                nodeOverlap: 30,
                edgeElasticity: 60,
                nestingFactor: 5,
                numIter: 500
            });
            layout.run();
        };
        var runCollisionLight = function() {
            if (!ctx.cy) return;

            var nodes = ctx.cy.nodes();
            var nodeCount = nodes.length;
            if (nodeCount < 2) return;

            // 根据节点数量动态调整参数
            var iterations = nodeCount < 50 ? 8 : (nodeCount < 150 ? 6 : 4);
            var minGap = nodeCount < 50 ? 18 : (nodeCount < 150 ? 15 : 12);
            var pushStrength = 1.5;

            for (var iter = 0; iter < iterations; iter++) {
                var moved = false;

                for (var i = 0; i < nodeCount; i++) {
                    for (var j = i + 1; j < nodeCount; j++) {
                        var n1 = nodes[i];
                        var n2 = nodes[j];

                        var pos1 = n1.position();
                        var pos2 = n2.position();

                        var w1 = getNodeWidth(n1.data('label'));
                        var w2 = getNodeWidth(n2.data('label'));
                        var h = GRAPH_CONFIG.nodeHeight;

                        var overlapX = (w1 + w2) / 2 + minGap - Math.abs(pos1.x - pos2.x);
                        var overlapY = h + minGap - Math.abs(pos1.y - pos2.y);

                        if (overlapX > 0 && overlapY > 0) {
                            moved = true;
                            var dx = pos2.x - pos1.x;
                            var dy = pos2.y - pos1.y;
                            var dist = Math.sqrt(dx * dx + dy * dy) || 1;

                            var pushDist = (overlapX < overlapY ? overlapX : overlapY) * pushStrength;
                            var pushRatio = pushDist / dist / 2;

                            n1.position({
                                x: pos1.x - dx * pushRatio,
                                y: pos1.y - dy * pushRatio
                            });
                            n2.position({
                                x: pos2.x + dx * pushRatio,
                                y: pos2.y + dy * pushRatio
                            });
                        }
                    }
                }

                if (!moved) break;
            }
        };
        var runCollisionFull = function() {
            if (!ctx.cy) return;

            var nodes = ctx.cy.nodes();
            var nodeCount = nodes.length;
            if (nodeCount < 2) return;

            // 根据节点数量动态调整参数
            var maxRounds = nodeCount < 50 ? 3 : (nodeCount < 150 ? 2 : 1);
            var iterationsPerRound = nodeCount < 50 ? 12 : (nodeCount < 150 ? 8 : 5);
            var minGap = nodeCount < 50 ? 20 : (nodeCount < 150 ? 16 : 13);
            var pushStrength = 1.8;

            // 多轮碰撞，每轮后检查是否还有重叠
            for (var round = 0; round < maxRounds; round++) {
                var hasOverlap = false;

                for (var iter = 0; iter < iterationsPerRound; iter++) {
                    var moved = false;

                    for (var i = 0; i < nodeCount; i++) {
                        for (var j = i + 1; j < nodeCount; j++) {
                            var n1 = nodes[i];
                            var n2 = nodes[j];

                            var pos1 = n1.position();
                            var pos2 = n2.position();

                            var w1 = getNodeWidth(n1.data('label'));
                            var w2 = getNodeWidth(n2.data('label'));
                            var h = GRAPH_CONFIG.nodeHeight;

                            var overlapX = (w1 + w2) / 2 + minGap - Math.abs(pos1.x - pos2.x);
                            var overlapY = h + minGap - Math.abs(pos1.y - pos2.y);

                            if (overlapX > 0 && overlapY > 0) {
                                hasOverlap = true;
                                moved = true;
                                var dx = pos2.x - pos1.x;
                                var dy = pos2.y - pos1.y;
                                var dist = Math.sqrt(dx * dx + dy * dy) || 1;

                                var pushDist = (overlapX < overlapY ? overlapX : overlapY) * pushStrength;
                                var pushRatio = pushDist / dist / 2;

                                n1.position({
                                    x: pos1.x - dx * pushRatio,
                                    y: pos1.y - dy * pushRatio
                                });
                                n2.position({
                                    x: pos2.x + dx * pushRatio,
                                    y: pos2.y + dy * pushRatio
                                });
                            }
                        }
                    }

                    if (!moved) break;
                }

                // 如果这一轮没有重叠了，提前结束
                if (!hasOverlap) break;
            }
        };
        var runRealtimeCollision = function(draggedNode) {
            if (!ctx.cy || !draggedNode) return;

            var allNodes = ctx.cy.nodes();
            var nodeCount = allNodes.length;
            if (nodeCount < 2) return;

            var dragPos = draggedNode.position();
            var dragWidth = getNodeWidth(draggedNode.data('label'));
            var dragHeight = GRAPH_CONFIG.nodeHeight;
            var minGap = 10;              // 最小间距（拖动时稍微小一点，更灵活）
            var pushStrength = 1.0;       // 推开力度（适中，不要太猛）
            var maxIterations = 2;        // 最多迭代次数（拖动时不需要太多）

            // 记录被推开的节点，用于连锁碰撞
            var pushedNodes = [];

            // 第一轮：检测被拖动节点与其他节点的碰撞
            for (var i = 0; i < nodeCount; i++) {
                var otherNode = allNodes[i];
                if (otherNode.id() === draggedNode.id()) continue;

                var otherPos = otherNode.position();
                var otherWidth = getNodeWidth(otherNode.data('label'));

                // 计算重叠
                var overlapX = (dragWidth + otherWidth) / 2 + minGap - Math.abs(dragPos.x - otherPos.x);
                var overlapY = (dragHeight + minGap) - Math.abs(dragPos.y - otherPos.y);

                if (overlapX > 0 && overlapY > 0) {
                    // 有重叠，把其他节点推开（被拖动的节点不动）
                    var dx = otherPos.x - dragPos.x;
                    var dy = otherPos.y - dragPos.y;
                    var dist = Math.sqrt(dx * dx + dy * dy) || 1;

                    var pushDist = (overlapX < overlapY ? overlapX : overlapY) * pushStrength;
                    var pushX = (dx / dist) * pushDist;
                    var pushY = (dy / dist) * pushDist;

                    otherNode.position({
                        x: otherPos.x + pushX,
                        y: otherPos.y + pushY
                    });

                    pushedNodes.push(otherNode);
                }
            }

            // 第二轮：连锁碰撞（被推开的节点如果碰到其他节点，也推开）
            for (var iter = 1; iter < maxIterations; iter++) {
                if (pushedNodes.length === 0) break;

                var newPushedNodes = [];

                for (var p = 0; p < pushedNodes.length; p++) {
                    var pushedNode = pushedNodes[p];
                    var pushedPos = pushedNode.position();
                    var pushedWidth = getNodeWidth(pushedNode.data('label'));

                    for (var j = 0; j < nodeCount; j++) {
                        var targetNode = allNodes[j];
                        if (targetNode.id() === pushedNode.id()) continue;
                        if (targetNode.id() === draggedNode.id()) continue;

                        var targetPos = targetNode.position();
                        var targetWidth = getNodeWidth(targetNode.data('label'));

                        var cOverlapX = (pushedWidth + targetWidth) / 2 + minGap - Math.abs(pushedPos.x - targetPos.x);
                        var cOverlapY = (dragHeight + minGap) - Math.abs(pushedPos.y - targetPos.y);

                        if (cOverlapX > 0 && cOverlapY > 0) {
                            var cdx = targetPos.x - pushedPos.x;
                            var cdy = targetPos.y - pushedPos.y;
                            var cdist = Math.sqrt(cdx * cdx + cdy * cdy) || 1;

                            var cPushDist = (cOverlapX < cOverlapY ? cOverlapX : cOverlapY) * pushStrength * 0.8;
                            var cPushX = (cdx / cdist) * cPushDist;
                            var cPushY = (cdy / cdist) * cPushDist;

                            targetNode.position({
                                x: targetPos.x + cPushX,
                                y: targetPos.y + cPushY
                            });

                            newPushedNodes.push(targetNode);
                        }
                    }
                }

                pushedNodes = newPushedNodes;
            }
        };
        var updateEdgeHighlight = function() {
            if (!ctx.cy) return;

            // 先清除所有边的高亮和淡化状态
            ctx.cy.edges().removeClass('highlighted');
            ctx.cy.edges().removeClass('dimmed-edge');

            // 如果没有开启边聚焦模式，直接返回
            if (!edgeFocusMode.value) return;

            // 获取选中的节点
            var selectedNodes = ctx.cy.nodes('.selected');
            if (selectedNodes.length === 0) return;

            // 给选中节点的相邻边加高亮
            selectedNodes.connectedEdges().addClass('highlighted');

            // 给非高亮的边加淡化
            ctx.cy.edges().not('.highlighted').addClass('dimmed-edge');
        };
        var toggleEdgeFocus = function() {
            edgeFocusMode.value = !edgeFocusMode.value;
            updateEdgeHighlight();
        };
        var updateDisplayDepth = function() {
            if (!ctx.cy) return;

            var maxD = displayDepth.value;

            // 先清除所有节点的淡化状态
            ctx.cy.nodes().removeClass('dimmed');

            // 如果是0（全部显示），直接返回
            if (maxD === 0) return;

            // 给超过层数的节点加淡化
            ctx.cy.nodes().forEach(function(node) {
                var depth = node.data('depth') || 0;
                if (depth > maxD) {
                    node.addClass('dimmed');
                }
            });
        };
        var setDisplayDepth = function(depth) {
            displayDepth.value = depth;
            updateDisplayDepth();
        };
        var updateEdgeStyle = function() {
            if (!ctx.cy) return;

            var style = edgeStyle.value;
            ctx.cy.edges().style('curve-style', style);

            // 快速线模式下，去掉箭头（快速线不支持箭头）
            if (style === 'haystack') {
                ctx.cy.edges().style('target-arrow-shape', 'none');
            } else {
                ctx.cy.edges().style('target-arrow-shape', 'triangle');
            }
        };
        var setEdgeStyle = function(style) {
            edgeStyle.value = style;
            updateEdgeStyle();
        };
        var updateFisheye = function() {
            if (!ctx.cy || !fisheyeEnabled.value || !ctx.fisheyeMousePos) return;

            var centerX = ctx.fisheyeMousePos.x;
            var centerY = ctx.fisheyeMousePos.y;
            var radius = 150;  // 鱼眼效果半径
            var maxScale = 1.5; // 最大放大倍数

            ctx.cy.nodes().forEach(function(node) {
                var pos = node.renderedPosition();
                var dx = pos.x - centerX;
                var dy = pos.y - centerY;
                var dist = Math.sqrt(dx * dx + dy * dy);

                if (dist < radius) {
                    // 在鱼眼范围内，根据距离计算放大倍数
                    var scale = 1 + (maxScale - 1) * (1 - dist / radius);
                    var baseWidth = getNodeWidth(node.data('label'));
                    var baseHeight = GRAPH_CONFIG.nodeHeight;

                    // 选中节点保持原有大小，不参与鱼眼
                    if (!node.hasClass('selected')) {
                        node.style('width', (baseWidth * scale) + 'px');
                        node.style('height', (baseHeight * scale) + 'px');
                        node.style('font-size', (GRAPH_CONFIG.fontSize * scale) + 'px');
                    }
                } else {
                    // 不在范围内，恢复原始大小
                    if (!node.hasClass('selected')) {
                        node.style('width', '');
                        node.style('height', '');
                        node.style('font-size', '');
                    }
                }
            });
        };
        var toggleFisheye = function() {
            fisheyeEnabled.value = !fisheyeEnabled.value;

            // 关闭鱼眼时，恢复所有节点的原始大小
            if (!fisheyeEnabled.value) {
                if (ctx.cy) {
                    ctx.cy.nodes().style('width', '');
                    ctx.cy.nodes().style('height', '');
                    ctx.cy.nodes().style('font-size', '');
                }
                ctx.fisheyeMousePos = null;
            }
        };
        var updateGraphStats = function() {
            if (!ctx.cy) return;
            // V11.48：只数「画出来的」。环布局会把放不下的节点设成 display:none，
            // 若照旧数全部，顶栏会写「节点: 51」而屏幕上只有 12 个 —— 数字和画面打架，
            // 而且正好掩盖了「有东西没画」这件事。被藏起来的数量单独进 ringHidden，界面必须显示。
            var visNodes = 0, visEdges = 0, hiddenNodes = 0;
            ctx.cy.nodes().forEach(function(n) {
                if (n.visible()) visNodes++; else hiddenNodes++;
            });
            ctx.cy.edges().forEach(function(e) {
                if (e.visible()) visEdges++;
            });
            ctx.graphStats.nodes = visNodes;
            ctx.graphStats.edges = visEdges;
            ctx.graphStats.ringHidden = hiddenNodes;

            // 计算最大深度
            var maxD = 0;
            ctx.cy.nodes().forEach(function(node) {
                var d = node.data('depth') || 0;
                if (d > maxD) maxD = d;
            });
            ctx.graphStats.depth = maxD;

            // V11.104：把「图上真实出现的关系类型」写回响应式 ref（多选面板据此列选项）。
            // 用**全部边**（含被筛选 hidden 的），否则一筛就把没选中的类型从清单里抹掉、再也勾不回来。
            //
            // V11.114：径向模式**跳过**这一步。径向图只画「留下的那几类」（还受 maxCategories
            // 上限），边集天然是全集的一个子集 —— 拿它重写清单，一进径向模式就丢类型。
            if (radialMode && radialMode.value) return;
            var tset = {};
            ctx.cy.edges().forEach(function(e) {
                var r = e.data('relation');
                if (r) tset[r] = 1;
            });
            if (ctx.graphRelationTypes) ctx.graphRelationTypes.value = Object.keys(tset);
        };
        var zoomIn = function() {
            if (!ctx.cy) return;
            ctx.cy.zoom(ctx.cy.zoom() * 1.2);
        };
        var zoomOut = function() {
            if (!ctx.cy) return;
            ctx.cy.zoom(ctx.cy.zoom() * 0.8);
        };
        var fitGraph = function() {
            if (!ctx.cy) return;
            ctx.cy.fit(undefined, 30);
        };
        var resetGraph = function() {
            if (!ctx.cy) return;
            ctx.cy.elements().remove();
            ctx.expandedNodeSet.clear();
            ctx.nodeDepthMap = {};
            resetVariants();
            graphReady.value = false;
            ctx.graphStats.nodes = 0;
            ctx.graphStats.edges = 0;
            ctx.graphStats.depth = 0;
            ctx.graphStats.ringHidden = 0;
            fullNetworkToken++;              // 换词：作废在途的全图请求
            fullNetworkMode.value = false;
        };
        var fullNetworkToken = 0;   // 换词/退出全图时作废在途的全图请求
        var toggleFullNetwork = function() {
            if (!wordInfo.value) {
                error.value = '请先搜索一个单词';
                return;
            }

            // 如果是退出全图模式
            if (fullNetworkMode.value) {
                fullNetworkToken++;
                fullNetworkMode.value = false;
                if (wordInfo.value) {
                    renderGraph(wordInfo.value.word, wordInfo.value);
                }
                return;
            }

            // 进入全图模式前，先确认
            var confirmMsg = '⚠️ 全图模式会加载该单词的完整知识网络，可能包含数百个节点。\n\n';
            confirmMsg += '为防止浏览器卡死，已限制最多加载 ' + GRAPH_CONFIG.maxFullNetworkNodes + ' 个节点。\n\n';
            confirmMsg += '如果全图太大，建议使用探索式模式（点击节点逐步展开）。\n\n';
            confirmMsg += '确定要加载全图吗？';

            if (!confirm(confirmMsg)) {
                return;
            }

            fullNetworkMode.value = true;
            loading.value = true;
            error.value = '';
            var token = ++fullNetworkToken;

            // 超时保护
            var timeoutId = setTimeout(function() {
                if (token !== fullNetworkToken) return;
                error.value = '全图加载超时（超过' + (GRAPH_CONFIG.fullNetworkTimeout / 1000) + '秒），已取消。建议使用探索式模式。';
                fullNetworkMode.value = false;
                loading.value = false;
            }, GRAPH_CONFIG.fullNetworkTimeout);

            // 请求全图数据，后端也限制节点数
            // V11.128：走 Http。这里沿用严格解析（原来就是 `res.json()`）——
            // 全图 body 坏掉必须进 catch 报错，不能静默成一张空图。
            Http.raw('/api/word/' + encodeURIComponent(wordInfo.value.word) + '/full_network?max_nodes=' + GRAPH_CONFIG.maxFullNetworkNodes + '&max_depth=' + GRAPH_CONFIG.fullNetworkMaxDepth)
                .then(function(res) {
                    clearTimeout(timeoutId);
                    return Http.jsonStrict(res);
                })
                .then(function(data) {
                    if (token !== fullNetworkToken) return;
                    if (!ctx.cy) return;

                    ctx.cy.elements().remove();
                    ctx.expandedNodeSet.clear();
                    ctx.nodeDepthMap = {};
                    resetVariants();

                    var nodeCount = 0;
                    var edgeCount = 0;
                    var totalNodes = 0;

                    // 统计总节点数（用于提示是否被截断）
                    if (data.nodes && Array.isArray(data.nodes)) {
                        totalNodes = data.nodes.length;
                    }

                    // 添加节点（限制数量）
                    if (data.nodes && Array.isArray(data.nodes)) {
                        for (var i = 0; i < data.nodes.length; i++) {
                            if (nodeCount >= GRAPH_CONFIG.maxFullNetworkNodes) break;
                            var n = data.nodes[i];
                            var nId = extractWord(n);
                            if (!nId) continue;
                            // V11.103：API 的 full_network 把中心词标成 `type:'word'` + `is_center:true`，
                            // 直接 extractRelationType 会得到 `'word'` → 中心词被画成灰色（不是红色）、
                            // 悬停/信息框的关系类型显示英文 `word`。中心词必须显式落成 `center`。
                            var nType = (n && n.is_center) ? 'center' : extractRelationType(n);
                            var nDepth = (typeof n === 'object' && n.depth) ? n.depth : 0;
                            var added = addGraphNode(nId, nId, nType, nDepth);
                            if (added) nodeCount++;
                        }
                    }

                    // 添加边（只添加两端都存在的边）
                    if (data.edges && Array.isArray(data.edges)) {
                        for (var i = 0; i < data.edges.length; i++) {
                            var e = data.edges[i];
                            var src = (typeof e === 'object') ? (e.source || e.from || '') : '';
                            var tgt = (typeof e === 'object') ? (e.target || e.to || '') : '';
                            var rel = extractRelationType(e);
                            if (src && tgt && ctx.cy.getElementById(src).length > 0 && ctx.cy.getElementById(tgt).length > 0) {
                                addGraphEdge(src, tgt, rel);
                                edgeCount++;
                            }
                        }
                    }

                    // 标记所有节点为已展开（全图模式下不需要再展开）
                    ctx.cy.nodes().forEach(function(node) {
                        ctx.expandedNodeSet.add(node.id());
                        node.addClass('expanded');
                    });

                    runLayout();
                    updateGraphStats();

                    // 如果节点被截断，提示用户
                    if (totalNodes > GRAPH_CONFIG.maxFullNetworkNodes) {
                        error.value = '⚠️ 全图共 ' + totalNodes + ' 个节点，已截断为前 ' + GRAPH_CONFIG.maxFullNetworkNodes + ' 个。完整图谱建议使用探索式模式逐步展开。';
                    }

                    console.log('全图加载完成：节点' + nodeCount + '个，边' + edgeCount + '条');
                })
                .catch(function(err) {
                    clearTimeout(timeoutId);
                    if (token !== fullNetworkToken) return;
                    console.error('全图模式加载失败:', err);
                    error.value = '全图模式加载失败：' + err.message + '。建议使用探索式模式。';
                    fullNetworkMode.value = false;
                })
                .finally(function() {
                    if (token === fullNetworkToken) loading.value = false;
                });
        };
        var togglePhysics = function() {
            physicsEnabled.value = !physicsEnabled.value;
            if (physicsEnabled.value) {
                runCollision();
            }
        };
        var runCollision = function() {
            if (!ctx.cy || !physicsEnabled.value) return;

            var nodes = ctx.cy.nodes();
            var nodeCount = nodes.length;
            if (nodeCount < 2) return;

            // 调用更充分的完整碰撞检测
            runCollisionFull();

            // 碰撞后自动适应窗口
            setTimeout(function() {
                if (ctx.cy) ctx.cy.fit(undefined, 30);
            }, 100);
        };
        var filterByRelation = function(relationType) {
            if (!ctx.cy) return;

            filterRelationType.value = relationType;

            // 先显示所有元素
            ctx.cy.elements().removeClass('hidden');

            // 如果是"全部"，直接返回
            if (relationType === 'all') {
                return;
            }

            // 隐藏不匹配的边
            ctx.cy.edges().forEach(function(edge) {
                var edgeRel = edge.data('relation') || 'default';
                if (edgeRel !== relationType) {
                    edge.addClass('hidden');
                }
            });

            // V11.107：没勾选的类型 → 节点直接隐藏（中心词除外），与多选面板同一套判据。
            ctx.cy.nodes().forEach(function(node) {
                var nodeType = node.data('type') || 'default';
                if (nodeType === 'center' || nodeType === relationType) {
                    return;
                }
                node.addClass('hidden');
            });

            console.log('筛选关系类型：' + relationType);

            // V11.112：径向模式下要重排（扇区按可见类别重算，不然中间留空档）
            if (radialMode && radialMode.value) {
                radialSig = '';
                runLayout();
            }
        };
        // V11.106：把「全显示」物化成显式列表 —— 第一次改动筛选时才调用。
        // 不物化的话，「取消勾选 A」会被当成「只选 A」，其余全消失（语义反了）。
        var materializeFilter = function() {
            if (filterActive && filterActive.value) return;
            selectedRelationTypes.value = ((ctx.graphRelationTypes && ctx.graphRelationTypes.value) || []).slice();
            if (filterActive) filterActive.value = true;
        };
        var isRelationSelected = function(type) {
            // V11.106：没筛过 = 全显示（面板全勾）；筛过 = 只看显式选中的
            if (!filterActive || !filterActive.value) return true;
            return selectedRelationTypes.value.indexOf(type) !== -1;
        };
        var toggleRelationFilter = function(type) {
            materializeFilter();
            var cur = selectedRelationTypes.value;
            if (cur.indexOf(type) === -1) {
                selectedRelationTypes.value = cur.concat([type]);   // 勾上 = 显示
            } else {
                selectedRelationTypes.value = cur.filter(function(t) { return t !== type; });  // 取消 = 隐藏
            }
            applyMultiRelationFilter();
        };
        var selectAllRelations = function() {
            // V11.104：全选 = 当前图上**所有**真实类型（此前手抄 15 条，其中 8 条库里根本不存在，
            // 又漏掉 etymology_relation / meronym / morphophonology 等 → 「全选」之后词源链反而消失）
            var all = (ctx.graphRelationTypes && ctx.graphRelationTypes.value) || [];
            selectedRelationTypes.value = all.slice();
            if (filterActive) filterActive.value = true;   // V11.106：显式「全选」= 筛过，但显示全部
            applyMultiRelationFilter();
        };
        // V11.104：点组标题 → 整组在「全选 / 全不选」之间切换
        var toggleGroupFilter = function(types) {
            var list = (types || []).slice();
            if (!list.length) return;
            materializeFilter();
            var cur = selectedRelationTypes.value;
            var allIn = list.every(function(t) { return cur.indexOf(t) !== -1; });
            if (allIn) {
                selectedRelationTypes.value = cur.filter(function(t) { return list.indexOf(t) === -1; });
            } else {
                var next = cur.slice();
                list.forEach(function(t) { if (next.indexOf(t) === -1) next.push(t); });
                selectedRelationTypes.value = next;
            }
            applyMultiRelationFilter();
        };
        var clearAllRelations = function() {
            // V11.106：「清空」= 显式全隐藏（不是恢复到全显示）；要恢复全显示点「全选」
            selectedRelationTypes.value = [];
            if (filterActive) filterActive.value = true;
            applyMultiRelationFilter();
        };
        var applyMultiRelationFilter = function() {
            if (!ctx.cy) return;

            // 先显示所有元素
            ctx.cy.elements().removeClass('hidden');

            // V11.106：没筛过 → 全显示；筛过且一个都没选 → 全隐藏（不再是「空=全显示」）
            if (!filterActive || !filterActive.value) {
                return;
            }

            var selectedTypes = selectedRelationTypes.value;

            // 隐藏不匹配的边
            ctx.cy.edges().forEach(function(edge) {
                var edgeRel = edge.data('relation') || 'default';
                if (selectedTypes.indexOf(edgeRel) === -1) {
                    edge.addClass('hidden');
                }
            });

            // V11.107：没勾选的类型 → **节点直接隐藏**（中心词除外）。
            // 之前的判据是「没有可见边才藏」，于是「类型没勾选、但还连着一条已选类型的边」的节点
            // 会留在图上 —— 用户看到的就是「取消勾选了一类，它的节点还在」。
            // 现在只看节点自己的 type：不在选中列表里就藏（边跟着端点一起不渲染）。
            ctx.cy.nodes().forEach(function(node) {
                var nodeType = node.data('type') || 'default';
                if (nodeType === 'center') {
                    return;   // 中心词始终显示
                }
                if (selectedTypes.indexOf(nodeType) === -1) {
                    node.addClass('hidden');
                }
            });

            console.log('多选筛选关系类型：' + selectedTypes.join(', '));

            // V11.112：径向模式下「筛选」= 只看这几类 → 重建类别再重排。
            // 只加 hidden 类是不够的：扇区还是按原来的类别宽度分好的，中间会留一块空档。
            if (radialMode && radialMode.value) {
                radialSig = '';
                runLayout();
            }
        };
        var expandInGraph = function() {
            if (!wordInfo.value) return;
            if (!graphReady.value) {
                renderGraph(wordInfo.value.word, wordInfo.value);
            } else {
                expandNode(wordInfo.value.word);
            }
        };

        // ==================== V11.20：导出图表 / 数据 ====================
        // T4 盘点里的「①图谱导出 PNG / JSON」——旧版 layout-utils.js 有，换 Vue 架构时整块丢了。
        var _exportMsgTimer = null;

        // 提示写进 graphExportMsg 后自动消失；失败信息留久一点，成功提示短一点
        var setExportMsg = function(text, isError) {
            if (!graphExportMsg) return;
            graphExportMsg.value = text;
            if (graphExportErr) graphExportErr.value = !!isError;
            if (_exportMsgTimer) clearTimeout(_exportMsgTimer);
            _exportMsgTimer = setTimeout(function() {
                graphExportMsg.value = '';
                if (graphExportErr) graphExportErr.value = false;
            }, isError ? 6000 : 3000);
        };

        // 导出前的统一守卫：图谱没建或者为空时，别生成一个空文件糊弄用户。
        // ctx.cy 由 onMounted 里的 initGraph 赋值（app.js 里初始是 null；Cytoscape 加载失败
        // 时也会一直保持 null），所以这两步都必须挡住，否则下面 ctx.cy.nodes() 会直接抛错。
        var exportGuard = function() {
            if (!ctx.cy) return '图谱尚未初始化，请先搜索一个单词';
            if (ctx.cy.nodes().length === 0) return '图谱为空，没有可导出的内容';
            return '';
        };

        // 文件名：知识图谱_<当前词>_<日期>；词里的非法字符由 utils 的
        // sanitizeFileName 统一处理（V11.25 起下载与清洗只有一份实现）
        var exportFileName = function(ext) {
            var w = (searchWord && searchWord.value) ? String(searchWord.value) : '';
            w = sanitizeFileName(w, 'export').slice(0, 40);
            var d = new Date();
            var pad = function(n) { return (n < 10 ? '0' : '') + n; };
            return '知识图谱_' + w + '_' + d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + '.' + ext;
        };

        // 组装导出数据（纯数据，不碰 DOM，便于测试）。
        // 只导出业务字段，不带 Cytoscape 的渲染/位置信息 —— 那些是内部状态，导出去也没用。
        var buildGraphExport = function() {
            var nodes = [];
            ctx.cy.nodes().forEach(function(n) {
                nodes.push({
                    id: n.id(),
                    label: n.data('label'),
                    type: n.data('type'),
                    depth: n.data('depth')
                });
            });
            var edges = [];
            ctx.cy.edges().forEach(function(e) {
                edges.push({
                    source: e.data('source'),
                    target: e.data('target'),
                    relation: e.data('relation')
                });
            });
            return {
                word: (searchWord && searchWord.value) ? searchWord.value : '',
                export_time: new Date().toISOString(),
                node_count: nodes.length,
                edge_count: edges.length,
                nodes: nodes,
                edges: edges
            };
        };

        var exportGraphPNG = function() {
            var guard = exportGuard();
            if (guard) {
                setExportMsg('⚠️ ' + guard, true);
                return false;
            }
            try {
                // 注意：Cytoscape 的选项名是 bg。旧版写的是 background，是无效参数（等于没设背景）——
                // 这里不沿用旧的写法。
                var uri = ctx.cy.png({ full: true, scale: 2, bg: '#ffffff' });
                if (!uri) throw new Error('Cytoscape 返回了空的图片数据');
                var name = triggerDownload(uri, exportFileName('png'), false);
                setExportMsg('✅ 图片已导出：' + name, false);
                return true;
            } catch (err) {
                console.error('导出图片失败:', err);
                setExportMsg('❌ 导出图片失败：' + (err && err.message ? err.message : err), true);
                return false;
            }
        };

        var exportGraphJSON = function() {
            var guard = exportGuard();
            if (guard) {
                setExportMsg('⚠️ ' + guard, true);
                return false;
            }
            try {
                var payload = buildGraphExport();
                var name = downloadTextFile(JSON.stringify(payload, null, 2),
                                            exportFileName('json'), 'application/json');
                setExportMsg('✅ 数据已导出：' + name + '（' + payload.node_count + ' 节点 / ' + payload.edge_count + ' 边）', false);
                return true;
            } catch (err) {
                console.error('导出数据失败:', err);
                setExportMsg('❌ 导出数据失败：' + (err && err.message ? err.message : err), true);
                return false;
            }
        };

    return {
        initGraph: initGraph,
        showNodeInfo: showNodeInfo,
        hideNodeInfo: hideNodeInfo,
        viewNodeDetail: viewNodeDetail,
        renderGraph: renderGraph,
        addGraphNode: addGraphNode,
        addGraphEdge: addGraphEdge,
        expandNode: expandNode,
        expanding: expanding,
        runLayout: runLayout,
        computeRingLayout: computeRingLayout,
        computeLayeredLayout: computeLayeredLayout,
        starHubId: starHubId,
        runIncrementalLayout: runIncrementalLayout,
        runCollisionLight: runCollisionLight,
        runCollisionFull: runCollisionFull,
        runRealtimeCollision: runRealtimeCollision,
        updateEdgeHighlight: updateEdgeHighlight,
        toggleEdgeFocus: toggleEdgeFocus,
        updateDisplayDepth: updateDisplayDepth,
        setDisplayDepth: setDisplayDepth,
        updateEdgeStyle: updateEdgeStyle,
        setEdgeStyle: setEdgeStyle,
        updateFisheye: updateFisheye,
        toggleFisheye: toggleFisheye,
        updateGraphStats: updateGraphStats,
        zoomIn: zoomIn,
        zoomOut: zoomOut,
        fitGraph: fitGraph,
        resetGraph: resetGraph,
        toggleFullNetwork: toggleFullNetwork,
        // V11.111：径向模式
        toggleRadialMode: toggleRadialMode,
        toggleRadialCategory: toggleRadialCategory,
        setRadialCenter: setRadialCenter,
        radialBack: radialBack,
        resetRadialHistory: resetRadialHistory,
        applyRadialLayout: applyRadialLayout,
        togglePhysics: togglePhysics,
        runCollision: runCollision,
        filterByRelation: filterByRelation,
        isRelationSelected: isRelationSelected,
        toggleRelationFilter: toggleRelationFilter,
        toggleGroupFilter: toggleGroupFilter,
        selectAllRelations: selectAllRelations,
        clearAllRelations: clearAllRelations,
        applyMultiRelationFilter: applyMultiRelationFilter,
        expandInGraph: expandInGraph,
        // V11.20：导出（buildGraphExport 一并暴露，供无头回归直接校验数据组装）
        exportGraphPNG: exportGraphPNG,
        exportGraphJSON: exportGraphJSON,
        buildGraphExport: buildGraphExport,
    };
};
