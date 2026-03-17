# cloudpack

定时打包压缩文件夹并备份到云存储的 CLI 工具。

## 功能

- 压缩文件夹为 `.tar.zst` 格式（高压缩比、快速）
- 上传到 Google Drive
- 版本管理（保留最近 N 个备份）
- 通过 systemd timer 定时执行
- 从云端恢复备份

## 安装

```bash
# 使用 uv 安装
uv pip install .

# 或从源码安装
git clone https://github.com/yourusername/cloudpack.git
cd cloudpack
uv pip install -e .
```

## 快速开始

```bash
# 1. 初始化配置并认证 Google Drive
cloudpack init

# 2. 备份文件夹
cloudpack backup ~/Documents

# 3. 查看云端备份列表
cloudpack list ~/Documents

# 4. 从云端恢复
cloudpack restore ~/Documents

# 5. 设置定时备份（每天凌晨 2 点）
cloudpack schedule ~/Documents "0 2 * * *"

# 6. 查看所有定时任务
cloudpack timers

# 7. 查看配置
cloudpack config
```

## Google Drive 认证

首次使用需要设置 Google Drive API 凭证：

1. 访问 [Google Cloud Console](https://console.cloud.google.com/)
2. 创建新项目或选择现有项目
3. 启用 Google Drive API
4. 进入 "Credentials" 创建 OAuth 2.0 Client ID
   - 应用类型：Desktop app
5. 下载凭证 JSON 文件
6. 保存到 `~/.config/cloudpack/credentials.json`

运行 `cloudpack init` 后会自动打开浏览器进行授权。

## 配置

配置文件位于 `~/.config/cloudpack/config.toml`：

```toml
[default]
provider = "gdrive"
base_dir = "cloudpack"
keep_versions = 5

[paths."/home/user/Documents"]
enabled = true
schedule = "0 2 * * *"
```

## CLI 命令

| 命令 | 说明 |
|------|------|
| `cloudpack init` | 初始化配置并认证 |
| `cloudpack backup <path>` | 手动备份 |
| `cloudpack list <path>` | 列出云端备份 |
| `cloudpack restore <path> [version]` | 恢复备份 |
| `cloudpack schedule <path> <cron>` | 设置定时备份 |
| `cloudpack unschedule <path>` | 移除定时备份 |
| `cloudpack timers` | 列出所有定时任务 |
| `cloudpack config` | 查看配置 |

## Cron 表达式

使用标准 5 字段 cron 表达式：

```
分钟 小时 日 月 星期
```

示例：
- `0 2 * * *` - 每天凌晨 2 点
- `0 */6 * * *` - 每 6 小时
- `0 9 * * 1-5` - 周一到周五早上 9 点

## 开发

```bash
# 安装开发依赖
uv pip install -e ".[dev]"

# 运行 linting
ruff check .

# 运行格式化
ruff format .
```

## License

MIT
