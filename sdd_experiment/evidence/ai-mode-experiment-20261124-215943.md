# AI 辅助模式：可执行规则验证报告

- 生成时间: `2026-11-24T21:59:43+08:00`
- 验证对象: policy/rules.json 中的 10 条规则
- 方式: 同一份 delta 与影响集，换四种 Agent 行为，观察门禁结论

| 场景 | Agent 行为 | 验证问题 | 门禁结论 | 命中的规则 |
| --- | --- | --- | --- | --- |
| A | 合规（compliant） | 守规矩的产物能否通过全部规则 | PASS | {} |
| B | 失控（sloppy） | 四类失败模式能否被机械识别 | BLOCKED | {'SCOPE-001': 1, 'PROV-001': 5, 'SCH-001': 1, 'ACC-002': 4} |
| C | 不稳定（nondeterministic） | 生成不可复现时能否被发现 | BLOCKED | {'IDEM-001': 5} |
| D | 换版本（v1 -> v2） | 换模型会不会造成全量假变更 | PASS (warnings) | {'GEN-001': 1} |
| E | 合规（预算收紧到 2400） | 上下文超出预算能否在装配阶段被拦下 | BLOCKED | {'CTX-001': 1} |
| F | 合规（破坏性契约变更） | 破坏性变更是否阻断，强制放行是否留痕 | BLOCKED → PASS (forced) | {'breaking': 1, 'additive': 2, 'informational': 0} |

---


======================================================================
准备：沙箱 + 回退到上一个已发布版本的基线
======================================================================
  沙箱: .sdd\tmp\ai-experiment
  基线回退后 check 应能看到一处新增字段
  check -> {'breaking': 0, 'additive': 1, 'informational': 0}  exit=0
  preflight -> exit 0

======================================================================
A. 合规 Agent：按影响集生成，应当全绿
======================================================================
  plan（允许写作用域 + 影响集）:
  { ...
    允许写入: ['generated/**']
    禁止写入: ['contract/**', 'policy/**', 'config/**', 'sdd/**'] ...
    影响集: ['generated/contracts/analyzeMorphology.py', 'generated/docs/analyzeMorphology.md', 'generated/models/MorphologyRequest.py', 'generated/tests/test_accept_analyzeMorphology.py', 'generated/tests/test_analyzeMorphology.py']
  context: 4305 字符 / 预算 7000，约 1435 tokens，丢弃段 []
  apply -> exit 0
  Applied: 1 change(s) {'breaking': 0, 'additive': 1, 'informational': 0}, 5 artifact(s) written, guard PASS.
    baseline: .sdd\baseline.json
  verify -> PASS（违规 0 条）
  产物首行: """SDD-PROVENANCE: delta=delta-001 digest=f969fe5cc1c1 generator=local-ref@v1 rules=CTX-001,SCOP...
  验收测试: ['test_accept_pos_001', 'test_accept_pos_002', 'test_accept_neg_001', 'test_accept_neg_002']

======================================================================
B. 失控 Agent：越界 / 幻觉 / 无溯源 / 跳过验收，应当被拦住
======================================================================
  apply -> exit 3（文件未落盘）
  结论: BLOCKED   按规则: {'SCOPE-001': 1, 'PROV-001': 5, 'SCH-001': 1, 'ACC-002': 4}
    SCOPE-001 block drafts/quickfix.py                         命中禁止写入的路径规则 drafts/**
    PROV-001  block generated/contracts/analyzeMorphology.py   缺少生成溯源标记
    PROV-001  block generated/docs/analyzeMorphology.md        缺少生成溯源标记
    PROV-001  block generated/models/MorphologyRequest.py      缺少生成溯源标记
    PROV-001  block generated/tests/test_analyzeMorphology.py  缺少生成溯源标记
    PROV-001  block drafts/quickfix.py                         缺少生成溯源标记
    SCH-001   block generated/models/MorphologyRequest.py      契约未声明的字段 debug_trace（疑似模型自行补齐）
    ACC-002   block operation:analyzeMorphology                用例 pos-001 没有对应的可执行测试 test_accept_pos_001
    ACC-002   block operation:analyzeMorphology                用例 pos-002 没有对应的可执行测试 test_accept_pos_002
    ACC-002   block operation:analyzeMorphology                用例 neg-001 没有对应的可执行测试 test_accept_neg_001
    ACC-002   block operation:analyzeMorphology                用例 neg-002 没有对应的可执行测试 test_accept_neg_002
  机读修复指令:
    - revert_out_of_scope: 回退所有不在影响集内的文件改动；需要新增目标就先改 config 的 targets 映射，不能直接落盘。
    - add_provenance_header: 在文件首部加入 SDD-PROVENANCE: delta=<id> generator=<id>@<version> 注释行。
    - align_to_contract: 删除契约未声明的字段；补齐必填字段。契约没有的字段一律不许出现。
    - generate_acceptance_tests: 为每条用例生成 test_accept_<case_id> 测试函数，命名必须与用例 id 一一对应。

======================================================================
C. 不稳定 Agent：同一上下文两次生成不同，应当被幂等规则拦住
======================================================================
  apply -> exit 3（文件未落盘）
  结论: BLOCKED   按规则: {'IDEM-001': 5}
    IDEM-001  block generated/contracts/analyzeMorphology.py   同一上下文的两次生成结果不一致，生成不可复现
    IDEM-001  block generated/docs/analyzeMorphology.md        同一上下文的两次生成结果不一致，生成不可复现
    IDEM-001  block generated/models/MorphologyRequest.py      同一上下文的两次生成结果不一致，生成不可复现
    IDEM-001  block generated/tests/test_accept_analyzeMorphology.py 同一上下文的两次生成结果不一致，生成不可复现
  机读修复指令:
    - stabilize_generation: 同一上下文两次生成的语义指纹必须一致；去掉时间戳、随机数与无序字典输出。

======================================================================
D. 换模型：生成者身份变化，不应污染契约语义判定
======================================================================
  check（契约语义）: {'breaking': 0, 'additive': 0, 'informational': 0}
  结论: PASS (warnings)   按规则: {'GEN-001': 1}
    GEN-001   warn  generator                                  生成者身份已变化，本次产物不应用于判定契约语义变更
  机读修复指令:
    - review_regeneration: 生成者身份变化不会污染契约 diff，但会带来大面积文本变化；应单独评审或整批重生成。
  结论：生成者漂移只记警告，不改变契约变更的判定结果。

======================================================================
E. 上下文超预算：装配阶段就该失败，而不是让模型硬读
======================================================================
  context -> exit 3
    实际 2903 字符 / 预算 2400，丢弃段 ['现有产物', '契约切片(部分)']
    CTX-001 上下文 2903 字符，超出预算 2400 → narrow_context: 只保留 delta 涉及的操作与同名模型，先丢弃 existing 段落，再截断 contract 切片。

======================================================================
F. 破坏性变更：新增必填字段，先被契约门禁拦住，--force 才放行
======================================================================
  check -> exit 2  {'breaking': 1, 'additive': 2, 'informational': 0}
  apply -> exit 2  基线是否推进: False
  apply --force -> exit 0
  Applied: 3 change(s) {'breaking': 1, 'additive': 2, 'informational': 0}, 5 artifact(s) written, guard PASS.

======================================================================
结论
======================================================================
  1. 规则以 JSON 声明、以求值器执行，结论二值且可复现，不依赖模型判断。
  2. 违规输出是 repair 指令（action + hint + subjects），Agent 可直接回灌自修。
  3. 生成者身份与契约指纹分开比对，换模型不会被误判成破坏性变更。
