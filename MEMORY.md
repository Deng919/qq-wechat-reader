# QQ / WeChat Reader 开发交接

更新于 2026-12-24。配置和使用见 [README](README.md)。

- Python 模块与 QQ Digest 应用分离。数据入口为可读取的 QQ 本地来源和已经存在的微信上游 SQLite 归档。
- `ReaderService` 处理单群和所有来源的导入。按来源和群保存游标，按消息身份去重。失败隔离到来源或群。
- `MessageStore` 保存独立原始消息。MCP 查阅和补导共用这份归档，Python 可用 `MessageStore.read` 回放。`qq_wechat_reader.worker` 是 CLI 和 Windows 计划共用的归档循环入口。
- v0.2.3 包含 `discover_source_groups`、`add_group` 和统一归档工作器。新增范围按来源、账号和群保存在 `reader_group_enrollments`，与配置的 `group_ids` 合并，正在运行的导入器下一轮生效。QQ 使用可读群目录，微信只启用已有绑定的归档来源。重复添加幂等，未设置 `group_ids` 时保持默认全选。工作器、读取器与 MCP 专项通过，覆盖候选查询、添加、重复添加、后台下一轮导入和锁超时状态。
- 2026-12-15 流程审计补齐失败定位闭环。`ReaderService.sync_all` 会返回已配置但不在当前 QQ 群目录中的群，工作器在 `collection-status.json` 保存 `failed_groups` 明细，MCP 的 `start_archive_import` 透传该明细。历史归档保留，配置不会自动删除。
- Windows 计划可运行 `run_reader_archive_task.py`。`start_archive_import()` 启动独立入库计划并返回上一轮结果。`start_collection(platform)` 单独管理上游：微信用已配置的 `QQDigest-WeChatArchive` 计划；QQ 用 `QQWeChatReader-QQUpstream` 计划（配置 `qq_windows_task`），由 `run_qq_upstream_task.py` / `qq_upstream.py` 复用现成的 `qq_digest.refresh.refresh_database` 刷新各 QQ 来源的 `db_dir` 可读快照，写 `qq-upstream-status.json`，不启动 QQ Digest 应用。QQ 上游仍需 QQ 客户端运行；`QQWeChatReader-ArchiveImport` 再把快照导入独立库。
- 2026-12-24 `pipeline_lock.py` 用 `collection.lock` 独占串行上游刷新和读取器的一轮导入。此前读间隔改成 60 秒后，读取器打开快照时发布的 `os.replace` 会遇到 Windows PermissionError；加锁后上游全程持锁，读取器等锁释放再 collect，连续多轮刷新成功。`run_reader_archive_task.py` 的循环改为 `collect_once()` + 锁 + 原有 `record`。
- 2026-12-24 查明 `nt_msg.db` 的 quick_check 是 NTQQ 布局误报，不是损坏或 schema 变化：NTQQ 在 SQLite 前有 1024 字节私有头，物理 1 GiB 锁页对应逻辑第 262144 页，而标准 SQLite 仍按 262145 计算，于是报 `Page 262144: never used`、`2nd reference to page 262145`，索引条目错是连锁结果（QQBackup 讨论 #92）。`ntqq_sqlite.py` 在上游 `_refresh_source` 期间用 SQLite C API `sqlite3_test_control(SQLITE_TESTCTRL_PENDING_BYTE, 0x40000000-1024)` 临时恢复正确锁页号，结束后还原。实测刷新 19 个数据库成功、`files_failed=0`，`nt_msg.db` 已更新为新快照；读取器默认 pending byte 也能执行 `_scan_metadata`。
- 用 `python -m pytest tests/test_qq_wechat_reader.py tests/test_qq_upstream.py tests/test_reader_archive_mcp.py` 验证独立读取、QQ 上游、MCP 查询、按群补导及按需下载。MCP 专项需要安装 `.[mcp,test]`。真实环境的本机状态由使用者的来源和 Windows 任务决定。
