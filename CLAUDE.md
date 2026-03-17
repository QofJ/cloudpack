# Cloudpack

定时打包压缩文件夹并备份到云存储的 CLI 工具。

## 项目定位

- 命令行备份工具，可发布到 AUR 等包管理器
- 目标用户：Linux 桌面/服务器用户

## 技术栈

| 组件 | 选择 | 说明 |
|------|------|------|
| 语言 | Python 3.11+ | 丰富的库支持 |
| 依赖管理 | uv | 快速、现代 |
| CLI 框架 | typer | 类型提示友好 |
| 配置格式 | TOML | Python 内置支持 |
| 云存储 | Google Drive（首发） | 后续扩展其他 |
| 定时任务 | systemd timer | Linux 系统集成 |
| 备份格式 | .tar.zst | 压缩率好，速度快 |
| 加密 | 不加密 | 简单直接 |
| GDrive 认证 | OAuth 桌面流程 | 弹出浏览器授权 |

## 核心功能

- [ ] 指定存储服务提供商
- [ ] 指定云端 base 目录
- [ ] 选择本地目录（云端默认同名）
- [ ] 定时备份
- [ ] 默认保存 n 个版本的备份
- [ ] 列出云端的备份列表
- [ ] 从云端恢复

## CLI 设计（草案）

```bash
cloudpack init                    # 初始化配置
cloudpack backup <path>           # 手动备份
cloudpack list <path>             # 列出备份
cloudpack restore <path> [version] # 恢复
cloudpack schedule <path> <cron>  # 设置定时
cloudpack config                  # 查看配置
```

## 项目结构

```
cloudpack/
├── src/cloudpack/
│   ├── __init__.py
│   ├── cli.py          # typer 入口
│   ├── config.py       # TOML 配置
│   ├── backup.py       # 压缩逻辑
│   ├── storage/
│   │   ├── __init__.py
│   │   └── gdrive.py   # Google Drive 实现
│   └── scheduler.py    # systemd timer 生成
├── pyproject.toml
├── CLAUDE.md
└── README.md
```

## 代码规范

- 使用 ruff 进行 linting 和 formatting
- 类型注解必须
- 函数和类要有 docstring（重要逻辑）

## 发布目标

- [ ] PyPI
- [ ] AUR
