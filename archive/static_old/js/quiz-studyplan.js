    function getStudyPlan() {
        const p = localStorage.getItem('study_plan');
        if (p) return JSON.parse(p);
        return null;
    }
    function saveStudyPlan(plan) {
        localStorage.setItem('study_plan', JSON.stringify(plan));
    }

    // Fisher-Yates 随机打乱算法
    function shuffleArray(array) {
        const arr = [...array];
        for (let i = arr.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [arr[i], arr[j]] = [arr[j], arr[i]];
        }
        return arr;
    }

    // 显示批量导入页面
    function showImportPage() {
        const container = document.getElementById('tab-book');
        container.innerHTML = `
            <div class="import-container">
                <h3 style="font-size:20px;margin-bottom:8px;color:#333;">📥 批量导入单词</h3>
                <p style="color:#666;margin-bottom:24px;font-size:14px;">上传txt文件或直接粘贴单词列表，每行一个单词，自动随机分配到每日学习计划</p>

                <div class="import-drop-zone" id="dropZone" onclick="document.getElementById('fileInput').click()">
                    <div class="import-drop-icon">📄</div>
                    <div class="import-drop-text">点击上传txt文件，或拖拽文件到这里</div>
                    <div class="import-drop-hint">支持 .txt 格式，每行一个单词</div>
                    <input type="file" id="fileInput" accept=".txt" style="display:none;" onchange="handleFileImport(event)">
                </div>

                <div style="text-align:center;margin:16px 0;color:#999;font-size:14px;">—— 或者直接粘贴 ——</div>

                <textarea class="import-textarea" id="pasteArea" placeholder="在这里粘贴单词列表，每行一个单词，例如：&#10;biology&#10;unhappy&#10;impossible&#10;emotional&#10;..."></textarea>

                <div class="import-options">
                    <div class="import-option-group">
                        <div class="import-option-title">📚 每日新词数量</div>
                        <div class="import-count-btns">
                            <button class="import-count-btn ${importWordsPerDay===30?'selected':''}" onclick="selectImportCount(30)">30个/天（轻松）</button>
                            <button class="import-count-btn ${importWordsPerDay===50?'selected':''}" onclick="selectImportCount(50)">50个/天（标准）</button>
                            <button class="import-count-btn ${importWordsPerDay===70?'selected':''}" onclick="selectImportCount(70)">70个/天（紧凑）</button>
                            <button class="import-count-btn ${importWordsPerDay===100?'selected':''}" onclick="selectImportCount(100)">100个/天（冲刺）</button>
                        </div>
                    </div>
                </div>

                <button class="quiz-btn quiz-btn-start" onclick="startImport()" style="max-width:300px;margin:0 auto;">🚀 开始导入并生成学习计划</button>

                <div class="import-progress" id="importProgress">
                    <div class="import-progress-bar">
                        <div class="import-progress-fill" id="importProgressFill" style="width:0%"></div>
                    </div>
                    <div class="import-progress-text" id="importProgressText">正在导入...</div>
                </div>

                <div class="import-result" id="importResult"></div>

                <div style="margin-top:20px;">
                    <button onclick="renderVocabList()" style="padding:10px 20px;border:1px solid #ddd;border-radius:8px;background:#fff;cursor:pointer;font-size:14px;">← 返回单词本</button>
                </div>
            </div>`;

        // 拖拽支持
        const dropZone = document.getElementById('dropZone');
        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('dragover');
        });
        dropZone.addEventListener('dragleave', () => {
            dropZone.classList.remove('dragover');
        });
        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('dragover');
            const file = e.dataTransfer.files[0];
            if (file && file.name.endsWith('.txt')) {
                readFile(file);
            } else {
                alert('请上传 .txt 格式的文件！');
            }
        });
    }

    function selectImportCount(count) {
        importWordsPerDay = count;
        document.querySelectorAll('.import-count-btn').forEach(btn => {
            btn.classList.toggle('selected', btn.textContent.includes(count + '个'));
        });
    }

    function handleFileImport(event) {
        const file = event.target.files[0];
        if (file) readFile(file);
    }

    function readFile(file) {
        const reader = new FileReader();
        reader.onload = (e) => {
            document.getElementById('pasteArea').value = e.target.result;
        };
        reader.readAsText(file);
    }

    // 开始导入
    async function startImport() {
        const text = document.getElementById('pasteArea').value.trim();
        if (!text) {
            alert('请先上传文件或粘贴单词列表！');
            return;
        }

        // 解析单词
        let words = text.split('\n')
            .map(w => w.trim())
            .filter(w => w.length > 0 && w.length < 50)
            .filter(w => /^[a-zA-Z][a-zA-Z\s'-]*$/.test(w));

        // 去重
        words = [...new Set(words)];

        if (words.length < 4) {
            alert('有效单词太少了，至少需要4个单词！请检查格式（每行一个单词）。');
            return;
        }

        // 随机打乱（不按字母顺序！）
        words = shuffleArray(words);

        const totalDays = Math.ceil(words.length / importWordsPerDay);

        // 显示进度
        document.getElementById('importProgress').classList.add('show');
        document.getElementById('importProgressFill').style.width = '0%';
        document.getElementById('importProgressText').textContent = `正在处理 ${words.length} 个单词...`;

        // 批量添加到单词本
        const vocabWords = getVocabWords();
        const stage = getCurrentStage();
        const today = getTodayStr();
        let added = 0, duplicated = 0;

        for (let i = 0; i < words.length; i++) {
            const word = words[i];
            if (vocabWords[word]) {
                duplicated++;
            } else {
                vocabWords[word] = {
                    word: word,
                    phonetic: '',
                    meaning: '',
                    addedDate: today,
                    reviewCount: 0,
                    nextReviewDate: addDays(today, stage.interval[0]),
                    lastReviewDate: null,
                    difficulty: 'normal',
                    mastered: false,
                    history: [],
                    inPlan: true,
                    planDay: Math.floor(i / importWordsPerDay) + 1,
                };
                added++;
            }

            // 更新进度
            if (i % 10 === 0 || i === words.length - 1) {
                const progress = ((i + 1) / words.length * 100).toFixed(0);
                document.getElementById('importProgressFill').style.width = progress + '%';
                document.getElementById('importProgressText').textContent = `已处理 ${i + 1} / ${words.length} 个单词`;
                await new Promise(r => setTimeout(r, 10));
            }
        }

        saveVocabWords(vocabWords);

        // 保存学习计划
        const plan = {
            totalWords: words.length,
            wordsPerDay: importWordsPerDay,
            totalDays: totalDays,
            startDate: today,
            dailyWords: [],
            reviewLimit: 100,
        };
        for (let i = 0; i < totalDays; i++) {
            plan.dailyWords.push(words.slice(i * importWordsPerDay, (i + 1) * importWordsPerDay));
        }
        saveStudyPlan(plan);
        updateStreak();

        // 显示结果
        const resultDiv = document.getElementById('importResult');
        resultDiv.classList.add('show');
        resultDiv.innerHTML = `
            <h4>✅ 导入完成！</h4>
            <div class="import-result-item"><span>📊 总单词数</span><strong>${words.length}</strong></div>
            <div class="import-result-item"><span>✅ 成功导入</span><strong>${added}</strong></div>
            <div class="import-result-item"><span>⚠️ 重复跳过</span><strong>${duplicated}</strong></div>
            <div class="import-result-item"><span>📅 每日新词</span><strong>${importWordsPerDay} 个</strong></div>
            <div class="import-result-item"><span>📆 总学习天数</span><strong>${totalDays} 天</strong></div>
            <div class="import-result-item"><span>🎲 分配方式</span><strong>随机打乱（不按字母顺序）</strong></div>
            <div style="margin-top:16px;text-align:center;">
                <button onclick="switchVocabTab('daily')" style="padding:10px 24px;border:none;border-radius:8px;background:linear-gradient(135deg,#667eea,#764ba2);color:#fff;cursor:pointer;font-size:14px;font-weight:600;">📅 查看今日学习计划 →</button>
            </div>`;

        updateVocabBadges();
    }

    // 计算今日是第几天
    function getCurrentDay() {
        const plan = getStudyPlan();
        if (!plan) return 1;
        const days = daysBetween(plan.startDate, getTodayStr()) + 1;
        return Math.min(days, plan.totalDays);
    }

    // 获取今日新词
    function getTodayNewWords() {
        const plan = getStudyPlan();
        if (!plan) return [];
        const day = getCurrentDay();
        if (day > plan.totalDays) return [];
        const words = plan.dailyWords[day - 1] || [];
        const vocabWords = getVocabWords();
        // 排除已掌握的
        return words.filter(w => !vocabWords[w]?.mastered);
    }

    // 获取今日复习词（随机打乱）
    function getTodayReviewWordsForPlan() {
        const words = getVocabWords();
        const today = getTodayStr();
        const plan = getStudyPlan();
        const limit = plan?.reviewLimit || 100;

        let reviewList = [];
        for (const word in words) {
            const w = words[word];
            if (w.mastered) continue;
            if (w.nextReviewDate && w.nextReviewDate <= today) {
                // 计算复习优先级分数（和getTodayReviewWords一致）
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

        return reviewList.slice(0, limit);
    }

    // 渲染每日学习计划页面
    function renderDailyPlan() {
        const container = document.getElementById('dailyPlanContent');
        const plan = getStudyPlan();

        if (!plan) {
            container.innerHTML = `
                <div class="plan-empty">
                    <div class="plan-empty-icon">📚</div>
                    <div class="plan-empty-text">还没有学习计划<br>先批量导入单词，自动生成每日学习计划</div>
                    <button onclick="switchVocabTab('book');setTimeout(showImportPage,100);" class="daily-btn daily-btn-primary" style="max-width:250px;">📥 批量导入单词</button>
                </div>`;
            return;
        }

        const day = getCurrentDay();
        const newWords = getTodayNewWords();
        const reviewWords = getTodayReviewWordsForPlan();
        const vocabWords = getVocabWords();
        const totalLearned = Object.values(vocabWords).filter(w => !w.inPlan || w.addedDate <= getTodayStr()).length;
        const masteredCount = Object.values(vocabWords).filter(w => w.mastered).length;
        const progress = ((day - 1) / plan.totalDays * 100).toFixed(1);

        container.innerHTML = `
            <div class="daily-plan-header">
                <div class="daily-plan-title">📅 今日学习任务</div>
                <div class="daily-plan-subtitle">第 ${day} 天 / 共 ${plan.totalDays} 天 | 总进度 ${progress}%</div>
                <div class="daily-plan-stats">
                    <div class="daily-plan-stat">
                        <div class="daily-plan-stat-num">${newWords.length}</div>
                        <div class="daily-plan-stat-label">今日新词</div>
                    </div>
                    <div class="daily-plan-stat">
                        <div class="daily-plan-stat-num">${reviewWords.length}</div>
                        <div class="daily-plan-stat-label">今日复习</div>
                    </div>
                    <div class="daily-plan-stat">
                        <div class="daily-plan-stat-num">${plan.totalWords}</div>
                        <div class="daily-plan-stat-label">总单词数</div>
                    </div>
                    <div class="daily-plan-stat">
                        <div class="daily-plan-stat-num">${masteredCount}</div>
                        <div class="daily-plan-stat-label">已掌握</div>
                    </div>
                </div>
            </div>

            <div class="daily-section">
                <div class="daily-section-header">
                    <div class="daily-section-title">📚 今日新词（点击单词查看图谱）</div>
                    <div class="daily-section-count">${newWords.length} 个</div>
                </div>
                ${newWords.length > 0 ? `
                <div class="word-grid">
                    ${newWords.map(w => {
                        const vw = vocabWords[w];
                        const cls = vw?.mastered ? 'mastered' : (vw?.difficulty === 'hard' ? 'hard' : '');
                        return `<div class="word-chip ${cls}" onclick="jumpToWord('${w}')">${w}</div>`;
                    }).join('')}
                </div>` : '<div style="text-align:center;color:#999;padding:20px;">今日新词已全部学完！🎉</div>'}
            </div>

            <div class="daily-section">
                <div class="daily-section-header">
                    <div class="daily-section-title">🔄 今日复习（点击单词查看图谱）</div>
                    <div class="daily-section-count">${reviewWords.length} 个</div>
                </div>
                ${reviewWords.length > 0 ? `
                <div class="word-grid">
                    ${reviewWords.map(w => {
                        const cls = w.mastered ? 'mastered' : (w.difficulty === 'hard' ? 'hard' : '');
                        return `<div class="word-chip ${cls}" onclick="jumpToWord('${w.word}')">${w.word}</div>`;
                    }).join('')}
                </div>` : '<div style="text-align:center;color:#999;padding:20px;">今天没有需要复习的单词 😊</div>'}
            </div>

            <div class="daily-actions">
                <button class="daily-btn daily-btn-primary" onclick="switchVocabTab('review')">🎯 进入复习模式</button>
                <button class="daily-btn" style="background:linear-gradient(135deg,#11998e 0%,#38ef7d 100%);" onclick="showStudyAdvice()">🎯 AI学习建议</button>
                <button class="daily-btn daily-btn-outline" onclick="showImportPage()">📥 追加导入单词</button>
            </div>

            <div style="margin-top:16px;text-align:center;">
                <button onclick="if(confirm('确定要清除学习计划吗？这不会删除单词本里的单词。')){localStorage.removeItem('study_plan');renderDailyPlan();}" style="padding:8px 16px;border:none;background:none;color:#999;cursor:pointer;font-size:12px;text-decoration:underline;">清除学习计划（保留单词）</button>
            </div>`;
    }

    // ========== AI错词分析 ==========
    function showWrongAnalysis() {
        const container = document.getElementById('tab-book');
        const vocabWords = getVocabWords();
        const hardWords = Object.values(vocabWords).filter(w => w.difficulty === 'hard');
        const learningWords = Object.values(vocabWords).filter(w => !w.mastered && w.reviewCount > 0);
        const totalWords = Object.keys(vocabWords).length;

        if (hardWords.length === 0 && learningWords.length === 0) {
            container.innerHTML = `
                <div class="analysis-empty">
                    <div class="analysis-empty-icon">🎉</div>
                    <div class="analysis-empty-text">太棒了！你还没有难词<br>继续学习，积累一些难词后再来分析吧！</div>
                    <button onclick="renderVocabList()" class="analysis-btn analysis-btn-outline" style="max-width:200px;margin:0 auto;">← 返回单词本</button>
                </div>`;
            return;
        }

        // 收集错词数据（最多取30个难词 + 20个学习中的词）
        const sampleWords = [...hardWords.slice(0, 30), ...learningWords.slice(0, 20)];
        const sampleText = sampleWords.map(w => w.word).join(', ');

        container.innerHTML = `
            <div class="analysis-container">
                <div class="analysis-header">
                    <div class="analysis-title">🔍 AI错词分析</div>
                    <div class="analysis-subtitle">分析你总是记错的单词，找出规律，给出针对性建议</div>
                    <div class="analysis-stats">
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${totalWords}</div>
                            <div class="analysis-stat-label">总单词</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${hardWords.length}</div>
                            <div class="analysis-stat-label">难词</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${learningWords.length}</div>
                            <div class="analysis-stat-label">学习中</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${(hardWords.length / Math.max(totalWords,1) * 100).toFixed(0)}%</div>
                            <div class="analysis-stat-label">难词占比</div>
                        </div>
                    </div>
                </div>

                <div class="analysis-section">
                    <div class="analysis-section-title">📌 你的难词列表（点击可查看图谱）</div>
                    <div class="hard-words-grid">
                        ${hardWords.slice(0, 50).map(w => `<div class="hard-word-chip" onclick="jumpToWord('${w.word}')">${w.word}</div>`).join('')}
                    </div>
                    ${hardWords.length > 50 ? `<div style="text-align:center;color:#999;font-size:13px;margin-top:10px;">还有 ${hardWords.length - 50} 个难词...</div>` : ''}
                </div>

                <div id="analysisResult">
                    <div class="analysis-loading">
                        <div class="analysis-loading-icon">🧠</div>
                        <div style="font-size:15px;">AI正在分析你的错词规律...</div>
                        <div style="font-size:13px;color:#bbb;margin-top:8px;">分析中：${sampleWords.length} 个单词</div>
                    </div>
                </div>

                <div class="analysis-actions">
                    <button onclick="renderVocabList()" class="analysis-btn analysis-btn-outline">← 返回单词本</button>
                    <button onclick="showWrongAnalysis()" class="analysis-btn analysis-btn-primary">🔄 重新分析</button>
                </div>
            </div>`;

        // 调用AI分析
        analyzeWrongWords(sampleText, hardWords.length, learningWords.length, totalWords);
    }

    async function analyzeWrongWords(wordsText, hardCount, learningCount, totalCount) {
        try {
            const prompt = `我是一个英语学习者，以下是我总是记错、记不牢的单词列表：

${wordsText}

我的学习数据：
- 总单词数：${totalCount}
- 难词数量：${hardCount}
- 学习中（尚未掌握）数量：${learningCount}

请你帮我分析这些错词，找出我记忆薄弱的规律，并给出针对性的建议。请按以下结构回答：

## 一、错词规律分析
分析这些单词有什么共同特点？比如：
1. 是不是某个词根/词缀的词总是记错？
2. 是不是拼写相似的词容易混淆？
3. 是不是语义相近的词分不清？
4. 是不是某个长度范围的词记不住？
5. 是不是多音节词容易忘？

## 二、薄弱环节总结
用3-5条总结我最薄弱的地方，每条要具体。

## 三、针对性记忆建议
针对我薄弱的地方，给出5-8条具体的、可操作的记忆建议。每条建议要说明怎么做，不要泛泛而谈。

## 四、推荐强化练习
推荐3-5个针对我薄弱环节的强化练习方法，说明怎么练。

请用中文回答，语言通俗易懂，不要太学术化。`;

            const response = await fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: prompt }),
            });

            if (!response.ok) throw new Error('AI调用失败');
            const data = await response.json();
            const answer = data.answer || data.response || '分析失败，请稍后重试';

            // 简单的Markdown转HTML
            const html = markdownToHtml(answer);

            document.getElementById('analysisResult').innerHTML = `
                <div class="analysis-section">
                    <div class="analysis-section-title">💡 AI分析结果</div>
                    <div class="analysis-section-content">${html}</div>
                </div>`;
        } catch (err) {
            console.error('错词分析失败:', err);
            document.getElementById('analysisResult').innerHTML = `
                <div class="analysis-section" style="background:#fff1f0;border-color:#ffa39e;">
                    <div class="analysis-section-title" style="color:#ff4757;">⚠️ 分析失败</div>
                    <div class="analysis-section-content" style="color:#666;">
                        <p>AI分析失败，可能原因：</p>
                        <ul>
                            <li>AI功能未启用（启动时需要加 --api-key 参数）</li>
                            <li>网络连接问题</li>
                            <li>API密钥无效或额度用完</li>
                        </ul>
                        <p style="margin-top:12px;">你可以手动查看上面的难词列表，点击单词查看图谱进行复习。</p>
                    </div>
                </div>`;
        }
    }

    // 简单的Markdown转HTML
