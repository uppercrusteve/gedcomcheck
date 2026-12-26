# 上游来源与借用边界记录

## 来源元数据（只读自当日候选雷达 `radar/2026-12-27/scored.json` 快照）

| 字段 | 值 |
| --- | --- |
| fullName | `ItIsCuthNotCup/genealogy-agent-skills` |
| URL | https://github.com/ItIsCuthNotCup/genealogy-agent-skills |
| tier / score | B / 48.8 |
| reasons | `push<=3d`、`new`、`kw3`、`permissive` |
| stars | 61 |
| license | `apache-2.0` |
| pushedDays / createdDays | 0 / 0 |
| language | Python |
| description | Apache-2.0 AI agent skills & stdlib CLIs for deep primary-source genealogy (US 1950 Census/PHMC OCR, Southern Italian State Archives, Ulster-Scots/PRONI, surname reverse-engineering, GPS research) |

以上仅为本项目在候选雷达数据中的记录。本项目构建时没有重新抓取或审计上游仓库内容；上游后续变化不代表本仓库派生自其变更。slug `gedcomcheck` 的可用性由任务侧另行查重确认（本账号下 404 可用），与上游元数据无关。本项目未调用 GitHub、未推送、未发布。

## 借用了什么

- **仅借用抽象问题域**：族谱/家谱数据在进入研究或导入工具前需要质量校验、引用完整性检查与可复核的离线工具。
- **仅借用“零依赖 stdlib CLI、可测试、可离线运行”的产品形态取向**，该取向为通用工程实践，不来自上游具体实现。
- 上游的 Apache-2.0 许可与 stars 仅作为来源元数据如实记录。

## 没有借用/复制什么

- 没有下载、调用、fork、改编或复制上游或任何第三方的源代码、skills、CLI 实现、提示词、测试、工作流、配置、数据或文档原文。
- 没有复制 GEDCOM 5.5.1/7 规范原文；`gedcomcheck` 的解析、日期启发式、规则引擎、中文报告、测试与示例全部原创。
- 没有使用任何真实家谱数据、档案馆资料、Census/OCR 数据、姓氏数据或人物信息；`examples/example.ged` 为纯合成 fixture。
- 没有借用上游名称、品牌或图标作为本项目标识；本项目名称为 `gedcomcheck`。

## 问题域差异

| 上游（据雷达描述） | 本项目 |
| --- | --- |
| 面向深度原始史料研究的 agent skills 与 stdlib CLI | 面向 GEDCOM 文本文件的离线静态体检库/CLI |
| 涉及 Census/OCR、档案馆、姓氏等研究流程 | 不检索、不OCR、不推断；只检查 GEDCOM 行语法、结构、xref 与基础日期 |
| 研究辅助型 agent 工作流 | 确定性的静态检查器，退出码 0/1/2，可进 CI |

## 许可与关系

- 上游许可证（雷达记录）：**Apache-2.0**。
- 本项目许可证：**MIT**，版权 `uppercrusteve`（2026），见 `LICENSE`。
- 因未复制上游代码或素材，本项目为独立原创作品，不受上游版权条款约束；此处记录上游名称与许可证仅作出处说明与依赖边界澄清。
- 本项目与 `ItIsCuthNotCup/genealogy-agent-skills` 及其维护者**没有隶属、合作、赞助或背书关系**。
- 运行时零第三方依赖、不访问网络、不读取上游仓库。
