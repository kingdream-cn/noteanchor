<div align="center">

<img src="packaging/debian/noteanchor.svg" width="84" height="84" alt="NoteAnchor Logo" />

# NoteAnchor 锚记

**轻量级 Ubuntu 桌面便签与每日任务提醒工具**

把每日待办、循环提醒和随手备忘牢牢锚定在你的 Linux 桌面上

[![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white)](#快速安装与使用)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#本地开发与发版)
[![PyQt5](https://img.shields.io/badge/UI-PyQt5-41CD52?logo=qt&logoColor=white)](#实测指标)
[![CI](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml/badge.svg)](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[项目概述](#-项目概述) · [项目截图](#-项目截图) · [核心特性](#-核心特性) · [实测指标](#-实测指标) · [快速安装](#-快速安装与使用) · [本地开发](#-本地开发与发版)

</div>

---

## 📖 项目概述

**NoteAnchor 锚记（`noteanchor`）** 是一款专为 Ubuntu 桌面设计的开源轻量便签与每日任务提醒应用。项目基于 **Python 3 + PyQt5** 构建，直接复用 Ubuntu 系统运行库，不打包庞大的 Electron/Chromium 内核，做到极低内存常驻与超小 `.deb` 安装包，方便个人长期开机常驻及团队内一键分发安装。

- 🎯 **专注日常高频场景**：将「待办清单」「普通便签」「定时/每日循环提醒」融合在左侧彩色多标签卡片中，打开桌面就能敲字记录。
- ⚓ **贴合 Linux 桌面习惯**：X11 下默认贴靠桌面底层、不占任务栏 Dock，随时一键切换置顶与位置锁定；Wayland 下自动检测并平稳降级，绝不报错闪退。
- 📦 **团队开箱即用**：纯本地单机运行（免登录、零服务器依赖），推送版本 tag 后由 **GitHub Actions** 自动测试、实装验包并发布 `.deb` 到 Releases。

> 💡 **适合人群**：使用 Ubuntu 桌面环境的开发者、科研人员、算法/工程团队，以及想在 Linux 上寻找类似「好用便签」轻量桌面每日任务工具的用户。

---

## 📸 项目截图

| 待办清单（晴空蓝 · 拖拽排序与定时提醒） | 护眼深灰主题（暗色桌面适配） |
| :---: | :---: |
| <img src="docs/screenshots/todo-light.png" width="380" alt="待办清单晴空蓝" /> | <img src="docs/screenshots/todo-dark.png" width="380" alt="护眼深灰主题" /> |

| 普通文字便签（丁香紫 · 自动保存） | 循环提醒规则 & 居中强提醒弹窗 |
| :---: | :---: |
| <img src="docs/screenshots/note-lavender.png" width="380" alt="普通文字便签" /> | <img src="docs/screenshots/reminder-system.png" width="380" alt="提醒配置与居中强提醒弹窗" /> |

| 全局快搜 & 全部提醒汇总（`Ctrl+F`） | 误删 5 秒撤销悬浮条（防手滑误删） |
| :---: | :---: |
| <img src="docs/screenshots/search-reminders.png" width="380" alt="全局搜索与提醒汇总" /> | <img src="docs/screenshots/undo-toast.png" width="380" alt="误删5秒撤销提示条" /> |

---

## ✨ 核心特性

- **🗂️ 左侧彩色多标签**：支持按需新建「待办清单」或「普通便签」，提供 6 套马卡龙浅色 + 1 套护眼深灰主题；支持**上下直拖排序**与**鼠标滚轮快速切换标签**，每张便签独立换色、支持窗口透明度与字号调节。
- **✅ 待办管理与防误删**：回车极速新增、双击行内编辑、按住左侧 `⋮⋮` 手柄或任务文字上下自由拖拽排序；删除或批量清理已完成任务后弹出 **5 秒撤销悬浮条**，不怕手滑误删；已完成任务自动沉底并自动保护每日循环任务。
- **🔍 全局快搜与提醒汇总（`Ctrl+F`）**：支持一键跨全部便签和待办检索关键词，提供 `全部 / 仅提醒 / 待完成` 筛选标签，按触发时间顺序汇总所有已设提醒，点击直达对应便签页。
- **⏰ 本地时间循环提醒**：支持 `仅一次 / 每天 / 工作日（周一至五） / 每周指定天`；循环任务每日零点自动重置未勾选（支持电脑跨夜关机后次日开机补重置）。
- **🔔 轻量通知 + 可选强提醒**：默认发送 Ubuntu 原生桌面通知与可选轻提示音；关键任务可开 **强提醒**，到点弹出桌面居中提醒窗，支持 `标记完成` / `稍后 10 分钟` / `知道了`。
- **⚓ 桌面锚定与托盘状态摘要**：X11 下支持贴桌面底层 / 悬浮置顶一键切换、位置锁定防误拖；Wayland 会话自动识别（含 XWayland）并安全降级为常规窗 + 顶部托盘；**托盘悬浮提示与菜单顶部实时展示剩余待办数及下一次提醒时间**。
- **🛡️ 防死锁与数据自愈**：采用内核级 `fcntl.flock` 单实例锁（崩溃/`kill -9` 自动释放无残留）+ 原子写入（`tmp + fsync + os.replace`）+ 滚动备份；若主数据文件损坏，自动保留 `.corrupted` 现场并回滚恢复最近一份有效备份。

---

## 📊 实测指标

以下数据在 **Ubuntu 24.04.5 LTS（GNOME + X11）** 真机环境下实测测得：

| 指标项 | 实测结果 | 说明 |
| :--- | :--- | :--- |
| **`.deb` 安装包体积** | **~42 KB** | 复用 Ubuntu 官方源 `python3-pyqt5`，`apt` 自动补全依赖 |
| **进程私有内存 (`RssAnon`)** | **~34 MB** | 摊算系统共享库 `PSS` 约 68 MB，远低于 Electron 应用 |
| **静默期调度开销** | **事件驱动零轮询** | 单次 `QTimer` 精准唤醒 + systemd-logind D-Bus 休眠恢复重检 |
| **X11 / Wayland 兼容** | **双会话安全适配** | X11 支持贴桌面底层；Wayland 自动禁用受限项并提示，其余功能完整可用 |
| **自动化测试** | **20/20 通过** | 覆盖存储自愈、跨天重置、循环调度、单实例锁、Wayland 降级、拖拽排序、搜索与撤销 |

---

## 🚀 快速安装与使用

### 1. 团队成员一键安装（推荐）

前往本仓库右侧 **[Releases](https://github.com/kingdream-cn/noteanchor/releases)** 页面下载最新的 `noteanchor_<version>_all.deb`，在终端执行：

```bash
sudo apt install ./noteanchor_0.2.0_all.deb
```

> ⚠️ 请使用 `sudo apt install ./xxx.deb`（而不是裸用 `dpkg -i`），`apt` 会自动从 Ubuntu 官方源安装 `python3-pyqt5`、`python3-pyqt5.qtsvg`、`libnotify-bin` 等运行依赖。

### 2. 启动与日常操作

- 安装完成后，按 `Super` 键在应用菜单搜索 **NoteAnchor 锚记** 即可启动，或在终端运行 `noteanchor &`。
- **开机自启**：点击右上角 `☰` 菜单或顶部托盘图标，勾选 **「开机自动启动」** 即可。
- **数据备份**：菜单内支持一键 **导出 / 导入 JSON 备份**，换电脑可无缝迁移。

### 3. 可选：绑定全局快捷键随时呼出 / 隐藏

打开 Ubuntu **设置 → 键盘 → 查看和自定义快捷键 → 自定义快捷键**，添加一条记录：

- **名称**：显示 / 隐藏 NoteAnchor 锚记
- **命令**：`noteanchor --toggle`
- **快捷键**：例如 `Super + Shift + N`

---

## 🛠️ 本地开发与发版

```bash
# 1. 克隆仓库并直接从源码运行
git clone https://github.com/kingdream-cn/noteanchor.git
cd noteanchor
./scripts/run_dev.sh

# 2. 运行全部单元测试
pytest -v

# 3. 本地一键构建 .deb 安装包（产物位于 dist/）
./scripts/build_deb.sh
```

### 发布新版本（自动触发 GitHub Actions）

更新 `src/noteanchor/__init__.py` 与 `pyproject.toml` 中的版本号并提交后，推送 `v*` 标签即可自动跑完测试、在干净的 Ubuntu 24.04 环境中实装验包，并自动生成 GitHub Release：

```bash
git tag v0.2.0
git push origin main --tags
```

---

## 📁 项目结构与本地数据

```text
noteanchor/
├── src/noteanchor/
│   ├── app.py               # 主入口、CLI (--toggle/--show/--hide) 与零轮询信号退出
│   ├── models.py            # 数据模型、严格 Schema 校验与预留同步字段
│   ├── storage.py           # 原子写入、滚动快照备份与主文件损坏自动恢复
│   ├── search.py            # 跨标签关键词检索与全部定时提醒汇总
│   ├── recurrence.py        # 本地时间循环规则、跨天/跨夜自动重置与托盘状态摘要
│   ├── scheduler.py         # 事件驱动定时器、休眠恢复监听、系统通知与提示音
│   ├── single_instance.py   # 内核 fcntl.flock 单实例锁 + QLocalServer IPC
│   ├── window_manager.py    # 真实 X11/Wayland 会话识别与 X11 贴桌面底层控制
│   ├── autostart.py         # XDG 开机自启管理
│   └── ui/                  # 主窗口、左侧彩色标签栏、可拖拽待办、便签、强提醒与托盘
├── packaging/debian/        # .deb 元数据、桌面菜单入口与 SVG 图标
├── scripts/                 # build_deb.sh / run_dev.sh
├── docs/screenshots/        # README 实测截图
├── tests/                   # pytest 单元测试（含真实鼠标拖拽排序测试）
└── .github/workflows/       # GitHub Actions 测试 + 打包 + 实装验包 + 自动发版
```

- **本地数据文件**：`~/.local/share/noteanchor/data.json`
- **自动滚动备份**：`~/.local/share/noteanchor/backups/`
- **开机自启入口**：`~/.config/autostart/noteanchor.desktop`

---

## 🗺️ 迭代路线

- [x] 删除任务后增加 5 秒底部「撤销删除」防误操作提示条（v0.2.0）
- [x] 左侧彩色标签页支持鼠标直接拖拽排序与滚轮切换（v0.2.0）
- [x] 顶部托盘悬浮提示与菜单实时展示剩余待办数与下一次提醒时间（v0.2.0）
- [x] 支持 `Ctrl+F` 快速检索全部便签与待办任务及提醒汇总（v0.2.0）
- [ ] 基于预留的 `id / updated_at / deleted_at` 字段扩展可选团队同步能力（v0.3.0）

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎自用、二次定制与团队内部分发。
