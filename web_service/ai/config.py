# -*- coding: utf-8 -*-
"""AI 模式的**唯一配置出口**（V11.78）。

## 四态模式

| 模式 | 含义 | 降级链 |
|---|---|---|
| `off` | **不接任何 AI**：翻译只走受控层 / 术语表 / 翻译记忆 / 迷你词典；问答只给库内数据 | `off` |
| `local` | 本机模型（Ollama） | `local → online → off` |
| `online` | OpenAI 兼容的在线服务（自己填 base_url + key + model） | `online → local → off` |
| `auto` | **先本地、再在线**（默认） | `local → online → off` |

`off` 不是「把 AI 关了的 local」，它是**一条独立的、永远可用的通路**：
没有网络、没有显存、没有 key 也能把词典主功能跑完整。

## 三层优先级

    CLI 参数  >  ai.json  >  代码默认

`apply_cli()` 是**唯一**实现这条优先级的地方 —— 别在 web_api 里另写一遍
`if args.ai else ...`，那等于给「到底哪个值生效」留第二份答案。

## 密钥纪律

`online_key` 是**只写**字段：

  · `describe()` / `/api/ai/config` GET / `/api/ai/status` **只报 `key_set: true/false`**，
    一个字符都不回显（连长度都不报 —— 长度也是信息）；
  · 落盘到 `user_dir()/ai.json`，POSIX 上尽力 `chmod 0600`；Windows 上靠用户目录 ACL。
  · 命令行传 key 只作为**运行时覆盖**，`save_config()` 默认**不把 CLI 传进来的 key 写盘**
    （`persist_key=False`），避免「随手 `--ai-key` 一次就永久留在磁盘上」。
"""

import json
import os
import tempfile

import paths

# ============================================================================
# 模式
# ============================================================================
MODES = ('off', 'local', 'online', 'auto')

# ⚠️ `'off'` 在这个工程里现在有**两个互不相干的意思**：
#    · `--xxx-db off`  —— 关掉某个词库（判据在 `db_switch`，`tests/check_db_switch.py` 钉死
#      「除 db_switch 外不许自己比较 'off'」）；
#    · `--ai off`      —— 不接任何模型（本文件）。
# 为了让那条守卫保持锋利（它靠 AST 找 `== 'off'` 字面量），AI 侧一律用这个常量，
# 于是「新写一个 `mode == 'off'`」仍会被 db_switch 守卫抓住，而不是被放过。
MODE_OFF = 'off'

# 默认 `auto`：装了 Ollama 就自动用本地，没装但不配在线 → 落到 off。
# ⚠️ 不默认 `local`：那会让「没装 Ollama 的新用户」每次提问都等一次超时。
DEFAULT_MODE = 'auto'

# 本机 Ollama。用 127.0.0.1 而不是 localhost —— Windows 上 `localhost` 可能先解析到
# `::1`，而 Ollama 默认只监听 IPv4，探活会假失败（随后静默降级到 off）。
DEFAULT_LOCAL_BASE = 'http://127.0.0.1:11434'
DEFAULT_LOCAL_MODEL = 'qwen2.5'

# 在线服务必须显式配置（**不预置任何厂商地址**）。留空 = 没有在线后端。
DEFAULT_ONLINE_BASE = ''
DEFAULT_ONLINE_MODEL = ''
DEFAULT_ONLINE_TIMEOUT = 60.0

# 探活：只连一下，不生成文本。1.5s 是量出来的（本机 /api/tags 实测 3~8ms，
# 给 1.5s 是为了让「服务进程在但卡住」也能被判成不可用，而不是把请求拖死）。
PROBE_TIMEOUT = 1.5

CONFIG_FILENAME = 'ai.json'
CONFIG_VERSION = 1

