/**
 * speech-module.js（V11.7 模块化拆分）
 *
 * 由 app.js 拆分而来。工厂函数接收 ctx（共享上下文），
 * 返回暴露给模板的方法。所有模块在 setup() 末尾统一创建。
 */
window.createSpeechModule = function(ctx) {
    var aiInput = ctx.aiInput;
    var isAIRecording = ctx.isAIRecording;
    var isSearchRecording = ctx.isSearchRecording;
    var searchWord = ctx.searchWord;

        var initSpeechRecognition = function() {
            if (ctx.speechRecognition) return ctx.speechRecognition;
            var SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
            if (!SpeechRecognition) {
                console.warn('浏览器不支持语音识别');
                return null;
            }
            ctx.speechRecognition = new SpeechRecognition();
            ctx.speechRecognition.lang = 'zh-CN';
            ctx.speechRecognition.continuous = false;
            ctx.speechRecognition.interimResults = false;
            return ctx.speechRecognition;
        };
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
                ctx.handleSearch();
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

    return {
        initSpeechRecognition: initSpeechRecognition,
        toggleSearchVoice: toggleSearchVoice,
        toggleAIVoice: toggleAIVoice,
    };
};
