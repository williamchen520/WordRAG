#!/usr/bin/env python3
"""
AI 智能问答辅助模块（V10.42.0）
基于通义千问（Qwen）大语言模型，结合本地词汇数据库，实现智能问答

功能：
1. 从用户问题中提取关键词（单词、短语）
2. 查询本地数据库，获取相关单词的定义、例句、关系、词源
3. 调用通义千问 API，把查询结果整理成易懂的中文回答
4. 支持中英文混合问答

用法：
  from ai_helper import AIHelper
  ai = AIHelper(api_key="your-api-key")
  answer = ai.ask("happy 和 glad 有什么区别？")
"""

import json
import re
import sqlite3
import time
from collections import defaultdict

try:
    import requests
except ImportError:
    requests = None


class AIHelper:
    """AI 智能问答助手"""

    def __init__(self, api_key=None, db_path=None, model="qwen-turbo"):
        """
        初始化 AI 助手

        Args:
            api_key: 通义千问 API Key（sk-开头）
            db_path: SQLite 数据库路径
            model: 模型名称（qwen-turbo / qwen-plus / qwen-max）
        """
        self.api_key = api_key
        self.db_path = db_path
        self.model = model
        self.api_url = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text-generation/generation"

        # 常见英语单词模式（用于从问题中提取单词）
        self.word_pattern = re.compile(r'\b[a-zA-Z][a-zA-Z\-]{1,30}\b')

        # 问题类型关键词
        self.question_types = {
            'etymology_story': ['词源故事', '词源的故事', '故事', '讲一下.*故事', '给我.*故事', 'story', 'etymology story'],
            'morphology': ['构词法', '构词', '词根词缀', '词根', '词缀', '前缀', '后缀', 'morphology', 'word formation', 'prefix', 'suffix', 'root'],
            'difference': ['区别', '不同', '差异', 'difference', 'distinguish', 'compare'],
            'example': ['例句', '造句', '例子', '给我.*句', 'example', 'sentence', 'make a sentence', 'examples of'],
            'wsd': ['词义消歧', '歧义', '多个意思', '不同含义', '几种意思', '哪个意思', '什么意思.*上下文', '在这句话里', '在这个句子', 'word sense', 'disambiguation', 'wsd', 'which meaning', 'in this sentence'],
            'usage': ['用法', '怎么用', '使用', 'usage', 'how to use'],
            'etymology': ['词源', '来源', '由来', 'etymology', 'origin', 'history'],
            'synonym': ['同义词', '近义词', 'synonym', 'similar'],
            'antonym': ['反义词', 'antonym', 'opposite'],
            'derivation': ['派生词', '衍生', 'derivation', 'derive'],
            'definition': ['意思', '定义', '解释', '什么意思', 'meaning', 'definition'],
            'memory': ['怎么记', '记忆', 'memory', 'remember', 'memorize'],
        }

    def set_api_key(self, api_key):
        """设置 API Key"""
        self.api_key = api_key

    def set_db_path(self, db_path):
        """设置数据库路径"""
        self.db_path = db_path

    def extract_keywords(self, question):
        """
        从用户问题中提取英语单词关键词

        Args:
            question: 用户问题（中英文混合）

        Returns:
            list: 提取到的单词列表
        """
        # 提取所有英语单词
        words = self.word_pattern.findall(question)

        # 过滤掉常见的无意义单词
        stop_words = {
            'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
            'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would',
            'could', 'should', 'may', 'might', 'can', 'shall', 'to', 'of',
            'in', 'for', 'on', 'with', 'at', 'by', 'from', 'as', 'into',
            'through', 'during', 'before', 'after', 'above', 'below',
            'between', 'out', 'off', 'over', 'under', 'again', 'further',
            'then', 'once', 'and', 'but', 'or', 'nor', 'not', 'so', 'yet',
            'both', 'either', 'neither', 'each', 'every', 'all', 'any',
            'few', 'more', 'most', 'other', 'some', 'such', 'no', 'only',
            'own', 'same', 'than', 'too', 'very', 'just', 'also', 'about',
            'what', 'which', 'who', 'whom', 'this', 'that', 'these', 'those',
            'i', 'me', 'my', 'we', 'our', 'you', 'your', 'he', 'him', 'his',
            'she', 'her', 'it', 'its', 'they', 'them', 'their',
            'how', 'why', 'when', 'where', 'if', 'because', 'although',
        }

        # 去重并过滤
        keywords = []
        seen = set()
        for word in words:
            word_lower = word.lower()
            if word_lower not in stop_words and word_lower not in seen:
                keywords.append(word_lower)
                seen.add(word_lower)

        return keywords

    def detect_question_type(self, question):
        """
        检测问题类型

        Args:
            question: 用户问题

        Returns:
            str: 问题类型
        """
        question_lower = question.lower()
        for q_type, keywords in self.question_types.items():
            for kw in keywords:
                if kw in question_lower:
                    return q_type
        return 'general'

    def get_db_connection(self):
        """获取数据库连接"""
        if not self.db_path:
            return None
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def query_word_info(self, word):
        """
        查询单个单词的详细信息（定义、例句、关系、词源）

        Args:
            word: 单词

        Returns:
            dict: 单词信息
        """
        conn = self.get_db_connection()
        if not conn:
            return None

        try:
            cursor = conn.cursor()

            # 查询元数据
            cursor.execute('SELECT * FROM words WHERE word = ? LIMIT 1', (word,))
            metadata_row = cursor.fetchone()

            metadata = {}
            if metadata_row:
                metadata = dict(metadata_row)
                # 解析 JSON 字段
                for field in ['definitions', 'examples', 'etymology', 'phonetics', 'pos']:
                    if field in metadata and metadata[field]:
                        try:
                            metadata[field] = json.loads(metadata[field])
                        except (json.JSONDecodeError, TypeError):
                            pass

            # 查询关系（扁平关系，按类型分组）
            cursor.execute('SELECT * FROM relations WHERE word = ?', (word,))
            relation_rows = cursor.fetchall()

            relations_by_type = defaultdict(list)
            for row in relation_rows:
                rel = dict(row)
                rel_type = rel.get('relation_type', 'unknown')
                relations_by_type[rel_type].append({
                    'target': rel.get('target_word', ''),
                    'source': rel.get('source', ''),
                    'category': rel.get('category', ''),
                    'sub_category': rel.get('sub_category', ''),
                })

            conn.close()

            return {
                'word': word,
                'metadata': metadata,
                'relations': dict(relations_by_type),
            }
        except Exception as e:
            conn.close()
            return {'word': word, 'error': str(e)}

    def build_context(self, question, keywords, word_infos):
        """
        构建传给 AI 的上下文（提示词）

        Args:
            question: 用户问题
            keywords: 提取到的关键词
            word_infos: 查询到的单词信息列表

        Returns:
            str: 构建好的提示词
        """
        context_parts = []

        # 检测问题类型
        q_type = self.detect_question_type(question)

        # 根据问题类型使用不同的系统提示词
        if q_type == 'etymology_story':
            # 词源故事专用提示词（要求双语对照）
            system_prompt = """你是一个专业的英语词源故事讲述者，擅长把枯燥的词源知识变成生动有趣的故事。

请根据用户提供的单词词源数据，讲述一个有趣的词源故事。要求：

1. **故事要生动有趣**，像讲故事一样娓娓道来，不要干巴巴地罗列知识点
2. **双语对照**：故事中出现的所有外语词汇（古英语、拉丁语、希腊语、法语、原始印欧语等），都必须在后面用括号附上中文翻译，例如："古英语 *hæpp*（幸运）"、"拉丁语 *possibilis*（可能的）"
3. **结合提供的词源数据**，不要凭空编造，故事要基于真实的词源演变
4. **讲清楚演变脉络**：这个词从哪里来？经过了哪些语言的演变？怎么变成今天的样子？
5. **适当加入历史背景和文化知识**，让故事更有厚度
6. **最后给一个记忆小贴士**：怎么通过这个故事记住这个单词
7. **用中文讲述**，语言通俗易懂，有感染力
8. **长度适中**，一般300-600字，不要太长也不要太短
9. **不要用太多标题、分隔线、表格**，保持故事的连贯性
10. **如果词源数据不足**，诚实说明，并基于已知的部分讲故事，不确定的地方标注"据推测"
"""
        elif q_type == 'morphology':
            # 构词法分析专用提示词（基于数据库的形态学数据）
            system_prompt = """你是一个专业的英语构词法分析专家，擅长基于权威词典数据，详细分析英语单词的构词结构。

请根据用户提供的单词形态学数据（前缀、后缀、词根、派生词、屈折变化等），对这个单词进行专业的构词法分析。要求：

1. **基于提供的数据库数据**，不要凭空编造词根词缀，所有分析都要有数据支撑
2. **详细分析构词结构**：
   - 前缀（prefix）：有哪些前缀？每个前缀的含义和来源？
   - 词根（root）：词根是什么？含义和来源？
   - 后缀（suffix）：有哪些后缀？每个后缀的含义和词性作用？
   - 如果是合成词（compound），分析由哪几个词合成
   - 如果是词性转换（conversion），说明从什么词性转换成什么词性
3. **双语对照**：分析中出现的所有外语术语（拉丁语、希腊语、古英语等），都在后面用括号附上中文翻译，例如："拉丁语 *possibilis*（可能的）"、"希腊语 *bios*（生命）"
4. **列出同根词/同前缀词/同后缀词**：从提供的派生词数据里，列出含有相同词根、相同前缀或相同后缀的单词，帮助联想记忆（最多列10个）
5. **分析屈折变化**：如果数据库里有屈折变化数据（比较级、最高级、复数、过去式等），简要说明
6. **给构词法记忆技巧**：怎么通过构词法来记忆这个单词，以及同根词联想记忆
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般5-10条，不要太长也不要太短
10. **如果数据库里的形态学数据不足**，诚实说明哪些部分数据不足，基于已知部分进行分析，不确定的地方标注"据推测"
"""
        elif q_type in ('difference', 'synonym'):
            # 同义词/近义词辨析专用提示词
            system_prompt = """你是一个专业的英语词汇辨析专家，擅长详细对比同义词和近义词之间的细微差别。

请根据用户提供的多个单词的词典数据（定义、例句、同义词、搭配、词源等），对这些单词进行详细的同义词/近义词辨析。要求：

1. **基于提供的数据库数据**，不要凭空编造，所有辨析都要有数据支撑
2. **先总述**：这几个词的共同含义是什么，大致在什么场景下使用
3. **逐个分析每个词的特点**：
   - 核心含义：这个词最核心、最本质的意思是什么
   - 语气/语体：正式还是口语？褒义还是贬义？强烈还是温和？
   - 适用场景：在什么情况下用这个词最合适？
   - 常见搭配：常和哪些词搭配使用？
   - 典型例句：给1-2个典型例句（从提供的数据里选，或者基于数据构造）
4. **重点对比差异**：
   - 含义上的细微差别
   - 语气上的差别
   - 用法上的差别（能不能接宾语？能不能用于被动？）
   - 搭配上的差别
   - 适用场景的差别
5. **用表格或清晰的对比结构**，让差异一目了然
6. **最后给一个选择建议**：在什么情况下应该用哪个词
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般8-15条，不要太长也不要太短
10. **如果数据库里某个词的数据不足**，诚实说明，并基于已知的部分进行辨析，不确定的地方标注"据推测"
11. **如果用户只问了一个词的同义词**，先列出它的主要同义词（从数据库里选），然后对最容易混淆的3-5个进行辨析
"""
        elif q_type == 'memory':
            # 单词记忆法推荐专用提示词
            system_prompt = """你是一个专业的英语单词记忆专家，擅长根据单词的构词特点、词源、发音等，推荐多种高效的单词记忆方法。

请根据用户提供的单词数据（词根词缀、词源、派生词、同义词、反义词、例句等），为这个单词推荐多种实用的记忆方法。要求：

1. **基于提供的数据库数据**，不要凭空编造，所有记忆方法都要基于单词的真实特点
2. **推荐多种记忆方法**（至少3种，最多6种），让用户可以选择适合自己的方法：
   - **词根词缀记忆法**：如果数据库里有词根词缀数据，详细拆解前缀、词根、后缀，解释每个部分的含义，以及怎么组合起来记住这个单词
   - **词源故事记忆法**：如果数据库里有词源数据，用词源演变的故事来帮助记忆，讲清楚这个词从哪里来，怎么演变到今天的意思
   - **联想记忆法**：根据单词的发音、拼写、含义，联想一些有趣的场景、画面或故事来帮助记忆
   - **谐音记忆法**：如果单词的发音和某个中文词或短语谐音，可以用谐音来帮助记忆（注意：谐音只是辅助，不能代替正确发音）
   - **对比记忆法**：和同义词、反义词、形近词对比着记，通过差异来加深印象
   - **派生词串联记忆法**：如果数据库里有派生词数据，把同根词、同前缀词、同后缀词串在一起记，记一个词就能记住一串词
3. **每种记忆方法都要具体、可操作**，不要泛泛而谈，要给出具体的记忆步骤或联想内容
4. **优先使用数据库里有的数据**：词根词缀、词源、派生词这些是最可靠的记忆方法，优先推荐
5. **最后给一个综合记忆建议**：推荐1-2种最适合这个单词的记忆方法，以及怎么组合使用
6. **用中文回答**，生动有趣，通俗易懂
7. **结构清晰**，每种方法用一个小标题，分点说明
8. **长度适中**，一般6-12条，不要太长也不要太短
9. **如果数据库里的数据不足**，诚实说明哪些数据不足，基于已知的部分推荐记忆方法，不确定的地方标注"据推测"
10. **记忆方法要科学有效**，不要推荐太牵强、太难记的方法
"""
        elif q_type in ('example', 'usage'):
            # 智能例句生成专用提示词
            system_prompt = """你是一个专业的英语例句生成专家，擅长根据单词的含义、词性和用法，生成实用、地道的英语例句。

请根据用户提供的单词数据（定义、词性、搭配、真实例句、同义词、反义词等），为这个单词生成多种场景的实用例句。要求：

1. **基于提供的数据库数据**，优先使用数据库里的真实例句，然后再补充生成其他场景的例句
2. **按场景分类**，让用户清楚不同场景下的用法：
   - **日常口语**：日常生活中常用的、自然的口语表达（2-3句）
   - **学术写作**：论文、报告、正式文章中常用的表达（2-3句）
   - **商务/职场**：工作、商务场景中常用的表达（1-2句）
   - **文学/叙事**：小说、故事、描述性文字中的用法（1-2句）
3. **每个例句都要标注中文翻译**，翻译要准确、通顺
4. **例句要地道、自然**，符合英语母语者的表达习惯，不要中式英语
5. **覆盖单词的主要含义和用法**：如果单词有多个词性或多个含义，每个主要含义都至少给1个例句
6. **体现常见搭配**：例句中要体现这个单词的常见搭配和固定用法
7. **难度适中**：例句不要太简单（如 "I am happy."），也不要太复杂难懂
8. **用中文回答**，例句用英文，翻译和说明用中文
9. **结构清晰**，每个场景用一个小标题，例句编号，每个例句下面跟中文翻译
10. **长度适中**，一般6-10个例句，不要太多也不要太少
11. **如果数据库里有真实例句**，先列出来，标注"（来自词典）"，然后再补充生成其他例句
12. **如果单词有多个词性**，按词性分组，每个词性下面再按场景分类
13. **最后给一个用法小结**：总结这个单词的常见用法、注意事项、容易出错的地方
"""
        elif q_type == 'wsd':
            # 词义消歧专用提示词
            system_prompt = """你是一个专业的英语词义消歧专家，擅长根据上下文判断多义词在具体语境中的准确含义。

请根据用户提供的单词数据（多个定义、词性、例句、搭配等），以及用户提供的上下文（句子或短语），判断这个单词在该上下文中的准确含义。要求：

1. **基于提供的数据库数据**，优先从数据库里的多个定义中选择最匹配的含义，不要凭空编造
2. **先列出这个单词的所有主要含义**（从数据库里提取，最多5个），每个含义标注：
   - 词性
   - 中文释义
   - 英文释义（如果数据库里有）
   - 一个典型例句（从数据库里选）
3. **然后分析用户提供的上下文**：
   - 这个单词在句子中作什么成分（主语、谓语、宾语、定语等）
   - 前后有哪些关键词或搭配可以帮助判断含义
   - 句子的整体语境是什么（日常、学术、商务、文学等）
4. **给出判断结果**：
   - 明确指出在这个上下文中，这个单词是哪个含义
   - 说明判断的依据和理由（为什么是这个含义，而不是其他含义）
   - 给出这个含义的完整中文释义
5. **如果有歧义或不确定**：
   - 诚实说明可能有多个含义都符合
   - 列出可能的几个含义，并说明各自的依据
   - 给出最可能的含义，以及置信度（高/中/低）
6. **如果用户没有提供上下文**：
   - 先列出这个单词的所有主要含义
   - 说明每个含义的常见使用场景和搭配
   - 建议用户提供具体的句子或上下文，以便准确判断
7. **用中文回答**，专业但通俗易懂
8. **结构清晰**，分点说明，用 1. 2. 3. 编号
9. **长度适中**，一般6-12条，不要太长也不要太短
10. **如果数据库里的定义不足**，诚实说明，并基于已知的部分进行分析，不确定的地方标注"据推测"
11. **判断要准确、有依据**，不要凭感觉猜测，每个判断都要有上下文或搭配的支撑
"""
        else:
            # 通用问答提示词（简洁问答格式）
            system_prompt = """你是一个专业的英语词汇学习助手。请用简洁的问答格式直接回答用户的问题，问什么答什么，不要太多铺垫和总结。

回答要求：
1. 用中文回答，通俗易懂
2. 直接回答问题，开头不要说"好的"、"当然可以"之类的客套话
3. 分点回答，用 1. 2. 3. 编号，每条简洁明了
4. 结合提供的单词数据（定义、例句、关系、词源），不要凭空编造
5. 适当举例，但不要太多，每个点最多1-2个例子
6. 不要用太多标题、分隔线、表格，保持简洁
7. 回答长度适中，一般3-8条，不要长篇大论
8. 如果数据不足，诚实说明，并给出一般性建议
"""

        context_parts.append(f"【系统提示】\n{system_prompt}")

        # 用户问题
        context_parts.append(f"【用户问题】\n{question}")

        # 检测到的问题类型
        type_names = {
            'etymology_story': '词源故事',
            'morphology': '构词法分析',
            'difference': '单词区别对比',
            'example': '智能例句生成',
            'wsd': '词义消歧',
            'usage': '单词用法',
            'etymology': '词源分析',
            'synonym': '同义词辨析',
            'antonym': '反义词',
            'derivation': '派生词',
            'definition': '单词定义',
            'memory': '记忆方法',
            'general': '一般性问题',
        }
        context_parts.append(f"【问题类型】\n{type_names.get(q_type, '一般性问题')}")

        # 单词数据
        if word_infos:
            context_parts.append("【单词数据】")
            for info in word_infos:
                if not info or 'error' in info:
                    continue
                word = info.get('word', '')
                metadata = info.get('metadata', {})
                relations = info.get('relations', {})

                word_part = [f"\n--- 单词：{word} ---"]

                # 词性和音标
                pos = metadata.get('pos', [])
                phonetics = metadata.get('phonetics', [])
                if pos:
                    if isinstance(pos, list):
                        word_part.append(f"词性：{', '.join(pos[:5])}")
                    else:
                        word_part.append(f"词性：{pos}")
                if phonetics:
                    if isinstance(phonetics, list):
                        word_part.append(f"音标：{', '.join(phonetics[:3])}")
                    else:
                        word_part.append(f"音标：{phonetics}")

                # 定义（最多5条）
                definitions = metadata.get('definitions', [])
                if definitions:
                    word_part.append("\n定义：")
                    if isinstance(definitions, list):
                        for i, def_item in enumerate(definitions[:5]):
                            if isinstance(def_item, dict):
                                pos = def_item.get('pos', '')
                                text = def_item.get('definition', '') or def_item.get('text', '')
                                word_part.append(f"  {i+1}. [{pos}] {text}")
                            else:
                                word_part.append(f"  {i+1}. {def_item}")
                    else:
                        word_part.append(f"  {definitions}")

                # 例句（最多3条）
                examples = metadata.get('examples', [])
                if examples:
                    word_part.append("\n例句：")
                    if isinstance(examples, list):
                        for i, ex in enumerate(examples[:3]):
                            if isinstance(ex, dict):
                                text = ex.get('example', '') or ex.get('text', '')
                                word_part.append(f"  {i+1}. {text}")
                            else:
                                word_part.append(f"  {i+1}. {ex}")

                # 词源
                etymology = metadata.get('etymology', '')
                if etymology:
                    word_part.append(f"\n词源：{etymology}")

                # 关系（每种类型最多5个）
                if relations:
                    word_part.append("\n相关关系：")
                    type_names_cn = {
                        'synonym': '同义词',
                        'antonym': '反义词',
                        'derivation': '派生词',
                        'hypernym': '上位词',
                        'hyponym': '下位词',
                        'inflection': '屈折变化',
                        'related': '相关词',
                        'coordinate': '并列词',
                        'meronym': '部分词',
                        'etymology_relation': '词源关系',
                        'morphophonology': '词素/形态音位',
                    }
                    for rel_type, rel_list in relations.items():
                        if rel_list:
                            type_name = type_names_cn.get(rel_type, rel_type)
                            targets = [r.get('target', '') for r in rel_list[:5] if r.get('target')]
                            if targets:
                                word_part.append(f"  {type_name}（{len(rel_list)}个）：{', '.join(targets)}")

                context_parts.append('\n'.join(word_part))

        context_parts.append("\n【请回答】\n请根据以上单词数据，用中文回答用户的问题。要求结构清晰、通俗易懂、适当举例。")

        return '\n'.join(context_parts)

    def call_qwen_api(self, prompt):
        """
        调用通义千问 API

        Args:
            prompt: 提示词

        Returns:
            str: AI 回答
        """
        if not self.api_key:
            return "⚠️ 未配置通义千问 API Key，请先配置 API Key。"

        if requests is None:
            return "⚠️ 未安装 requests 库，请运行 pip install requests"

        try:
            headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/json',
            }

            data = {
                'model': self.model,
                'input': {
                    'messages': [
                        {
                            'role': 'system',
                            'content': '你是一个专业的英语词汇学习助手，擅长用通俗易懂的中文解释英语单词。'
                        },
                        {
                            'role': 'user',
                            'content': prompt
                        }
                    ]
                },
                'parameters': {
                    'result_format': 'message',
                    'temperature': 0.7,
                    'top_p': 0.8,
                    'max_tokens': 2000,
                }
            }

            response = requests.post(
                self.api_url,
                headers=headers,
                json=data,
                timeout=60
            )

            if response.status_code == 200:
                result = response.json()
                answer = result.get('output', {}).get('choices', [{}])[0].get('message', {}).get('content', '')
                return answer
            else:
                error_msg = response.text
                return f"⚠️ API 调用失败（状态码：{response.status_code}）：{error_msg}"

        except requests.exceptions.Timeout:
            return "⚠️ API 调用超时，请稍后重试。"
        except requests.exceptions.ConnectionError:
            return "⚠️ 网络连接失败，请检查网络连接。"
        except Exception as e:
            return f"⚠️ API 调用出错：{str(e)}"

    def ask(self, question):
        """
        智能问答主函数

        Args:
            question: 用户问题

        Returns:
            dict: 回答结果
        """
        start_time = time.time()

        # 1. 提取关键词
        keywords = self.extract_keywords(question)

        # 2. 检测问题类型
        q_type = self.detect_question_type(question)

        # 3. 查询本地数据库
        word_infos = []
        for keyword in keywords[:5]:  # 最多查询5个单词
            info = self.query_word_info(keyword)
            if info:
                word_infos.append(info)

        # 4. 构建上下文
        context = self.build_context(question, keywords, word_infos)

        # 5. 调用 AI API
        answer = self.call_qwen_api(context)

        # 6. 返回结果
        return {
            'question': question,
            'answer': answer,
            'keywords': keywords,
            'question_type': q_type,
            'words_queried': [info.get('word') for info in word_infos if info],
            'query_time': round(time.time() - start_time, 2),
            'model': self.model,
        }


# ============================================================================
# 测试代码
# ============================================================================

if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='AI 智能问答测试')
    parser.add_argument('--api-key', required=True, help='通义千问 API Key')
    parser.add_argument('--db', required=True, help='SQLite 数据库路径')
    parser.add_argument('--question', required=True, help='用户问题')
    parser.add_argument('--model', default='qwen-turbo', help='模型名称')

    args = parser.parse_args()

    ai = AIHelper(api_key=args.api_key, db_path=args.db, model=args.model)

    print("=" * 70)
    print("🤖 AI 智能问答测试")
    print("=" * 70)
    print(f"问题：{args.question}")
    print("-" * 70)

    result = ai.ask(args.question)

    print(f"提取关键词：{result['keywords']}")
    print(f"问题类型：{result['question_type']}")
    print(f"查询单词：{result['words_queried']}")
    print(f"耗时：{result['query_time']}秒")
    print("-" * 70)
    print("AI 回答：")
    print(result['answer'])
    print("=" * 70)
