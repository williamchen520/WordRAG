/**
 * Vue 3 应用主逻辑 - 知识图谱版（V11.1）
 * 集成 Cytoscape.js 知识图谱可视化
 *
 * V11.0 架构调整（相对 V10 的单库架构）：
 * 1. 从单库架构升级为多源联合检索架构，五个数据源各自独立展示、联合检索
 *    kaikki（维基词典）/ wordnet / etymology_db / unimorph（新增）/ morpholex（新增）
 * 2. 关系面板支持按「数据源 / 分类槽 / 标签」过滤（消费接口的 refs / extra）
 * 3. 支持「按关系类型」与「按数据源分组」两种视图切换
 *
 * V11.1 新增：
 * 1. 关系过滤侧栏：固定显示 kaikki/wordnet/etymology_db/unimorph/morpholex 五个数据源
 *    （始终可见，源无关系时显示 0），加分类槽多选面板
 * 2. 数据源与分类槽过滤组合（AND）：分类槽列表只显示当前选中数据源下的项
 * 3. （后端）AI 问答从通义千问 API 切换到本地 Ollama qwen2.5（http://localhost:11434）
 *
 * 功能：
 * 1. 单词查询（释义、例句、音标、词源、关系词）
 * 2. 知识图谱可视化（Cytoscape.js）
 * 3. 探索式点击展开（点节点长一阶关系）
 * 4. 全图模式
 * 5. 物理碰撞防重叠
 * 6. 三级熔断（深度≤6、单节点≤50、全局≤2000）
 * 7. 搜索历史、收藏、发音
 * 8. 多源关系筛选（数据源 / 分类槽 / 标签）
 */

// 从Vue全局对象获取API
var createApp = Vue.createApp;
var ref = Vue.ref;
var reactive = Vue.reactive;
var computed = Vue.computed;
var onMounted = Vue.onMounted;
var watch = Vue.watch;

// 版本号（唯一来源，后续小版本递增只改这里：V11.1、V11.2、V11.3、V11.4、V11.5、V11.6 ...）
var APP_VERSION = 'V11.6';

// ==================== 图谱配置常量 ====================
var GRAPH_CONFIG = {
    maxDepth: 6,           // 最大展开深度（三级熔断1）
    maxNodesPerExpand: 50, // 单次展开最大节点数（三级熔断2）
    maxTotalNodes: 2000,   // 全局最大节点数（三级熔断3）
    maxFullNetworkNodes: 500, // 全图模式最大节点数（防止卡死）
    fullNetworkTimeout: 15000, // 全图模式加载超时（毫秒）
    nodeHeight: 32,        // 节点高度（固定，减少高度让字体占比更大）
    nodeMinWidth: 60,      // 节点最小宽度
    nodeCharWidth: 10,      // 每个字符的宽度（字体变大了，宽度也要增加）
    fontSize: 16,           // 节点文字大小（放大）
    layoutPadding: 30,      // 布局内边距
    idealEdgeLength: 120,   // 边的理想长度
    nodeRepulsion: 8000,    // 节点斥力
    gravity: 0.08           // 重力
};

// 节点颜色配置（按关系类型）
var NODE_COLORS = {
    center:     '#ff4757',  // 中心词（赤红，醒目，彩虹第一色）
    derivation: '#ff7f50',  // 派生词（橙色，彩虹第二色）
    synonym:    '#1e90ff',  // 同义词（蓝色，彩虹第六色）
    antonym:    '#ff6348',  // 反义词（红橙，彩虹第一二色之间）
    etymology:  '#2ed573',  // 词源关系（绿色，彩虹第四色）
    hypernym:   '#ffa502',  // 上位词（橙黄，彩虹第二三色之间）
    hyponym:    '#a55eea',  // 下位词（紫色，彩虹第七色）
    inflection: '#ff6b81',  // 屈折变化（粉红，赤色系）
    part:       '#00d2d3',  // 部分词（青色，彩虹第五色）
    morph:      '#54a0ff',  // 形态音位（浅蓝，蓝色系）
    related:    '#feca57',  // 相关词（黄色，彩虹第三色）
    root:       '#48dbfb',  // 词根（天蓝，青蓝色系）
    prefix:     '#1dd1a1',  // 前缀（青绿，绿青色系）
    suffix:     '#c56cf0',  // 后缀（浅紫，紫色系）
    morpheme:   '#55efc4',  // 词素（淡绿，绿色系）
    affix:      '#ff9ff3',  // 词缀（粉紫，紫红色系）
    default:    '#a55eea'   // 默认（紫色，彩虹第七色）
};

// 边的颜色配置（按关系类型，和节点颜色保持一致，稍微深一点）
var EDGE_COLORS = {
    derivation: '#e67e22',
    synonym:    '#2980b9',
    antonym:    '#e74c3c',
    etymology:  '#27ae60',
    hypernym:   '#f39c12',
    hyponym:    '#8e44ad',
    inflection: '#e84393',
    part:       '#00cec9',
    morph:      '#0984e3',
    related:    '#fdcb6e',
    root:       '#0abde3',
    prefix:     '#00b894',
    suffix:     '#a29bfe',
    morpheme:   '#00b894',
    affix:      '#fd79a8',
    default:    '#6c5ce7'
};

