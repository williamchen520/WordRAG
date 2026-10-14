    function markdownToHtml(text) {
        if (!text) return '';
        let html = text
            .replace(/^### (.*$)/gm, '<h4 style="font-size:15px;font-weight:600;color:#333;margin:16px 0 8px;">$1</h4>')
            .replace(/^## (.*$)/gm, '<h3 style="font-size:16px;font-weight:700;color:#222;margin:20px 0 10px;">$1</h3>')
            .replace(/^# (.*$)/gm, '<h2 style="font-size:18px;font-weight:700;color:#111;margin:20px 0 12px;">$1</h2>')
            .replace(/\*\*(.*?)\*\*/g, '<strong style="color:#333;">$1</strong>')
            .replace(/\*(.*?)\*/g, '<em>$1</em>')
            .replace(/`(.*?)`/g, '<code style="background:#f5f5f5;padding:2px 6px;border-radius:4px;font-size:13px;">$1</code>')
            .replace(/^- (.*$)/gm, '<li style="margin:4px 0;">$1</li>')
            .replace(/^(\d+)\. (.*$)/gm, '<li style="margin:4px 0;">$2</li>')
            .replace(/\n\n/g, '</p><p style="margin:8px 0;">')
            .replace(/\n/g, '<br>');

        // 处理列表
        html = html.replace(/(<li[^>]*>.*?<\/li>)+/g, function(match) {
            return '<ul style="padding-left:20px;margin:8px 0;">' + match + '</ul>';
        });

        return '<p style="margin:8px 0;">' + html + '</p>';
    }

    // ========== AI学习建议 ==========
    function showStudyAdvice() {
        const container = document.getElementById('dailyPlanContent');
        const vocabWords = getVocabWords();
        const plan = getStudyPlan();
        const stats = getStatistics();

        const totalWords = Object.keys(vocabWords).length;
        const masteredWords = Object.values(vocabWords).filter(w => w.mastered).length;
        const hardWords = Object.values(vocabWords).filter(w => w.difficulty === 'hard').length;
        const learningWords = totalWords - masteredWords;
        const currentDay = plan ? getCurrentDay() : 0;
        const totalDays = plan ? plan.totalDays : 0;
        const wordsPerDay = plan ? plan.wordsPerDay : 0;

        if (totalWords === 0) {
            container.innerHTML = `
                <div class="plan-empty">
                    <div class="plan-empty-icon">📚</div>
                    <div class="plan-empty-text">单词本还是空的<br>先添加单词或批量导入，再来获取学习建议</div>
                    <button onclick="switchVocabTab('book');setTimeout(showImportPage,100);" class="daily-btn daily-btn-primary" style="max-width:250px;">📥 批量导入单词</button>
                </div>`;
            return;
        }

        container.innerHTML = `
            <div class="analysis-container">
                <div class="advice-header">
                    <div class="analysis-title">🎯 AI个性化学习建议</div>
                    <div class="analysis-subtitle">根据你的学习数据，AI给出个性化的学习计划和建议</div>
                    <div class="analysis-stats">
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${totalWords}</div>
                            <div class="analysis-stat-label">总单词</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${masteredWords}</div>
                            <div class="analysis-stat-label">已掌握</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${hardWords}</div>
                            <div class="analysis-stat-label">难词</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${plan ? currentDay + '/' + totalDays : '-'}</div>
                            <div class="analysis-stat-label">学习进度</div>
                        </div>
                    </div>
                </div>

                <div id="adviceResult">
                    <div class="analysis-loading">
                        <div class="analysis-loading-icon">📊</div>
                        <div style="font-size:15px;">AI正在分析你的学习情况...</div>
                        <div style="font-size:13px;color:#bbb;margin-top:8px;">正在生成个性化建议</div>
                    </div>
                </div>

                <div class="analysis-actions">
                    <button onclick="renderDailyPlan()" class="analysis-btn analysis-btn-outline">← 返回今日学习</button>
                    <button onclick="showStudyAdvice()" class="analysis-btn analysis-btn-primary" style="background:linear-gradient(135deg,#11998e,#38ef7d);">🔄 重新获取建议</button>
                </div>
            </div>`;

        // 调用AI生成建议
        generateStudyAdvice(totalWords, masteredWords, hardWords, learningWords, currentDay, totalDays, wordsPerDay, stats);
    }

    async function generateStudyAdvice(totalWords, masteredWords, hardWords, learningWords, currentDay, totalDays, wordsPerDay, stats) {
        try {
            const masteryRate = totalWords > 0 ? (masteredWords / totalWords * 100).toFixed(1) : 0;
            const hardRate = totalWords > 0 ? (hardWords / totalWords * 100).toFixed(1) : 0;
            const progress = totalDays > 0 ? (currentDay / totalDays * 100).toFixed(1) : 0;

            const prompt = `我是一个用英语词汇学习系统的学习者，以下是我的学习数据：

【基本数据】
- 单词本总单词数：${totalWords}
- 已掌握单词数：${masteredWords}（掌握率 ${masteryRate}%）
- 难词数量：${hardWords}（难词占比 ${hardRate}%）
- 学习中（尚未掌握）：${learningWords}

【学习计划数据】
${wordsPerDay > 0 ? `
- 每日新词量：${wordsPerDay}个/天
- 当前学习进度：第 ${currentDay} 天 / 共 ${totalDays} 天（完成 ${progress}%）
` : '- 尚未设置批量学习计划'}

【连续学习】
- 连续学习天数：${stats?.streak || 0} 天
- 总复习次数：${stats?.totalReviews || 0} 次

请根据我的学习数据，给出个性化的学习建议。请按以下结构回答：

## 一、学习现状评估
用3-5句话客观评估我当前的学习状态，包括：
1. 学习进度是否合理？
2. 掌握率处于什么水平？
3. 难词占比是否偏高？
4. 学习节奏是否需要调整？

## 二、存在的问题
指出我当前学习中可能存在的2-4个问题，每个问题要具体说明。

## 三、个性化学习建议
给出5-8条具体的、可操作的学习建议，包括：
1. 每日新词量是否需要调整？（加快/放慢/保持）
2. 复习策略是否需要优化？
3. 难词应该怎么处理？
4. 学习时间怎么分配更合理？
5. 有没有什么学习技巧推荐？

## 四、下一阶段目标
给我制定接下来1-2周的具体学习目标，包括：
1. 应该学多少新词？
2. 应该复习多少旧词？
3. 难词突破目标？
4. 掌握率目标？

请用中文回答，语言通俗易懂，建议要具体可操作，不要泛泛而谈。`;

            const response = await fetch('/api/ask', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ question: prompt }),
            });

            if (!response.ok) throw new Error('AI调用失败');
            const data = await response.json();
            const answer = data.answer || data.response || '生成失败，请稍后重试';

            const html = markdownToHtml(answer);

            document.getElementById('adviceResult').innerHTML = `
                <div class="advice-card">
                    <div class="advice-card-content">${html}</div>
                </div>`;
        } catch (err) {
            console.error('学习建议生成失败:', err);
            document.getElementById('adviceResult').innerHTML = `
                <div class="analysis-section" style="background:#fff1f0;border-color:#ffa39e;">
                    <div class="analysis-section-title" style="color:#ff4757;">⚠️ 生成失败</div>
                    <div class="analysis-section-content" style="color:#666;">
                        <p>AI学习建议生成失败，可能原因：</p>
                        <ul>
                            <li>AI功能未启用（启动时需要加 --api-key 参数）</li>
                            <li>网络连接问题</li>
                            <li>API密钥无效或额度用完</li>
                        </ul>
                        <p style="margin-top:12px;">你可以根据上面的学习数据自行调整学习计划。</p>
                    </div>
                </div>`;
        }
    }

    // 点击单词跳转到搜索
    function jumpToWord(word) {
        closeVocabModal();
        const searchInput = document.getElementById('searchInput');
        if (searchInput) {
            searchInput.value = word;
            searchWord();
        }
    }

    // 重写switchVocabTab，支持daily标签
    const originalSwitchVocabTab = switchVocabTab;
    // 渲染学习报告
    function renderReport() {
        const container = document.getElementById('reportContent');
        const words = getVocabWords();
        const wordList = Object.values(words);
        const today = getTodayStr();
        const stats = getStatistics();

        if (wordList.length === 0) {
            container.innerHTML = `
                <div class="analysis-empty">
                    <div class="analysis-empty-icon">📊</div>
                    <div class="analysis-empty-text">还没有学习数据<br>先添加单词开始学习吧！</div>
                </div>`;
            return;
        }

        // 计算各项指标
        const totalWords = wordList.length;
        const masteredWords = wordList.filter(w => w.mastered).length;
        const hardWords = wordList.filter(w => w.difficulty === 'hard').length;
        const learningWords = totalWords - masteredWords;
        const masteryRate = totalWords > 0 ? (masteredWords / totalWords * 100).toFixed(1) : 0;

        // 遗忘分析
        const overdueWords = wordList.filter(w => !w.mastered && w.nextReviewDate && w.nextReviewDate < today).length;
        const todayReviewWords = wordList.filter(w => !w.mastered && w.nextReviewDate && w.nextReviewDate <= today).length;
        const strengthHigh = wordList.filter(w => calcMemoryStrength(w) >= 70).length;
        const strengthMid = wordList.filter(w => calcMemoryStrength(w) >= 40 && calcMemoryStrength(w) < 70).length;
        const strengthLow = wordList.filter(w => calcMemoryStrength(w) < 40).length;

        // 复习统计
        const totalReviews = wordList.reduce((sum, w) => sum + (w.reviewCount || 0), 0);
        const avgReviews = totalWords > 0 ? (totalReviews / totalWords).toFixed(1) : 0;
        const mostReviewed = [...wordList].sort((a, b) => (b.reviewCount || 0) - (a.reviewCount || 0)).slice(0, 5);

        // 难词TOP10
        const hardTop10 = wordList.filter(w => w.difficulty === 'hard')
            .sort((a, b) => (b.reviewCount || 0) - (a.reviewCount || 0))
            .slice(0, 10);

        // 最近7天学习趋势（简化版，基于添加日期和复习历史）
        const last7Days = [];
        for (let i = 6; i >= 0; i--) {
            const date = addDays(today, -i);
            const added = wordList.filter(w => w.addedDate === date).length;
            const reviewed = wordList.filter(w => w.history && w.history.some(h => h.date === date)).length;
            last7Days.push({ date: date.slice(5), added, reviewed });
        }
        const maxTrend = Math.max(...last7Days.map(d => Math.max(d.added, d.reviewed)), 1);

        container.innerHTML = `
            <div class="analysis-container">
                <!-- 报告头部 -->
                <div class="analysis-header" style="background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);">
                    <div class="analysis-title">📈 学习报告</div>
                    <div class="analysis-subtitle">报告生成时间：${today} | 累计学习 ${stats.totalReviews || 0} 次</div>
                    <div class="analysis-stats">
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${totalWords}</div>
                            <div class="analysis-stat-label">总单词</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${masteredWords}</div>
                            <div class="analysis-stat-label">已掌握</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${masteryRate}%</div>
                            <div class="analysis-stat-label">掌握率</div>
                        </div>
                        <div class="analysis-stat">
                            <div class="analysis-stat-num">${stats.streak || 0}</div>
                            <div class="analysis-stat-label">连续天数</div>
                        </div>
                    </div>
                </div>

                <!-- 遗忘分析 -->
                <div class="analysis-section">
                    <div class="analysis-section-title">⏰ 遗忘分析</div>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-bottom:16px;">
                        <div style="background:#fff1f0;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#ff4757;">${overdueWords}</div>
                            <div style="font-size:12px;color:#666;">超期未复习</div>
                        </div>
                        <div style="background:#fff7e6;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#fa8c16;">${todayReviewWords}</div>
                            <div style="font-size:12px;color:#666;">今日待复习</div>
                        </div>
                        <div style="background:#fff1f0;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#ff4757;">${hardWords}</div>
                            <div style="font-size:12px;color:#666;">难词数量</div>
                        </div>
                    </div>
                    <div style="font-size:14px;color:#555;margin-bottom:10px;">💪 记忆强度分布：</div>
                    <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;">
                        <div style="width:80px;font-size:13px;color:#52c41a;">高(≥70)</div>
                        <div style="flex:1;height:20px;background:#f0f0f0;border-radius:10px;overflow:hidden;">
                            <div style="height:100%;width:${totalWords>0?(strengthHigh/totalWords*100):0}%;background:#52c41a;"></div>
                        </div>
                        <div style="width:50px;text-align:right;font-size:13px;">${strengthHigh}个</div>
                    </div>
                    <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;">
                        <div style="width:80px;font-size:13px;color:#faad14;">中(40-69)</div>
                        <div style="flex:1;height:20px;background:#f0f0f0;border-radius:10px;overflow:hidden;">
                            <div style="height:100%;width:${totalWords>0?(strengthMid/totalWords*100):0}%;background:#faad14;"></div>
                        </div>
                        <div style="width:50px;text-align:right;font-size:13px;">${strengthMid}个</div>
                    </div>
                    <div style="display:flex;gap:8px;align-items:center;">
                        <div style="width:80px;font-size:13px;color:#ff4757;">低(<40)</div>
                        <div style="flex:1;height:20px;background:#f0f0f0;border-radius:10px;overflow:hidden;">
                            <div style="height:100%;width:${totalWords>0?(strengthLow/totalWords*100):0}%;background:#ff4757;"></div>
                        </div>
                        <div style="width:50px;text-align:right;font-size:13px;">${strengthLow}个</div>
                    </div>
                </div>

                <!-- 复习统计 -->
                <div class="analysis-section">
                    <div class="analysis-section-title">📊 复习统计</div>
                    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-bottom:16px;">
                        <div style="background:#f0f5ff;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#1890ff;">${totalReviews}</div>
                            <div style="font-size:12px;color:#666;">总复习次数</div>
                        </div>
                        <div style="background:#f0f5ff;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#1890ff;">${avgReviews}</div>
                            <div style="font-size:12px;color:#666;">平均每词复习</div>
                        </div>
                        <div style="background:#f0f5ff;border-radius:10px;padding:14px;text-align:center;">
                            <div style="font-size:24px;font-weight:700;color:#1890ff;">${learningWords}</div>
                            <div style="font-size:12px;color:#666;">学习中</div>
                        </div>
                    </div>
                    <div style="font-size:14px;color:#555;margin-bottom:10px;">🔥 复习最多的单词 TOP5：</div>
                    <div style="display:flex;flex-direction:column;gap:6px;">
                        ${mostReviewed.map((w, i) => `
                            <div style="display:flex;align-items:center;gap:10px;padding:8px 12px;background:#f9f9f9;border-radius:8px;">
                                <span style="font-weight:700;color:#667eea;width:20px;">${i+1}</span>
                                <span style="flex:1;font-weight:500;">${w.word}</span>
                                <span style="font-size:13px;color:#999;">复习 ${w.reviewCount} 次</span>
                                <span style="font-size:13px;color:${calcForgetPrediction(w).color};">${calcForgetPrediction(w).text}</span>
                            </div>
                        `).join('')}
                    </div>
                </div>

                <!-- 难词TOP10 -->
                ${hardTop10.length > 0 ? `
                <div class="analysis-section">
                    <div class="analysis-section-title">🔴 难词 TOP10（重点突破）</div>
                    <div class="hard-words-grid">
                        ${hardTop10.map(w => `<div class="hard-word-chip" onclick="jumpToWord('${w.word}')">${w.word}</div>`).join('')}
                    </div>
                    <div style="margin-top:12px;font-size:13px;color:#999;">点击单词可跳转到图谱进行复习</div>
                </div>
                ` : ''}

                <!-- 最近7天学习趋势 -->
                <div class="analysis-section">
                    <div class="analysis-section-title">📈 最近7天学习趋势</div>
                    <div style="display:flex;gap:8px;align-items:flex-end;height:120px;padding:10px 0;">
                        ${last7Days.map(d => `
                            <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:4px;">
                                <div style="display:flex;flex-direction:column-reverse;gap:2px;height:80px;justify-content:flex-start;">
                                    <div style="width:100%;background:#52c41a;border-radius:3px 3px 0 0;height:${(d.added/maxTrend)*70}px;min-height:${d.added>0?4:0}px;" title="新学${d.added}个"></div>
                                    <div style="width:100%;background:#1890ff;border-radius:3px 3px 0 0;height:${(d.reviewed/maxTrend)*70}px;min-height:${d.reviewed>0?4:0}px;" title="复习${d.reviewed}次"></div>
                                </div>
                                <div style="font-size:11px;color:#999;">${d.date}</div>
                            </div>
                        `).join('')}
                    </div>
                    <div style="display:flex;gap:20px;justify-content:center;font-size:12px;color:#666;margin-top:8px;">
                        <span><span style="display:inline-block;width:12px;height:12px;background:#52c41a;border-radius:2px;vertical-align:middle;margin-right:4px;"></span>新学单词</span>
                        <span><span style="display:inline-block;width:12px;height:12px;background:#1890ff;border-radius:2px;vertical-align:middle;margin-right:4px;"></span>复习次数</span>
                    </div>
                </div>

                <!-- 学习建议 -->
                <div class="analysis-section" style="background:#f6ffed;border-color:#b7eb8f;">
                    <div class="analysis-section-title" style="color:#389e0d;">💡 学习建议</div>
                    <div class="analysis-section-content">
                        ${overdueWords > 0 ? `<p>⚠️ 你有 <strong>${overdueWords}</strong> 个单词已经超期未复习，建议今天优先复习这些单词，防止遗忘。</p>` : ''}
                        ${hardWords > 0 ? `<p>🔴 你有 <strong>${hardWords}</strong> 个难词，建议每天花10分钟专门突破难词，可以用AI记忆提示辅助记忆。</p>` : ''}
                        ${strengthLow > 0 ? `<p>📉 有 <strong>${strengthLow}</strong> 个单词记忆强度较低（<40分），这些单词快忘了，建议尽快复习。</p>` : ''}
                        ${masteryRate < 30 ? `<p>📊 当前掌握率 ${masteryRate}%，还比较低，建议增加每天的复习量，先把已学的词巩固好再学新词。</p>` : ''}
                        ${masteryRate >= 70 ? `<p>🎉 当前掌握率 ${masteryRate}%，表现很好！可以适当增加每天的新词量，加快学习进度。</p>` : ''}
                        ${(stats.streak || 0) >= 7 ? `<p>🔥 你已经连续学习 ${stats.streak} 天了，非常棒！继续保持，坚持就是胜利！</p>` : `<p>📅 建议每天固定时间学习，保持连续学习天数，养成习惯效果更好。</p>`}
                    </div>
                </div>
            </div>`;
    }

    switchVocabTab = function(tab) {
        document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
        document.querySelector(`.modal-tab[data-tab="${tab}"]`).classList.add('active');
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        document.getElementById(`tab-${tab}`).classList.add('active');

        const titles = { book: '📚 单词本', daily: '📅 今日学习', review: '🔄 复习模式', stats: '📊 学习统计', report: '📈 学习报告' };
        document.getElementById('vocabModalTitle').textContent = titles[tab] || '📚 单词本';

        if (tab === 'book') renderVocabList();
        if (tab === 'daily') renderDailyPlan();
        if (tab === 'review') renderReviewMode();
        if (tab === 'stats') renderStats();
        if (tab === 'report') renderReport();
    };

    // 页面加载时检查 AI 状态
    checkAIStatus();

    // 初始化单词本系统
    initVocabularySystem();

