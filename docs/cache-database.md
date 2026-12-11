# PostgreSQL 答案缓存

缓存通过 `CacheDAO` 优先读取 PostgreSQL。表 `public.answer_cache` 保存题目原文、答案、`verified` 复核状态和更新时间；SHA-256 主键允许索引任意长度的题目。

将根目录的 `cache_database.ini.example` 复制到 `data/cache_database.ini` 并填写本地连接信息。`data/` 被 Git 忽略，不应提交真实密码。可用 `CACHE_DATABASE_CONFIG` 环境变量指定其他配置路径。没有配置或 `enabled = false` 时只使用 JSON。

```bash
uv sync --frozen
uv run --frozen python -m api.cache_store
```

此命令在一个数据库事务中导入当前目录的 `cache.json`。旧字符串答案的 `verified` 为 `false`，已有的复核状态保留。重复导入保留数据库已有答案。首次读写也会自动导入旧缓存。

JSON 文件继续作为本地镜像。更新先原子写入 JSON，标记 `pending = true`；数据库提交后标记清除。数据库不可用时读取镜像、将新答案保存在镜像，恢复后先同步待更新答案。跨进程文件锁避免并行答题覆盖 JSON。数据库连接失败后退避 5 秒，日志只报告降级与恢复，不输出连接密码。

迁移完成后重启后端进程以加载新实现。正在运行的旧进程仍会使用其原来的 JSON 实现，应等学习任务结束后重启。

数据库集成测试使用本地配置连接，在随机命名的临时 schema 内运行并清理，不写入正式 `answer_cache`。无本地配置时这些测试会跳过。
