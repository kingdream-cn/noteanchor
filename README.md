<div align="center">

<img src="packaging/debian/noteanchor.svg" width="84" height="84" alt="NoteAnchor Logo" />

# NoteAnchor 锚记

**轻量级 Ubuntu 桌面便签与每日任务提醒工具（v0.5.4）**

把今日待办、日历未来排期、长期任务进度、Markdown 预览便签与每日总结牢牢锚定在你的 Linux 桌面上

[![Release](https://img.shields.io/github/v/release/kingdream-cn/noteanchor?color=4F7DF3&label=Release)](https://github.com/kingdream-cn/noteanchor/releases/latest)
[![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white)](#-快速安装与升级)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#-本地开发与发版)
[![PyQt5](https://img.shields.io/badge/UI-PyQt5-41CD52?logo=qt&logoColor=white)](#-实测指标)
[![CI](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml/badge.svg)](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[项目概述](#-项目概述) · [v0.5.4 新特性](#-v054-交互体验升级与-v05x-特性总览) · [项目截图](#-项目截图) · [快捷操作](#-快捷操作速查) · [实测指标](#-实测指标) · [快速安装](#-快速安装与升级) · [本地开发](#-本地开发与发版)

</div>

---

## 📖 项目概述

**NoteAnchor 锚记（`noteanchor`）** 是一款专为 Ubuntu 桌面打造的开源轻量便签与每日任务提醒工具。项目基于 **Python 3 + PyQt5** 开发，直接复用 Ubuntu 系统运行库，不捆绑臃肿的 Electron/Chromium 内核，实现超低内存常驻与 **~83 KB** 轻量 `.deb` 安装包，方便个人长期开机自启，也适合团队内部一键分发统一使用。

- 🎯 **高频效率一体化**：将「今日待办」「日历未来排期」「长期任务进度条」「Markdown 预览便签」「循环提醒」「全局快搜」与「每日/每周总结草稿」收拢在一套轻量工作流中，桌面随手即写。
- ⚓ **深度适配 Ubuntu 桌面**：X11 下默认贴靠桌面底层、不占底部 Dock 栏，支持一键置顶与位置锁定；Wayland（含 XWayland）启动自动识别并平稳降级，绝不报错闪退。
- 🛡️ **稳定可靠的本地工程设计**：纯本地免登录运行，内置内核级 `flock` 防死锁单实例、原子写盘 + 滚动备份与损坏自愈；推送 tag 后由 GitHub Actions 自动测试、实装验包并发布 Releases。

> 💡 **适合人群**：使用 Ubuntu 桌面环境的开发者、科研人员、算法/工程团队，以及想在 Linux 上找一款类似「好用便签」的超轻量每日任务桌面工具的用户。

---

## 🆕 v0.5.4 交互体验升级与 v0.5.x 特性总览

- **🔍 `Ctrl + 滚轮` 实时字号缩放与一键隐藏（v0.5.4 新增）**：支持在待办列表、行内备注编辑框、普通便签编辑/预览、全局搜索与总结弹窗内直接按住 `Ctrl + 滚轮`（或 `Ctrl++ / Ctrl+- / Ctrl+0`）无重建实时缩放字号（`10px ~ 24px`，默认 `13px`），右上角浮现瞬态缩放比例提示并自动防抖保存、双向同步总结弹窗；顶栏右上角新增 `×` 关闭按钮，点击直接收起隐藏至顶部系统托盘（隐藏前自动落盘未保存编辑与字号）。
- **📝 任务下方轻量行内备注（v0.5.3 新增）**：不增加右侧多余图标，保持窄卡片极致清爽；无备注任务零额外占位，有备注任务在标题下方以柔和竖线浅灰副文展示（默认折叠最多 2 行并支持「`展开 / 收起`」），点击备注区即可原地展开多行编辑器（`Ctrl+Enter` 保存、`Esc` 取消、一键清空），支持右键菜单及双击标题时 `Shift+Enter` / 点「`备注`」直达。**三项联动同步打通**：每日/每周总结自动把备注带入各条详情（支持「`含备注`」复选框开关）、`Ctrl+F` 全局搜索可搜备注并展示摘要、每日循环任务零点重置保留备注。
- **🪟 原生 Wayland 拖拽与边缘缩放（v0.5.2 修复）**：在原生 Wayland（GNOME Mutter）会话下自动改用 `QWindow.startSystemMove()` / `startSystemResize()` 交由桌面合成器接管，彻底解决无边框窗口拖不动与无法边缘调尺寸问题。
- **🔔 轻量级新版本提醒（v0.5.1 新增）**：支持每 24 小时静默检查一次 GitHub Releases（零第三方依赖、零高频轮询、断网静默不报错、内置防团队同 IP 限流回退）；无新版时界面零占位，发现新版时顶栏与顶部托盘自动浮现带圆点的更新小图标，点击懒加载更新弹窗即可预览更新日志、打开下载页、一键复制终端升级命令或「忽略此版本」（也可在 `☰` 菜单手动检查或关闭自动检查）。
- **📆 迷你日历任意未来日期排期**：保留输入框旁「`今日 / 明日`」一键切换，新增按需弹出的中文迷你选日弹窗（点击 `📅` 图标或右键任务「排期到指定日期…」）；支持 `今天 / 明天 / 后天 / 下周一` 快捷点选与任意未来日期点选，有任务的日期自动高亮并在底部预览当日已有安排；列表下方自动按期排序收纳为 **「后续计划」**，到期零点（含跨夜开机补检）自动转入今日待办。
- **✨ 零依赖原生 Markdown 语法高亮与效果预览（`Ctrl+E`）**：不引入 WebView / Electron，基于纯 Python + PyQt5 原生实现非侵入式语法着色与一键「`编辑 / 预览`」切换（预览态双击即可瞬间切回编辑），同时覆盖 **普通便签** 与 **每日 / 每周总结弹窗**，支持标题、粗斜体、行内/围栏代码、表格、任务勾选列表与 Obsidian 风格提示卡片（如 `> [!note]`、`> [!tip]`），自动适配 6 套马卡龙浅色与护眼深灰主题。
- **📦 安装包元数据与开箱体验完善**：修复 Ubuntu 应用中心打开本地 `.deb` 时出现的 `NoteAnchor (???)` 乱码并补充完整特性简介，补齐标准 AppStream 元数据、MIT 版权声明、64×64 / 128×128 PNG 应用图标与 GitHub Release 自动发布说明模板，并更新首次启动的内置 Markdown 欢迎速查便签。

> 📝 **总结功能定位说明**：总结弹窗用于根据已完成待办、推进中的长期任务与未来计划，**快速生成简略概览与提纲草稿**并支持 Markdown 预览排版，帮你省去从零回忆与整理格式的时间；具体项目细节、数据结论与反思仍需你在此基础上自行补充完善。

<details>
<summary>查看完整版本演进记录（v0.1.0 → v0.5.4）</summary>

| 版本 | 核心更新 |
| :--- | :--- |
| **v0.5.4** | 新增 `Ctrl + 滚轮` / `Ctrl++/-/0` 无重建实时缩放字号（`10px ~ 24px`，带浮层提示并与每日总结双向同步），顶栏右上角新增 `×` 关闭按钮直接隐藏到托盘 |
| **v0.5.3** | 新增任务下方轻量行内备注（无备注零占位、两行折叠/展开、原地多行编辑与右键/标题直达），全面联动每日/每周总结（「含备注」开关）、`Ctrl+F` 全局搜索与循环任务跨日保留 |
| **v0.5.2** | 修复原生 Wayland（GNOME）下无边框主窗与强提醒弹窗无法拖拽/边缘缩放的问题，改用 `QWindow.startSystemMove()` / `startSystemResize()` 原生交由合成器接管，保留双击重命名与锁定 |
| **v0.5.1** | 新增轻量级 GitHub Releases 版本更新提醒（顶栏/托盘小圆点图标、24 小时节流 + 防限流 302 回退、懒加载更新详情弹窗与一键复制升级命令、忽略此版本与开关） |
| **v0.5.0** | 新增迷你日历任意未来日期排期与当日任务预览、纯原生零依赖 Markdown 语法高亮与「编辑 / 预览」切换（覆盖普通便签与每日/每周总结，支持提示卡片），修复 `.deb` 乱码并补齐 AppStream / 版权 / PNG 图标与 Release 说明 |
| **v0.4.0** | 新增「明日计划」同页折叠区与次日零点自动升入今日、长期任务「百分比 / 目标计数」双模式进度条（满 100% 自动勾选完成），并全面联动每日/每周总结与托盘摘要 |
| **v0.3.1** | 全入口打通总结弹窗：新增 `noteanchor --summary` CLI/单实例 IPC、桌面启动器右键动作与 `☰` 菜单入口，新增 `AGENTS.md` |
| **v0.3.0** | 新增「每日 / 每周总结」（`Ctrl+D`）：纯本地提炼概览句 + Markdown 草稿骨架/极简一段话、静默 90 天完成日志、草稿自动保存与新完成项无损追加、一键复制与导出 `.md` |
| **v0.2.0** | 误删 5 秒撤销条、左侧标签拖拽排序与滚轮切换、托盘实时状态摘要、`Ctrl+F` 全局搜索与全部提醒汇总 |
| **v0.1.1** | 待办事项纯组件内原生鼠标拖拽排序（X11/Wayland 通用）、自然顺序追加录入 |
| **v0.1.0** | 首个可用版本：彩色多标签、待办/便签双模式、本地时间循环提醒与居中强提醒弹窗、X11 贴桌面与 Wayland 降级、原子备份自愈、`.deb` 自动发版 |

</details>

---

## 📸 项目截图

<p align="center">
  <img src="docs/screenshots/task-notes.png" width="780" alt="v0.5.3 任务行内备注（两行折叠展开、原地编辑）与每日总结自动带入备注" />
  <br />
  <sub><b>v0.5.3 任务行内备注</b>：左为默认两行折叠与无备注零占位，中为原地多行编辑与长备注展开，右为日报总结自动带入备注（支持「含备注」开关）</sub>
</p>

| 迷你日历未来排期 + 长期任务进度条（v0.5.0 新增） | 便签 Markdown 语法高亮 & 效果预览（`Ctrl+E`） |
| :---: | :---: |
| <img src="docs/screenshots/calendar-schedule.png" width="380" alt="迷你日历未来排期与长期任务进度条" /> | <img src="docs/screenshots/markdown-preview.png" width="380" alt="Markdown 语法高亮编辑与深色效果预览" /> |

| 每日 / 每周总结窗（支持 Markdown 预览与一键复制） | 待办清单（晴空蓝 · 拖拽排序与定时提醒） |
| :---: | :---: |
| <img src="docs/screenshots/daily-summary.png" width="380" alt="每日每周任务总结弹窗 Markdown 预览" /> | <img src="docs/screenshots/todo-light.png" width="380" alt="待办清单晴空蓝" /> |

| 护眼深灰主题（暗色桌面适配） | 循环提醒规则 & 居中强提醒弹窗 |
| :---: | :---: |
| <img src="docs/screenshots/todo-dark.png" width="380" alt="护眼深灰主题" /> | <img src="docs/screenshots/reminder-system.png" width="380" alt="提醒配置与居中强提醒弹窗" /> |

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
| `Enter` / 双击任务文字 | 快速新增待办 / 原地双击编辑任务内容（标题编辑时按 `Shift+Enter` 或点「备注」直达备注编辑） |
| 右键任务「添加备注…」/ 点击已有备注 | 原地展开多行备注框（`Ctrl+Enter` 保存、`Esc` 取消），超 2 行自动折叠可「展开 / 收起」 |
| 点输入框旁 `今日 / 明日`、`📅` 日历或右键任务 | 录入明日或任意未来日期计划（到期零点自动升入今日） |
| `Ctrl + E` 或点击「预览 / 编辑」（双击预览回编辑） | 在普通便签与总结弹窗中一键切换 Markdown 效果预览与语法高亮编辑 |
| 点任务进度图标 / 点进度条或 `− +` | 开启长期任务百分比或计数进度条并快速推进（满 100% 自动完成） |
| 按住任务行或 `⋮⋮` 手柄拖动 | 上下自由调整待办顺序（按 `Esc` 取消拖动） |
| 按住左侧彩色标签拖动 / 滚轮 | 上下重排标签页顺序 / 滚轮快速切换标签 |
| 双击顶部标签标题 | 直接在顶栏重命名当前标签页 |
| `Ctrl + F` 或点击顶栏 `🔍` | 打开全局搜索与「仅提醒」全部定时汇总（`Esc` 返回） |
| `Ctrl + D` / `noteanchor --summary` | 打开「每日 / 每周总结」弹窗，自动提炼概览并一键复制 |
| `Ctrl + N` / `Ctrl + H` / 顶栏 `×` | 聚焦快速录入框 / 直接隐藏便签到顶部托盘（保持提醒常驻） |
| `Ctrl + 滚轮` / `Ctrl + + / - / 0` | 实时缩放字号与界面内容（`10px ~ 24px`）/ 恢复默认 `13px` |
| `noteanchor --toggle` | 单实例切换显示/隐藏，可绑定为 Ubuntu 全局快捷键 |

---

## 📊 实测指标

以下数据在 **Ubuntu 24.04.5 LTS（GNOME + X11）** 真机环境下实测测得：

| 指标项 | 实测结果 | 说明 |
| :--- | :--- | :--- |
| **`.deb` 安装包体积** | **~83 KB** | 含 AppStream 元数据与多分辨率图标，复用系统 `python3-pyqt5`，`apt` 自动补全依赖 |
| **进程私有内存 (`RssAnon`)** | **~36 MB** | 摊算系统共享库 `PSS` 约 56 MB，二级弹窗（总结 / 日历 / 进度）懒加载零常驻开销 |
| **静默期调度开销** | **事件驱动零轮询** | 单次 `QTimer` 精准唤醒 + systemd-logind D-Bus 休眠恢复重检 |
| **X11 / Wayland 兼容** | **双会话安全适配** | X11 支持贴桌面底层；Wayland 自动禁用受限项并提示，其余功能完整可用 |
| **自动化测试** | **53/53 通过** | 覆盖存储自愈、`Ctrl+滚轮` 缩放与顶栏隐藏、任务行内备注与三项联动、日历未来排期/跨天升今日、长期进度条、Markdown 渲染与预览、版本检测与回退、循环调度、单实例锁、Wayland 降级与系统级拖拽缩放、拖拽排序、搜索、撤销与总结 |

---

## 🚀 快速安装与升级

### 1. 团队新装或从旧版平滑升级（保留全部便签数据）

前往本仓库 **[Releases](https://github.com/kingdream-cn/noteanchor/releases/latest)** 下载最新的 `noteanchor_0.5.4_all.deb`，在终端执行：

```bash
sudo apt install ./noteanchor_0.5.4_all.deb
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
git tag v0.5.4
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
│   ├── markdown_render.py   # 纯 Python 轻量 Markdown 渲染引擎（含提示卡片与表格）
│   ├── updater.py           # 纯 Python GitHub Releases 版本检测与防限流 302 回退
│   ├── recurrence.py        # 本地时间循环规则、跨天/跨夜自动重置与托盘状态摘要
│   ├── scheduler.py         # 事件驱动定时器、休眠恢复监听、系统通知与提示音
│   ├── single_instance.py   # 内核 fcntl.flock 单实例锁 + QLocalServer IPC
│   ├── window_manager.py    # 真实 X11/Wayland 会话识别与 X11 贴桌面底层控制
│   ├── autostart.py         # XDG 开机自启管理
│   └── ui/                  # 主窗口、标签栏、拖拽待办、日历弹窗、Markdown 便签、搜索、总结窗与托盘
├── packaging/debian/        # .deb 元数据、AppStream、版权声明、桌面入口与图标
├── scripts/                 # build_deb.sh / run_dev.sh
├── docs/screenshots/        # README 真机实测截图
├── tests/                   # pytest 单元测试（53 项）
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
- [x] **v0.5.0 ~ v0.5.4**：迷你日历任意未来日期排期、纯原生 Markdown 语法高亮与效果预览（便签 + 总结窗）、完善 `.deb` 元数据、轻量新版本更新提醒小图标、原生 Wayland 拖拽与边缘缩放适配、任务下方轻量行内备注（折叠/展开、原地多行编辑及总结/搜索/循环重置三项联动）、`Ctrl + 滚轮` 实时字号缩放与顶栏 `×` 一键隐藏到托盘
- [ ] **v0.6.0**：基于已预留的 `id / updated_at / deleted_at` 字段，探索轻量多机/团队共享同步能力

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎自用、二次定制与团队内部分发。
