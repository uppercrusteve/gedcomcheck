# 示例文件

`example.ged` 是为离线单元测试与 CLI 演示手写的合成 fixture：

- 覆盖 HEAD、INDI、FAM、SOUR、NOTE、REPO、OBJE、SUBM、TRLR 及常见指针/日期写法；
- 不包含任何真实人物、真实家庭或真实来源，也不来自上游 `ItIsCuthNotCup/genealogy-agent-skills`；
- 使用 UTF-8（无 BOM）与 LF；测试中会另行构造 UTF-8 BOM + CRLF 变体验证解码边界；
- 预期 `python -m gedcomcheck examples/example.ged` 无发现并以退出码 0 结束。
