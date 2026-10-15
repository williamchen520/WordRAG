#!/usr/bin/env python3
"""
词源智能 RAG - Flask 后端 API

提供 RESTful API 接口，调用统一查询引擎（数据库版本）。

用法:
  python3 web_service/app.py --db ./data/unified_db/vocabulary.db --port 5000

API 接口:
  GET /                          - 前端页面
  GET /api/search?q=xxx         - 模糊搜索单词
  GET /api/word/<word>          - 查询单词完整信息
  GET /api/word/<word>/metadata - 查询单词元数据
  GET /api/word/<word>/relations - 查询单词关系（按分类槽）
  GET /api/word/<word>/network  - 查询单词网络
"""

import argparse
import json
import os
import sys
from flask import Flask, jsonify, request, send_from_directory, g

# 把当前目录与查询引擎目录加入 path，方便导入查询引擎
_SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
_PROJECT_ROOT = os.path.dirname(_SERVICE_DIR)
sys.path.insert(0, _SERVICE_DIR)                                  # web_service/（同目录模块）
sys.path.insert(0, os.path.join(_PROJECT_ROOT, 'query_engine'))   # query_engine/（统一查询引擎）

from unified_query_engine_db import UnifiedQueryEngineDB


app = Flask(__name__, static_folder='static', static_url_path='/static')

# 数据库路径（全局配置）
DB_PATH = None


def get_engine():
    """获取当前请求的查询引擎实例（每个请求创建一个新连接）"""
    if 'engine' not in g:
        g.engine = UnifiedQueryEngineDB(DB_PATH)
        g.engine.connect()
    return g.engine


@app.teardown_appcontext
def close_engine(exception):
    """请求结束后关闭查询引擎连接"""
    engine = g.pop('engine', None)
    if engine is not None:
        engine.close()


# ============================================================================
# API 接口
# ============================================================================

@app.route('/api/search')
def api_search():
    """模糊搜索单词"""
    q = request.args.get('q', '').strip().lower()
    limit = int(request.args.get('limit', 10))
    
    if not q:
        return jsonify({'error': '查询词不能为空'}), 400
    
    try:
        engine = get_engine()
        results = engine.fuzzy_search(q, limit=limit)
        return jsonify({
            'query': q,
            'results': results,
            'count': len(results)
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/word/<word>')
def api_word_full(word):
    """查询单词完整信息"""
    word = word.strip().lower()
    
    if not word:
        return jsonify({'error': '单词不能为空'}), 400
    
    try:
        engine = get_engine()
        result = engine.query_word_full(word)
        # 去掉 query_time，避免混淆
        result.pop('query_time', None)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/word/<word>/metadata')
def api_word_metadata(word):
    """查询单词元数据"""
    word = word.strip().lower()
    
    if not word:
        return jsonify({'error': '单词不能为空'}), 400
    
    try:
        engine = get_engine()
        result = engine.query_word_metadata(word)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/word/<word>/relations')
def api_word_relations(word):
    """查询单词关系（按分类槽）"""
    word = word.strip().lower()
    
    if not word:
        return jsonify({'error': '单词不能为空'}), 400
    
    try:
        engine = get_engine()
        result = engine.query_relations_by_source(word)
        return jsonify({
            'word': word,
            'relations_by_source': result
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/word/<word>/network')
def api_word_network(word):
    """查询单词网络"""
    word = word.strip().lower()
    max_depth = int(request.args.get('max_depth', 1))
    max_nodes = int(request.args.get('max_nodes', 50))
    
    if not word:
        return jsonify({'error': '单词不能为空'}), 400
    
    try:
        engine = get_engine()
        result = engine.query_network(word, max_depth=max_depth, max_nodes=max_nodes)
        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# ============================================================================
# 前端页面
# ============================================================================

@app.route('/')
def index():
    """前端页面"""
    return send_from_directory('static', 'index.html')


# ============================================================================
# 启动
# ============================================================================

def main():
    global DB_PATH
    
    parser = argparse.ArgumentParser(description='词源智能 RAG - Flask 后端')
    parser.add_argument('--db', required=True, help='数据库文件路径')
    parser.add_argument('--host', default='127.0.0.1', help='监听地址')
    parser.add_argument('--port', type=int, default=5000, help='监听端口')
    parser.add_argument('--debug', action='store_true', help='调试模式')
    parser.add_argument('--threaded', action='store_true', default=True, help='多线程模式（默认开启）')
    
    args = parser.parse_args()
    
    DB_PATH = args.db
    
    print(f"[启动] 数据库: {DB_PATH}")
    print(f"[启动] 服务地址: http://{args.host}:{args.port}")
    print(f"[启动] 按 Ctrl+C 停止服务")
    
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=args.threaded)


if __name__ == '__main__':
    main()
