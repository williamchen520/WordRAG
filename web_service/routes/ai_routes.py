#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 类接口：/api/ask、/api/analyze_morphology、/api/ai/*（P3 从 web_api.py 拆出）。

⚠️ 文件名叫 `ai_routes.py` 而不是 `ai.py`：`web_service/ai/` 是个包（`ai.config` / `ai.providers`），`routes/ai.py` 会让 `import ai` 出现两个候选 ——加进 `sys.path` 的顺序一变就解析错。这不是假想：codegraph 的模块索引当场把`ai_helper → ai` 的边指到了 `routes/ai.py`，ARCH-001 直接判红。

五个 handler 的共同点：都要问"AI 现在能不能用、用的哪个模型"，而那个答案只有一份，
在 `ai_status._ai_status_payload()` 里（V11.78 起 `/api/ai/status` 与 `/api/ai/config`
共用同一个状态体 —— 前端只认这一种形状）。

`/api/ai/config` POST 还有一条硬约束：**只接受本机请求**（`_is_loopback_addr`）。
服务默认只听 127.0.0.1，但用户可以 `--host 0.0.0.0`，那时局域网里任何人都能改
你的 base_url —— 那等于拿走你所有提问内容。这条判据跟着 handler 一起搬。

切到无 AI 模式时它要顺手把预热状态置成 off（`_WARMUP` / `_WARMUP_LOCK`），
所以这里 import `warmup` —— 状态机只有那一份，不在这里另存一个。
"""

from flask import Blueprint, jsonify, request

import ai as ai_layer
from ai import config as ai_config
import app_state
import sysenv  # noqa: F401  （状态体里的阈值判据在 ai_status，这里只是同层依赖）
from ai_status import _ai_status_payload, _is_loopback_addr
from flask_app import app
from warmup import _WARMUP, _WARMUP_LOCK

state = app_state.state

bp = Blueprint('ai', __name__)


@bp.route('/api/ask', methods=['POST'])
def api_ask():
    """AI 智能问答（V11.78：无 AI 时**仍然返回库内数据**）

    V11.78 之前这里是 `if AI_HELPER is None: 400` —— 于是「没接 AI」等于
    「连数据库都不给查」。现在两种「没有 AI」要分开：

        `AI_HELPER is None`  -> ai_helper 导入失败（代码/依赖坏了）→ 400
        `ai.enabled == False` -> 模式 off 或后端全挂（**正常状态**）→ 200 + 库内数据

    后者返回 `answer: None` + `answer_available: false` + `ai` 块，
    而 `citations` / `morphology` / `keywords` 一个不少。
    """
    if state.ai_helper is None:
        return jsonify({
            'error': 'AI 模块导入失败（ai_helper 不可用），这不是「无 AI 模式」。'
                     '请看启动日志里的 ImportError。'
        }), 400

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': '请求体必须是 JSON 对象'}), 400

        question = data.get('question', '')
        if not isinstance(question, str):
            return jsonify({'error': 'question 必须是字符串'}), 400
        question = question.strip()
        if not question:
            return jsonify({'error': '问题不能为空'}), 400

        # 调用 AI 助手回答问题（无 AI 时它自己降级成「只给库内数据」）
        result = state.ai_helper.ask(question)

        return jsonify(result)

    except Exception as e:
        return jsonify({'error': f'AI 问答失败: {str(e)}'}), 500


@bp.route('/api/analyze_morphology', methods=['POST'])
def api_analyze_morphology():
    """基于分类槽的构词法分析（V11.78：无 AI 时给槽位与同槽词，不给 AI 分析）"""
    if state.ai_helper is None:
        return jsonify({
            'error': 'AI 模块导入失败（ai_helper 不可用），这不是「无 AI 模式」。'
                     '请看启动日志里的 ImportError。'
        }), 400

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': '请求体必须是 JSON 对象'}), 400

        word = data.get('word', '')
        if not isinstance(word, str):
            return jsonify({'error': 'word 必须是字符串'}), 400
        word = word.strip()
        if not word:
            return jsonify({'error': '单词不能为空'}), 400

        # 调用构词法分析
        result = state.ai_helper.analyze_morphology(word)

        return jsonify(result)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'构词法分析失败: {str(e)}'}), 500


@bp.route('/api/etymology/story', methods=['POST'])
def api_etymology_story():
    """AI 词源叙事（V11.125，三档⑦）。

    与 `api_analyze_morphology` 同构：无 AI 时不编故事，但把结构化词源链
    （`chain` 内容行 + `etymology_detail` 原始数据）原样下发，前端据此渲染
    「涉及语言 / PIE 重建形式 / 直接来源」的原始数据视图。
    """
    if state.ai_helper is None:
        return jsonify({
            'error': 'AI 模块导入失败（ai_helper 不可用），这不是「无 AI 模式」。'
                     '请看启动日志里的 ImportError。'
        }), 400

    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': '请求体必须是 JSON 对象'}), 400

        word = data.get('word', '')
        if not isinstance(word, str):
            return jsonify({'error': 'word 必须是字符串'}), 400
        word = word.strip()
        if not word:
            return jsonify({'error': '单词不能为空'}), 400

        result = state.ai_helper.etymology_story(word)

        return jsonify(result)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({'error': f'词源叙事失败: {str(e)}'}), 500


@bp.route('/api/ai/status')
def api_ai_status():
    """查询 AI 状态（V11.78：四态模式 + 真探活 + 降级链）。

    Query:
        refresh=1  跳过 10 秒探活缓存（设置界面点「测试连接」时用）
    """
    refresh = request.args.get('refresh') in ('1', 'true', 'yes')
    return jsonify(_ai_status_payload(refresh=refresh))


# ============================================================================
# V11.78：AI 设置的后端接口
# ----------------------------------------------------------------------------
# 本版**只做后端**：前端那个「AI 设置」按钮按用户要求留到下一版（先设计）。
# 这里先把契约定下来，免得界面落地时又反过来改接口：
#
#     GET  /api/ai/config  -> 脱敏配置（模式 / 本地 / 在线 / key 是否已配）
#     POST /api/ai/config  -> 改模式或在线配置，**立刻生效、不用重启**
#
# 安全两条：
#   1. key **只写不读**；`clear_key: true` 才清除。
#   2. POST 只接受**本机**请求。服务默认只听 127.0.0.1，但用户可以 `--host 0.0.0.0`
#      —— 那时局域网里的任何人都能改你的 key 指向（把 base_url 换成他的服务器
#      就等于拿走你所有提问内容）。这一条不是洁癖，是泄漏面。
# ============================================================================
@bp.route('/api/ai/config', methods=['GET'])
def api_ai_config_get():
    """读脱敏配置（**永不回显 key**）。"""
    if state.ai_config is None:
        return jsonify({'error': 'AI 配置尚未初始化（服务可能未通过 main() 启动）'}), 503
    payload = state.ai_config.describe()
    payload['config_path'] = state.ai_config_path
    payload['status'] = _ai_status_payload()
    return jsonify(payload)


@bp.route('/api/ai/config', methods=['POST'])
def api_ai_config_post():
    """改 AI 模式 / 在线配置。**立刻生效**（重建降级链，不重启服务）。

    请求体（都可选，只改传了的）::

        {"mode": "off|local|online|auto",
         "local":  {"base_url": "...", "model": "..."},
         "online": {"base_url": "...", "model": "...", "api_key": "...", "timeout": 60},
         "clear_key": true,          // 清掉已存的 key
         "persist": true}            // 是否写盘（默认 true）
    """
    if not _is_loopback_addr(request.remote_addr):
        return jsonify({
            'error': '只允许本机修改 AI 配置（当前来源 %s）。'
                     '需要远程管理请显式开启反向代理鉴权，别把改 key 的接口开放到网络。'
                     % request.remote_addr
        }), 403
    if state.ai_config is None:
        return jsonify({'error': 'AI 配置尚未初始化'}), 503

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400

    new_cfg = state.ai_config.copy()

    if 'mode' in body:
        mode = ai_config.normalize_mode(body.get('mode'))
        if mode is None:
            return jsonify({'error': 'mode 只能是 %s 之一，收到 %r'
                                     % ('/'.join(ai_layer.MODES), body.get('mode'))}), 400
        new_cfg.mode = mode
        new_cfg.origins['mode'] = 'file'      # 落盘后的真实来源

    local = body.get('local') if isinstance(body.get('local'), dict) else {}
    online = body.get('online') if isinstance(body.get('online'), dict) else {}
    for field, key, section in (('local_base', 'base_url', local),
                                ('local_model', 'model', local),
                                ('online_base', 'base_url', online),
                                ('online_model', 'model', online)):
        if key not in section:
            continue
        raw = (section.get(key) or '').strip() if isinstance(section.get(key), str) else ''
        if field.endswith('_base'):
            try:
                raw = ai_config.clean_base_url(raw, field)
            except ValueError as e:
                return jsonify({'error': str(e)}), 400
        if field.endswith('_model') and not raw:
            return jsonify({'error': '%s 不能为空' % field}), 400
        setattr(new_cfg, field, raw)
        new_cfg.origins[field] = 'file'

    if body.get('clear_key'):
        new_cfg.online_key = ''
        new_cfg.origins['online_key'] = 'file'
    elif isinstance(online.get('api_key'), str) and online.get('api_key').strip():
        new_cfg.online_key = online['api_key'].strip()
        new_cfg.origins['online_key'] = 'file'

    timeout = online.get('timeout')
    if isinstance(timeout, (int, float)):
        if timeout <= 0:
            return jsonify({'error': 'online.timeout 必须大于 0'}), 400
        new_cfg.online_timeout = float(timeout)

    # 保存失败**不许**静默：用户可以接受「这次没存上」，但不能接受「以为存上了」
    #
    # key 的落盘判据（V11.134）：
    #   · 请求显式给了 persist_key → 听它的；
    #   · 请求里带了 api_key / clear_key → 用户明确在改 key，落盘；
    #   · 生效中的 key 来自 ai.json（origins=file）→ 继续保存，别把旧 key 弄丢；
    #   · 生效中的 key 来自 --ai-key（origins=cli）且本次没改 key → **不落盘**
    #     （旧代码无条件 persist_key=True，改一次 mode 就把 CLI 临时 key 写进文件）。
    explicit = body.get('persist_key')
    if isinstance(explicit, bool):
        persist_key = explicit
    else:
        key_from_file = (new_cfg.origins.get('online_key') == 'file'
                         and bool(new_cfg.online_key))
        persist_key = bool(body.get('clear_key')
                           or online.get('api_key')
                           or key_from_file)

    saved_to = None
    if body.get('persist', True):
        try:
            saved_to = ai_config.save_config(new_cfg, state.ai_config_path,
                                            persist_key=persist_key)
        except OSError as e:
            return jsonify({'error': '配置保存失败（%s）：%s —— 本次修改未生效'
                                     % (state.ai_config_path, e)}), 500

    # P1：换配置对象走 setter（路径不动 —— 落盘位置在这次请求里没变）
    state.set_ai_config(new_cfg)
    if state.ai_helper is not None:
        state.ai_helper.reconfigure(new_cfg)
        # 换模式之后预热状态要重来：off/online 模式下没有本地模型可预热
        if new_cfg.mode == ai_config.MODE_OFF:
            with _WARMUP_LOCK:
                _WARMUP['state'] = 'off'
                _WARMUP['error'] = '当前为无 AI 模式'
    app.logger.info('AI 配置已更新：mode=%s（写入 %s）'
                    % (new_cfg.mode, saved_to or '内存（persist=false）'))
    payload = new_cfg.describe()
    payload['config_path'] = state.ai_config_path
    payload['saved_to'] = saved_to
    payload['status'] = _ai_status_payload(refresh=True)
    return jsonify(payload)
