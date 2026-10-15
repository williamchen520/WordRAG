#!/bin/bash
# 词源智能RAG - Web应用启动脚本（V11.0）
# 用法: ./start_web.sh [端口号]

PORT=${1:-5000}
DB_PATH=${2:-./data/unified_db/vocabulary.db}

echo "============================================================"
echo "🔧 词源智能RAG - Web应用启动（V11.0 - 多源联合检索架构版）"
echo "============================================================"
echo "  数据库: $DB_PATH"
echo "  端口: $PORT"
echo "  访问地址: http://localhost:$PORT"
echo "============================================================"

# 检查数据库文件是否存在
if [ ! -f "$DB_PATH" ]; then
    echo "⚠️  警告: 数据库文件不存在: $DB_PATH"
    echo "   请先运行构建脚本: python3 data_processing/build_unified_db.py"
    echo "   或者修改启动脚本中的 DB_PATH"
    echo "============================================================"
fi

# 检查依赖
python3 -c "import flask" 2>/dev/null
if [ $? -ne 0 ]; then
    echo "📦 正在安装依赖..."
    pip install flask flask-cors
fi

# 启动服务
echo "🚀 正在启动服务..."
python3 web_service/web_api.py --db "$DB_PATH" --port "$PORT"
