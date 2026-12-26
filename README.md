# gedcomcheck

[![CI](https://github.com/uppercrusteve/gedcomcheck/actions/workflows/ci.yml/badge.svg)](https://github.com/uppercrusteve/gedcomcheck/actions/workflows/ci.yml)

零依赖、离线的 GEDCOM 文本静态体检 CLI/库：给 `.ged` / `.gedcom` 族谱文件做结构、交叉引用、基础日期与常见子结构的启发式检查。

> **English TL;DR** — `gedcomcheck` is a zero-dependency Python 3.10+ static linter for text GEDCOM 5.5.1/7 files (UTF-8 / UTF-8-BOM, file or stdin). It checks line grammar, levels, HEAD/TRLR, xref syntax/uniqueness, dangling or type-mismatched pointers, basic DATE forms, and a few record heuristics. It is **not** a full GEDCOM conformance certifier, does **not** infer genealogy, and does **not** decode ANSEL. Exit codes: `0` clean/low-info only, `1` any high/medium finding, `2` input/argument error.

## 做什么

- 读取 **UTF-8 / UTF-8-BOM** 文本 `.ged` / `.gedcom`（文件或 stdin）；支持 CRLF / LF / CR 行尾。
- 解析每行 `level [xref] tag [value]`，检查 level 非负整数、首个有效逻辑行 level 为 0、相邻行 level 不能上升超过 1。
- 顶层结构：`HEAD` 必须且仅有一个并在最前；`TRLR` 必须且仅有一个并在最后；检测 TRLR 后的残留内容。
- `xref` 形式 `@...@`（`@` 之间非空、不含空白或 `@`）并全局唯一；检测非法形式、重复定义。
- 识别 `HEAD/TRLR/INDI/FAM/SOUR/NOTE/REPO/OBJE/SUBM`，并兼容 `SUBN`（5.5.1）与 `SNOTE`（7.x）；统计个体/家庭/来源/其他记录。
- 指针标签 `HUSB/WIFE/CHIL/SUBM/ANCI/DESI/ASSO/ALIA/FAMC/FAMS/SOUR/NOTE/OBJE/REPO`：检查已定义的 `@xref@` 引用、悬空引用、格式错误与目标类型不匹配（`HUSB/WIFE/CHIL→INDI`、`FAMC/FAMS→FAM` 等）。
- 启发式提醒：INDI 缺 `NAME`（medium）、FAM 没有 `HUSB/WIFE/CHIL` 任一成员（medium）、同一记录内重复出现通常唯一的标签（medium）、未知顶层记录类型（medium）、非 `_` 开头的未知标签（medium）；`_` 开头的自定义标签只报 **info** 并放行。
- 基础 `DATE` 检查：`日 MON YYYY`（含 `MON YYYY`、`YYYY`）、`ABT/BEF/AFT/EST/CAL/INT` 前缀、`BET ... AND ...` 范围；对明显坏日期（如 `32 FOO 2020`、`30 FEB 1900`）给 medium 提醒。支持 `FROM ... TO ...` 与括号自由文本短语作为宽松补充。
- 输出中文文本报告或 `--json`；退出码 `0/1/2`。

**不做**：家谱推断、亲缘关系推导、人物合并、完整 GEDCOM 5.5.1/7 规范认证、完整 schema/基数认证、ANSEL/Latin-1/UTF-16 转码、网络访问。

## 怎么跑

要求 Python 3.10+，运行时只用标准库，无需安装依赖。

```bash
# 在仓库根目录直接以模块运行（无需安装）
python -m gedcomcheck examples/example.ged
python -m gedcomcheck examples/example.ged --json

# 从 stdin 读取（省略路径或写 - 均可）
python -m gedcomcheck --json - < family.ged

# 可选：安装后使用 console script
python -m pip install .
gedcomcheck family.ged --json

# 离线单元测试（60 个 unittest 用例，无网络、无第三方包）
python -m unittest discover -s tests -v
```

PowerShell 如遇控制台中文乱码，可先执行 `chcp 65001` 或设置 `PYTHONUTF8=1`；重定向到文件时输出为 UTF-8。

### 退出码

| 退出码 | 含义 |
| --- | --- |
| `0` | 无 high/medium 发现；允许低优先级（low）或提示（info） |
| `1` | 至少一条 high 或 medium 发现（错误或警告都算；警告不是错误，但同样使退出码为 1） |
| `2` | 读取/参数错误、空输入、非 UTF-8 编码、UTF-16 BOM、NUL/二进制内容 |

`high` = 结构错误（如缺 HEAD/TRLR、坏 level、重复 xref）；`medium` = 质量问题警告（如悬空引用、缺 NAME、坏日期）；`low` / `info` 不影响退出码。

### JSON 输出

```json
{
  "tool": "gedcomcheck",
  "version": "0.1.0",
  "source": "family.ged",
  "exit_code": 1,
  "summary": {
    "records": 12,
    "individuals": 3,
    "families": 2,
    "sources": 1,
    "other": 6,
    "defined_xrefs": 10,
    "resolved_refs": 10,
    "unresolved_refs": 0,
    "max_depth": 2,
    "lines": 44
  },
  "findings": [
    {
      "code": "DANGLING_REFERENCE",
      "severity": "medium",
      "line": 5,
      "record": "@F1@",
      "tag": "HUSB",
      "message": "HUSB 引用了未定义的 xref @I9@（悬空引用）。",
      "suggestion": "确认目标记录是否缺失或 xref 大小写/拼写不一致；补全目标记录或修正引用。"
    }
  ],
  "limitations": ["…"]
}
```

`summary` 字段口径：

| 字段 | 含义 |
| --- | --- |
| `records` | level 为 0 的顶层记录数 |
| `individuals` / `families` / `sources` | tag 分别为 `INDI` / `FAM` / `SOUR` 的顶层记录数 |
| `other` | `records - individuals - families - sources`（含 HEAD、TRLR、NOTE、REPO、OBJE、SUBM、自定义/未知记录等） |
| `defined_xrefs` | 语法有效且全局去重后的 xref 定义数 |
| `resolved_refs` | 子级指针标签中出现且目标 xref 已定义的次数（目标类型不匹配仍计入 resolved，并另报类型提醒） |
| `unresolved_refs` | 子级指针标签中格式非法、为空（必填指针标签）或目标未定义的次数 |
| `max_depth` | 所有有效 level 中的最大值 |
| `lines` | 附加字段：物理行数（含空行） |

`findings` 每条含 `code`、`severity`、`line`、`record`、`tag`、`message`、`suggestion`；文件级或空行发现的 `record`/`tag` 可为 `null`。`line` 为 1 起始的物理行号。

## 检查规则与发现代码

| 代码 | 级别 | 触发条件与说明 |
| --- | --- | --- |
| `MALFORMED_LINE` | high | level 非数字、只有 level 缺 tag、xref 后缺 tag、tag 词法非法 |
| `NEGATIVE_LEVEL` | high | level 为负整数；仍会尽量解析其余字段，但不参与层级计算 |
| `FIRST_LINE_NOT_LEVEL0` | high | 首个有效逻辑行 level 非 0（跳空行后） |
| `LEVEL_JUMP` | high | 当前行 level 比上一有效行升高超过 1（level 回落不限制） |
| `MISSING_HEAD` / `HEAD_NOT_FIRST` / `DUPLICATE_HEAD` | high | 无 HEAD / 存在 HEAD 但首个顶层记录不是 HEAD / HEAD 多于一个 |
| `MISSING_TRLR` / `DUPLICATE_TRLR` / `CONTENT_AFTER_TRLR` | high | 无 TRLR / TRLR 多于一个 / 首个 TRLR 之后仍有非空行（空行仅报 low） |
| `INVALID_XREF` / `DUPLICATE_XREF` | high | xref 不是 `@...@` 形式 / xref 重复定义（首次定义行会在消息中给出） |
| `MALFORMED_POINTER` | medium | 必填指针标签值为空或不是合法 `@...@`；或 `SOUR/NOTE/OBJE` 呈指针形状但格式错误 |
| `DANGLING_REFERENCE` | medium | 指针标签引用的 `@xref@` 未定义 |
| `REFERENCE_TYPE_MISMATCH` | medium | 目标已定义但类型不符：`HUSB/WIFE/CHIL/ALIA/ASSO→INDI`，`FAMC/FAMS→FAM`，`SUBM→SUBM`，`SOUR→SOUR`，`NOTE→NOTE`，`OBJE→OBJE`，`REPO→REPO`；`ANCI/DESI` 只查存在性 |
| `INDI_MISSING_NAME` | medium | INDI 的直接子行（level 1）中没有 `NAME` |
| `FAM_EMPTY` | medium | FAM 的直接子行中没有 `HUSB/WIFE/CHIL` 任一标签（即使指针悬空也算有成员行；悬空另报） |
| `DUPLICATE_TAG` | medium | 同一 INDI 内 `SEX/BIRT/DEAT/BURI/CREM` 或同一 FAM 内 `MARR/DIV/DIVF/ENGA/MARB/MARC/MARL/MARS/ANUL` 重复出现（启发式基数提醒） |
| `UNKNOWN_RECORD` | medium | level 0 的 tag 既不在已识别记录类型中，也不是 `_` 开头的自定义标签 |
| `UNCOMMON_TAG` | medium | 非顶层 tag 不在本工具维护的常见 GEDCOM 5.5.1/7 标签清单中，且不是 `_` 自定义标签 |
| `INVALID_DATE` | medium | DATE 值不符合本工具支持的基础日期写法（启发式；消息内注明不验证全部历法） |
| `EMPTY_LINE` | low | 空行或仅空白行（会被跳过，不参与层级比较） |
| `LEADING_WHITESPACE` | low | 行首有多余空白；仍继续解析该行 |
| `CUSTOM_TAG` | info | 任意层级中以 `_` 开头的自定义记录/标签，放行不改退出码 |

补充约定：

- **可重复指针**：同一 INDI/FAM 可以多次出现同一指针标签（例如多个 `FAMC`/`FAMS`、多个 `CHIL`、多个 `HUSB`），不会触发 `DUPLICATE_TAG`。`NAME`、`NOTE`、`SOUR`、`OBJE`、`REPO` 等也不在重复基数提醒集合内。
- **`SOUR/NOTE/OBJE` 的内联文本**：只有值以 `@` 开头或结尾（指针形状）时才按引用校验；纯文本按内联 NOTE、HEAD 的 SOUR 系统描述或嵌入对象放行。`HUSB/WIFE/CHIL/SUBM/ANCI/DESI/ASSO/ALIA/FAMC/FAMS/REPO` 则必须是合法 `@...@` 指针。
- **层级 0 是记录定义**：`0 @R1@ REPO`、`0 @M1@ SUBM`、`0 @N1@ NOTE text` 等是记录本身，不按指针使用校验；只有子级行上的同名标签才作为引用。
- **DATE 支持范围**：`YYYY`、`MON YYYY`、`DAY MON YYYY`（英文月份 `JAN..DEC`，大小写不敏感）、`ABT/BEF/AFT/EST/CAL` 前缀、`INT <日期> (<短语>)`、`BET <日期> AND <日期>`；宽松补充 `FROM ... TO ...`、`FROM <日期>`、`TO <日期>`、整体括号自由短语 `(circa 1800)`。公历月份天数与闰年只做基础判断；**不验证全部历法**（儒略历、希伯来历、法国共和历、双日期、`@#D...@` 历法转义等未覆盖），也不保证覆盖所有 GEDCOM 版本允许的日期写法。无法识别时会 medium 提醒并请人工核对。
- **`UNCOMMON_TAG` 是启发式**：标签白名单覆盖常见 5.5.1/7 结构但非穷尽；真实文件中的合法冷门标签可能被提醒。检查器不会因此把它当解析错误，也不会中断扫描。

## 作为库使用

```python
from gedcomcheck import check_text, check_bytes, check_file, render_json, GedcomInputError

report = check_file("family.ged")            # 或 check_text(text) / check_bytes(bytes)
print(report.exit_code)                      # 0 / 1（输入错误会抛异常，由调用方映射到 2）
print(report.summary.records, report.summary.unresolved_refs)
for finding in report.findings:
    print(finding.code, finding.severity, finding.line, finding.message)
payload = report.to_dict()                   # 与 --json 相同的结构
```

- `check_text(text, source="<memory>")` / `check_bytes(data, source="<memory>")` / `check_file(path)`。
- 空文本/空白输入、非法 UTF-8、UTF-16 BOM、NUL、二进制输入抛 `GedcomInputError`；`check_file` 的读取失败抛 `OSError`，CLI 捕获两者并返回 2。
- 扫描是单遍为主的线性处理（O(n) 行数，指针查表 O(1) 均摊），不递归、不执行文件内任何内容、不访问网络。

## 上游

本项目源于 2026-12-27 夜班研发候选任务，问题域参考当日候选雷达快照中的 [ItIsCuthNotCup/genealogy-agent-skills](https://github.com/ItIsCuthNotCup/genealogy-agent-skills)：Apache-2.0、61 stars、B 档，面向家谱原始史料的 agent skills 与 stdlib CLI。**只借用“族谱文件/家谱数据质量校验”这一抽象问题域**，没有下载、调用、fork 或复制上游的代码、skills、提示词、测试、数据或文档原文；本项目也不做 Census/OCR/档案馆检索/姓氏反推。完整元数据与边界见 [upstream.md](upstream.md)。

## 许可

本项目以 **MIT License** 发布，版权归 `uppercrusteve`（2026），全文见 [LICENSE](LICENSE)。上游记录的许可证为 Apache-2.0；本项目不包含上游代码或素材，因此不沿用其版权条款，仅在 `upstream.md` 中如实记录来源元数据。本项目与上游作者及仓库无隶属、合作、赞助或背书关系。

## 原创

- `gedcomcheck/` 下的解析器、日期启发式、规则引擎、报告与 CLI，`tests/` 下 60 个 `unittest` 用例，`examples/` 下的合成 fixture，以及全部中文文档均为本项目从零原创编写。
- 未复制任何 GEDCOM 规范原文、第三方库或上游代码；GEDCOM 是族谱数据交换格式，本项目仅按任务约定实现常见结构的启发式校验。
- `examples/example.ged` 是为测试与演示手写的**纯合成数据**（姓名“Li Lei /测试/”等为虚构占位），不包含真实人物、真实家庭或真实史料，也不来自上游或任何数据集。
- 运行时零第三方依赖；开发与 CI 也不依赖 pytest 或网络服务（仅用标准库 `unittest`）。

## 诚实边界

- **不是完整 GEDCOM 5.5.1/7 规范认证**：不验证全部标签、全部层级允许关系、全部基数约束、编码声明、头部版本一致性、排序、URI/扩展规范等。未发现 high/medium 不等于文件一定通过任何第三方导入器。
- **不做家谱推断**：不推断亲缘关系、不根据日期/姓氏/地点合并人物、不检查家庭生物学一致性；只检查静态结构与引用形态。
- **编码边界**：只接受并严格解码 UTF-8 / UTF-8-BOM 文本；不解码、不转换 ANSEL（也不转换 Latin-1、UTF-16、GBK 等）。即使文件头写 `CHAR ANSEL`，本工具也不会按 ANSEL 解码：纯 ASCII 部分可能被当作 UTF-8 读取，非 ASCII 字节会解码失败（退出码 2）。需要先由外部工具转码为 UTF-8。
- **日期检查是启发式**：仅覆盖常见公历写法；不验证全部历法、双日期、历法转义或自由文本语义。括号短语会被接受但不会核对内容。
- **标签/基数提醒是启发式**：`UNCOMMON_TAG`、`DUPLICATE_TAG` 基于保守清单，可能对合法冷门扩展或 GEDCOM 7 的宽松基数产生提醒；`_` 自定义标签永远只报 info。
- **ANCI/DESI** 只检查目标存在，不强制目标类型；`SOUR/NOTE/OBJE` 的纯文本值不被当作指针。
- **未发布**：本仓库仅本地交付，未推送到 GitHub、未调用发布接口；CI 徽章指向预期仓库 `uppercrusteve/gedcomcheck`，在首次推送并运行 Actions 前可能显示未知/不可用。本地验证以 `python -m unittest discover -s tests -v` 为准。

## 开发与 CI

- CI 工作流：[.github/workflows/ci.yml](.github/workflows/ci.yml)，在 Python **3.10 / 3.12 / 3.13** 上运行 60 个离线单元测试与 CLI 冒烟测试（合法示例退出 0、悬空引用退出 1）。
- 权限最小化：工作流级与 job 级 `permissions: contents: read`，checkout 设置 `persist-credentials: false`；带 `timeout-minutes: 10`、`concurrency` 取消过期运行；不使用 secrets、不发布。
- 本地同样可运行：`python -m unittest discover -s tests -v`。