# ============================================================================
# 翻译的两项硬配置（V11.19 起）—— 从 `ai_helper.py` 搬到这里
# ============================================================================
# 为什么要搬：Provider 需要带 `keep_alive`，而 `ai_helper` 要 import Provider。
# 常量留 Original 文件里就成了循环依赖，所以放到**谁都不依赖**的这一层。
# `ai_helper.TRANSLATE_TIMEOUT` / `.TRANSLATE_KEEP_ALIVE` 仍然可用（原地 re-export）。
#
# TRANSLATE_TIMEOUT：单次翻译的超时上限。必须 > 冷启动加载时间 + 生成长文本。
#   实测最坏 ≈ 55s(加载) + 20s(长词源生成) ≈ 75s，给到 180s 留 2 倍余量。
# TRANSLATE_KEEP_ALIVE：每次请求都告诉 Ollama「用完别卸载」，
#   翻译完 30 分钟内再翻就不用重新加载，把 50s 压回 1~5s。
try:
    TRANSLATE_TIMEOUT = int(os.environ.get('ETYMOLOGY_TRANSLATE_TIMEOUT') or 180)
except ValueError:
    TRANSLATE_TIMEOUT = 180
TRANSLATE_KEEP_ALIVE = os.environ.get('ETYMOLOGY_TRANSLATE_KEEP_ALIVE') or '30m'


# ============================================================================
# 模式归一
# ============================================================================
def normalize_mode(raw):
    """把用户写的模式归一成 `MODES` 里的一员。

    Returns:
        str | None: 合法返回小写模式名；不合法返回 None（**不猜** ——
        把 `ofl` 猜成 `off` 会让「拼错」变成「悄悄关了 AI」）。
    """
    if not isinstance(raw, str):
        return None
    value = raw.strip().lower()
    return value if value in MODES else None


def default_config_path():
    """默认配置文件：`user_dir()/ai.json`。

    ⚠️ 放在**用户可写目录**，不是仓库/安装目录：装进 `Program Files` 之后
    安装目录只读，配置写不进去（V11.77 把日志迁出去正是同一条理由）。
    ⚠️ 不 `create=True`：只是读配置时不该顺手造目录。
    """
    return os.path.join(paths.user_dir(), CONFIG_FILENAME)


# ============================================================================
# 配置对象
# ============================================================================
class AIConfig:
    """AI 配置（纯数据 + 归一，不含任何 IO）。

    Attributes:
        mode: 四态之一
        local_base / local_model: 本机 Ollama
        online_base / online_model / online_key: 在线服务（OpenAI 兼容）
        online_timeout: 在线请求超时（秒）
        origins: 每个字段的**来源**（`cli` / `file` / `default`）—— 只给日志和状态用
        notes: 读取过程中发现的异常（坏 JSON / 未知 mode ...）—— 不许静默
    """

    __slots__ = ('mode', 'local_base', 'local_model', 'online_base', 'online_model',
                 'online_key', 'online_timeout', 'origins', 'notes')

    def __init__(self, mode=DEFAULT_MODE, local_base=DEFAULT_LOCAL_BASE,
                 local_model=DEFAULT_LOCAL_MODEL, online_base=DEFAULT_ONLINE_BASE,
                 online_model=DEFAULT_ONLINE_MODEL, online_key='',
                 online_timeout=DEFAULT_ONLINE_TIMEOUT, origins=None, notes=None):
        self.mode = mode
        self.local_base = local_base
        self.local_model = local_model
        self.online_base = online_base
        self.online_model = online_model
        self.online_key = online_key
        self.online_timeout = online_timeout
        self.origins = dict(origins or {})
        self.notes = list(notes or [])

    # ---------------------------------------------------------------- 复制
    def copy(self):
        """浅拷贝（字符串字段都是不可变的，够用；origins/notes 各拿一份）。"""
        c = AIConfig(self.mode, self.local_base, self.local_model,
                     self.online_base, self.online_model, self.online_key,
                     self.online_timeout, self.origins, self.notes)
        return c

    def note(self, text):
        """记一条配置异常（去重）。"""
        if text and text not in self.notes:
            self.notes.append(text)

    # ---------------------------------------------------------------- 判断
    def online_configured(self):
        """在线后端是否**配得起来**：base_url 和 model 缺一个就不能用。

        key 不算必要条件：自己搭的 vLLM / LM Studio / Ollama 的 `/v1` 都不鉴权。
        """
        return bool(self.online_base and self.online_model)

    def key_set(self):
        return bool(self.online_key)

    def origin_of(self, field):
        return self.origins.get(field, 'default')

    # ---------------------------------------------------------------- 对外
    def describe(self):
        """给接口/日志看的**脱敏**视图。

        ⚠️ 这里**没有** online_key 的任何形式（不报长度、不报前后缀、不报哈希）。
        「配了没配」是运维需要的信息，「是什么」不是。
        """
        return {
            'mode': self.mode,
            'mode_source': self.origin_of('mode'),
            'local': {
                'base_url': self.local_base,
                'model': self.local_model,
                'configured': status_ok(self.local_base) and status_ok(self.local_model),
            },
            'online': {
                'base_url': self.online_base,
                'model': self.online_model,
                'configured': self.online_configured(),
                'key_set': self.key_set(),
                'timeout': self.online_timeout,
            },
            'notes': list(self.notes),
        }

    def __repr__(self):                                    # pragma: no cover - 调试用
        return ('AIConfig(mode=%r, local=%s/%s, online=%s/%s, key_set=%s)'
                % (self.mode, self.local_base, self.local_model,
                   self.online_base or '-', self.online_model or '-', self.key_set()))


