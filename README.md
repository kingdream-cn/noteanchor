# NoteAnchor 锚记 (`noteanchor`)

轻量级 Ubuntu 桌面便签与每日任务提醒工具，基于 **Python 3 + PyQt5** 构建，复用 Ubuntu 系统运行库，常驻内存低（约 35–48 MB）、零服务器依赖、支持打包 `.deb` 一键分发给团队成员。

## 核心特性

- **左侧彩色多标签栏**：支持新建「待办清单」与「普通便签」两种标签页，右键支持重命名、切换配色、上下排序与删前确认。
- **待办与提醒合一**：
  - 回车极速新增（按录入顺序自然排列）、支持鼠标拖拽自由排序（带实时插入线与悬浮预览）、双击行内编辑、勾选后自动沉底并支持一键清理已完成的一次性任务（自动保护每日循环任务）。
  - 支持 `仅一次` / `每天` / `工作日(周一至五)` / `每周指定星期` 定时提醒。
  - **跨天自动重置**：循环任务每日本地零点自动恢复未勾选（支持电脑跨夜关机后次日开机补重置）。
  - **双提醒模式**：默认走 Ubuntu 系统原生桌面通知 + 可选轻提示音；关键任务可开 **强提醒**，到点弹出桌面居中提醒窗（支持 `标记完成` / `稍后 10 分钟` / `知道了`）。
- **贴合 Ubuntu 桌面习惯**：
  - **X11 会话**：默认贴在桌面底层（不遮挡浏览器/IDE、不占底部 Dock、跨工作区常驻），一键切换「悬浮置顶」与「位置锁定」。
  - **Wayland 会话**：启动时自动检测真实会话（兼容 XWayland 场景），自动禁用受限的“贴桌面底层”并给出明确提示，平稳降级为常规窗口 + 顶部托盘模式，绝不硬跑报错。
  - **顶部状态栏托盘**：一键显示/隐藏、快速记录待办、切换窗口模式、开关开机自启。
- **高可靠工程细节**：
  - **内核级单实例锁**：使用 `$XDG_RUNTIME_DIR/noteanchor.lock`（`fcntl.flock`）+ `QLocalServer` IPC，进程异常退出或 `kill -9` 后内核自动释放锁、自动清理残留 socket，杜绝死锁。
  - **防损数据持久化**：本地 JSON（`~/.local/share/noteanchor/data.json`）采用 `tmp + fsync + os.replace` 原子写入与滚动快照备份；若主文件损坏或 Schema 校验失败，会自动保留现场 `.corrupted` 文件并回滚恢复最近一份有效备份。
  - **低功耗事件调度**：单次 `QTimer` 精准唤醒 + 休眠恢复（systemd-logind D-Bus `PrepareForSleep`）自动重算，无高频轮询。

---

## 团队安装方式（Ubuntu 24.04 / 22.04）

从本仓库的 **Releases** 页面下载最新的 `noteanchor_<version>_all.deb`，在终端执行：

```bash
sudo apt install ./noteanchor_0.1.0_all.deb
```

> 请使用 `sudo apt install ./xxx.deb`（而不是裸用 `dpkg -i`），`apt` 会自动从 Ubuntu 官方源补全 `python3-pyqt5`、`python3-pyqt5.qtsvg`、`libnotify-bin` 等运行依赖。

安装完成后即可在应用菜单搜索 **NoteAnchor 锚记** 启动，或在终端直接运行：

```bash
noteanchor
```

### 可选：绑定全局快捷键唤出/隐藏

打开 Ubuntu **设置 → 键盘 → 查看和自定义快捷键 → 自定义快捷键**，添加一条命令：

- **名称**：唤出 NoteAnchor 锚记
- **命令**：`noteanchor --toggle`
- **快捷键**：例如 `Super + Shift + N`

---

## 本地开发与构建 `.deb`

### 从源码直接运行

```bash
./scripts/run_dev.sh
```

### 运行单元测试

```bash
pytest -v
```

### 本地构建 `.deb` 安装包

```bash
./scripts/build_deb.sh
# 生成产物：dist/noteanchor_0.1.0_all.deb
```

### 发布新版本给团队（自动触发 GitHub Actions）

更新 `src/noteanchor/__init__.py` 与 `pyproject.toml` 中的版本号并提交后，推送版本标签即可自动跑测试、验包并发布到 GitHub Releases：

```bash
git tag v0.1.0
git push origin main --tags
```

---

## 数据位置与备份

- 主数据文件：`~/.local/share/noteanchor/data.json`
- 自动滚动备份：`~/.local/share/noteanchor/backups/`
- 开机自启文件：`~/.config/autostart/noteanchor.desktop`
- 软件右上角菜单与顶部托盘均支持一键 **导出 / 导入 JSON 备份**。
