# DangwindWebExtension

唐韵中古拼音（Dangwind）网页阅读助手，包含 **Chrome / Edge 浏览器扩展** 与 **油猴脚本（Tampermonkey / Violentmonkey）**，支持在任意网页为汉字加注 Ruby 拼音、强制替换中英文字体、调整行距、多音字高亮与点击切音、简繁互转及等宽对齐。

## 效果示例

![唐韵中古拼音网页注音效果示例](docs/demo.png)

## 目录结构

```text
DangwindWebExtension/
├── extension/                  # 浏览器扩展核心文件（Edge / Chrome 加载此目录）
│   ├── manifest.json           # Manifest V3 扩展清单
│   ├── content.js              # 页面注音、SPA 动态监听与样式注入逻辑
│   ├── popup.html / .css / .js # 扩展设置弹窗
│   ├── pinyin_dict.json        # 扩展专用拼音词典（含 4% 低频与 o/a 标记）
│   └── zh_conv.json            # OpenCC 单字简繁映射表
├── userscript/                 # 油猴脚本目录（桌面与安卓 Edge 通用）
│   └── dangwind_ruby.user.js   # 内联词典的单文件油猴脚本
└── tools/                      # 构建与词典导出工具
    ├── generate_dict_json.py   # 从 Dangwind.dict.yaml 导出 pinyin_dict.json 与 zh_conv.json
    └── build_userscript.py     # 将词典与逻辑内联打包生成 dangwind_ruby.user.js
```

## 安装与使用

### 方式一：浏览器扩展（桌面 Edge / Chrome）

1. 打开 `edge://extensions` 或 `chrome://extensions`。
2. 开启右上角 **开发人员模式**。
3. 点击 **加载解压缩的扩展**，选择本仓库下的 `extension/` 目录。
4. 点击浏览器工具栏上的扩展图标即可配置：
   - **总开关 / 单站开关**：支持全局启用或按当前域名单独配置。
   - **字体与行距**：自定义中文/英文字体名称与正文行距。
   - **Ruby 注音设置**：调整拼音字号、垂直偏移、左右间距、普通字/多音字颜色及等宽模式。
   - **读音与简繁**：支持过滤 4% 低频多音、选择 `ion/ian` 类读音偏好，以及简繁实时互转。
   - **多音字切音**：网页中红色高亮的多音字拼音可直接点击循环切换读音。

> 修改 `extension/` 内文件后，请在扩展管理页点击 **重新加载** 并刷新目标网页。

### 方式二：油猴脚本（安卓 Edge / 桌面 Tampermonkey）

1. 在浏览器中安装 **Tampermonkey** 或 **Violentmonkey** 扩展。
2. 导入或新建脚本，粘贴 `userscript/dangwind_ruby.user.js` 的全部内容并保存。
3. 打开任意网页后，点击页面右下角悬浮按钮（或在扩展菜单中点击设置入口）即可打开与桌面扩展一致的可视化设置面板。

## 重新生成词典与油猴脚本

当更新了 `D:\0音韻處理\Dangwind.dict.yaml` 或修改了注入逻辑时，可按顺序执行：

```powershell
# 1. 从 Dangwind.dict.yaml 重新导出 extension/pinyin_dict.json 与 extension/zh_conv.json
python tools/generate_dict_json.py

# 2. 重新打包单文件油猴脚本 userscript/dangwind_ruby.user.js
python tools/build_userscript.py
```

### 依赖项

- Python 3.8+
- `opencc-python-reimplemented`（`from opencc import OpenCC`）
- `fonttools`（`from fontTools.ttLib import TTFont`）