createApp({
    setup: function() {
        // ==================== 响应式数据 ====================

        // 搜索相关
        var searchWord = ref('');
        var loading = ref(false);
        var error = ref('');
        var wordInfo = ref(null);

        // 标签页
        var activeTab = ref('word');
        var tabs = [
            { id: 'word', name: '单词详情', icon: '📖', iconImg: '' },
            { id: 'ai', name: 'AI助手', icon: '🤖', iconImg: 'img/ai-icon.png' },
            { id: 'history', name: '搜索历史', icon: '🕐', iconImg: '' },
            { id: 'vocab', name: '我的收藏', icon: '⭐', iconImg: '' }
        ];

        // 快捷单词
        var quickWords = ['biology', 'happy', 'impossible', 'emotional', 'technology', 'universe'];

        // 搜索历史
        var searchHistory = ref(
            JSON.parse(localStorage.getItem('vue_demo_history') || '[]')
        );

        // 收藏列表
        var vocabList = ref(
            JSON.parse(localStorage.getItem('vue_demo_vocab') || '[]')
        );

        // ==================== AI聊天相关响应式数据 ====================
        var aiEnabled = ref(false);              // AI功能是否启用
        var aiStatus = ref('检查中...');         // AI状态文本
        var aiModel = ref('');                   // AI模型名称
        var aiMessages = ref([]);                // 聊天消息列表
        var aiInput = ref('');                   // 输入框内容
        var aiLoading = ref(false);               // 是否正在加载
        var aiSuggestions = [                     // 快捷建议
            '这个单词的词源故事是什么？',
            '帮我分析这个单词的构词法',
            '推荐几种记忆这个单词的方法',
            '用这个单词造几个例句'
        ];

        // 展开的关系类型
        var expandedRelations = reactive({});

        // 关系筛选：数据源 / 分类槽 / 标签（五源联合索引，不合并展示）
        var sourceFilter = ref([]);           // 选中的数据源（空 = 全部）
        var slotFilter = ref([]);             // 选中的分类槽
        var tagFilter = ref([]);              // 选中的标签
        var relationsViewMode = ref('category');  // V11.2 默认按大类折叠 | type：按关系类型 | source：按数据源分组
        var showRelationTagFilter = ref(false);  // 筛选面板是否展开（与图谱的多选筛选面板区分）

        // ==================== 图谱相关响应式数据 ====================
        var graphReady = ref(false);           // 图谱是否已就绪（有节点）
        var fullNetworkMode = ref(false);      // 全图模式
        var physicsEnabled = ref(true);        // 物理碰撞开关
        var maxDepth = ref(GRAPH_CONFIG.maxDepth); // 当前最大深度
        var filterRelationType = ref('all');   // 关系类型筛选（兼容旧版，单选）
        var selectedRelationTypes = ref([]);    // 多选关系类型筛选（空数组=全部显示）
        var showRelationFilter = ref(false);     // 是否显示关系筛选面板
        var graphStats = reactive({             // 图谱统计
            nodes: 0,
            edges: 0,
            depth: 0
        });

        // 视图优化控制变量
        var edgeFocusMode = ref(false);         // 边聚焦模式（只高亮选中节点的边）
        var displayDepth = ref(0);              // 显示层数（0=全部，1=只显示第1层，以此类推）
        var fisheyeEnabled = ref(false);        // 鱼眼效果开关
        var edgeStyle = ref('bezier');          // 边样式：bezier(曲线)/haystack(快速线)/straight(直线)

        // 边样式选项
        var edgeStyleOptions = [
            { value: 'bezier', name: '🎨 曲线' },
            { value: 'straight', name: '📏 直线' },
            { value: 'haystack', name: '⚡ 快速线' }
        ];

        // 显示层数选项
        var displayDepthOptions = [
            { value: 0, name: '全部层' },
            { value: 1, name: '只看第1层' },
            { value: 2, name: '前2层' },
            { value: 3, name: '前3层' },
            { value: 4, name: '前4层' }
        ];

        // 节点简要信息框（单击节点时显示）
        var nodeInfoVisible = ref(false);       // 信息框是否可见
        var nodeInfoLoading = ref(false);       // 信息框加载中
        var nodeInfoData = reactive({            // 信息框数据
            word: '',
            phonetic: '',
            pos: '',
            definition: '',
            relationType: '',
            depth: 0,
            expanded: false
        });
        var nodeInfoPosition = reactive({        // 信息框位置
            x: 0,
            y: 0
        });

        // 关系类型筛选选项
        var relationTypeOptions = [
            { value: 'all', name: '全部关系' },
            { value: 'derivation', name: '派生词' },
            { value: 'synonym', name: '同义词' },
            { value: 'antonym', name: '反义词' },
            { value: 'etymology', name: '词源关系' },
            { value: 'hypernym', name: '上位词' },
            { value: 'hyponym', name: '下位词' },
            { value: 'inflection', name: '屈折变化' },
            { value: 'part', name: '部分词' },
            { value: 'morph', name: '形态音位' },
            { value: 'related', name: '相关词' },
            { value: 'root', name: '词根' },
            { value: 'prefix', name: '前缀' },
            { value: 'suffix', name: '后缀' },
            { value: 'morpheme', name: '词素' },
            { value: 'affix', name: '词缀' }
        ];

        // ==================== 图谱内部变量（非响应式） ====================
        var cy = null;                          // Cytoscape实例
        var expandedNodeSet = new Set();       // 已展开的节点集合
        var nodeDepthMap = {};                  // 节点深度映射 {nodeId: depth}
        var currentCenterWord = '';             // 当前中心词
        var lastCollisionTime = 0;              // 上一次碰撞检测时间（用于限制频率）
        var draggingNode = null;                // 当前正在拖动的节点

        // ==================== AI聊天相关函数 ====================

        // 检查AI功能状态
        var checkAIStatus = function() {
            fetch('/api/ai/status')
                .then(function(response) { return response.json(); })
                .then(function(data) {
                    aiEnabled.value = data.enabled;
                    if (data.enabled) {
                        aiStatus.value = '已启用';
                        aiModel.value = data.model || 'qwen-turbo';
                        // 添加欢迎消息
                        if (aiMessages.value.length === 0) {
                            aiMessages.value.push({
                                type: 'assistant',
                                content: '你好！我是你的英语词汇学习助手 📚<br><br>你可以问我任何关于英语单词的问题，比如：<br>• happy 和 glad 有什么区别？<br>• impossible 的词源是什么？<br>• 怎么记忆 biological 这个词？<br>• 给我几个用 emotional 的例句<br><br>我会结合本地词汇数据库，用通俗易懂的中文回答你的问题！'
                            });
                        }
                    } else {
                        aiStatus.value = '未启用';
                        aiModel.value = '';
                        aiMessages.value.push({
                            type: 'assistant',
                            content: '⚠️ AI 功能未启用。<br><br>请在启动后端服务时添加 <code>--api-key</code> 参数配置通义千问 API Key：<br><br><code>python3 web_api.py --db ./data/vocabulary.db --api-key sk-你的API密钥</code>'
                        });
                    }
                })
                .catch(function(e) {
                    aiStatus.value = '状态检查失败';
                    aiEnabled.value = false;
                });
        };

        // 发送AI问题
        var sendAIQuestion = function(question) {
            if (!question || !question.trim()) return;

            // 添加用户消息
            aiMessages.value.push({
                type: 'user',
                content: question
            });
            aiInput.value = '';

            // 如果AI未启用，显示提示
            if (!aiEnabled.value) {
                aiMessages.value.push({
                    type: 'assistant',
                    content: '⚠️ AI 功能未启用。<br><br>请在启动后端服务时添加 <code>--api-key</code> 参数配置通义千问 API Key。'
                });
                return;
            }

            // 显示加载中
            aiLoading.value = true;
            var loadingMsg = {
                type: 'assistant',
                content: '🤔 正在思考中，请稍候...',
                loading: true
            };
            aiMessages.value.push(loadingMsg);

            fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: question })
            })
            .then(function(response) { return response.json(); })
            .then(function(data) {
                // 移除加载消息
                aiMessages.value = aiMessages.value.filter(function(msg) {
                    return !msg.loading;
                });

                if (data.error) {
                    aiMessages.value.push({
                        type: 'error',
                        content: '❌ ' + data.error
                    });
                } else if (data.answer) {
                    // 格式化回答
                    var formattedAnswer = formatAIAnswer(data.answer);
                    aiMessages.value.push({
                        type: 'assistant',
                        content: formattedAnswer
                    });

                    // 显示查询信息
                    if (data.keywords && data.keywords.length > 0) {
                        aiMessages.value.push({
                            type: 'info',
                            content: '📊 提取关键词: ' + data.keywords.join(', ') + ' | 耗时: ' + data.query_time + '秒'
                        });
                    }
                } else {
                    aiMessages.value.push({
                        type: 'error',
                        content: '❌ 未收到有效回答'
                    });
                }
            })
            .catch(function(e) {
                // 移除加载消息
                aiMessages.value = aiMessages.value.filter(function(msg) {
                    return !msg.loading;
                });
                aiMessages.value.push({
                    type: 'error',
                    content: '❌ 请求失败: ' + e.message
                });
            })
            .finally(function() {
                aiLoading.value = false;
            });
        };

        // 简单的Markdown格式化
        var formatAIAnswer = function(text) {
            if (!text) return '';
            var html = text;
            // 转义HTML
            html = html.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
            // 标题
            html = html.replace(/^### (.*$)/gm, '<h4>$1</h4>');
            html = html.replace(/^## (.*$)/gm, '<h4>$1</h4>');
            html = html.replace(/^# (.*$)/gm, '<h4>$1</h4>');
            // 粗体
            html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
            // 斜体
            html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
            // 无序列表
            html = html.replace(/^- (.*$)/gm, '<li>$1</li>');
            html = html.replace(/(<li>.*<\/li>\n?)+/g, '<ul>$&</ul>');
            // 有序列表
            html = html.replace(/^\d+\. (.*$)/gm, '<li>$1</li>');
            // 换行
            html = html.replace(/\n/g, '<br>');
            // 清理多余的br
            html = html.replace(/(<br>\s*){3,}/g, '<br><br>');
            return html;
        };

        // 快捷AI问题（结合当前搜索的单词）
        var quickAIQuestion = function(template) {
            var word = searchWord.value || (wordInfo.value && wordInfo.value.word) || '';
            var question = template;
            if (word) {
                question = template.replace(/这个单词/g, '"' + word + '"');
            }
            sendAIQuestion(question);
        };

        // 清空AI聊天记录
        var clearAIChat = function() {
            aiMessages.value = [];
            if (aiEnabled.value) {
                aiMessages.value.push({
                    type: 'assistant',
                    content: '聊天记录已清空。有什么关于英语单词的问题想问我吗？📚'
                });
            }
        };

        // ==================== AI音效（摩斯码+电流声） ====================
        var audioContext = null;
        var soundEnabled = ref(true);  // 音效开关

        // 初始化AudioContext（需要用户交互后才能创建）
        var initAudioContext = function() {
            if (!audioContext) {
                try {
                    audioContext = new (window.AudioContext || window.webkitAudioContext)();
                } catch (e) {
                    console.warn('Web Audio API不支持');
                }
            }
            // 如果是suspended状态，resume
            if (audioContext && audioContext.state === 'suspended') {
                audioContext.resume();
            }
            return audioContext;
        };

        // 生成白噪声buffer
        var createWhiteNoise = function(ctx, duration) {
            var bufferSize = ctx.sampleRate * duration;
            var buffer = ctx.createBuffer(1, bufferSize, ctx.sampleRate);
            var data = buffer.getChannelData(0);
            for (var i = 0; i < bufferSize; i++) {
                data[i] = Math.random() * 2 - 1;
            }
            return buffer;
        };

        // 播放摩斯码+电流声混合音效
        var playAISound = function() {
            if (!soundEnabled.value) return;
            var ctx = initAudioContext();
            if (!ctx) return;

            var now = ctx.currentTime;
            var duration = 2.5;  // 总时长2.5秒

            // ========== 1. 电流声（滋滋滋） ==========
            var noiseBuffer = createWhiteNoise(ctx, duration);
            var noiseSource = ctx.createBufferSource();
            noiseSource.buffer = noiseBuffer;

            // 带通滤波，让声音更像电流声
            var noiseFilter = ctx.createBiquadFilter();
            noiseFilter.type = 'bandpass';
            noiseFilter.frequency.value = 2500;  // 中心频率
            noiseFilter.Q.value = 3;  // 品质因数

            // 用LFO调制滤波器频率，产生"滋滋滋"的变化
            var lfo = ctx.createOscillator();
            lfo.type = 'sine';
            lfo.frequency.value = 12;  // 12Hz的调制频率
            var lfoGain = ctx.createGain();
            lfoGain.gain.value = 800;  // 调制深度
            lfo.connect(lfoGain);
            lfoGain.connect(noiseFilter.frequency);

            // 电流声音量
            var noiseGain = ctx.createGain();
            noiseGain.gain.setValueAtTime(0, now);
            noiseGain.gain.linearRampToValueAtTime(0.08, now + 0.1);  // 淡入
            noiseGain.gain.setValueAtTime(0.08, now + duration - 0.4);
            noiseGain.gain.linearRampToValueAtTime(0, now + duration);  // 淡出

            noiseSource.connect(noiseFilter);
            noiseFilter.connect(noiseGain);
            noiseGain.connect(ctx.destination);

            // ========== 2. 摩斯码滴滴声 ==========
            var morseGain = ctx.createGain();
            morseGain.gain.setValueAtTime(0, now);
            morseGain.gain.linearRampToValueAtTime(0.12, now + 0.05);
            morseGain.gain.setValueAtTime(0.12, now + duration - 0.3);
            morseGain.gain.linearRampToValueAtTime(0, now + duration);
            morseGain.connect(ctx.destination);

            // 随机生成摩斯码序列（滴=短音，嗒=长音）
            var morseOsc = ctx.createOscillator();
            morseOsc.type = 'square';  // 方波，更像电子声
            morseOsc.frequency.value = 950;  // 频率
            morseOsc.connect(morseGain);

            // 生成随机摩斯码序列
            var morseSequence = [];
            var t = 0.15;  // 起始时间
            while (t < duration - 0.5) {
                var isLong = Math.random() > 0.65;  // 35%概率是长音
                var toneDuration = isLong ? 0.18 : 0.07;  // 长音0.18秒，短音0.07秒
                var gap = 0.05 + Math.random() * 0.1;  // 间隔0.05-0.15秒

                // 随机变化频率，更有数据传输的感觉
                var freq = 850 + Math.random() * 300;
                morseOsc.frequency.setValueAtTime(freq, now + t);

                // 用gain控制摩斯码的开关（更精确）
                morseGain.gain.setValueAtTime(0.12, now + t);
                morseGain.gain.setValueAtTime(0, now + t + toneDuration);

                morseSequence.push({ time: t, duration: toneDuration, isLong: isLong });
                t += toneDuration + gap;
            }

            // ========== 3. 偶尔的高频脉冲（像数据突发） ==========
            var pulseCount = 2 + Math.floor(Math.random() * 3);  // 2-4个脉冲
            for (var i = 0; i < pulseCount; i++) {
                var pulseTime = 0.3 + Math.random() * (duration - 0.8);
                var pulseOsc = ctx.createOscillator();
                pulseOsc.type = 'sine';
                pulseOsc.frequency.value = 1800 + Math.random() * 800;
                var pulseGain = ctx.createGain();
                pulseGain.gain.setValueAtTime(0, now + pulseTime);
                pulseGain.gain.linearRampToValueAtTime(0.06, now + pulseTime + 0.01);
                pulseGain.gain.exponentialRampToValueAtTime(0.001, now + pulseTime + 0.15);
                pulseOsc.connect(pulseGain);
                pulseGain.connect(ctx.destination);
                pulseOsc.start(now + pulseTime);
                pulseOsc.stop(now + pulseTime + 0.2);
            }

            // 启动所有声源
            noiseSource.start(now);
            noiseSource.stop(now + duration);
            lfo.start(now);
            lfo.stop(now + duration);
            morseOsc.start(now);
            morseOsc.stop(now + duration);
        };

        // 切换音效开关
        var toggleSound = function() {
            soundEnabled.value = !soundEnabled.value;
        };

        // 切换标签页（AI助手标签页播放音效）
        var switchTab = function(tabId) {
            activeTab.value = tabId;
            if (tabId === 'ai') {
                playAISound();
            }
        };

        // 发送AI问题（带音效）
        var sendAIQuestionWithSound = function(question) {
            playAISound();
            sendAIQuestion(question);
        };

        // ==================== 语音输入（Web Speech API） ====================
        var isSearchRecording = ref(false);
        var isAIRecording = ref(false);
        var speechRecognition = null;

        // 初始化语音识别
        var initSpeechRecognition = function() {
            if (speechRecognition) return speechRecognition;
            var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SpeechRecognition) {
                console.warn('浏览器不支持语音识别');
                return null;
            }
            speechRecognition = new SpeechRecognition();
            speechRecognition.lang = 'zh-CN';
            speechRecognition.continuous = false;
            speechRecognition.interimResults = false;
            return speechRecognition;
        };

        // 搜索框语音输入
        var toggleSearchVoice = function() {
            var recognition = initSpeechRecognition();
            if (!recognition) {
                alert('您的浏览器不支持语音识别，请使用Chrome或Edge浏览器');
                return;
            }
            if (isSearchRecording.value) {
                recognition.stop();
                isSearchRecording.value = false;
                return;
            }
            if (isAIRecording.value) {
                recognition.stop();
                isAIRecording.value = false;
            }
            isSearchRecording.value = true;
            recognition.onresult = function(event) {
                var transcript = event.results[0][0].transcript;
                transcript = transcript.replace(/[。，！？、,.!?]$/, '');
                searchWord.value = transcript.trim();
                isSearchRecording.value = false;
                handleSearch();
            };
            recognition.onerror = function(event) {
                console.error('语音识别错误', event.error);
                isSearchRecording.value = false;
                if (event.error === 'not-allowed') {
                    alert('请允许浏览器使用麦克风');
                }
            };
            recognition.onend = function() {
                isSearchRecording.value = false;
            };
            try {
                recognition.start();
            } catch (e) {
                console.error('启动语音识别失败', e);
                isSearchRecording.value = false;
            }
        };

        // AI聊天语音输入
        var toggleAIVoice = function() {
            var recognition = initSpeechRecognition();
            if (!recognition) {
                alert('您的浏览器不支持语音识别，请使用Chrome或Edge浏览器');
                return;
            }
            if (isAIRecording.value) {
                recognition.stop();
                isAIRecording.value = false;
                return;
            }
            if (isSearchRecording.value) {
                recognition.stop();
                isSearchRecording.value = false;
            }
            isAIRecording.value = true;
            recognition.onresult = function(event) {
                var transcript = event.results[0][0].transcript;
                aiInput.value = (aiInput.value ? aiInput.value + ' ' : '') + transcript.trim();
                isAIRecording.value = false;
            };
            recognition.onerror = function(event) {
                console.error('语音识别错误', event.error);
                isAIRecording.value = false;
                if (event.error === 'not-allowed') {
                    alert('请允许浏览器使用麦克风');
                }
            };
            recognition.onend = function() {
                isAIRecording.value = false;
            };
            try {
                recognition.start();
            } catch (e) {
                console.error('启动语音识别失败', e);
                isAIRecording.value = false;
            }
        };

        // ==================== 单词本+艾宾浩斯复习系统 ====================

        // 艾宾浩斯复习间隔（天）：第1次1天，第2次2天，第3次4天，第4次7天，第5次15天，第6次及以后30天
        var REVIEW_INTERVALS = [1, 2, 4, 7, 15, 30];

        // 学习阶段配置
        var STAGE_CONFIG = {
            junior:  { name: '初中',     wordsPerDay: 20, totalWords: 1600 },
            senior:  { name: '高中',     wordsPerDay: 30, totalWords: 3500 },
            college: { name: '大学四级', wordsPerDay: 40, totalWords: 4500 },
            cet6:    { name: '大学六级', wordsPerDay: 50, totalWords: 6000 },
            ielts:   { name: '雅思托福', wordsPerDay: 60, totalWords: 8000 }
        };

        // 单词本响应式数据
        var vocabWords = ref({});
        var vocabSettings = ref({
            stage: 'senior',
            wordsPerDay: 30,
            lastStudyDate: null,
            streak: 0,
            totalReviews: 0
        });
        var vocabActiveTab = ref('today');  // today/review/all/stats
        var importText = ref('');
        var showImportPanel = ref(false);

        // 日期工具函数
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

        // 从localStorage加载单词本
        var loadVocab = function() {
            try {
                var savedWords = localStorage.getItem('vue_vocab_words');
                if (savedWords) vocabWords.value = JSON.parse(savedWords);
                var savedSettings = localStorage.getItem('vue_vocab_settings');
                if (savedSettings) vocabSettings.value = Object.assign(vocabSettings.value, JSON.parse(savedSettings));
            } catch (e) {
                console.warn('加载单词本失败', e);
            }
        };

        // 保存单词本到localStorage
        var saveVocab = function() {
            localStorage.setItem('vue_vocab_words', JSON.stringify(vocabWords.value));
            localStorage.setItem('vue_vocab_settings', JSON.stringify(vocabSettings.value));
        };

        // 添加单词到单词本
        var addToVocabBook = function(word, phonetic, meaning) {
            if (!word || !word.trim()) return false;
            word = word.trim().toLowerCase();
            if (vocabWords.value[word]) return false; // 已存在
            var today = getTodayStr();
            vocabWords.value[word] = {
                word: word,
                phonetic: phonetic || '',
                meaning: meaning || '',
                addedDate: today,
                reviewCount: 0,
                nextReviewDate: addDays(today, REVIEW_INTERVALS[0]),
                lastReviewDate: null,
                mastered: false,
                history: []
            };
            saveVocab();
            return true;
        };

        // 从单词本删除单词
        var removeFromVocabBook = function(word) {
            if (vocabWords.value[word]) {
                delete vocabWords.value[word];
                saveVocab();
            }
        };

        // 检查单词是否在单词本
        var isInVocabBook = function(word) {
            if (!word) return false;
            return !!vocabWords.value[word.trim().toLowerCase()];
        };

        // 获取今日要学的新词（按添加日期排序，取前wordsPerDay个）
        var getTodayNewWords = function() {
            var today = getTodayStr();
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                // 新词：reviewCount=0 且 添加日期<=今天
                if (w.reviewCount === 0 && w.addedDate <= today) {
                    words.push(w);
                }
            }
            // 按添加日期排序
            words.sort(function(a, b) { return a.addedDate.localeCompare(b.addedDate); });
            // 取前wordsPerDay个
            return words.slice(0, vocabSettings.value.wordsPerDay);
        };

        // 获取今日要复习的单词
        var getTodayReviewWords = function() {
            var today = getTodayStr();
            var words = [];
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                // 需要复习：reviewCount>0 且 nextReviewDate<=今天 且 未掌握
                if (w.reviewCount > 0 && w.nextReviewDate <= today && !w.mastered) {
                    words.push(w);
                }
            }
            // 按下次复习日期排序（越早的越靠前）
            words.sort(function(a, b) { return a.nextReviewDate.localeCompare(b.nextReviewDate); });
            return words;
        };

        // 标记单词已复习
        var markWordReviewed = function(word, quality) {
            // quality: 'good'（记得）、'hard'（模糊）、'forgot'（忘记）
            word = word.trim().toLowerCase();
            var w = vocabWords.value[word];
            if (!w) return;
            var today = getTodayStr();
            w.reviewCount++;
            w.lastReviewDate = today;
            w.history.push({ date: today, quality: quality });

            // 根据复习质量调整下次复习时间
            var intervalIndex = Math.min(w.reviewCount - 1, REVIEW_INTERVALS.length - 1);
            var interval = REVIEW_INTERVALS[intervalIndex];
            if (quality === 'hard') {
                interval = Math.max(1, Math.floor(interval * 0.5)); // 模糊的话间隔减半
                w.mastered = false;
            } else if (quality === 'forgot') {
                interval = 1; // 忘记的话明天再复习
                w.reviewCount = Math.max(0, w.reviewCount - 1); // 回退一次
                w.mastered = false;
            } else if (quality === 'good' && w.reviewCount >= 6) {
                w.mastered = true; // 连续复习6次都记得，标记为已掌握
            }
            w.nextReviewDate = addDays(today, interval);

            // 更新统计
            vocabSettings.value.totalReviews++;
            if (vocabSettings.value.lastStudyDate !== today) {
                if (vocabSettings.value.lastStudyDate === addDays(today, -1)) {
                    vocabSettings.value.streak++; // 连续学习
                } else {
                    vocabSettings.value.streak = 1; // 重新开始
                }
                vocabSettings.value.lastStudyDate = today;
            }
            saveVocab();
        };

        // 从文本批量导入单词（支持每行一个单词，或单词+释义用空格/制表符分隔）
        var importWordsFromText = function(text) {
            if (!text || !text.trim()) return 0;
            var lines = text.split('\n');
            var imported = 0;
            var wordsToAdd = [];
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (!line) continue;
                // 支持格式：单词 释义（用空格或制表符分隔）
                var parts = line.split(/[\s\t]+/);
                var word = parts[0].trim().toLowerCase();
                var meaning = parts.slice(1).join(' ');
                if (word && !vocabWords.value[word]) {
                    wordsToAdd.push({ word: word, meaning: meaning });
                }
            }
            // Fisher-Yates 随机打乱
            for (var i = wordsToAdd.length - 1; i > 0; i--) {
                var j = Math.floor(Math.random() * (i + 1));
                var temp = wordsToAdd[i];
                wordsToAdd[i] = wordsToAdd[j];
                wordsToAdd[j] = temp;
            }
            // 添加到单词本
            var today = getTodayStr();
            for (var i = 0; i < wordsToAdd.length; i++) {
                var w = wordsToAdd[i];
                vocabWords.value[w.word] = {
                    word: w.word,
                    phonetic: '',
                    meaning: w.meaning,
                    addedDate: today,
                    reviewCount: 0,
                    nextReviewDate: addDays(today, REVIEW_INTERVALS[0]),
                    lastReviewDate: null,
                    mastered: false,
                    history: []
                };
                imported++;
            }
            saveVocab();
            return imported;
        };

        // 获取单词本统计
        var getVocabStats = function() {
            var total = Object.keys(vocabWords.value).length;
            var learned = 0;     // 已学（reviewCount>0）
            var mastered = 0;    // 已掌握
            var dueToday = 0;    // 今日待复习
            var newToday = 0;    // 今日待学新词
            var today = getTodayStr();
            var keys = Object.keys(vocabWords.value);
            for (var i = 0; i < keys.length; i++) {
                var w = vocabWords.value[keys[i]];
                if (w.reviewCount > 0) learned++;
                if (w.mastered) mastered++;
                if (w.reviewCount > 0 && w.nextReviewDate <= today && !w.mastered) dueToday++;
                if (w.reviewCount === 0 && w.addedDate <= today) newToday++;
            }
            return {
                total: total,
                learned: learned,
                mastered: mastered,
                dueToday: dueToday,
                newToday: Math.min(newToday, vocabSettings.value.wordsPerDay),
                streak: vocabSettings.value.streak,
                totalReviews: vocabSettings.value.totalReviews,
                progress: total > 0 ? Math.round((learned / total) * 100) : 0
            };
        };

        // 切换学习阶段
        var changeStage = function(stage) {
            vocabSettings.value.stage = stage;
            var config = STAGE_CONFIG[stage];
            if (config) {
                vocabSettings.value.wordsPerDay = config.wordsPerDay;
            }
            saveVocab();
        };

        // 清空单词本
        var clearVocabBook = function() {
            if (confirm('确定要清空单词本吗？此操作不可恢复！')) {
                vocabWords.value = {};
                saveVocab();
            }
        };

        // 初始化时加载单词本
        loadVocab();

        // ==================== 工具函数 ====================

        // 安全获取嵌套字段（兼容写法，不用可选链）
        var getMergedField = function(fieldName) {
            if (!wordInfo.value) return null;
            if (!wordInfo.value.metadata) return null;
            if (!wordInfo.value.metadata.merged) return null;
            return wordInfo.value.metadata.merged[fieldName];
        };

        // 从对象中安全提取单词字符串（兼容字符串和对象）
        var extractWord = function(item) {
            if (!item) return '';
            if (typeof item === 'string') return item.trim();
            if (typeof item === 'object') {
                return (item.target || item.word || item.text || item.name || item.id || '').trim();
            }
            return '';
        };

        // 从对象中提取关系类型
        var extractRelationType = function(item) {
            if (!item) return 'related';
            if (typeof item === 'object') {
                return item.relation || item.type || item.rel_type || 'related';
            }
            return 'related';
        };

        // 获取节点颜色
        var getNodeColor = function(type) {
            return NODE_COLORS[type] || NODE_COLORS.default;
        };

        // 获取节点边框颜色（用比背景色深一点的同色系颜色）
        var getNodeBorderColor = function(type) {
            return EDGE_COLORS[type] || EDGE_COLORS.default;
        };

        // 获取边的颜色
        var getEdgeColor = function(type) {
            return EDGE_COLORS[type] || EDGE_COLORS.default;
        };

        // 计算节点宽度（根据单词长度自动调整）
        var getNodeWidth = function(label) {
            if (!label) return GRAPH_CONFIG.nodeMinWidth;
            var charCount = label.length;
            var width = charCount * GRAPH_CONFIG.nodeCharWidth + 20;
            return Math.max(width, GRAPH_CONFIG.nodeMinWidth);
        };

        // ==================== 计算属性 ====================

        // 词性列表
        var posList = computed(function() {
            var pos = getMergedField('pos_list');
            if (!Array.isArray(pos)) return [];
            var result = [];
            for (var i = 0; i < pos.length; i++) {
                var p = pos[i];
                if (!p) continue;
                var posText = '';
                if (typeof p === 'string') posText = p.trim();
                else if (typeof p === 'object') posText = (p.pos || p.partOfSpeech || p.type || '').trim();
                if (posText) result.push(posText);
            }
            return result;
        });

        // 释义列表（统一格式化为 {pos, text}）
        var definitionsList = computed(function() {
            var defs = getMergedField('definitions');
            if (!Array.isArray(defs)) return [];
            var result = [];
            for (var i = 0; i < defs.length; i++) {
                var d = defs[i];
                if (!d) continue;
                var item = { pos: '', text: '' };
                if (typeof d === 'string') item.text = d.trim();
                else if (typeof d === 'object') {
                    item.pos = d.pos || d.partOfSpeech || d.type || '';
                    item.text = d.text || d.definition || d.gloss || d.meaning || d.def || '';
                    if (typeof item.text === 'string') item.text = item.text.trim();
                }
                if (item.text) result.push(item);
            }
            return result;
        });

        // 例句列表
        var examplesList = computed(function() {
            var examples = getMergedField('examples');
            if (!Array.isArray(examples)) return [];
            var result = [];
            for (var i = 0; i < examples.length; i++) {
                var e = examples[i];
                if (!e) continue;
                var text = '';
                if (typeof e === 'string') text = e.trim();
                else if (typeof e === 'object') text = (e.text || e.sentence || e.example || '').trim();
                if (text) result.push(text);
            }
            return result;
        });

        // ==================== V11.3 例句默认折叠 ====================
        // 例句是否展开（默认 false → 只显示前 EXAMPLES_PREVIEW_COUNT 条）
        var examplesExpanded = ref(false);

        // V11.3：默认折叠时预览的例句条数
        var EXAMPLES_PREVIEW_COUNT = 2;

        // 当前应显示的例句（折叠时只取前 2 条）
        var visibleExamples = computed(function() {
            var list = examplesList.value;
            if (examplesExpanded.value) return list;
            return list.slice(0, EXAMPLES_PREVIEW_COUNT);
        });

        // 折叠时被隐藏的例句条数（用于「还有 N 条例句...」）
        var hiddenExamplesCount = computed(function() {
            var n = examplesList.value.length - EXAMPLES_PREVIEW_COUNT;
            return n > 0 ? n : 0;
        });

        // 音标显示
        var phoneticDisplay = computed(function() {
            var pron = getMergedField('pronunciation');
            if (!Array.isArray(pron) || pron.length === 0) return '';
            var first = pron[0];
            if (typeof first === 'string') return first.trim();
            if (typeof first === 'object' && first) {
                return first.text || first.ipa || first.value || first.pronunciation || '';
            }
            return '';
        });

        // 词源文本
        var etymologyText = computed(function() {
            var text = getMergedField('etymology_text');
            return text || '';
        });

        // ==================== 关系筛选（数据源 / 分类槽 / 标签）====================

        // 从单条关系里收集可筛选的标签（tags / pos / 词素类型 / 语言 / 来源）
        var collectRelationTags = function(item, source) {
            var tags = [];
            var push = function(v) {
                if (v === null || v === undefined || v === '') return;
                if (Array.isArray(v)) {
                    for (var i = 0; i < v.length; i++) push(v[i]);
                    return;
                }
                v = String(v);
                if (tags.indexOf(v) === -1) tags.push(v);
            };

            var extra = (item && item.extra) || {};
            push(extra.tags);
            push(extra.pos);
            push(extra.morpheme_type);
            push(extra.language);
            push(extra.related_language);
            push(extra.schema);

            var refs = (item && item.refs) || [];
            for (var i = 0; i < refs.length; i++) {
                if (refs[i] && typeof refs[i] === 'object') push(refs[i].tags);
            }

            // 多源共同命中的关系，把每个源也当作可筛选标签
            var sources = (item && item.sources) || [];
            for (var j = 0; j < sources.length; j++) push(sources[j]);

            return tags;
        };

        // 扁平关系项：每条关系带 数据源 / 分类槽 / 标签（各源独立，不合并）
        var relationItems = computed(function() {
            var info = wordInfo.value;
            if (!info) return [];
            var items = [];

            var bySource = info.relations_by_source;
            if (bySource && typeof bySource === 'object') {
                var sources = Object.keys(bySource);
                for (var i = 0; i < sources.length; i++) {
                    var src = sources[i];
                    var cats = bySource[src] || {};
                    var catKeys = Object.keys(cats);
                    for (var a = 0; a < catKeys.length; a++) {
                        var cat = catKeys[a];
                        var subs = cats[cat] || {};
                        var subKeys = Object.keys(subs);
                        for (var b = 0; b < subKeys.length; b++) {
                            var sub = subKeys[b];
                            var dets = subs[sub] || {};
                            var detKeys = Object.keys(dets);
                            for (var c = 0; c < detKeys.length; c++) {
                                var det = detKeys[c];
                                var arr = dets[det] || [];
                                for (var d = 0; d < arr.length; d++) {
                                    var it = arr[d] || {};
                                    if (!it.target) continue;
                                    items.push({
                                        target: it.target,
                                        relation_type: it.relation_type,
                                        source: src,
                                        detail_category: det,
                                        slot: src + ' / ' + cat + ' / ' + sub + ' / ' + det,
                                        tags: collectRelationTags(it, src)
                                    });
                                }
                            }
                        }
                    }
                }
            }

            // 兜底：接口无分类槽数据时退回 relations_flat
            if (!items.length && info.relations_flat) {
                var flat = info.relations_flat;
                var types = Object.keys(flat);
                for (var t = 0; t < types.length; t++) {
                    var arr2 = flat[types[t]];
                    if (!Array.isArray(arr2)) continue;
                    for (var k = 0; k < arr2.length; k++) {
                        var it2 = arr2[k];
                        var target = (typeof it2 === 'string') ? it2 : (it2 && it2.target);
                        if (!target) continue;
                        var srcList = (it2 && it2.sources) || [];
                        items.push({
                            target: target,
                            relation_type: types[t],
                            source: srcList.length ? srcList.join(' + ') : '未知数据源',
                            detail_category: '未分类',
                            slot: '未分类',
                            tags: collectRelationTags(it2 || {}, '未知数据源')
                        });
                    }
                }
            }

            return items;
        });

        // 可选筛选项：数据源
        var sourceOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                if (!seen[items[i].source]) {
                    seen[items[i].source] = 1;
                    out.push(items[i].source);
                }
            }
            return out.sort();
        });

        // V11.1：固定的五个数据源（侧栏永远显示这五个，源无关系时显示 0）
        var allSources = ['kaikki', 'wordnet', 'etymology_db', 'unimorph', 'morpholex'];

        // 可选筛选项：分类槽
        var slotOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                var s = items[i].slot;
                if (!seen[s]) {
                    seen[s] = 1;
                    out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
                }
            }
            return out;
        });

        // V11.1：侧栏用的分类槽（与数据源过滤组合：只显示当前选中数据源下的分类槽）
        var sidebarSlotOptions = computed(function() {
            var sel = sourceFilter.value;
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                if (sel.length && sel.indexOf(items[i].source) === -1) continue;
                var s = items[i].slot;
                if (!seen[s]) {
                    seen[s] = 1;
                    out.push({ slot: s, detail: items[i].detail_category, source: items[i].source });
                }
            }
            return out;
        });

        // 可选筛选项：标签
        var tagOptions = computed(function() {
            var seen = {}, out = [];
            var items = relationItems.value;
            for (var i = 0; i < items.length; i++) {
                var tags = items[i].tags;
                for (var j = 0; j < tags.length; j++) {
                    if (!seen[tags[j]]) {
                        seen[tags[j]] = 1;
                        out.push(tags[j]);
                    }
                }
            }
            return out.sort().slice(0, 80);
        });

        // 过滤后的关系项（多选条件之间是 AND，同组内是 OR）
        var filteredRelationItems = computed(function() {
            var items = relationItems.value;
            var srcSel = sourceFilter.value;
            var slotSel = slotFilter.value;
            var tagSel = tagFilter.value;
            if (!srcSel.length && !slotSel.length && !tagSel.length) return items;

            var out = [];
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                if (srcSel.length && srcSel.indexOf(it.source) === -1) continue;
                if (slotSel.length && slotSel.indexOf(it.slot) === -1) continue;
                if (tagSel.length) {
                    var hit = false;
                    for (var j = 0; j < tagSel.length; j++) {
                        if (it.tags.indexOf(tagSel[j]) !== -1) { hit = true; break; }
                    }
                    if (!hit) continue;
                }
                out.push(it);
            }
            return out;
        });

        // 已选筛选条件数
        var activeRelationFilterCount = computed(function() {
            return sourceFilter.value.length + slotFilter.value.length + tagFilter.value.length;
        });

        // 关系词按类型分组（统计数量，受筛选影响）
        var relationsByType = computed(function() {
            var items = filteredRelationItems.value;
            var result = {};
            for (var i = 0; i < items.length; i++) {
                var type = items[i].relation_type;
                result[type] = (result[type] || 0) + 1;
            }
            return result;
        });

        // 按数据源分组的展示视图：source -> 分类槽 -> [关系词]
        var relationsBySourceView = computed(function() {
            var items = filteredRelationItems.value;
            var out = {};
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                if (!out[it.source]) out[it.source] = {};
                var slots = out[it.source];
                if (!slots[it.slot]) slots[it.slot] = [];
                if (slots[it.slot].indexOf(it.target) === -1) {
                    slots[it.slot].push(it.target);
                }
            }
            return out;
        });

        // V11.2 按大类折叠视图：category(大类) -> sub(子类) -> items[]
        // 默认只显示大类，点击展开看子类和细节
        var relationsByCategory = computed(function() {
            var items = filteredRelationItems.value;
            var tree = {};
            for (var i = 0; i < items.length; i++) {
                var it = items[i];
                // slot 形如 "source / 大类 / 子类 / detail"，逐段拆分兜底
                var parts = (it.slot || '').split(' / ');
                var cat = parts[1] || '未分类';
                var sub = parts[2] || '未细分';
                if (!tree[cat]) tree[cat] = { _count: 0, _sub: {} };
                if (!tree[cat]._sub[sub]) tree[cat]._sub[sub] = { _count: 0, _items: [] };
                var arr = tree[cat]._sub[sub]._items;
                var exists = false;
                for (var j = 0; j < arr.length; j++) {
                    if (arr[j].target === it.target) { exists = true; break; }
                }
                if (!exists) {
                    arr.push(it);
                    tree[cat]._sub[sub]._count++;
                    tree[cat]._count++;
                }
            }
            return tree;
        });

        // V11.2：按大类/子类展开状态（默认全部折叠）
        var expandedCategories = ref({});

        // V11.2：切换大类折叠
        var toggleCategory = function(cat) {
            var cur = expandedCategories.value;
            cur[cat] = !cur[cat];
        };

        // V11.2：切换子类折叠（key 形如 "cat::sub"）
        var toggleSubCategory = function(cat, sub) {
            var key = cat + '::' + sub;
            expandedCategories.value[key] = !expandedCategories.value[key];
        };

        // 关系词总数
        var relationsCount = computed(function() {
            var total = 0;
            var counts = relationsByType.value;
            var keys = Object.keys(counts);
            for (var i = 0; i < keys.length; i++) {
                total += counts[keys[i]];
            }
            return total;
        });

        // 是否已收藏
        var isInVocab = computed(function() {
            if (!wordInfo.value) return false;
            var w = wordInfo.value.word;
            for (var i = 0; i < vocabList.value.length; i++) {
                if (vocabList.value[i].word === w) return true;
            }
            return false;
        });

        // ==================== 方法 ====================

        // 获取某类型的关系词列表（提取纯单词字符串，受筛选条件影响）
        var getRelationWords = function(type) {
            if (!wordInfo.value) return [];
            var items = filteredRelationItems.value;
            var result = [];
            for (var i = 0; i < items.length; i++) {
                if (items[i].relation_type !== type) continue;
                var w = items[i].target;
                if (w && result.indexOf(w) === -1) result.push(w);
            }
            // 兜底：接口无分类槽数据且筛选未启用时，退回 relations_flat
            if (!result.length && !activeRelationFilterCount.value && wordInfo.value.relations_flat) {
                var words = wordInfo.value.relations_flat[type];
                if (Array.isArray(words)) {
                    for (var j = 0; j < words.length; j++) {
                        var w2 = extractWord(words[j]);
                        if (w2 && result.indexOf(w2) === -1) result.push(w2);
                    }
                }
            }
            return result;
        };

        // 取某类型下带来源信息的关系项（供列表项显示数据源标签 / 提示）
        var getRelationItems = function(type) {
            var items = filteredRelationItems.value;
            var result = [];
            for (var i = 0; i < items.length; i++) {
                if (items[i].relation_type === type) result.push(items[i]);
            }
            return result;
        };

        // 关系类型名称转换
        var relationTypeName = function(type) {
            var names = {
                derivation: '派生词',
                synonym: '同义词',
                antonym: '反义词',
                etymology: '词源关系',
                hypernym: '上位词',
                hyponym: '下位词',
                inflection: '屈折变化',
                part: '部分词',
                morph: '形态音位',
                related: '相关词',
                root: '词根',
                prefix: '前缀',
                suffix: '后缀',
                morpheme: '词素',
                affix: '词缀'
            };
            return names[type] || type;
        };

        // 获取关系类型对应的节点颜色
        var getRelationColor = function(type) {
            return NODE_COLORS[type] || NODE_COLORS.default;
        };

        // 切换关系类型展开
        var toggleRelationType = function(type) {
            expandedRelations[type] = !expandedRelations[type];
        };

        // 切换筛选面板显示
        var toggleRelationTagPanel = function() {
            showRelationTagFilter.value = !showRelationTagFilter.value;
        };

        // 切换关系视图（按大类 / 按类型 / 按数据源）
        var toggleRelationViewMode = function() {
            var cur = relationsViewMode.value;
            relationsViewMode.value = (cur === 'category') ? 'type'
                                    : (cur === 'type') ? 'source' : 'category';
        };

        // 当前视图模式的按钮标签
        var viewModeLabel = computed(function() {
            var m = relationsViewMode.value;
            if (m === 'category') return '📂 按大类';
            if (m === 'type') return '🗂 按类型';
            if (m === 'source') return '📚 按数据源';
            return m;
        });

        // 通用：在筛选数组里增删一项
        var toggleFilterValue = function(filterRef, value) {
            var arr = filterRef.value.slice();
            var idx = arr.indexOf(value);
            if (idx === -1) arr.push(value);
            else arr.splice(idx, 1);
            filterRef.value = arr;
        };

        var toggleSourceFilter = function(source) { toggleFilterValue(sourceFilter, source); };
        var toggleSlotFilter = function(slot) { toggleFilterValue(slotFilter, slot); };
        var toggleTagFilter = function(tag) { toggleFilterValue(tagFilter, tag); };

        // 清空全部关系筛选
        var clearRelationFilters = function() {
            sourceFilter.value = [];
            slotFilter.value = [];
            tagFilter.value = [];
        };

        // 是否命中某筛选条件（给模板做高亮）
        var isRelationSourceActive = function(source) { return sourceFilter.value.indexOf(source) !== -1; };
        var isRelationSlotActive = function(slot) { return slotFilter.value.indexOf(slot) !== -1; };
        var isRelationTagActive = function(tag) { return tagFilter.value.indexOf(tag) !== -1; };

        // 某数据源的关系数（按数据源视图标题显示）
        var getSourceRelationCount = function(source) {
            var items = filteredRelationItems.value;
            var n = 0;
            for (var i = 0; i < items.length; i++) {
                if (items[i].source === source) n++;
            }
            return n;
        };

        // 搜索单词
        var handleSearch = function() {
            var word = searchWord.value.trim();
            if (!word) {
                error.value = '请输入要查询的单词';
                return;
            }
            loading.value = true;
            error.value = '';

            WordAPI.getWordInfo(word)
                .then(function(data) {
                    wordInfo.value = data;
                    // V11.3：换词后重置双语缓存与例句折叠，并自动翻译（默认双语，无需点按钮）
                    resetDetailTranslation();
                    translateDetailContent();
                    // 换词后清空关系筛选（筛选条件跟着上一个词走没有意义）
                    clearRelationFilters();
                    // 添加到搜索历史
                    addToHistory(word);
                    // 渲染知识图谱
                    renderGraph(word, data);
                })
                .catch(function(err) {
                    error.value = '查询失败：' + err.message;
                    wordInfo.value = null;
                })
                .finally(function() {
                    loading.value = false;
                });
        };

        // 快捷搜索
        var quickSearch = function(word) {
            searchWord.value = word;
            handleSearch();
        };

        // 添加到搜索历史
        var addToHistory = function(word) {
            var idx = searchHistory.value.indexOf(word);
            if (idx > -1) searchHistory.value.splice(idx, 1);
            searchHistory.value.unshift(word);
            if (searchHistory.value.length > 50) searchHistory.value.pop();
            localStorage.setItem('vue_demo_history', JSON.stringify(searchHistory.value));
        };

        // 清空搜索历史
        var clearHistory = function() {
            searchHistory.value = [];
            localStorage.removeItem('vue_demo_history');
        };

        // 添加到收藏
        var addToVocab = function() {
            if (!wordInfo.value) return;
            if (isInVocab.value) {
                // 取消收藏
                var w = wordInfo.value.word;
                for (var i = 0; i < vocabList.value.length; i++) {
                    if (vocabList.value[i].word === w) {
                        vocabList.value.splice(i, 1);
                        break;
                    }
                }
            } else {
                vocabList.value.push({
                    word: wordInfo.value.word,
                    phonetic: phoneticDisplay.value,
                    addedAt: new Date().toISOString()
                });
            }
            localStorage.setItem('vue_demo_vocab', JSON.stringify(vocabList.value));
        };

        // 从收藏移除
        var removeFromVocab = function(index) {
            vocabList.value.splice(index, 1);
            localStorage.setItem('vue_demo_vocab', JSON.stringify(vocabList.value));
        };

        // 清空收藏
        var clearVocab = function() {
            vocabList.value = [];
            localStorage.removeItem('vue_demo_vocab');
        };

        // 发音
        var speakWord = function() {
            if (!wordInfo.value) return;
            if (!('speechSynthesis' in window)) {
                error.value = '当前浏览器不支持语音合成';
                return;
            }
            try {
                var utterance = new SpeechSynthesisUtterance(wordInfo.value.word);
                utterance.lang = 'en-US';
                utterance.rate = 0.9;
                window.speechSynthesis.speak(utterance);
            } catch (e) {
                error.value = '发音失败：' + e.message;
            }
        };

        // 复制单词（兼容写法）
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

        var copyWord = function() {
            if (!wordInfo.value) return;
            var word = wordInfo.value.word;
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(word)
                    .then(function() { alert('已复制：' + word); })
                    .catch(function() { fallbackCopy(word); alert('已复制：' + word); });
            } else {
                fallbackCopy(word);
                alert('已复制：' + word);
            }
        };

        // ==================== 图谱相关方法 ====================

        // 初始化Cytoscape图谱
        var initGraph = function() {
            if (typeof cytoscape === 'undefined') {
                console.error('Cytoscape.js 未加载');
                return;
            }

            cy = cytoscape({
                container: document.getElementById('cy-graph'),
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
                            'transition-duration': '0.3s',
                            // 悬停提示（tooltip）
                            'tooltip': function(ele) {
                                var type = ele.data('type') || 'default';
                                var depth = ele.data('depth') || 0;
                                var typeName = relationTypeName(type);
                                return '单词: ' + ele.data('label') + '\n类型: ' + typeName + '\n深度: 第' + depth + '层';
                            }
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
                    // 边样式（默认淡化，减少视觉干扰）
                    {
                        selector: 'edge',
                        style: {
                            'width': 1.2,
                            'line-color': function(ele) {
                                return getEdgeColor(ele.data('relation') || 'default');
                            },
                            'target-arrow-color': function(ele) {
                                return getEdgeColor(ele.data('relation') || 'default');
                            },
                            'target-arrow-shape': 'triangle',
                            'curve-style': 'bezier',
                            'opacity': 0.35,
                            'tooltip': function(ele) {
                                var rel = ele.data('relation') || 'default';
                                return '关系类型: ' + relationTypeName(rel);
                            }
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
                    // 悬停样式
                    {
                        selector: 'node:hover',
                        style: {
                            'border-width': 0,
                            'border-color': 'transparent',
                            'cursor': 'pointer'
                        }
                    },
                    {
                        selector: 'edge:hover',
                        style: {
                            'width': 3,
                            'opacity': 1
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
            cy.on('tap', 'node', function(evt) {
                var node = evt.target;
                var nodeId = node.id();

                // 切换选中状态
                cy.nodes().removeClass('selected');
                node.addClass('selected');

                // 更新边高亮（边聚焦模式）
                updateEdgeHighlight();

                // 显示简要信息框
                showNodeInfo(nodeId, node);
            });

            // 点击空白处：取消选中 + 隐藏信息框
            cy.on('tap', function(evt) {
                if (evt.target === cy) {
                    cy.nodes().removeClass('selected');
                    hideNodeInfo();
                    updateEdgeHighlight();
                }
            });

            // 节点双击事件：展开下一级关系点
            cy.on('dbltap', 'node', function(evt) {
                var node = evt.target;
                var nodeId = node.id();

                // 双击时先选中
                cy.nodes().removeClass('selected');
                node.addClass('selected');

                // 更新边高亮
                updateEdgeHighlight();

                // 展开下一级
                expandNode(nodeId);

                // 更新信息框（如果正在显示这个节点）
                if (nodeInfoVisible.value && nodeInfoData.value.word === nodeId) {
                    showNodeInfo(nodeId, node);
                }
            });

            // 开始拖动节点：记录拖动节点，隐藏信息框
            cy.on('dragstart', 'node', function(evt) {
                draggingNode = evt.target;
                hideNodeInfo();
            });

            // 拖动节点过程中：实时碰撞检测，碰到其他节点自动弹开
            cy.on('drag', 'node', function(evt) {
                var node = evt.target;
                if (!node) return;

                // 限制碰撞检测频率（约60fps，每16ms一次）
                var now = Date.now();
                if (now - lastCollisionTime < 16) return;
                lastCollisionTime = now;

                // 执行实时碰撞（只检测被拖动节点与其他节点的碰撞）
                runRealtimeCollision(node);
            });

            // 拖动结束：做一次完整碰撞优化，清除拖动节点记录
            cy.on('dragend', 'node', function() {
                draggingNode = null;
                // 延迟一点再做完整碰撞，让节点位置稳定
                setTimeout(function() {
                    if (physicsEnabled.value) {
                        runCollisionFull();
                    }
                }, 100);
            });

            // 窗口大小变化时，自动适应
            window.addEventListener('resize', function() {
                if (cy) {
                    setTimeout(function() {
                        cy.resize();
                        cy.fit(undefined, 20);
                    }, 100);
                }
            });

            // 鱼眼效果：鼠标移动时更新节点大小
            var lastFisheyeTime = 0;
            cy.on('mousemove', function(evt) {
                if (!fisheyeEnabled.value) return;

                // 限制更新频率（约30fps）
                var now = Date.now();
                if (now - lastFisheyeTime < 33) return;
                lastFisheyeTime = now;

                fisheyeMousePos = {
                    x: evt.renderedPosition.x,
                    y: evt.renderedPosition.y
                };
                updateFisheye();
            });

            // 鼠标离开图谱时，关闭鱼眼效果的临时状态
            cy.on('mouseleave', function() {
                if (fisheyeEnabled.value) {
                    fisheyeMousePos = null;
                    // 恢复所有节点大小
                    cy.nodes().style('width', '');
                    cy.nodes().style('height', '');
                    cy.nodes().style('font-size', '');
                }
            });

            console.log('Cytoscape 图谱初始化完成');
        };

        // 显示节点简要信息框（单击节点时调用）
        var showNodeInfo = function(nodeId, nodeEle) {
            if (!nodeId) return;

            // 先显示加载状态和基本信息
            nodeInfoVisible.value = true;
            nodeInfoLoading.value = true;
            nodeInfoData.word = nodeId;
            nodeInfoData.phonetic = '';
            nodeInfoData.pos = '';
            nodeInfoData.definition = '加载中...';
            nodeInfoData.relationType = nodeEle ? (nodeEle.data('type') || 'related') : 'related';
            nodeInfoData.depth = nodeEle ? (nodeEle.data('depth') || 0) : 0;
            nodeInfoData.expanded = expandedNodeSet.has(nodeId);

            // 计算信息框位置（显示在节点右下方）
            if (nodeEle) {
                var renderPos = nodeEle.renderedPosition();
                var graphContainer = document.getElementById('cy-graph');
                if (graphContainer) {
                    var containerRect = graphContainer.getBoundingClientRect();
                    nodeInfoPosition.x = renderPos.x + 20;
                    nodeInfoPosition.y = renderPos.y + 20;

                    // 防止信息框超出右边界
                    var infoWidth = 260;
                    if (nodeInfoPosition.x + infoWidth > containerRect.width - 10) {
                        nodeInfoPosition.x = renderPos.x - infoWidth - 20;
                    }
                    // 防止超出下边界
                    var infoHeight = 180;
                    if (nodeInfoPosition.y + infoHeight > containerRect.height - 10) {
                        nodeInfoPosition.y = renderPos.y - infoHeight - 10;
                    }
                }
            }

            // 调用API获取单词详细信息
            WordAPI.getWordInfo(nodeId)
                .then(function(data) {
                    if (!nodeInfoVisible.value || nodeInfoData.word !== nodeId) return;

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

                    nodeInfoData.phonetic = phonetic;
                    nodeInfoData.pos = pos;
                    nodeInfoData.definition = definition || '暂无释义';
                    nodeInfoLoading.value = false;
                })
                .catch(function() {
                    if (nodeInfoVisible.value && nodeInfoData.word === nodeId) {
                        nodeInfoData.definition = '查询失败';
                        nodeInfoLoading.value = false;
                    }
                });
        };

        // 隐藏节点简要信息框
        var hideNodeInfo = function() {
            nodeInfoVisible.value = false;
            nodeInfoLoading.value = false;
        };

        // 在左侧面板查看节点详情（信息框里的按钮调用）
        var viewNodeDetail = function() {
            if (!nodeInfoData.word) return;
            quickSearch(nodeInfoData.word);
            hideNodeInfo();
        };

        // 渲染图谱（搜索单词时调用）
        var renderGraph = function(word, data) {
            if (!cy) return;

            // 清空图谱
            cy.elements().remove();
            expandedNodeSet.clear();
            nodeDepthMap = {};
            currentCenterWord = word;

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
                        if (cy.getElementById(relWord).length > 0) continue;

                        addGraphNode(relWord, relWord, relType, 1);
                        addGraphEdge(word, relWord, relType);
                        addedCount++;
                    }
                    if (addedCount >= GRAPH_CONFIG.maxNodesPerExpand) break;
                }
            }

            // 标记中心词为已展开
            expandedNodeSet.add(word);
            nodeDepthMap[word] = 0;

            // 运行布局
            runLayout();
            graphReady.value = true;
            updateGraphStats();
            updateDisplayDepth();
            updateEdgeStyle();
        };

        // 添加节点到图谱
        var addGraphNode = function(id, label, type, depth) {
            if (!cy) return;
            if (cy.getElementById(id).length > 0) return false;

            // 三级熔断：全局节点数限制
            if (cy.nodes().length >= GRAPH_CONFIG.maxTotalNodes) {
                console.warn('已达到全局节点上限 ' + GRAPH_CONFIG.maxTotalNodes);
                return false;
            }

            cy.add({
                group: 'nodes',
                data: {
                    id: id,
                    label: label,
                    type: type,
                    depth: depth
                }
            });
            nodeDepthMap[id] = depth;
            return true;
        };

        // 添加边到图谱
        var addGraphEdge = function(source, target, relation) {
            if (!cy) return;
            var edgeId = source + '->' + target;
            if (cy.getElementById(edgeId).length > 0) return;

            cy.add({
                group: 'edges',
                data: {
                    id: edgeId,
                    source: source,
                    target: target,
                    relation: relation
                }
            });
        };

        // 展开节点（探索式）
        var expandNode = function(nodeId) {
            if (!cy) return;

            // 已展开的节点不再重复展开
            if (expandedNodeSet.has(nodeId)) {
                console.log('节点 ' + nodeId + ' 已展开');
                return;
            }

            var currentDepth = nodeDepthMap[nodeId] || 0;

            // 三级熔断：深度限制
            if (currentDepth >= GRAPH_CONFIG.maxDepth) {
                console.warn('已达到最大深度 ' + GRAPH_CONFIG.maxDepth);
                return;
            }

            // 标记为已展开
            expandedNodeSet.add(nodeId);
            var nodeEle = cy.getElementById(nodeId);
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
                        var existingEdge = cy.getElementById(nodeId + '-' + partWord);
                        if (existingEdge.length === 0) {
                            addGraphEdge(nodeId, partWord, 'part');
                        }
                    }
                }
            }
            // ========== 短语拆分功能结束 ==========

            // 调用API获取该节点的网络数据
            loading.value = true;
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
                    expandedNodeSet.delete(nodeId);
                    if (nodeEle.length > 0) nodeEle.removeClass('expanded');
                })
                .finally(function() {
                    loading.value = false;
                });
        };

        // 运行布局
        var runLayout = function() {
            if (!cy) return;
            var layout = cy.layout({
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

        // 增量布局（新节点展开时，保持旧节点位置不动）
        var runIncrementalLayout = function() {
            if (!cy) return;

            // 记录所有已有节点的位置（布局前）
            var oldPositions = {};
            cy.nodes().forEach(function(node) {
                oldPositions[node.id()] = {
                    x: node.position().x,
                    y: node.position().y
                };
            });

            // 运行布局（参数更温和，避免大幅移动）
            var layout = cy.layout({
                name: 'cose',
                padding: GRAPH_CONFIG.layoutPadding,
                idealEdgeLength: 100,              // 新节点边更短，靠近父节点
                nodeRepulsion: 6000,               // 斥力适中
                gravity: 0.03,                      // 重力很弱，不影响旧节点
                animate: true,
                animationDuration: 500,
                randomize: false,
                fit: false,                          // 不自动fit，保持当前视图
                componentSpacing: 80,
                nodeOverlap: 30,                     // 重叠惩罚大
                edgeElasticity: 60,
                nestingFactor: 5,
                numIter: 500                         // 迭代次数适中
            });

            layout.on('layoutstop', function() {
                // 布局完成后，恢复旧节点的位置
                cy.nodes().forEach(function(node) {
                    if (oldPositions[node.id()]) {
                        node.position(oldPositions[node.id()]);
                    }
                });

                // 对所有节点运行完整碰撞检测，避免重叠（层数多了也能弹开）
                setTimeout(function() {
                    if (physicsEnabled.value) {
                        runCollisionFull();
                    }
                }, 100);
            });

            layout.run();
        };

        // 轻量级碰撞检测（用于增量布局后，只处理新节点附近的重叠）
        var runCollisionLight = function() {
            if (!cy) return;

            var nodes = cy.nodes();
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

        // 完整碰撞检测（用于展开新节点后、拖动结束后，做更充分的碰撞）
        var runCollisionFull = function() {
            if (!cy) return;

            var nodes = cy.nodes();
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

        // 实时碰撞检测（拖动节点时调用，只检测被拖动节点与其他节点的碰撞）
        var runRealtimeCollision = function(draggedNode) {
            if (!cy || !draggedNode) return;

            var allNodes = cy.nodes();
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

        // 更新边的高亮状态（边聚焦模式：选中节点的边高亮，其他边淡化）
        var updateEdgeHighlight = function() {
            if (!cy) return;

            // 先清除所有边的高亮和淡化状态
            cy.edges().removeClass('highlighted');
            cy.edges().removeClass('dimmed-edge');

            // 如果没有开启边聚焦模式，直接返回
            if (!edgeFocusMode.value) return;

            // 获取选中的节点
            var selectedNodes = cy.nodes('.selected');
            if (selectedNodes.length === 0) return;

            // 给选中节点的相邻边加高亮
            selectedNodes.connectedEdges().addClass('highlighted');

            // 给非高亮的边加淡化
            cy.edges().not('.highlighted').addClass('dimmed-edge');
        };

        // 切换边聚焦模式
        var toggleEdgeFocus = function() {
            edgeFocusMode.value = !edgeFocusMode.value;
            updateEdgeHighlight();
        };

        // 更新显示层数（超过层数的节点半透明）
        var updateDisplayDepth = function() {
            if (!cy) return;

            var maxD = displayDepth.value;

            // 先清除所有节点的淡化状态
            cy.nodes().removeClass('dimmed');

            // 如果是0（全部显示），直接返回
            if (maxD === 0) return;

            // 给超过层数的节点加淡化
            cy.nodes().forEach(function(node) {
                var depth = node.data('depth') || 0;
                if (depth > maxD) {
                    node.addClass('dimmed');
                }
            });
        };

        // 设置显示层数
        var setDisplayDepth = function(depth) {
            displayDepth.value = depth;
            updateDisplayDepth();
        };

        // 更新边样式（曲线/直线/快速线）
        var updateEdgeStyle = function() {
            if (!cy) return;

            var style = edgeStyle.value;
            cy.edges().style('curve-style', style);

            // 快速线模式下，去掉箭头（快速线不支持箭头）
            if (style === 'haystack') {
                cy.edges().style('target-arrow-shape', 'none');
            } else {
                cy.edges().style('target-arrow-shape', 'triangle');
            }
        };

        // 设置边样式
        var setEdgeStyle = function(style) {
            edgeStyle.value = style;
            updateEdgeStyle();
        };

        // 鱼眼效果：鼠标附近的节点放大，远处缩小
        var fisheyeMousePos = null;
        var updateFisheye = function() {
            if (!cy || !fisheyeEnabled.value || !fisheyeMousePos) return;

            var centerX = fisheyeMousePos.x;
            var centerY = fisheyeMousePos.y;
            var radius = 150;  // 鱼眼效果半径
            var maxScale = 1.5; // 最大放大倍数

            cy.nodes().forEach(function(node) {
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

        // 切换鱼眼效果
        var toggleFisheye = function() {
            fisheyeEnabled.value = !fisheyeEnabled.value;

            // 关闭鱼眼时，恢复所有节点的原始大小
            if (!fisheyeEnabled.value) {
                if (cy) {
                    cy.nodes().style('width', '');
                    cy.nodes().style('height', '');
                    cy.nodes().style('font-size', '');
                }
                fisheyeMousePos = null;
            }
        };

        // 更新图谱统计
        var updateGraphStats = function() {
            if (!cy) return;
            graphStats.nodes = cy.nodes().length;
            graphStats.edges = cy.edges().length;

            // 计算最大深度
            var maxD = 0;
            cy.nodes().forEach(function(node) {
                var d = node.data('depth') || 0;
                if (d > maxD) maxD = d;
            });
            graphStats.depth = maxD;
        };

        // 放大
        var zoomIn = function() {
            if (!cy) return;
            cy.zoom(cy.zoom() * 1.2);
        };

        // 缩小
        var zoomOut = function() {
            if (!cy) return;
            cy.zoom(cy.zoom() * 0.8);
        };

        // 适应窗口
        var fitGraph = function() {
            if (!cy) return;
            cy.fit(undefined, 30);
        };

        // 重置图谱
        var resetGraph = function() {
            if (!cy) return;
            cy.elements().remove();
            expandedNodeSet.clear();
            nodeDepthMap = {};
            graphReady.value = false;
            graphStats.nodes = 0;
            graphStats.edges = 0;
            graphStats.depth = 0;
            fullNetworkMode.value = false;
        };

        // 切换全图模式（加多重保护，防止卡死）
        var toggleFullNetwork = function() {
            if (!wordInfo.value) {
                error.value = '请先搜索一个单词';
                return;
            }

            // 如果是退出全图模式
            if (fullNetworkMode.value) {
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

            // 超时保护
            var timeoutId = setTimeout(function() {
                error.value = '全图加载超时（超过' + (GRAPH_CONFIG.fullNetworkTimeout / 1000) + '秒），已取消。建议使用探索式模式。';
                fullNetworkMode.value = false;
                loading.value = false;
            }, GRAPH_CONFIG.fullNetworkTimeout);

            // 请求全图数据，后端也限制节点数
            fetch('/api/word/' + encodeURIComponent(wordInfo.value.word) + '/full_network?max_nodes=' + GRAPH_CONFIG.maxFullNetworkNodes)
                .then(function(res) {
                    clearTimeout(timeoutId);
                    return res.json();
                })
                .then(function(data) {
                    if (!cy) return;

                    cy.elements().remove();
                    expandedNodeSet.clear();
                    nodeDepthMap = {};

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
                            var nType = extractRelationType(n);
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
                            if (src && tgt && cy.getElementById(src).length > 0 && cy.getElementById(tgt).length > 0) {
                                addGraphEdge(src, tgt, rel);
                                edgeCount++;
                            }
                        }
                    }

                    // 标记所有节点为已展开（全图模式下不需要再展开）
                    cy.nodes().forEach(function(node) {
                        expandedNodeSet.add(node.id());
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
                    console.error('全图模式加载失败:', err);
                    error.value = '全图模式加载失败：' + err.message + '。建议使用探索式模式。';
                    fullNetworkMode.value = false;
                })
                .finally(function() {
                    loading.value = false;
                });
        };

        // 切换物理碰撞
        var togglePhysics = function() {
            physicsEnabled.value = !physicsEnabled.value;
            if (physicsEnabled.value) {
                runCollision();
            }
        };

        // 执行一次碰撞检测（增强版：更多迭代、更大斥力、连锁碰撞）
        var runCollision = function() {
            if (!cy || !physicsEnabled.value) return;

            var nodes = cy.nodes();
            var nodeCount = nodes.length;
            if (nodeCount < 2) return;

            // 调用更充分的完整碰撞检测
            runCollisionFull();

            // 碰撞后自动适应窗口
            setTimeout(function() {
                if (cy) cy.fit(undefined, 30);
            }, 100);
        };

        // 按关系类型筛选（显示/隐藏节点和边）
        var filterByRelation = function(relationType) {
            if (!cy) return;

            filterRelationType.value = relationType;

            // 先显示所有元素
            cy.elements().removeClass('hidden');

            // 如果是"全部"，直接返回
            if (relationType === 'all') {
                return;
            }

            // 隐藏不匹配的边
            cy.edges().forEach(function(edge) {
                var edgeRel = edge.data('relation') || 'default';
                if (edgeRel !== relationType) {
                    edge.addClass('hidden');
                }
            });

            // 隐藏没有匹配边的节点（中心词和已展开节点除外）
            cy.nodes().forEach(function(node) {
                var nodeType = node.data('type') || 'default';
                // 中心词和当前筛选类型的节点保持显示
                if (nodeType === 'center' || nodeType === relationType) {
                    return;
                }
                // 检查该节点是否有匹配的边
                var connectedEdges = node.connectedEdges();
                var hasVisibleEdge = false;
                connectedEdges.forEach(function(edge) {
                    if (!edge.hasClass('hidden')) {
                        hasVisibleEdge = true;
                    }
                });
                if (!hasVisibleEdge) {
                    node.addClass('hidden');
                }
            });

            console.log('筛选关系类型：' + relationType);
        };

        // 判断某个关系类型是否被选中（多选）
        var isRelationSelected = function(type) {
            // 如果没有选中任何类型，默认全部显示
            if (selectedRelationTypes.value.length === 0) return true;
            return selectedRelationTypes.value.indexOf(type) !== -1;
        };

        // 切换某个关系类型的选中状态（多选）
        var toggleRelationFilter = function(type) {
            var idx = selectedRelationTypes.value.indexOf(type);
            if (idx === -1) {
                selectedRelationTypes.value.push(type);
            } else {
                selectedRelationTypes.value.splice(idx, 1);
            }
            applyMultiRelationFilter();
        };

        // 全选所有关系类型
        var selectAllRelations = function() {
            selectedRelationTypes.value = [
                'derivation', 'synonym', 'antonym', 'etymology',
                'hypernym', 'hyponym', 'inflection', 'part', 'morph', 'related',
                'root', 'prefix', 'suffix', 'morpheme', 'affix'
            ];
            applyMultiRelationFilter();
        };

        // 全不选（清空筛选）
        var clearAllRelations = function() {
            selectedRelationTypes.value = [];
            applyMultiRelationFilter();
        };

        // 应用多选关系类型筛选
        var applyMultiRelationFilter = function() {
            if (!cy) return;

            // 先显示所有元素
            cy.elements().removeClass('hidden');

            // 如果没有选中任何类型，默认全部显示
            if (selectedRelationTypes.value.length === 0) {
                return;
            }

            var selectedTypes = selectedRelationTypes.value;

            // 隐藏不匹配的边
            cy.edges().forEach(function(edge) {
                var edgeRel = edge.data('relation') || 'default';
                if (selectedTypes.indexOf(edgeRel) === -1) {
                    edge.addClass('hidden');
                }
            });

            // 隐藏没有匹配边的节点（中心词除外）
            cy.nodes().forEach(function(node) {
                var nodeType = node.data('type') || 'default';
                // 中心词始终显示
                if (nodeType === 'center') {
                    return;
                }
                // 如果节点类型在选中列表中，保持显示
                if (selectedTypes.indexOf(nodeType) !== -1) {
                    return;
                }
                // 检查该节点是否有匹配的边
                var connectedEdges = node.connectedEdges();
                var hasVisibleEdge = false;
                connectedEdges.forEach(function(edge) {
                    if (!edge.hasClass('hidden')) {
                        hasVisibleEdge = true;
                    }
                });
                if (!hasVisibleEdge) {
                    node.addClass('hidden');
                }
            });

            console.log('多选筛选关系类型：' + selectedTypes.join(', '));
        };

        // 在图谱中展开当前单词（按钮触发）
        var expandInGraph = function() {
            if (!wordInfo.value) return;
            if (!graphReady.value) {
                renderGraph(wordInfo.value.word, wordInfo.value);
            } else {
                expandNode(wordInfo.value.word);
            }
        };

        // ==================== 生命周期 ====================
        onMounted(function() {
            // 检查AI功能状态
            checkAIStatus();
            // 延迟初始化图谱，确保DOM已渲染
            setTimeout(function() {
                initGraph();
            }, 100);
        });

        // ==================== 单词详情双语翻译（V11.3：默认开启，无需点按钮） ====================
        var showBilingual = ref(true);          // V11.3 默认双语
        var isDetailTranslating = ref(false);
        var translatedDefs = ref({});
        var translatedExamples = ref({});
        var translatedEtymology = ref('');

        // V11.3：释义翻译条数上限（与释义区显示的 5 条保持一致）
        var DEF_TRANSLATE_LIMIT = 5;
        // V11.3：展开例句后最多翻译多少条（避免一次打太多 /api/translate）
        var EX_TRANSLATE_LIMIT = 20;

        function toggleBilingual() {
            showBilingual.value = !showBilingual.value;
            if (showBilingual.value) {
                translateDetailContent();
            }
        }

        // V11.3：切换单词时清空上一个词的翻译缓存，并把例句折叠状态复位
        function resetDetailTranslation() {
            translatedDefs.value = {};
            translatedExamples.value = {};
            translatedEtymology.value = '';
            examplesExpanded.value = false;
            // V11.6：换词后同时清空上一次的构词法分析结果
            resetMorphologyAnalysis();
        }

        // 翻译「当前可见」的例句：折叠时只翻前 2 条，展开后翻到上限
        function translateVisibleExamples() {
            var list = examplesList.value;
            var limit = examplesExpanded.value ? Math.min(EX_TRANSLATE_LIMIT, list.length)
                                               : Math.min(EXAMPLES_PREVIEW_COUNT, list.length);
            var promises = [];
            for (var j = 0; j < limit; j++) {
                (function(index) {
                    var ex = list[index];
                    var exKey = 'ex_' + index;
                    if (!translatedExamples.value[exKey]) {
                        promises.push(
                            WordAPI.translate(ex)
                                .then(function(result) {
                                    translatedExamples.value[exKey] = result;
                                })
                                .catch(function() {
                                    translatedExamples.value[exKey] = '翻译失败';
                                })
                        );
                    }
                })(j);
            }
            return promises;
        }

        function translateDetailContent() {
            var allPromises = [];

            // 翻译释义（前 5 条，与释义区显示条数一致）
            for (var i = 0; i < Math.min(DEF_TRANSLATE_LIMIT, definitionsList.value.length); i++) {
                (function(index) {
                    var def = definitionsList.value[index];
                    var key = 'def_' + index;
                    if (!translatedDefs.value[key]) {
                        allPromises.push(
                            WordAPI.translate(def.text)
                                .then(function(result) {
                                    translatedDefs.value[key] = result;
                                })
                                .catch(function() {
                                    translatedDefs.value[key] = '翻译失败';
                                })
                        );
                    }
                })(i);
            }

            // 翻译例句（按需：折叠时只翻可见的 2 条）
            allPromises = allPromises.concat(translateVisibleExamples());

            // 翻译词源
            if (etymologyText.value && !translatedEtymology.value) {
                allPromises.push(
                    WordAPI.translate(etymologyText.value)
                        .then(function(result) {
                            translatedEtymology.value = result;
                        })
                        .catch(function() {
                            translatedEtymology.value = '翻译失败';
                        })
                );
            }

            if (!allPromises.length) return;

            isDetailTranslating.value = true;
            Promise.all(allPromises).then(function() {
                isDetailTranslating.value = false;
            }).catch(function() {
                isDetailTranslating.value = false;
            });
        }

        // V11.3：展开/收起例句（展开时才补翻剩余例句）
        function toggleExamples() {
            examplesExpanded.value = !examplesExpanded.value;
            if (examplesExpanded.value) {
                var promises = translateVisibleExamples();
                if (promises.length) {
                    isDetailTranslating.value = true;
                    Promise.all(promises).then(function() {
                        isDetailTranslating.value = false;
                    }).catch(function() {
                        isDetailTranslating.value = false;
                    });
                }
            }
        }

        function getDefTranslation(index) {
            return translatedDefs.value['def_' + index] || '';
        }

        function getExampleTranslation(index) {
            return translatedExamples.value['ex_' + index] || '';
        }

        // ==================== 构词法分析（V11.6） ====================
        // 与 AI 问答区分开：这是专门的构词法分析，走 /api/analyze_morphology。
        // 后端 V11.6 起复用 /api/ask 的同一套严格性 prompt，
        // 只基于数据库内容（词素切分 / 派生关系 / 分类槽）分析，数据库没有就直说没有。
        var morphologyLoading = ref(false);
        var morphologyAnalysis = ref('');
        var morphologySlots = ref([]);
        var morphologyError = ref('');
        var morphologyTime = ref(0);

        // 切词时清空上一次的分析结果（由 resetDetailTranslation 调用）
        function resetMorphologyAnalysis() {
            morphologyAnalysis.value = '';
            morphologySlots.value = [];
            morphologyError.value = '';
            morphologyTime.value = 0;
            morphologyLoading.value = false;
        }

        function loadMorphologyAnalysis() {
            var word = (wordInfo.value && wordInfo.value.word) || searchWord.value.trim();
            if (!word) {
                morphologyError.value = '请先搜索一个单词，再进行构词法分析';
                return;
            }
            morphologyLoading.value = true;
            morphologyError.value = '';
            morphologyAnalysis.value = '';

            WordAPI.analyzeMorphology(word)
                .then(function(data) {
                    morphologyAnalysis.value = data.analysis || '';
                    morphologySlots.value = data.slots || [];
                    morphologyTime.value = data.query_time || 0;
                    morphologyLoading.value = false;
                })
                .catch(function(err) {
                    console.error('构词法分析失败', err);
                    morphologyError.value = '构词法分析失败：' + err.message;
                    morphologyLoading.value = false;
                });
        }

        // ==================== 返回数据和方法 ====================
        return {
            // 版本号
            appVersion: APP_VERSION,

            // 响应式数据
            searchWord: searchWord,
            loading: loading,
            error: error,
            wordInfo: wordInfo,
            activeTab: activeTab,
            tabs: tabs,
            quickWords: quickWords,
            searchHistory: searchHistory,
            vocabList: vocabList,
            expandedRelations: expandedRelations,

            // 关系筛选（数据源 / 分类槽 / 标签）
            sourceFilter: sourceFilter,
            slotFilter: slotFilter,
            tagFilter: tagFilter,
            relationsViewMode: relationsViewMode,
            showRelationTagFilter: showRelationTagFilter,

            // AI聊天相关
            aiEnabled: aiEnabled,
            aiStatus: aiStatus,
            aiModel: aiModel,
            aiMessages: aiMessages,
            aiInput: aiInput,
            aiLoading: aiLoading,
            aiSuggestions: aiSuggestions,

            // 图谱相关
            graphReady: graphReady,
            fullNetworkMode: fullNetworkMode,
            physicsEnabled: physicsEnabled,
            maxDepth: maxDepth,
            filterRelationType: filterRelationType,
            relationTypeOptions: relationTypeOptions,
            graphStats: graphStats,
            // 节点简要信息框
            nodeInfoVisible: nodeInfoVisible,
            nodeInfoLoading: nodeInfoLoading,
            nodeInfoData: nodeInfoData,
            nodeInfoPosition: nodeInfoPosition,
            hideNodeInfo: hideNodeInfo,
            viewNodeDetail: viewNodeDetail,

            // 视图优化控制
            edgeFocusMode: edgeFocusMode,
            toggleEdgeFocus: toggleEdgeFocus,
            displayDepth: displayDepth,
            displayDepthOptions: displayDepthOptions,
            setDisplayDepth: setDisplayDepth,
            fisheyeEnabled: fisheyeEnabled,
            toggleFisheye: toggleFisheye,
            edgeStyle: edgeStyle,
            edgeStyleOptions: edgeStyleOptions,
            setEdgeStyle: setEdgeStyle,

            // 计算属性
            posList: posList,
            definitionsList: definitionsList,
            examplesList: examplesList,
            phoneticDisplay: phoneticDisplay,
            etymologyText: etymologyText,
            relationsByType: relationsByType,
            relationsCount: relationsCount,
            relationItems: relationItems,
            filteredRelationItems: filteredRelationItems,
            relationsBySourceView: relationsBySourceView,
            relationsByCategory: relationsByCategory,
            expandedCategories: expandedCategories,
            toggleCategory: toggleCategory,
            toggleSubCategory: toggleSubCategory,
            viewModeLabel: viewModeLabel,
            sourceOptions: sourceOptions,
            slotOptions: slotOptions,
            sidebarSlotOptions: sidebarSlotOptions,
            allSources: allSources,
            tagOptions: tagOptions,
            activeRelationFilterCount: activeRelationFilterCount,
            isInVocab: isInVocab,

            // 方法
            handleSearch: handleSearch,
            quickSearch: quickSearch,
            clearHistory: clearHistory,
            addToVocab: addToVocab,
            removeFromVocab: removeFromVocab,
            clearVocab: clearVocab,
            speakWord: speakWord,
            copyWord: copyWord,
            getRelationWords: getRelationWords,
            getRelationItems: getRelationItems,
            relationTypeName: relationTypeName,
            getRelationColor: getRelationColor,
            toggleRelationType: toggleRelationType,
            toggleRelationTagPanel: toggleRelationTagPanel,
            toggleRelationViewMode: toggleRelationViewMode,
            toggleSourceFilter: toggleSourceFilter,
            toggleSlotFilter: toggleSlotFilter,
            toggleTagFilter: toggleTagFilter,
            clearRelationFilters: clearRelationFilters,
            isRelationSourceActive: isRelationSourceActive,
            isRelationSlotActive: isRelationSlotActive,
            isRelationTagActive: isRelationTagActive,
            getSourceRelationCount: getSourceRelationCount,

            // AI聊天方法
            checkAIStatus: checkAIStatus,
            sendAIQuestion: sendAIQuestion,
            quickAIQuestion: quickAIQuestion,
            clearAIChat: clearAIChat,

            // AI音效
            soundEnabled: soundEnabled,
            playAISound: playAISound,
            toggleSound: toggleSound,
            switchTab: switchTab,
            sendAIQuestionWithSound: sendAIQuestionWithSound,

            // 语音输入
            isSearchRecording: isSearchRecording,
            isAIRecording: isAIRecording,
            toggleSearchVoice: toggleSearchVoice,
            toggleAIVoice: toggleAIVoice,

            // 翻译功能
            translatedText: ref(''),
            isTranslating: ref(false),
            translateWord: function() {
                var word = searchWord.value.trim();
                if (!word) {
                    error.value = '请先输入要翻译的单词';
                    return;
                }
                var self = this;
                self.isTranslating = true;
                self.translatedText = '';
                WordAPI.translate(word)
                    .then(function(result) {
                        self.translatedText = result;
                        self.isTranslating = false;
                    })
                    .catch(function(err) {
                        console.error('翻译失败', err);
                        self.translatedText = '翻译失败，请稍后重试';
                        self.isTranslating = false;
                    });
            },

            // 单词详情双语翻译（V11.3：默认双语 + 例句折叠）
            showBilingual: showBilingual,
            isDetailTranslating: isDetailTranslating,
            translatedDefs: translatedDefs,
            translatedExamples: translatedExamples,
            translatedEtymology: translatedEtymology,
            toggleBilingual: toggleBilingual,
            translateDetailContent: translateDetailContent,
            getDefTranslation: getDefTranslation,
            getExampleTranslation: getExampleTranslation,
            examplesExpanded: examplesExpanded,
            visibleExamples: visibleExamples,
            hiddenExamplesCount: hiddenExamplesCount,
            toggleExamples: toggleExamples,

            // 构词法分析（V11.6）
            morphologyLoading: morphologyLoading,
            morphologyAnalysis: morphologyAnalysis,
            morphologySlots: morphologySlots,
            morphologyError: morphologyError,
            morphologyTime: morphologyTime,
            loadMorphologyAnalysis: loadMorphologyAnalysis,

            // 单词本+艾宾浩斯复习
            vocabWords: vocabWords,
            vocabSettings: vocabSettings,
            vocabActiveTab: vocabActiveTab,
            importText: importText,
            showImportPanel: showImportPanel,
            STAGE_CONFIG: STAGE_CONFIG,
            REVIEW_INTERVALS: REVIEW_INTERVALS,
            addToVocabBook: addToVocabBook,
            removeFromVocabBook: removeFromVocabBook,
            isInVocabBook: isInVocabBook,
            getTodayNewWords: getTodayNewWords,
            getTodayReviewWords: getTodayReviewWords,
            markWordReviewed: markWordReviewed,
            importWordsFromText: importWordsFromText,
            getVocabStats: getVocabStats,
            changeStage: changeStage,
            clearVocabBook: clearVocabBook,

            // 图谱方法
            zoomIn: zoomIn,
            zoomOut: zoomOut,
            fitGraph: fitGraph,
            resetGraph: resetGraph,
            toggleFullNetwork: toggleFullNetwork,
            togglePhysics: togglePhysics,
            runCollision: runCollision,
            expandInGraph: expandInGraph,
            filterByRelation: filterByRelation,
            selectedRelationTypes: selectedRelationTypes,
            showRelationFilter: showRelationFilter,
            isRelationSelected: isRelationSelected,
            toggleRelationFilter: toggleRelationFilter,
            selectAllRelations: selectAllRelations,
            clearAllRelations: clearAllRelations,
            applyMultiRelationFilter: applyMultiRelationFilter
        };
    }
}).mount('#app');
