"""兼容入口：契约级实验已并入 run_ai_experiment.py。

保留此文件是为了让旧命令继续可用。实际逻辑全部在 run_ai_experiment.py 中，
并且在 .sdd/tmp 沙箱内运行，不再直接改写仓库工作区的文件。
"""

from __future__ import annotations

from run_ai_experiment import main

if __name__ == "__main__":
    raise SystemExit(main())