def status_ok(value):
    """这个字段有没有**有效值**（空串 / None 都不算）。"""
    return bool(value and str(value).strip())


# ============================================================================
# 读 / 写
# ============================================================================
def load_config(path=None):
    """从 `ai.json` 读配置。**永不抛异常** —— 坏文件退化成默认值 + 一条 note。

    Args:
        path: 配置文件路径，默认 `user_dir()/ai.json`

    Returns:
        AIConfig: 失败也返回一个可用对象（`notes` 里写着为什么）
    """
    cfg = AIConfig()
    cfg.origins = {'mode': 'default'}
    target = path or default_config_path()

    if not os.path.exists(target):
        return cfg
    try:
        with open(target, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except (OSError, ValueError) as e:
        cfg.note('配置文件读取失败（%s）：%s —— 已退回默认值' % (target, e))
        return cfg

    if not isinstance(raw, dict):
        cfg.note('配置文件顶层不是对象（%s）—— 已退回默认值' % type(raw).__name__)
        return cfg

    mode = normalize_mode(raw.get('mode'))
    if mode:
        cfg.mode = mode
        cfg.origins['mode'] = 'file'
    elif raw.get('mode') is not None:
        cfg.note('配置文件里的 mode=%r 不是 %s 之一 —— 已按默认 %s 处理'
                 % (raw.get('mode'), '/'.join(MODES), DEFAULT_MODE))

    local = raw.get('local') if isinstance(raw.get('local'), dict) else {}
    online = raw.get('online') if isinstance(raw.get('online'), dict) else {}

    for field, key, section in (('local_base', 'base_url', local),
                                ('local_model', 'model', local),
                                ('online_base', 'base_url', online),
                                ('online_model', 'model', online),
                                ('online_key', 'api_key', online)):
        value = section.get(key)
        if isinstance(value, str) and value.strip():
            setattr(cfg, field, value.strip())
            cfg.origins[field] = 'file'

    t = online.get('timeout')
    if isinstance(t, (int, float)) and t > 0:
        cfg.online_timeout = float(t)
        cfg.origins['online_timeout'] = 'file'

    return cfg


def save_config(cfg, path=None, persist_key=False):
    """把配置写回 `ai.json`（原子替换：先写临时文件再 `os.replace`）。

    Args:
        cfg: AIConfig
        path: 目标文件，默认 `user_dir()/ai.json`
        persist_key: 是否把 key 写盘。默认 **False** ——
            `--ai-key` 那种一次性覆盖不该被持久化；设置界面明确要保存时才传 True。

    Returns:
        str: 实际写入的路径

    Raises:
        OSError: 写不进去（只读目录 / 磁盘满）—— 由调用方翻译成 HTTP 错误
    """
    target = path or default_config_path()
    parent = os.path.dirname(target)
    if parent:
        os.makedirs(parent, exist_ok=True)

    payload = {
        'version': CONFIG_VERSION,
        'mode': cfg.mode,
        'local': {
            'base_url': cfg.local_base,
            'model': cfg.local_model,
        },
        'online': {
            'base_url': cfg.online_base,
            'model': cfg.online_model,
            'timeout': cfg.online_timeout,
        },
    }
    if persist_key and cfg.online_key:
        payload['online']['api_key'] = cfg.online_key

    # 原子写：Windows 上 `os.replace` 也是原子的。直接 open('w') 会在
    # 「写到一半断电」时留下一个半截 JSON —— 下次启动整个配置都读不出来。
    fd, tmp = tempfile.mkstemp(prefix='.ai-', suffix='.json', dir=parent or '.')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

    if os.name != 'nt':
        try:
            os.chmod(target, 0o600)      # 里面有 key，别让同机其他用户读到
        except OSError:
            pass
    return target


# ============================================================================
# 命令行覆盖 —— **优先级只有这一处实现**
# ============================================================================
BASE_URL_FIELDS = {
    'local_base': '--ollama-url',
    'online_base': '--ai-base-url',
}


def _clean_base(raw, flag):
    """校验并归一 base_url：必须 http(s)，去掉尾斜杠。"""
    value = (raw or '').strip()
    if not value:
        return ''
    if not (value.startswith('http://') or value.startswith('https://')):
        raise ValueError('%s 必须以 http:// 或 https:// 开头，收到 %r' % (flag, raw))
    return value.rstrip('/')


# 公开别名：`/api/ai/config` 校验用户输入的地址时要调它。
# （同一个判据只有一份实现；别名只是把「私有」这个名字去掉，别复制逻辑。）
clean_base_url = _clean_base


def apply_cli(cfg, args):
    """把命令行里**显式传了**的字段覆盖到配置上。

    ⚠️ 判据是「`None` = 没传」，所以 `web_api.main()` 里这几个参数的 default
    必须是 `None`（不是 `'qwen2.5'`）。否则「没传」会被当成「显式传了默认值」，
    把 `ai.json` 里的设置**悄悄盖掉** —— 那正是「配置文件看起来不生效」的经典成因。

    Args:
        cfg: 从文件读出来的 AIConfig
        args: argparse 的 Namespace

    Returns:
        AIConfig: 覆盖后的**新对象**（不改入参）

    Raises:
        ValueError: base_url 格式不对 / mode 拼错
    """
    out = cfg.copy()

    raw_mode = getattr(args, 'ai', None)
    if raw_mode is not None:
        mode = normalize_mode(raw_mode)
        if mode is None:
            raise ValueError('--ai 只能是 %s 之一，收到 %r' % ('/'.join(MODES), raw_mode))
        out.mode = mode
        out.origins['mode'] = 'cli'

    pairs = (
        ('local_base', getattr(args, 'ollama_url', None)),
        ('online_base', getattr(args, 'ai_base_url', None)),
    )
    for field, raw in pairs:
        if raw is None:
            continue
        out.__setattr__(field, _clean_base(raw, BASE_URL_FIELDS[field]))
        out.origins[field] = 'cli'

    for field, raw in (('local_model', getattr(args, 'ai_model', None)),
                       ('online_model', getattr(args, 'ai_online_model', None))):
        if raw is None:
            continue
        value = (raw or '').strip()
        if value:
            out.__setattr__(field, value)
            out.origins[field] = 'cli'

    key = getattr(args, 'ai_key', None)
    if key is not None and str(key).strip():
        out.online_key = str(key).strip()
        out.origins['online_key'] = 'cli'

    timeout = getattr(args, 'ai_timeout', None)
    if timeout is not None:
        if timeout <= 0:
            raise ValueError('--ai-timeout 必须大于 0，收到 %r' % timeout)
        out.online_timeout = float(timeout)
        out.origins['online_timeout'] = 'cli'

    return out
