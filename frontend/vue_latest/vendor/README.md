# vendor/ —— 前端离线固定依赖

这个目录里只有两个第三方运行时库，**没有一行是本项目代码**。它们被放进仓库只有一个原因：

> **V11.80 之前，`index.html` 从 `unpkg.com` 引 Vue 与 Cytoscape。断网、CDN 被墙、
> 公司防火墙拦 CDN 的时候，页面整站白屏 —— 而且所有无头测试都发现不了，
> 因为它们根本不加载这两个文件（`verify_frontend_headless.js` 用 vm 直接 require `js/*.js`）。**

桌面安装版尤其致命：用户双击图标 → 浏览器打开 `127.0.0.1:5099` → 白屏 → 用户只会说「装了打不开」。

| 文件 | 包 | 版本 | 体积 | 许可 |
|---|---|---|---|---|
| `vue.global.prod.js` | [vue](https://github.com/vuejs/core) | 3.5.44 | 170,605 B | MIT（`LICENSE.vue.txt`） |
| `cytoscape.min.js` | [cytoscape.js](https://github.com/cytoscape/cytoscape.js) | 3.28.1 | 365,827 B | MIT（`LICENSE.cytoscape.txt`） |

版本、来源 URL、sha256 全部登记在 `MANIFEST.json`，由 `tests/check_offline_assets.py` 校验。

## 两条容易被误解的地方

**1. 为什么是 `vue.global.prod.js` 而不是原来 CDN 上的 `vue.global.js`？**

原来引的 `vue.global.js` 是**开发构建**（带警告、带 devtools 钩子、未压缩，约 590 KB）。
发布版不该带开发构建：它会在控制台打印 "You are running a development build of Vue"，
而且打包后的程序是 `--windowed`、**根本不存在控制台**，那些警告没人看得到 ——
真要看警告请从源码跑：把下面这行临时换回 `vue.global.js` 即可。

两个构建都**含模板编译器**（`vue.global` 家族 = full build），所以 `index.html` 里的
in-DOM 模板照旧工作，不需要改成 SFC 或运行时版。行为差异只有「警告不再打印」。

**2. 为什么版本从 `vue@3`（浮动）变成 `3.5.44`（钉死）？**

`vue@3` 是**浮动标签**，unpkg 会把它 302 到当时的 3.x 最新版：2026-10-21 实测指向
`3.5.44`。也就是说以前的「能跑」是**当时那一刻**的 CDN 状态，CDN 升到 3.6 时
前端会在没人改过代码的情况下变样。钉死版本 + 校验哈希之后，仓库里是哪一版就是哪一版。

## 怎么升级

```bat
:: 1) 下载（版本自己改）
curl -sSL -o frontend\vue_latest\vendor\vue.global.prod.js ^
     https://unpkg.com/vue@3.5.44/dist/vue.global.prod.js

:: 2) 算哈希（先做 CRLF→LF 归一，理由见 MANIFEST 的 _note）
.\venv_rag\Scripts\python.exe -c "import hashlib,sys;d=open(r'frontend\vue_latest\vendor\vue.global.prod.js','rb').read().replace(b'\r\n',b'\n');print(hashlib.sha256(d).hexdigest())"

:: 3) 把新版本 / 新哈希写进 MANIFEST.json，然后：
.\venv_rag\Scripts\python.exe tests\check_offline_assets.py
node tests\verify_frontend_headless.js
```

升级完**必须在真浏览器里过一遍图谱页**（无头 harness 用的是 cytoscape 桩，
从不解样式表、也从不画图 —— 见 AGENTS §6「桩替你通过了，不等于真库能通过」）。
