<div align="center">

<img src="packaging/debian/noteanchor.svg" width="84" height="84" alt="NoteAnchor Logo" />

# NoteAnchor 锚记

**轻量级 Ubuntu 桌面便签与每日任务提醒工具（v0.4.0）**

把今日待办、明日计划、长期任务进度、循环提醒与每日总结牢牢锚定在你的 Linux 桌面上

[![Release](https://img.shields.io/github/v/release/kingdream-cn/noteanchor?color=4F7DF3&label=Release)](https://github.com/kingdream-cn/noteanchor/releases/latest)
[![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white)](#-快速安装与升级)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#-本地开发与发版)
[![PyQt5](https://img.shields.io/badge/UI-PyQt5-41CD52?logo=qt&logoColor=white)](#-实测指标)
[![CI](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml/badge.svg)](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[项目概述](#-项目概述) · [v0.4.0 新特性](#-v040-明日任务与长期进度条) · [项目截图](#-项目截图) · [快捷操作](#-快捷操作速查) · [实测指标](#-实测指标) · [快速安装](#-快速安装与升级) · [本地开发](#-本地开发与发版)

</div>

---

## 📖 项目概述

**NoteAnchor 锚记（`noteanchor`）** 是一款专为 Ubuntu 桌面打造的开源轻量便签与每日任务提醒工具。项目基于 **Python 3 + PyQt5** 开发，直接复用 Ubuntu 系统运行库，不捆绑臃肿的 Electron/Chromium 内核，实现超低内存常驻与 **~55 KB** 轻量 `.deb` 安装包，方便个人长期开机自启，也适合团队内部一键分发统一使用。

- 🎯 **高频效率一体化**：将「今日待办」「明日计划」「长期任务进度条」「普通便签」「循环提醒」「全局快搜」与「每日/每周总结草稿」收拢在一套轻量工作流中，桌面随手即写。
- ⚓ **深度适配 Ubuntu 桌面**：X11 下默认贴靠桌面底层、不占底部 Dock 栏，支持一键置顶与位置锁定；Wayland（含 XWayland）启动自动识别并平稳降级，绝不报错闪退。
- 🛡️ **稳定可靠的本地工程设计**：纯本地免登录运行，内置内核级 `flock` 防死锁单实例、原子写盘 + 滚动备份与损坏自愈；推送 tag 后由 GitHub Actions 自动测试、实装验包并发布 Releases。

> 💡 **适合人群**：使用 Ubuntu 桌面环境的开发者、科研人员、算法/工程团队，以及想在 Linux 上找一款类似「好用便签」的超轻量每日任务桌面工具的用户。

---

## 🆕 v0.4.0 明日任务与长期进度条

- **📅 明日计划 → 次日零点自动升入今日**：输入框旁新增轻量 **`今日 / 明日`** 切换胶囊（也支持右键将任意今日任务「移至明日计划」）；写进明日的任务收纳在列表下方可折叠的 **「明日计划」** 区块（为空时自动隐藏不占空间），支持点击标签提前移入今日；次日零点（含跨夜关机后开机补检）自动转为普通今日待办。
- **📊 长期任务双模式进度条**：普通短任务保持单行极简；点击任意任务右侧进度图标可按需开启 **「百分比模式（0~100%）」** 或 **「目标计数模式（如 `3/5题`、`8/20章`）」**，行内支持点击进度条直接定位与 `−` / `+` 一键微调，推进到 `100%` 自动勾选完成并记入今日日志。
- **📝 全面联动每日 / 每周总结草稿（`Ctrl+D` / `noteanchor --summary`）**：晚上打开总结窗时，已规划的「明日任务」自动填入 **`#### 明日计划`**，当天有推进但未满 100% 的长期任务自动单列 **`#### 进行中（长期任务）`**。

> 📝 **总结功能定位说明**：总结弹窗用于根据已完成待办、推进中的长期任务与明日计划，**快速生成简略概览与提纲草稿**，帮你省去从零回忆与排版的时间；具体项目细节、数据结论与反思仍需你在此基础上自行补充完善。

<details>
<summary>查看完整版本演进记录（v0.1.0 → v0.4.0）</summary>

| 版本 | 核心更新 |
| :--- | :--- |
| **v0.4.0** | 新增「明日计划」同页折叠区与次日零点自动升入今日、长期任务「百分比 / 目标计数」双模式进度条（满 100% 自动勾选完成），并全面联动每日/每周总结与托盘摘要 |
| **v0.3.1** | 全入口打通总结弹窗：新增 `noteanchor --summary` CLI/单实例 IPC、桌面启动器右键动作与 `☰` 菜单入口，新增 `AGENTS.md` |
| **v0.3.0** | 新增「每日 / 每周总结」（`Ctrl+D`）：纯本地提炼概览句 + Markdown 草稿骨架/极简一段话、静默 90 天完成日志、草稿自动保存与新完成项无损追加、一键复制与导出 `.md` |
| **v0.2.0** | 误删 5 秒撤销条、左侧标签拖拽排序与滚轮切换、托盘实时状态摘要、`Ctrl+F` 全局搜索与全部提醒汇总 |
| **v0.1.1** | 待办事项纯组件内原生鼠标拖拽排序（X11/Wayland 通用）、自然顺序追加录入 |
| **v0.1.0** | 首个可用版本：彩色多标签、待办/便签双模式、本地时间循环提醒与居中强提醒弹窗、X11 贴桌面与 Wayland 降级、原子备份自愈、`.deb` 自动发版 |

</details>

---

## 📸 项目截图

| 明日计划 + 长期任务进度条（v0.4.0 新增） | 每日 / 每周总结草稿窗（联动进度与明日计划） |
| :---: | :---: |
| <img src="docs/screenshots/tomorrow-progress.png" width="380" alt="明日计划与长期任务进度条" /> | <img src="docs/screenshots/daily-summary.png" width="380" alt="每日每周任务总结弹窗" /> |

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

- **🗂️ 左侧彩色多标签**：支持按需新建「待办清单」或「普通便签」，提供 6 套马卡龙浅色 + 1 套护眼深灰主题；支持上下直拖排序、滚轮切换、独立换色、透明度滑块与字号调节。
- **✅ 顺手待办管理**：回车极速录入、双击行内编辑、按住 `⋮⋮` 手柄或任务文字上下拖拽排序；已完成任务自动沉底，清理已完成时自动保护每日循环任务，误删 5 秒内一键撤销。
- **⏰ 精准循环提醒**：支持 `仅一次 / 每天 / 工作日（周一至五） / 每周指定天`；每日零点自动重置循环勾选（支持跨夜关机后次日开机补重置）；默认系统原生通知 + 可选轻提示音，关键任务可开 **居中强提醒弹窗**（支持 `标记完成 / 稍后 10 分钟 / 知道了`）。
- **🛡️ 工程级可靠性**：内核级 `fcntl.flock` 单实例锁（崩溃/`kill -9` 自动释放无死锁）+ `tmp + fsync + os.replace` 原子写盘 + 滚动备份；若主数据损坏自动保留 `.corrupted` 现场并回滚恢复最近有效备份。

---

## ⌨️ 快捷操作速查

| 操作 / 快捷键 | 效果 |
| :--- | :--- |
| `Enter` / 双击任务文字 | 快速新增待办 / 原地双击编辑任务内容 |
| 点输入框旁 `今日 / 明日` 或右键任务 | 录入明日计划或移至明日（次日零点自动升入今日） |
| 点任务进度图标 / 点进度条或 `− +` | 开启长期任务百分比或计数进度条并快速推进（满 100% 自动完成） |
| 按住任务行或 `⋮⋮` 手柄拖动 | 上下自由调整待办顺序（按 `Esc` 取消拖动） |
| 按住左侧彩色标签拖动 / 滚轮 | 上下重排标签页顺序 / 滚轮快速切换标签 |
| 双击顶部标签标题 | 直接在顶栏重命名当前标签页 |
| `Ctrl + F` 或点击顶栏 `🔍` | 打开全局搜索与「仅提醒」全部定时汇总（`Esc` 返回） |
| `Ctrl + D` / `noteanchor --summary` | 打开「每日 / 每周总结」弹窗，自动提炼概览并一键复制 |
| `Ctrl + N` / `Ctrl + H` | 聚焦快速录入框 / 隐藏便签到顶部托盘 |
| `noteanchor --toggle` | 单实例切换显示/隐藏，可绑定为 Ubuntu 全局快捷键 |

---

## 📊 实测指标

以下数据在 **Ubuntu 24.04.5 LTS（GNOME + X11）** 真机环境下实测测得：

| 指标项 | 实测结果 | 说明 |
| :--- | :--- | :--- |
| **`.deb` 安装包体积** | **~55 KB** | 复用 Ubuntu 官方源 `python3-pyqt5`，`apt` 自动补全依赖 |
| **进程私有内存 (`RssAnon`)** | **~34.9 MB** | 摊算系统共享库 `PSS` 约 55–65 MB，二级弹窗懒加载零常驻开销 |
| **静默期调度开销** | **事件驱动零轮询** | 单次 `QTimer` 精准唤醒 + systemd-logind D-Bus 休眠恢复重检 |
| **X11 / Wayland 兼容** | **双会话安全适配** | X11 支持贴桌面底层；Wayland 自动禁用受限项并提示，其余功能完整可用 |
| **自动化测试** | **30/30 通过** | 覆盖存储自愈、跨天重置/明日升今日、长期进度条、循环调度、单实例锁、Wayland 降级、拖拽排序、搜索、撤销与总结 |

---

## 🚀 快速安装与升级

### 1. 团队新装或从旧版平滑升级（保留全部便签数据）

前往本仓库 **[Releases](https://github.com/kingdream-cn/noteanchor/releases/latest)** 下载最新的 `noteanchor_0.4.0_all.deb`，在终端执行：

```bash
sudo apt install ./noteanchor_0.4.0_all.deb
```

> ⚠️ 请使用 `sudo apt install ./xxx.deb`（而不是裸用 `dpkg -i`），`apt` 会自动从 Ubuntu 官方源安装 `python3-pyqt5`、`python3-pyqt5.qtsvg`、`libnotify-bin` 等运行依赖。若之前正在运行旧版，升级后在顶部托盘右键退出再重新打开即可生效，本地任务与便签数据会自动保留。

### 2. 启动、开机自启与备份

- **启动方式**：按 `Super` 键在应用菜单搜索 **NoteAnchor 锚记**，或在终端运行 `noteanchor &`。
- **开机自启**：点击右上角 `☰` 菜单或顶部托盘图标，勾选 **「开机自动启动」**。
- **备份迁移**：菜单内支持一键 **导出 / 导入 JSON 备份**。

### 3. 可选：绑定 Ubuntu 全局快捷键随时呼出

打开 Ubuntu **设置 → 键盘 → 查看和自定义快捷键 → 自定义快捷键**，添加：

- **名称**：显示 / 隐藏 NoteAnchor 锚记（命令：`noteanchor --toggle`，例如 `Super + Shift + N`）
- **名称**：一键打开每日/每周总结（命令：`noteanchor --summary`，例如 `Super + Shift + D`）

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
git tag v0.4.0
git push origin main --tags
```

---

## 📁 项目结构与本地数据

```text
noteanchor/
├── AGENTS.md                # 工程架构约定、核心红线与发版指南（面向协作者与 AI 助手）
├── src/noteanchor/
│   ├── app.py               # 主入口、CLI (--toggle/--summary/--show/--hide) 与零轮询信号退出
│   ├── models.py            # 数据模型、严格 Schema 校验与预留同步字段
│   ├── storage.py           # 原子写入、滚动快照备份与主文件损坏自动恢复
│   ├── search.py            # 跨标签关键词检索与全部定时提醒汇总
│   ├── summary.py           # 纯本地每日/每周任务总结与草稿增量追加引擎
│   ├── recurrence.py        # 本地时间循环规则、跨天/跨夜自动重置与托盘状态摘要
│   ├── scheduler.py         # 事件驱动定时器、休眠恢复监听、系统通知与提示音
│   ├── single_instance.py   # 内核 fcntl.flock 单实例锁 + QLocalServer IPC
│   ├── window_manager.py    # 真实 X11/Wayland 会话识别与 X11 贴桌面底层控制
│   ├── autostart.py         # XDG 开机自启管理
│   └── ui/                  # 主窗口、左侧标签栏、拖拽待办、便签、搜索汇总、总结弹窗、强提醒与托盘
├── packaging/debian/        # .deb 元数据、桌面菜单入口与 SVG 图标
├── scripts/                 # build_deb.sh / run_dev.sh
├── docs/screenshots/        # README 真机实测截图
├── tests/                   # pytest 单元测试（30 项）
└── .github/workflows/       # GitHub Actions 测试 + 打包 + 实装验包 + 自动发版
```

- **本地数据文件**：`~/.local/share/noteanchor/data.json`
- **自动滚动备份**：`~/.local/share/noteanchor/backups/`
- **开机自启入口**：`~/.config/autostart/noteanchor.desktop`

---

## 🗺️ 迭代路线

- [x] **v0.1.0**：彩色多标签、待办与便签双形态、本地时间循环提醒与强提醒弹窗、X11 贴桌面底层与 Wayland 自动降级、`.deb` 自动发版
- [x] **v0.1.1**：待办事项自由拖拽排序与自然顺序录入
- [x] **v0.2.0**：误删 5 秒撤销提示条、左侧标签拖拽排序与滚轮切页、托盘实时状态摘要、`Ctrl+F` 全局搜索与提醒汇总
- [x] **v0.3.0 / v0.3.1**：纯本地「每日 / 每周总结草稿」、90 天静默留档、Markdown 骨架 / 极简一段话切换、草稿自动保存与无损追加、`noteanchor --summary` 全入口打通
- [x] **v0.4.0**：明日计划同页分区与零点自动升入今日、长期任务「百分比 / 计数」双模式进度条（满 100% 自动勾选）与总结联动
- [ ] **v0.5.0**：基于已预留的 `id / updated_at / deleted_at` 字段，探索轻量多机/团队共享同步能力

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎自用、二次定制与团队内部分发。
