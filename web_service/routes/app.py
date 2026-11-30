#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""应用级接口：/api/sysinfo、/api/data-status、/api/app/*、/api/feedback（P3 从 web_api.py 拆出）。

这一组的共同点是**它们回答"这台机器/这份数据现在是什么状态"**，不查主库业务表：
  · `/api/sysinfo`     运行环境与词库形态（明文/密文、内存门禁、暗码）
  · `/api/data-status` 词库完整性对账（`datacheck` 纯 stdlib，主库坏掉也能回答）
  · `/api/app/*`       首次启动的免责声明与"打开文件夹"
  · `/api/feedback`    意见反馈落盘（`FEEDBACK_FILE` 跟着它走）

`FEEDBACK_FILE` 仍是**导入期**按 `paths.log_dir()` 算的 —— 与在 web_api.py 里时
同一时刻求值（routes 包在 web_api 导入期就被导入），所以落盘位置没变。
"""

import json
import os
import time
from collections import deque
from datetime import datetime

from flask import Blueprint, jsonify, request

import app_state
import consent
import crashlog
import datacheck
import opendb
import paths
import sysenv
import watermark
from flask_app import app

state = app_state.state

bp = Blueprint('app', __name__)


@bp.route('/api/sysinfo')
def api_sysinfo():
    """系统版本 / 物理内存 / 四根路径。

    为什么前端要**问后端**而不是自己判断：
      - 浏览器拿不到物理内存总量（`navigator.deviceMemory` 只有约数，且被隐私策略
        截断到 0.5/1/2/4/8）；
      - 路径（日志在哪、词库在哪）只有后端知道 —— 帮助页要把**绝对路径**写给用户看，
        写死一段 `%APPDATA%\\...` 等于让人自己去猜。
    """
    data = sysenv.snapshot()
    data['paths'] = {
        'user_dir': paths.user_dir(),
        'log_dir': paths.log_dir(),
        'data_root': paths.data_root(),
        'resource_root': paths.resource_root(),
        'crash_log': crashlog.last_log_path(),
    }
    # V11.82：签名 ID（不是判定，只是「这一份是谁打的包」）。原始暗码**不上网** ——
    # ID 是它的 sha256 前 12 位，够售后对数，也不把签名摊在接口上。
    data['build'] = {'watermark': watermark.ID}
    # V11.83：词库形态（明文/密文）+ 驱动 + **密钥来自哪里**（不报值）。
    # 售后最常碰到的一句话是「我的词库打不开」—— 这一行能直接区分
    # 「装了加密版但没拿到密钥」「密钥放错位置」「词库文件被杀毒删了」。
    data['db'] = opendb.describe(state.db_path)
    return jsonify(data)


@bp.route('/api/data-status')
def api_data_status():
    """词库完整性（V11.86）：装进来的 9 个库到底对不对。

    为什么要有这个接口：词库包 4.56 GB，装到一半中断是最现实的坏法，
    而 SQLite 只会说 `database disk image is malformed`。有了这条，用户把
    `http://127.0.0.1:5099/api/data-status?detail=1` 的返回贴过来，
    「哪个库、应该是多少字节、实际多少」就直接在答案里了。

    ⚠️ **只比字节数，刻意不做 sha256**：全量 sha256 要 96 秒（实测 49 MB/s），
    放进 HTTP 路由等于让一次误点占住一个请求线程一分半。要验内容走
    `EtymologyRAG.exe --selftest --deep`。

    Query:
        detail=1   附多行明细（默认只给一行结论）
    """
    rep = datacheck.verify(paths.data_root())
    payload = {
        'ok': bool(rep.get('ok')),
        'summary': datacheck.summarize(rep),
        'manifest': rep.get('manifest'),
        'data_version': rep.get('data_version'),
        'expected': rep.get('expected'),
        'present': rep.get('present'),
        'total_bytes': rep.get('total_bytes'),
        'missing': rep.get('missing'),
        'truncated': rep.get('truncated'),
        'size_mismatch': rep.get('size_mismatch'),
        'elapsed_ms': rep.get('elapsed_ms'),
        'data_root': paths.data_root(),
        'db_path': state.db_path,
        # 接口自证：这里**没有** hash_mismatch —— 没算 sha256 就不该有那个字段，
        # 否则读的人会以为「内容验过了」。
        'hash_verified': False,
    }
    if request.args.get('detail') in ('1', 'true', 'yes'):
        payload['detail'] = datacheck.detail_lines(rep)
    return jsonify(payload)


@bp.route('/api/app/open-folder', methods=['POST'])
def api_open_folder():
    """在资源管理器里打开一个**白名单**目录（帮助页的「打开日志文件夹」）。

    ⚠️ 只接受 `log` / `user` / `data` 三个键，**不接受前端传路径** ——
    这个服务虽然只绑 127.0.0.1，但同一台机器上的任何网页都能 POST 到它，
    开放「打开任意路径」等于给了别人一个本地文件系统入口。
    """
    import subprocess
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400
    which = body.get('which')
    targets = {
        'log': paths.log_dir(create=True),
        'user': paths.user_dir(create=True),
        'data': paths.data_root(),
    }
    if which not in targets:
        return jsonify({'error': 'which 只能是 %s 之一，收到 %r'
                                 % ('/'.join(sorted(targets)), which)}), 400
    target = targets[which]
    if not os.path.isdir(target):
        return jsonify({'error': '目录不存在：%s' % target}), 404
    try:
        if os.name == 'nt':
            os.startfile(target)            # noqa: 只在 Windows 上有
        else:
            subprocess.Popen(['xdg-open', target])
        return jsonify({'ok': True, 'path': target})
    except Exception as exc:
        return jsonify({'error': '打开失败：%s' % exc, 'path': target}), 500


# ============================================================================
# V11.81：首次启动的免责声明（第 3/5 项）
# ----------------------------------------------------------------------------
#     GET  /api/app/firstrun  -> 要不要弹 / 条款版本 / 上次同意的时间 / 记在哪
#     POST /api/app/consent   -> 记一笔「同意」，落 <用户目录>/consent.json
#
# ⚠️ 三条边界：
#   ① 写入的版本号**只用后端的 `consent.DOC_VERSION`**，客户端传什么都不看 ——
#      否则一个开着旧页面的标签页能把「旧版条款」记成新版的同意；
#   ② 写盘失败**不是 4xx/5xx**，是 200 + `persisted: false` + 原因。前端据此
#      把话说清楚并给一条「仍然进入（本次不记录）」的路 —— 永远关不掉的弹窗
#      会把用户锁在门外；
#   ③ 这个接口只写一个 json，**不碰词库、不碰用户数据**。
@bp.route('/api/app/firstrun', methods=['GET'])
def api_app_firstrun():
    return jsonify(consent.status())


@bp.route('/api/app/consent', methods=['POST'])
def api_app_consent():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({'error': '请求体必须是 JSON 对象'}), 400
    if body.get('accepted') is not True:
        return jsonify({'error': '只有 accepted=true 才记录（收到 %r）'
                                 % (body.get('accepted'),)}), 400
    record, persisted, err = consent.accept()
    out = {
        'ok': True,
        'persisted': persisted,
        'doc_version': record['version'],
        'accepted_at': record['accepted_at'],
        'path': consent.consent_path(),
    }
    if not persisted:
        out['error'] = '写入失败：%s' % err
    return jsonify(out)


# ============================================================================
# 意见反馈接口
# ============================================================================

# V11.77：反馈落盘的目录也走用户可写目录。
# 以前是 `os.path.join('logs', 'feedback.jsonl')` —— **CWD 相对**：
# 从仓库根起服务写 `./logs/`，从 `web_service/` 起服务写 `web_service/logs/`，
# 装进 Program Files 则直接写不进去（每次反馈都 500，而用户只会看到「提交失败」）。
FEEDBACK_FILE = os.path.join(paths.log_dir(), 'feedback.jsonl')


@bp.route('/api/feedback', methods=['POST'])
def api_submit_feedback():
    """提交意见反馈"""
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': '请求体必须是 JSON 对象'}), 400

        # 基本验证
        suggestion = data.get('suggestion')
        suggestion = suggestion.strip() if isinstance(suggestion, str) else ''
        if not suggestion:
            return jsonify({'error': '请填写您的意见和建议'}), 400

        raw_rating = data.get('rating', 0)
        try:
            rating = int(raw_rating)
        except (TypeError, ValueError):
            return jsonify({'error': 'rating 必须是整数'}), 400
        if rating < 0 or rating > 5:
            return jsonify({'error': 'rating 必须在 0~5 之间'}), 400

        raw_name = data.get('name')
        raw_contact = data.get('contact')
        name = raw_name.strip()[:50] if isinstance(raw_name, str) else ''
        contact = raw_contact.strip()[:100] if isinstance(raw_contact, str) else ''

        # 构建反馈记录
        feedback = {
            'id': int(time.time() * 1000),
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'ip': request.remote_addr or 'unknown',
            'user_agent': request.headers.get('User-Agent', '')[:200],
            'name': name,
            'contact': contact,
            'rating': rating,
            'problems': data.get('problems', []),
            'favorite_features': data.get('favorite_features', []),
            'suggestion': suggestion[:2000],
        }

        # 目录必须跟着 FEEDBACK_FILE 走。旧版写死 CWD 相对的 'logs'：
        # 反馈实际写到 paths.log_dir()，这里却去建另一个目录；装进 Program Files
        # 时还会因无权限直接 500。
        os.makedirs(os.path.dirname(FEEDBACK_FILE), exist_ok=True)

        # 追加写入文件（每行一个JSON）
        with open(FEEDBACK_FILE, 'a', encoding='utf-8') as f:
            f.write(json.dumps(feedback, ensure_ascii=False) + '\n')

        app.logger.info(f"收到新反馈 | 评分:{feedback['rating']} | IP:{feedback['ip']} | 建议:{suggestion[:50]}...")

        return jsonify({
            'success': True,
            'message': '感谢您的反馈！我们会认真阅读每一条意见。',
            'feedback_id': feedback['id']
        })

    except Exception as e:
        app.logger.error(f"提交反馈失败: {str(e)}")
        return jsonify({'error': f'提交失败: {str(e)}'}), 500


@bp.route('/api/feedback', methods=['GET'])
def api_get_feedback():
    """查看所有反馈（只允许本地IP访问，保护用户隐私）"""
    # 只允许本地访问
    client_ip = request.remote_addr or ''
    if client_ip not in ('127.0.0.1', 'localhost', '::1'):
        return jsonify({'error': '无权限访问，该接口仅允许本地查看'}), 403

    try:
        if not os.path.exists(FEEDBACK_FILE):
            return jsonify({
                'total': 0,
                'feedbacks': [],
                'average_rating': 0,
                'message': '暂无反馈'
            })

        feedbacks = []
        total = 0
        total_rating = 0
        rating_count = 0
        keep = deque(maxlen=1000)   # V11.135：GET 不许把整个反馈文件读进内存

        with open(FEEDBACK_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        fb = json.loads(line)
                        total += 1
                        keep.append(fb)
                        if fb.get('rating', 0) > 0:
                            total_rating += fb['rating']
                            rating_count += 1
                    except json.JSONDecodeError:
                        continue

        # 按时间倒序（只保留最近 1000 条，total 仍是全量计数）
        feedbacks = list(keep)
        feedbacks.sort(key=lambda x: x.get('id', 0), reverse=True)

        avg_rating = round(total_rating / rating_count, 1) if rating_count > 0 else 0

        return jsonify({
            'total': total,
            'returned': len(feedbacks),
            'truncated': total > len(feedbacks),
            'average_rating': avg_rating,
            'feedbacks': feedbacks,
            'file': FEEDBACK_FILE
        })

    except Exception as e:
        return jsonify({'error': f'读取反馈失败: {str(e)}'}), 500
