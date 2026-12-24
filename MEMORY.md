# QQ / WeChat Reader 开发交接

更新于 2026-12-15。配置和使用见 [README](README.md)。

- Python 模块与 QQ Digest 应用分离。数据入口为可读取的 QQ 本地来源和已经存在的微信上游 SQLite 归档。
- `ReaderService` 处理单群和所有来源的导入。按来源和群保存游标，按消息身份去重。失败隔离到来源或群。
- `MessageStore` 保存独立原始消息。MCP 查阅和补导共用这份归档，Python 可用 `MessageStore.read` 回放。
- Windows 计划可运行 `run_reader_archive_task.py`。`start_archive_import()` 启动独立入库计划并返回上一轮结果。`start_collection(platform)` 单独管理上游，支持已配置微信任务，QQ 上游未接入时明确返回未配置。首次部署需自行提供可读来源。
- 用 `python -m pytest tests/test_qq_wechat_reader.py tests/test_reader_archive_mcp.py` 验证独立读取、MCP 查询、按群补导及按需下载。MCP 专项需要安装 `.[mcp,test]`。真实环境的本机状态由使用者的来源和 Windows 任务决定。
