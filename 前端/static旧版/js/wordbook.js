    function getTodayStr() {
        const d = new Date();
        return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
    }
    function addDays(dateStr, days) {
        const d = new Date(dateStr);
        d.setDate(d.getDate() + days);
        return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0');
    }
    function daysBetween(date1, date2) {
        const d1 = new Date(date1), d2 = new Date(date2);
        return Math.floor((d2 - d1) / (1000*60*60*24));
    }

    // 设置管理
    function getVocabSettings() {
        const s = localStorage.getItem('vocab_settings');
        if (s) return JSON.parse(s);
        return { stage: 'senior', lastStudyDate: null, streak: 0, totalReviews: 0 };
    }
    function saveVocabSettings(settings) {
        localStorage.setItem('vocab_settings', JSON.stringify(settings));
    }
    function getCurrentStage() {
        const settings = getVocabSettings();
        return STAGE_CONFIG[settings.stage] || STAGE_CONFIG.senior;
    }

    // 单词本管理
    function getVocabWords() {
        const w = localStorage.getItem('vocab_words');
        if (w) return JSON.parse(w);
        return {};
    }
    function saveVocabWords(words) {
        localStorage.setItem('vocab_words', JSON.stringify(words));
    }
    function addToVocabulary(word, phonetic, meaning) {
        const words = getVocabWords();
        if (words[word]) return false; // 已存在
        const stage = getCurrentStage();
        words[word] = {
            word: word,
            phonetic: phonetic || '',
            meaning: meaning || '',
            addedDate: getTodayStr(),
            reviewCount: 0,
            nextReviewDate: addDays(getTodayStr(), stage.interval[0]),
            lastReviewDate: null,
            difficulty: 'normal',
            mastered: false,
            history: [],
        };
        saveVocabWords(words);
        updateStreak();
        return true;
    }
    function removeFromVocabulary(word) {
        const words = getVocabWords();
        delete words[word];
        saveVocabWords(words);
    }
    function isInVocabulary(word) {
        const words = getVocabWords();
        return !!words[word];
    }

    // 从单词详情面板加入/移除单词本
    function toggleVocabulary() {
        const word = document.getElementById('explainPanelWord').textContent;
        if (!word || word === '单词解释') return;
        const phonetic = document.getElementById('explainPanelPhonetic').textContent;
        const btn = document.getElementById('addToVocabBtn');

        if (isInVocabulary(word)) {
            if (confirm(`确定要从单词本删除 "${word}" 吗？`)) {
                removeFromVocabulary(word);
                btn.textContent = '+ 加入单词本';
                btn.style.background = '#667eea';
                updateVocabBadges();
            }
        } else {
            // 尝试获取单词的中文释义
            let meaning = '';
            const defItems = document.querySelectorAll('.explain-def-text');
            if (defItems.length > 0) {
                meaning = defItems[0].textContent.replace(/^\d+\.\s*/, '').substring(0, 50);
            }
            const success = addToVocabulary(word, phonetic, meaning);
            if (success) {
                btn.textContent = '✅ 已加入';
                btn.style.background = '#52c41a';
                updateVocabBadges();
                setTimeout(() => {
                    btn.textContent = '✅ 已在单词本';
                }, 1000);
            }
        }
    }

    // 更新加入单词本按钮的状态
    function updateVocabBtnState(word) {
        const btn = document.getElementById('addToVocabBtn');
        if (!btn) return;
        if (isInVocabulary(word)) {
            btn.textContent = '✅ 已在单词本';
            btn.style.background = '#52c41a';
        } else {
            btn.textContent = '+ 加入单词本';
            btn.style.background = '#667eea';
        }
    }

    // 计算记忆强度（0-100分）
    function calcMemoryStrength(w) {
        if (w.mastered) return 100;
        let score = 0;
        // 复习次数：最多50分
        score += Math.min(w.reviewCount * 10, 50);
        // 连续答对：最多30分
        score += Math.min((w.streak || 0) * 10, 30);
        // 最近复习：距离上次复习越近，强度越高，最多20分
        if (w.lastReviewDate) {
            const daysSince = daysBetween(w.lastReviewDate, getTodayStr());
            score += Math.max(0, 20 - daysSince * 2);
        }
        // 难词：-20分
        if (w.difficulty === 'hard') score -= 20;
        return Math.max(0, Math.min(100, Math.round(score)));
    }

    // 遗忘预测：计算单词的遗忘状态
    function calcForgetPrediction(w) {
        if (w.mastered) {
            return { status: 'mastered', text: '✅ 已掌握', color: '#52c41a', days: null, risk: 'low' };
        }
        const today = getTodayStr();
        if (!w.nextReviewDate) {
            return { status: 'new', text: '🆕 待学习', color: '#1890ff', days: null, risk: 'medium' };
        }
        const days = daysBetween(today, w.nextReviewDate);
        if (days < 0) {
            // 已经超期
            const overdueDays = Math.abs(days);
            let risk = 'high';
            let color = '#ff4757';
            let text = `🔴 已超期${overdueDays}天，快忘了！`;
            if (overdueDays > 7) {
                text = `🔴 已超期${overdueDays}天，可能已经忘了！`;
                risk = 'critical';
            }
            return { status: 'overdue', text, color, days: -overdueDays, risk };
        } else if (days === 0) {
            return { status: 'today', text: '🟠 今天该复习了', color: '#fa8c16', days: 0, risk: 'high' };
        } else if (days <= 3) {
            return { status: 'soon', text: `🟡 ${days}天后复习`, color: '#fadb14', days, risk: 'medium' };
        } else {
            return { status: 'safe', text: `🟢 ${days}天后复习`, color: '#52c41a', days, risk: 'low' };
        }
    }

    // 复习队列计算（智能排序版）
    function getTodayReviewWords() {
        const words = getVocabWords();
        const today = getTodayStr();
        const stage = getCurrentStage();
        let reviewList = [];
        for (const word in words) {
            const w = words[word];
            if (w.mastered) continue;
            if (w.nextReviewDate <= today) {
                // 计算复习优先级分数
                const overdueDays = Math.max(0, daysBetween(w.nextReviewDate, today));
                const strength = calcMemoryStrength(w);
                const priority = overdueDays * 3 + (100 - strength) + (w.difficulty === 'hard' ? 20 : 0) + (w.reviewCount < 2 ? 10 : 0);
                w._priority = priority;
                w._strength = strength;
                reviewList.push(w);
            }
        }
        // 按优先级从高到低排序（快忘的、难的、超期的先复习）
        reviewList.sort((a, b) => b._priority - a._priority);
        // 取前N个（每日复习上限）
        return reviewList.slice(0, stage.reviewLimit);
    }

    // 复习一个单词（跳级机制 + 自适应间隔）
    function reviewWord(word, remembered) {
        const words = getVocabWords();
        const w = words[word];
        if (!w) return;
        const stage = getCurrentStage();
        const today = getTodayStr();

        w.lastReviewDate = today;
        w.history.push({ date: today, result: remembered ? 'remembered' : 'forgot' });

        const settings = getVocabSettings();
        settings.totalReviews = (settings.totalReviews || 0) + 1;

        if (remembered) {
            w.reviewCount++;
            w.streak = (w.streak || 0) + 1;

            // 跳级机制：连续答对3次，直接掌握
            if (w.streak >= 3) {
                w.mastered = true;
                w.nextReviewDate = null;
                w.masteredDate = today;
            }
            // 复习次数达到阶段要求，也掌握
            else if (w.reviewCount >= stage.reviewCount) {
                w.mastered = true;
                w.nextReviewDate = null;
                w.masteredDate = today;
            }
            else {
                // 自适应间隔：连续答对2次以上，间隔跳一级
                let intervalIndex = w.reviewCount;
                if (w.streak >= 2 && intervalIndex < stage.interval.length - 1) {
                    intervalIndex++; // 跳一级，拉长间隔
                }
                const nextInterval = stage.interval[intervalIndex] || stage.interval[stage.interval.length-1];
                w.nextReviewDate = addDays(today, nextInterval);
            }
        } else {
            // 答错：连续答对清零，复习次数清零，标记为难词，间隔退回第1次
            w.streak = 0;
            w.reviewCount = 0;
            w.difficulty = 'hard';
            w.nextReviewDate = addDays(today, stage.interval[0]);
        }

        // 更新记忆强度
        w.memoryStrength = calcMemoryStrength(w);

        words[word] = w;
        saveVocabWords(words);
        saveVocabSettings(settings);

        // 记录今日复习
        let todayReview = JSON.parse(localStorage.getItem('vocab_today_review') || '{}');
        if (todayReview.date !== today) {
            todayReview = { date: today, reviewed: [], remembered: 0, forgot: 0 };
        }
        if (!todayReview.reviewed.includes(word)) {
            todayReview.reviewed.push(word);
            if (remembered) todayReview.remembered++;
            else todayReview.forgot++;
        }
        localStorage.setItem('vocab_today_review', JSON.stringify(todayReview));
    }

    // 连续学习天数
    function updateStreak() {
        const settings = getVocabSettings();
        const today = getTodayStr();
        if (settings.lastStudyDate === today) return;
        if (settings.lastStudyDate && daysBetween(settings.lastStudyDate, today) === 1) {
            settings.streak = (settings.streak || 0) + 1;
        } else {
            settings.streak = 1;
        }
        settings.lastStudyDate = today;
        saveVocabSettings(settings);
    }

    // 统计计算
    function getStatistics() {
        const words = getVocabWords();
        const settings = getVocabSettings();
        const todayReview = JSON.parse(localStorage.getItem('vocab_today_review') || '{}');
        const stage = getCurrentStage();

        let total = 0, mastered = 0, learning = 0, hard = 0;
        for (const word in words) {
            total++;
            if (words[word].mastered) mastered++;
            else learning++;
            if (words[word].difficulty === 'hard') hard++;
        }

        const todayReviewWords = getTodayReviewWords();
        const todayReviewed = todayReview.date === getTodayStr() ? todayReview.reviewed.length : 0;

        return {
            total, mastered, learning, hard,
            todayReview: todayReviewWords.length,
            todayReviewed,
            todayRemembered: todayReview.date === getTodayStr() ? todayReview.remembered : 0,
            todayForgot: todayReview.date === getTodayStr() ? todayReview.forgot : 0,
            streak: settings.streak || 0,
            totalReviews: settings.totalReviews || 0,
            newWordGoal: stage.newWordGoal,
            reviewLimit: stage.reviewLimit,
            todayNewWords: Math.max(0, Math.min(stage.newWordGoal, stage.newWordGoal - Math.max(0, todayReviewed - stage.newWordGoal))),
        };
    }

    // UI渲染和交互
    let currentReviewList = [];
    let currentReviewIndex = 0;

    function initVocabularySystem() {
        // 更新侧边栏的复习数量徽章
        updateVocabBadges();
        // 点击模态框外部关闭
        document.getElementById('vocabModal').addEventListener('click', function(e) {
            if (e.target === this) closeVocabModal();
        });
    }

    function updateVocabBadges() {
        const stats = getStatistics();
        const reviewBadge = document.getElementById('reviewBadge');
        if (reviewBadge) {
            reviewBadge.textContent = stats.todayReview;
            reviewBadge.style.display = stats.todayReview > 0 ? 'inline-block' : 'none';
        }
    }

    function openVocabModal(tab) {
        document.getElementById('vocabModal').classList.add('active');
        if (tab) switchVocabTab(tab);
        updateVocabBadges();
    }

    function closeVocabModal() {
        document.getElementById('vocabModal').classList.remove('active');
    }

    function switchVocabTab(tab) {
        // 更新标签页样式
        document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
        document.querySelector(`.modal-tab[data-tab="${tab}"]`).classList.add('active');
        // 更新内容
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        document.getElementById(`tab-${tab}`).classList.add('active');
        // 更新标题
        const titles = { book: '📚 单词本', review: '🔄 复习模式', stats: '📊 学习统计' };
        document.getElementById('vocabModalTitle').textContent = titles[tab] || '📚 单词本';
        // 渲染对应内容
        if (tab === 'book') renderVocabList();
        if (tab === 'review') renderReviewMode();
        if (tab === 'stats') renderStats();
    }

    function renderVocabList() {
        const words = getVocabWords();
        const filter = document.getElementById('vocabFilter').value;
        const stats = getStatistics();

        document.getElementById('vocabTotalCount').textContent = stats.total;
        document.getElementById('vocabMasteredCount').textContent = stats.mastered;
        document.getElementById('vocabReviewCount').textContent = stats.todayReview;

        let wordList = Object.values(words);
        if (filter === 'learning') wordList = wordList.filter(w => !w.mastered && w.difficulty !== 'hard');
        if (filter === 'review') wordList = wordList.filter(w => !w.mastered && w.nextReviewDate <= getTodayStr());
        if (filter === 'mastered') wordList = wordList.filter(w => w.mastered);
        if (filter === 'hard') wordList = wordList.filter(w => w.difficulty === 'hard');

        // 按添加时间倒序
        wordList.sort((a, b) => b.addedDate.localeCompare(a.addedDate));

        const container = document.getElementById('vocabList');
        if (wordList.length === 0) {
            container.innerHTML = `
                <div class="review-empty">
                    <div class="review-empty-icon">📭</div>
                    <div class="review-empty-text">单词本还是空的<br>搜索单词后点击"加入单词本"开始学习吧！</div>
                </div>`;
            return;
        }

        container.innerHTML = wordList.map(w => {
            const statusClass = w.mastered ? 'mastered' : (w.difficulty === 'hard' ? 'hard' : '');
            const statusText = w.mastered ? '✅ 已掌握' : (w.difficulty === 'hard' ? '🔴 难词' : `📖 复习${w.reviewCount}次`);
            const forgetPred = calcForgetPrediction(w);
            return `
                <div class="vocab-item ${statusClass}">
                    <div style="flex:1;">
                        <div class="vocab-word">${w.word} <span style="font-size:12px;color:#999;font-weight:normal;">${w.phonetic || ''}</span></div>
                        <div class="vocab-meta">${w.meaning || ''} | ${statusText} | 🔥连续${w.streak || 0}次 | 💪强度${calcMemoryStrength(w)} | <span style="color:${forgetPred.color};">${forgetPred.text}</span> | 添加：${w.addedDate}</div>
                    </div>
                    <button class="vocab-remove" onclick="removeFromVocabAndRefresh('${w.word}')" title="从单词本删除">×</button>
                </div>`;
        }).join('');
    }

    function removeFromVocabAndRefresh(word) {
        if (confirm(`确定要从单词本删除 "${word}" 吗？`)) {
            removeFromVocabulary(word);
            renderVocabList();
            updateVocabBadges();
        }
    }

    function renderReviewMode() {
        currentReviewList = getTodayReviewWords();
        currentReviewIndex = 0;

        const container = document.getElementById('reviewContent');
        if (currentReviewList.length === 0) {
            container.innerHTML = `
                <div class="review-empty">
                    <div class="review-empty-icon">🎉</div>
                    <div class="review-empty-text">今天没有需要复习的单词<br>去单词本添加新单词吧！</div>
                </div>`;
            return;
        }

        showReviewCard();
    }

    function showReviewCard() {
        const container = document.getElementById('reviewContent');
        if (currentReviewIndex >= currentReviewList.length) {
            const stats = getStatistics();
            container.innerHTML = `
                <div class="review-empty">
                    <div class="review-empty-icon">🎊</div>
                    <div class="review-empty-text" style="font-size:20px;margin-bottom:16px;">今日复习完成！</div>
                    <div style="font-size:14px;color:#666;line-height:2;">
                        <div>✅ 记住了：${stats.todayRemembered} 个</div>
                        <div>❌ 没记住：${stats.todayForgot} 个</div>
                        <div>📚 今日可学新词：${stats.todayNewWords} 个</div>
                    </div>
                </div>`;
            updateVocabBadges();
            return;
        }

        const word = currentReviewList[currentReviewIndex];
        const total = currentReviewList.length;
        const progress = ((currentReviewIndex) / total * 100).toFixed(0);

        container.innerHTML = `
            <div class="review-container">
                <div class="review-progress">
                    第 ${currentReviewIndex + 1} / ${total} 个
                    <div class="review-progress-bar">
                        <div class="review-progress-fill" style="width:${progress}%"></div>
                    </div>
                </div>
                <div class="review-card">
                    <div class="review-word">${word.word}</div>
                    <div class="review-phonetic">${word.phonetic || ''}</div>
                    <div class="review-answer" id="reviewAnswer">
                        <div class="review-meaning">${word.meaning || '暂无释义'}</div>
                        ${word.history && word.history.length > 0 ? `
                        <div style="font-size:12px;opacity:0.8;margin-top:8px;line-height:1.8;">
                            <div>已复习 ${word.reviewCount} 次 | ${word.difficulty === 'hard' ? '🔴 难词' : '🟢 正常'}</div>
                            <div>🔥 连续答对：${word.streak || 0} 次 ${word.streak === 2 ? '（再答对1次即可跳级掌握！）' : ''} ${word.streak >= 3 ? '（已跳级掌握）' : ''}</div>
                            <div>💪 记忆强度：${calcMemoryStrength(word)} / 100</div>
                            <div style="color:${calcForgetPrediction(word).color};">⏰ ${calcForgetPrediction(word).text}</div>
                        </div>` : ''}
                        <div id="aiTipContainer"></div>
                    </div>
                </div>
                <div class="review-actions" id="reviewActions">
                    <button class="review-btn review-btn-show" onclick="showReviewAnswer()">👁️ 显示答案</button>
                </div>
            </div>`;
    }

    function showReviewAnswer() {
        document.getElementById('reviewAnswer').classList.add('show');
        document.getElementById('reviewActions').innerHTML = `
            <button class="review-btn review-btn-ai" onclick="getAIMemoryTip()" id="aiTipBtn">💡 AI记忆提示</button>
            <button class="review-btn review-btn-forget" onclick="handleReviewResult(false)">❌ 没记住</button>
            <button class="review-btn review-btn-remember" onclick="handleReviewResult(true)">✅ 记住了</button>
        `;
    }

    // AI记忆提示
    async function getAIMemoryTip() {
        const word = currentReviewList[currentReviewIndex];
        const btn = document.getElementById('aiTipBtn');
        const container = document.getElementById('aiTipContainer');

        if (!word) return;

        // 如果AI未启用，显示提示
        if (!aiEnabled) {
            container.innerHTML = `
                <div class="ai-tip-box">
                    <p style="color:#ffd700;">⚠️ AI功能未启用，请在启动服务时添加 --api-key 参数</p>
                </div>`;
            return;
        }

        // 禁用按钮，显示加载中
        btn.disabled = true;
        btn.textContent = '🤔 AI思考中...';
        container.innerHTML = `
            <div class="ai-tip-box">
                <div class="ai-tip-loading">正在为你生成 "${word.word}" 的记忆技巧...</div>
            </div>`;

        try {
            const question = `怎么记忆 "${word.word}" 这个单词？请给出2-3种记忆方法，包括词根词缀拆解、联想记忆、对比记忆等，简洁明了，适合快速记忆。`;
            const response = await fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: question })
            });

            const data = await response.json();

            if (data.error) {
                container.innerHTML = `
                    <div class="ai-tip-box">
                        <p style="color:#ff6b6b;">❌ ${data.error}</p>
                    </div>`;
            } else if (data.answer) {
                // 格式化回答
                const formatted = formatAnswer(data.answer);
                container.innerHTML = `
                    <div class="ai-tip-box">
                        <h4>💡 AI记忆技巧</h4>
                        ${formatted}
                    </div>`;
            } else {
                container.innerHTML = `
                    <div class="ai-tip-box">
                        <p style="color:#ff6b6b;">❌ 未收到有效回答</p>
                    </div>`;
            }
        } catch (e) {
            container.innerHTML = `
                <div class="ai-tip-box">
                    <p style="color:#ff6b6b;">❌ 请求失败: ${e.message}</p>
                </div>`;
        } finally {
            btn.disabled = false;
            btn.textContent = '💡 AI记忆提示';
        }
    }

    function handleReviewResult(remembered) {
        const word = currentReviewList[currentReviewIndex];
        reviewWord(word.word, remembered);
        currentReviewIndex++;
        showReviewCard();
    }

    function renderStats() {
        const stats = getStatistics();
        const settings = getVocabSettings();
        const stage = getCurrentStage();

        // 更新阶段选择器
        document.querySelectorAll('.stage-option').forEach(opt => {
            opt.classList.toggle('active', opt.dataset.stage === settings.stage);
        });
        document.getElementById('currentStageName').textContent = stage.name;
        document.getElementById('currentNewWordGoal').textContent = stage.newWordGoal;
        document.getElementById('currentReviewLimit').textContent = stage.reviewLimit;

        // 更新统计数字
        document.getElementById('statTotal').textContent = stats.total;
        document.getElementById('statMastered').textContent = stats.mastered;
        document.getElementById('statLearning').textContent = stats.learning;
        document.getElementById('statTodayReview').textContent = stats.todayReview;
        document.getElementById('statStreak').textContent = stats.streak;
        document.getElementById('statTotalReviews').textContent = stats.totalReviews;

        // 更新今日进度
        document.getElementById('todayReviewed').textContent = stats.todayReviewed;
        document.getElementById('todayTotal').textContent = stats.todayReview;
        document.getElementById('todayRemembered').textContent = stats.todayRemembered;
        document.getElementById('todayForgot').textContent = stats.todayForgot;
        document.getElementById('todayNewWords').textContent = stats.todayNewWords;
        const progress = stats.todayReview > 0 ? (stats.todayReviewed / stats.todayReview * 100).toFixed(0) : 0;
        document.getElementById('todayProgressBar').style.width = progress + '%';
    }

    function setStage(stage) {
        const settings = getVocabSettings();
        settings.stage = stage;
        saveVocabSettings(settings);
        renderStats();
        updateVocabBadges();
        const stageName = STAGE_CONFIG[stage]?.name || stage;
        alert(`已切换到"${stageName}"阶段，每日新词目标：${STAGE_CONFIG[stage].newWordGoal}个，每日复习上限：${STAGE_CONFIG[stage].reviewLimit}个`);
    }

    // ========== AI出题测试 ==========
    let quizQuestions = [];
    let quizCurrentIndex = 0;
    let quizAnswers = [];
    let quizScope = 'all';
    let quizCount = 10;

    // 显示测试设置页面
    function startQuizSetup() {
        const words = getVocabWords();
        const wordList = Object.values(words);
        if (wordList.length < 4) {
            alert('单词本里的单词太少了，至少需要4个单词才能开始测试！先多添加一些单词吧。');
            return;
        }

        const container = document.getElementById('tab-book');
        quizScope = 'all';
        quizCount = Math.min(10, wordList.length);

        container.innerHTML = `
            <div class="quiz-setup">
                <h3>📝 AI出题测试</h3>
                <p style="color:#666;margin-bottom:20px;">从单词本中随机抽词，AI生成选择题，测试你的掌握程度</p>

                <div class="quiz-setup-options">
                    <div class="quiz-setup-option selected" data-scope="all" onclick="selectQuizScope('all')">
                        <div class="quiz-setup-option-title">📚 全部单词</div>
                        <div class="quiz-setup-option-desc">从单词本所有单词中随机抽取</div>
                    </div>
                    <div class="quiz-setup-option" data-scope="review" onclick="selectQuizScope('review')">
                        <div class="quiz-setup-option-title">⏰ 待复习单词</div>
                        <div class="quiz-setup-option-desc">只从今天需要复习的单词中抽取</div>
                    </div>
                    <div class="quiz-setup-option" data-scope="hard" onclick="selectQuizScope('hard')">
                        <div class="quiz-setup-option-title">🔴 难词专项</div>
                        <div class="quiz-setup-option-desc">只从标记为难词的单词中抽取，重点突破</div>
                    </div>
                    <div class="quiz-setup-option" data-scope="learning" onclick="selectQuizScope('learning')">
                        <div class="quiz-setup-option-title">📖 学习中</div>
                        <div class="quiz-setup-option-desc">只从尚未掌握的单词中抽取</div>
                    </div>
                </div>

                <div style="margin-bottom:16px;font-size:14px;color:#666;">题目数量：</div>
                <div class="quiz-count-selector">
                    <button class="quiz-count-btn ${quizCount===5?'selected':''}" onclick="selectQuizCount(5)">5题</button>
                    <button class="quiz-count-btn ${quizCount===10?'selected':''}" onclick="selectQuizCount(10)">10题</button>
                    <button class="quiz-count-btn ${quizCount===15?'selected':''}" onclick="selectQuizCount(15)">15题</button>
                    <button class="quiz-count-btn ${quizCount===20?'selected':''}" onclick="selectQuizCount(20)">20题</button>
                </div>

                <button class="quiz-btn quiz-btn-start" onclick="startQuiz()" style="max-width:300px;margin:0 auto;">🚀 开始测试</button>
            </div>`;
    }

    function selectQuizScope(scope) {
        quizScope = scope;
        document.querySelectorAll('.quiz-setup-option').forEach(opt => {
            opt.classList.toggle('selected', opt.dataset.scope === scope);
        });
    }

    function selectQuizCount(count) {
        quizCount = count;
        document.querySelectorAll('.quiz-count-btn').forEach(btn => {
            btn.classList.toggle('selected', btn.textContent === count + '题');
        });
    }

    // 开始测试
    async function startQuiz() {
        const words = getVocabWords();
        let wordList = Object.values(words);

        // 按范围筛选
        if (quizScope === 'review') {
            const today = getTodayStr();
            wordList = wordList.filter(w => !w.mastered && w.nextReviewDate <= today);
        } else if (quizScope === 'hard') {
            wordList = wordList.filter(w => w.difficulty === 'hard');
        } else if (quizScope === 'learning') {
            wordList = wordList.filter(w => !w.mastered);
        }

        if (wordList.length < 4) {
            alert('该范围内的单词太少了，至少需要4个单词才能开始测试！');
            return;
        }

        // 随机打乱，取前N个
        wordList = wordList.sort(() => Math.random() - 0.5).slice(0, Math.min(quizCount, wordList.length));

        const container = document.getElementById('tab-book');
        container.innerHTML = `
            <div class="quiz-container">
                <div style="text-align:center;padding:60px 20px;">
                    <div style="font-size:48px;margin-bottom:16px;">🤔</div>
                    <div style="font-size:18px;color:#666;margin-bottom:8px;">AI正在生成题目...</div>
                    <div style="font-size:14px;color:#999;">正在为你挑选 ${wordList.length} 个单词，生成选择题</div>
                </div>
            </div>`;

        // 生成题目
        quizQuestions = await generateQuizQuestions(wordList);
        quizCurrentIndex = 0;
        quizAnswers = [];

        if (quizQuestions.length === 0) {
            alert('题目生成失败，请重试！');
            renderVocabList();
            return;
        }

        showQuizQuestion();
    }

    // 生成题目（优先AI，失败降级本地）
    async function generateQuizQuestions(wordList) {
        // 尝试用AI生成
        if (aiEnabled) {
            try {
                const wordsStr = wordList.map(w => w.word).join(', ');
                const question = `请为以下英语单词生成4选1的选择题（英文单词选中文释义），共${wordList.length}题。
单词列表：${wordsStr}

请严格返回JSON格式，不要返回其他文字：
{
  "questions": [
    {
      "word": "单词",
      "phonetic": "音标（没有就留空）",
      "options": ["选项A", "选项B", "选项C", "选项D"],
      "correctIndex": 0,
      "explanation": "简短解析"
    }
  ]
}

注意：
1. 正确答案要随机分布在A/B/C/D四个选项中
2. 错误选项要有迷惑性，不要太明显
3. 释义要准确，符合单词的常用含义`;

                const response = await fetch('/api/ask', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ question: question })
                });
                const data = await response.json();

                if (data.answer) {
                    // 尝试解析JSON
                    let jsonStr = data.answer;
                    // 提取JSON部分
                    const jsonMatch = jsonStr.match(/\{[\s\S]*\}/);
                    if (jsonMatch) {
                        jsonStr = jsonMatch[0];
                        const parsed = JSON.parse(jsonStr);
                        if (parsed.questions && parsed.questions.length > 0) {
                            return parsed.questions;
                        }
                    }
                }
            } catch (e) {
                console.log('AI出题失败，降级为本地生成:', e);
            }
        }

        // 降级：本地生成题目
        return generateQuizQuestionsLocal(wordList);
    }

    // 本地生成题目（从数据库取释义，随机选错误选项）
    function generateQuizQuestionsLocal(wordList) {
        const allWords = Object.values(getVocabWords());
        const allMeanings = allWords.map(w => w.meaning).filter(m => m && m.length > 0);

        return wordList.map(w => {
            const correctMeaning = w.meaning || '暂无释义';
            // 随机选3个错误选项
            const wrongOptions = allMeanings
                .filter(m => m !== correctMeaning)
                .sort(() => Math.random() - 0.5)
                .slice(0, 3);

            const options = [correctMeaning, ...wrongOptions].sort(() => Math.random() - 0.5);
            const correctIndex = options.indexOf(correctMeaning);

            return {
                word: w.word,
                phonetic: w.phonetic || '',
                options: options,
                correctIndex: correctIndex,
                explanation: `正确答案：${correctMeaning}`
            };
        });
    }

    // 显示题目
    function showQuizQuestion() {
        const container = document.getElementById('tab-book');
        const q = quizQuestions[quizCurrentIndex];
        const total = quizQuestions.length;
        const progress = ((quizCurrentIndex) / total * 100).toFixed(0);

        container.innerHTML = `
            <div class="quiz-container">
                <div class="quiz-header">
                    <div class="quiz-title">📝 第 ${quizCurrentIndex + 1} 题</div>
                    <div class="quiz-progress-text">${quizCurrentIndex + 1} / ${total}</div>
                </div>
                <div class="quiz-progress-bar">
                    <div class="quiz-progress-fill" style="width:${progress}%"></div>
                </div>

                <div class="quiz-card">
                    <div class="quiz-word">${q.word}</div>
                    <div class="quiz-phonetic">${q.phonetic || ''}</div>
                    <div class="quiz-question">请选择这个单词的正确中文释义：</div>
                </div>

                <div class="quiz-options" id="quizOptions">
                    ${q.options.map((opt, i) => `
                        <button class="quiz-option" data-index="${i}" onclick="selectQuizOption(${i})">
                            ${String.fromCharCode(65 + i)}. ${opt}
                        </button>
                    `).join('')}
                </div>

                <div class="quiz-feedback" id="quizFeedback"></div>

                <div class="quiz-actions" id="quizActions" style="display:none;">
                    <button class="quiz-btn quiz-btn-next" onclick="nextQuizQuestion()">
                        ${quizCurrentIndex < quizQuestions.length - 1 ? '下一题 →' : '查看成绩 📊'}
                    </button>
                </div>
            </div>`;
    }

    // 选择答案
    function selectQuizOption(index) {
        const q = quizQuestions[quizCurrentIndex];
        const options = document.querySelectorAll('.quiz-option');
        const feedback = document.getElementById('quizFeedback');
        const actions = document.getElementById('quizActions');

        // 禁用所有选项
        options.forEach(opt => opt.disabled = true);

        const isCorrect = index === q.correctIndex;
        quizAnswers.push({
            word: q.word,
            selected: index,
            correct: q.correctIndex,
            isCorrect: isCorrect
        });

        // 显示正确/错误
        options[q.correctIndex].classList.add('correct');
        if (!isCorrect) {
            options[index].classList.add('wrong');
        }

        // 显示反馈
        feedback.className = 'quiz-feedback show ' + (isCorrect ? 'correct' : 'wrong');
        feedback.innerHTML = isCorrect
            ? `<div style="font-weight:600;margin-bottom:4px;">✅ 回答正确！</div><div>${q.explanation || ''}</div>`
            : `<div style="font-weight:600;margin-bottom:4px;">❌ 回答错误</div><div>正确答案是：${String.fromCharCode(65 + q.correctIndex)}. ${q.options[q.correctIndex]}</div><div style="margin-top:4px;opacity:0.8;">${q.explanation || ''}</div>`;

        // 显示下一题按钮
        actions.style.display = 'flex';
    }

    // 下一题
    function nextQuizQuestion() {
        quizCurrentIndex++;
        if (quizCurrentIndex < quizQuestions.length) {
            showQuizQuestion();
        } else {
            showQuizResult();
        }
    }

    // 显示成绩报告
    function showQuizResult() {
        const container = document.getElementById('tab-book');
        const correctCount = quizAnswers.filter(a => a.isCorrect).length;
        const wrongCount = quizAnswers.filter(a => !a.isCorrect).length;
        const score = Math.round((correctCount / quizAnswers.length) * 100);

        // 错题自动标记为难词
        const wrongWords = quizAnswers.filter(a => !a.isCorrect).map(a => a.word);
        markWrongWordsAsHard(wrongWords);

        let grade = '';
        let gradeColor = '';
        if (score >= 90) { grade = '优秀！🎉'; gradeColor = '#52c41a'; }
        else if (score >= 80) { grade = '良好！👍'; gradeColor = '#1890ff'; }
        else if (score >= 60) { grade = '及格，继续加油！💪'; gradeColor = '#faad14'; }
        else { grade = '需要多复习哦！📚'; gradeColor = '#ff4757'; }

        container.innerHTML = `
            <div class="quiz-result">
                <div class="quiz-score" style="color:${gradeColor};background:linear-gradient(135deg,${gradeColor},${gradeColor}cc);-webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;">${score}</div>
                <div class="quiz-score-label">${grade}</div>

                <div class="quiz-stats-grid">
                    <div class="quiz-stat-card">
                        <div class="quiz-stat-number">${quizAnswers.length}</div>
                        <div class="quiz-stat-label">总题数</div>
                    </div>
                    <div class="quiz-stat-card">
                        <div class="quiz-stat-number" style="color:#52c41a;">${correctCount}</div>
                        <div class="quiz-stat-label">答对</div>
                    </div>
                    <div class="quiz-stat-card">
                        <div class="quiz-stat-number" style="color:#ff4757;">${wrongCount}</div>
                        <div class="quiz-stat-label">答错</div>
                    </div>
                    <div class="quiz-stat-card">
                        <div class="quiz-stat-number">${score}%</div>
                        <div class="quiz-stat-label">正确率</div>
                    </div>
                </div>

                ${wrongWords.length > 0 ? `
                <div class="quiz-wrong-list">
                    <h4 style="text-align:left;margin-bottom:12px;color:#333;">❌ 错题列表（已自动标记为难词，明天优先复习）</h4>
                    ${quizAnswers.filter(a => !a.isCorrect).map(a => {
                        const q = quizQuestions.find(q => q.word === a.word);
                        return `
                        <div class="quiz-wrong-item">
                            <div>
                                <div class="quiz-wrong-word">${a.word}</div>
                                <div class="quiz-wrong-meaning">正确：${q.options[q.correctIndex]}</div>
                            </div>
                            <div style="font-size:12px;color:#ff4757;">你的答案：${String.fromCharCode(65 + a.selected)}</div>
                        </div>`;
                    }).join('')}
                </div>` : ''}

                <div class="quiz-actions" style="margin-top:24px;">
                    <button class="quiz-btn" style="background:#667eea;" onclick="startQuizSetup()">🔄 再测一次</button>
                    <button class="quiz-btn" style="background:#52c41a;" onclick="renderVocabList()">📚 返回单词本</button>
                </div>
            </div>`;

        updateVocabBadges();
    }

    // 错题标记为难词
    function markWrongWordsAsHard(wrongWords) {
        const words = getVocabWords();
        wrongWords.forEach(word => {
            if (words[word]) {
                words[word].difficulty = 'hard';
            }
        });
        saveVocabWords(words);
    }

    // ========== 批量导入 & 每日学习计划 ==========
    let importWordsPerDay = 50;

    // 学习计划存储
