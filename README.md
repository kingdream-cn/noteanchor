<div align="center">

<img src="packaging/debian/noteanchor.svg" width="84" height="84" alt="NoteAnchor Logo" />

# NoteAnchor 锚记

**轻量级 Ubuntu 桌面便签与每日任务提醒工具（v0.5.7）**

把今日待办、日历未来排期、玻璃试管进度管、Markdown 预览便签与每日总结牢牢锚定在你的 Linux 桌面上

[![Release](https://img.shields.io/github/v/release/kingdream-cn/noteanchor?color=4F7DF3&label=Release)](https://github.com/kingdream-cn/noteanchor/releases/latest)
[![Ubuntu](https://img.shields.io/badge/Ubuntu-22.04%20%7C%2024.04-E95420?logo=ubuntu&logoColor=white)](#-快速安装与升级)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#-本地开发与发版)
[![PyQt5](https://img.shields.io/badge/UI-PyQt5-41CD52?logo=qt&logoColor=white)](#-实测指标)
[![CI](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml/badge.svg)](https://github.com/kingdream-cn/noteanchor/actions/workflows/build-deb.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[项目概述](#-项目概述) · [界面预览](#-界面预览) · [核心功能](#-核心功能) · [快捷操作](#-快捷操作速查) · [实测指标](#-实测指标) · [快速安装](#-快速安装与升级) · [更新日志](CHANGELOG.md)

</div>

---

## 📖 项目概述

**NoteAnchor 锚记（`noteanchor`）** 是一款专为 Ubuntu 桌面打造的开源轻量便签与每日任务提醒工具。基于 **Python 3 + PyQt5** 开发，直接复用系统运行库，不捆绑 Electron / Chromium 内核，常驻私有内存仅 **~36 MB**，`.deb` 安装包仅 **~101 KB**。

> 💡 **适合人群**：使用 Ubuntu 22.04 / 24.04 桌面的开发者、科研人员、工程团队，以及想在 Linux 上找一款清爽、极简、超轻量每日任务桌面便签的用户。

---

## 📸 界面预览

<p align="center">
  <img src="docs/screenshots/v056-unified-glass-tube.png" width="860" alt="NoteAnchor v0.5.7 一体化圆角白卡格局与玻璃试管液柱进度管" />
  <br />
  <sub>左：<b>原生纯白</b>一体化白卡（内嵌水平胶囊标签 + 居中状态副标题 + 顶栏迷你液柱管胶囊 + 悬停显隐行操作） · 中：按需弹出的<b>玻璃试管详情浮卡</b>（今日 / 近 7 日切换、刻度与分标签页明细） · 右：<b>护眼深灰</b>主题适配</sub>
</p>

---

## ✨ 核心功能

- **🪟 一体化对称圆角白卡 & 多主题皮肤**：`14px` 对称圆角消除外挂接缝，内嵌水平胶囊标签条（支持横向拖拽排序与滚轮切页）。内置「原生纯白」+ 6 套马卡龙浅色 + 1 套护眼深灰主题，支持导入 `PNG / JPG / WebP` 作为全局自定义图片皮肤（自动识别明暗文字、可调遮罩浓度、一键恢复纯色）。
- **✅ 顺手待办管理**：悬浮一体圆角输入框回车极速录入，双击行内编辑，按住任务行上下拖拽排序；平时隐藏手柄与右侧操作图标、悬停显现，视觉安静清爽。支持轻量「紧急 / 重要 / 普通」优先级彩条与徽标、标题下方两行折叠行内备注、长期任务「百分比 / 计数」进度条及误删 5 秒撤销。
- **🧪 纯 `QPainter` 玻璃试管液柱进度管**：零图片资源、零常驻轮询定时器，仅在进度变化时播放 `220ms` 一次性过渡动画后自动停止。顶栏胶囊直观显示液位与百分比，悬停提示**今日已完成/总数与近 7 日完成率**；点击按需展开 `WA_DeleteOnClose` 详情浮卡（`今日 / 近 7 日` 切换、浸没刻度与分标签页跳转），`≡` 菜单内置持久化开关可随时隐藏。
- **📆 日历未来排期 & 精准循环提醒**：输入框支持「`今日 / 明日`」切换与中文迷你日历选日，未来任务自动收纳并到期零点升入今日。提醒支持 `仅一次 / 每天 / 工作日 / 每周指定天` 与跨夜开机补重置，提供系统原生通知、轻提示音与居中强提醒弹窗（`完成 / 稍后 10 分钟 / 知道了`）。
- **📝 原生 Markdown 便签 & 每日/每周总结**：零 WebView 依赖，支持 `Ctrl+E` 一键切换 Markdown 语法高亮编辑与效果预览（含代码块、表格与提示卡片）；`Ctrl+D` 纯本地生成每日/每周概览与草稿（90 天完成留档、无损追加新完成项、自动带入备注与优先级、一键复制导出）。
- **🛡️ Ubuntu 桌面适配与工程可靠性**：X11 默认贴靠桌面底层不占 Dock，**点击窗口自动临时浮起看全、失焦自动沉回桌面底**（弹窗/菜单期间不误沉）；Wayland（含 XWayland）平稳降级并改用原生 `startSystemMove / startSystemResize` 拖拽缩放；支持 `Ctrl + 滚轮` 实时缩放字号（`10px ~ 24px`）、轻量 GitHub Releases 版本提醒、内核级 `flock` 防死锁单实例、后台异步合并原子写盘与滚动备份自愈。

---

## ⌨️ 快捷操作速查

| 操作 / 快捷键 | 效果 |
| :--- | :--- |
| 点顶栏迷你液柱管胶囊（或 `≡` →「显示玻璃液柱管」） | 悬停查看今日与近 7 日完成率；点击展开大号玻璃试管详情浮卡；菜单内随时隐藏/显示 |
| 点 `≡` →「更换配色与图片皮肤…」 | 切换「原生纯白」/ 马卡龙色 / 深灰（可一键应用全部），或导入背景图调节明暗与遮罩 |
| 点输入框旁 `普 / 重 / 急`、任务徽标或右键菜单 | 快速切换「普通 / 重要 / 紧急」优先级（联动搜索、总结与跨日保留） |
| `Enter` / 双击任务文字 | 快速新增待办 / 原地编辑（编辑时按 `Shift+Enter` 或点「备注」直达备注编辑） |
| 右键任务「添加备注…」/ 点击已有备注 | 原地多行编辑备注（`Ctrl+Enter` 保存、`Esc` 取消），超 2 行自动折叠可展开 |
| 点输入框旁 `今日 / 明日`、`📅` 日历或右键任务 | 排期到明日或任意未来日期（到期零点自动升入今日） |
| `Ctrl + E`（双击预览切回编辑） | 普通便签与总结弹窗内一键切换 Markdown 预览与编辑 |
| 悬停任务行点进度 / 提醒 / 删除图标 | 开启长期进度条、设置定时循环提醒、删除任务（5 秒内可撤销） |
| 按住任务行拖动 / 按住顶部胶囊标签拖动 | 上下重排待办顺序 / 左右重排标签顺序（滚轮亦可切页） |
| 双击顶栏标题 | 直接重命名当前标签页 |
| `Ctrl + F` / `Ctrl + D` | 打开全局搜索与全部提醒汇总 / 打开每日与每周总结草稿窗 |
| `Ctrl + 滚轮` / `Ctrl + + / - / 0` | 实时缩放字号与界面内容（`10px ~ 24px`）/ 恢复默认 `13px` |
| `Ctrl + H` / 顶栏 `×` / `noteanchor --toggle` | 隐藏到顶部系统托盘（保持提醒常驻）/ 单实例切换显隐 |

---

## 📊 实测指标

以下数据在 **Ubuntu 24.04.5 LTS（GNOME + X11）** 环境下测得：

| 指标项 | 实测结果 | 说明 |
| :--- | :--- | :--- |
| **`.deb` 安装包体积** | **~101 KB** | 含 AppStream 元数据与多分辨率图标，复用系统 `python3-pyqt5`，`apt` 自动补全依赖 |
| **进程私有内存 (`RssAnon`)** | **~36 MB** | 摊算系统共享库 `PSS` 约 56 MB，二级弹窗（总结 / 日历 / 进度 / 玻璃试管）懒加载零常驻开销 |
| **静默期调度开销** | **事件驱动零轮询** | 单次 `QTimer` 精准唤醒 + systemd-logind D-Bus 休眠恢复重检 |
| **X11 / Wayland 兼容** | **双会话安全适配** | X11 支持贴桌面底层与智能点起失沉；Wayland 自动禁用受限项并支持原生拖拽缩放 |
| **自动化测试** | **65/65 通过** | 覆盖存储自愈、异步合并写盘、SVG 缓存、一体化格局、玻璃试管进度管、X11 智能浮起沉底、皮肤/优先级、缩放、备注、日历排期、Markdown 预览、提醒与总结 |

---

## 🚀 快速安装与升级

前往 **[Releases](https://github.com/kingdream-cn/noteanchor/releases/latest)** 下载最新的 `noteanchor_0.5.7_all.deb`，在终端执行：

```bash
sudo apt install ./noteanchor_0.5.7_all.deb
```

> ⚠️ 请使用 `sudo apt install ./xxx.deb`（而非裸用 `dpkg -i`），`apt` 会自动补全 `python3-pyqt5`、`python3-pyqt5.qtsvg`、`libnotify-bin` 等依赖。升级时本地数据 `~/.local/share/noteanchor/data.json` 会完整保留；如旧版正在运行，在顶部托盘退出后重新启动即可生效。

- **启动与自启**：按 `Super` 搜索 **NoteAnchor 锚记**，或终端运行 `noteanchor &`；在 `≡` 菜单或托盘勾选 **「开机自动启动」**。
- **全局快捷键**（Ubuntu 设置 → 键盘 → 自定义快捷键）：`noteanchor --toggle`（显隐便签）、`noteanchor --summary`（一键打开总结）。

---

## 🛠️ 本地开发与发版

```bash
git clone https://github.com/kingdream-cn/noteanchor.git
cd noteanchor
./scripts/run_dev.sh          # 从源码启动
pytest -v                     # 运行全部测试（65 项）
./scripts/build_deb.sh        # 本地构建 .deb（产物位于 dist/）
```

更新 `src/noteanchor/__init__.py`、`pyproject.toml` 与 `metainfo.xml` 版本号后，推送 `v*` 标签即由 GitHub Actions 自动测试、在干净 Ubuntu 24.04 实装验包并发布 GitHub Release：

```bash
git tag -a v0.5.7 -m "Release v0.5.7"
git push origin main v0.5.7
```

---

## 📁 项目结构与更新日志

```text
noteanchor/
├── AGENTS.md                # 工程架构约定、核心红线与发版指南
├── CHANGELOG.md             # 完整历史版本演进与旧版截图归档
├── src/noteanchor/
│   ├── app.py / models.py / storage.py / recurrence.py / search.py
│   ├── summary.py / markdown_render.py / updater.py / scheduler.py
│   ├── single_instance.py / window_manager.py / autostart.py / icons.py
│   └── ui/                  # 一体化主窗口、水平胶囊标签栏、悬停待办、玻璃试管进度管、日历、Markdown 便签、搜索、总结与托盘
├── packaging/debian/        # .deb 元数据、AppStream、版权声明、桌面入口与图标
├── scripts/                 # build_deb.sh / run_dev.sh
├── docs/screenshots/        # 展示截图
├── tests/                   # pytest 自动化测试（65 项）
└── .github/workflows/       # GitHub Actions 测试 + 打包 + 实装验包 + 自动发版
```

- **本地数据**：`~/.local/share/noteanchor/data.json`（滚动备份位于 `backups/`）
- **开机自启**：`~/.config/autostart/noteanchor.desktop`
- 📜 **历史版本演进与旧版截图**：详见 [CHANGELOG.md](CHANGELOG.md) 与 [GitHub Releases](https://github.com/kingdream-cn/noteanchor/releases)

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎自用、二次定制与团队内部分发。
