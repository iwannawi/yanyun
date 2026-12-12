# 燕云十六州 · 历史文旅站

一个以「燕云十六州」为主题的单页历史文旅网站：从失地、山河形胜、疆域图、遗迹、光复，到行前功课与行路清单，用滚动叙事串起十六州的地理与史事。

## 站点结构

- `site/` — 站点本体，纯静态、单文件自包含
  - `index.html` — 页面、样式、脚本、数据全在一个文件内（约 410 KB）
  - `assets/img/` — 遗迹大图与缩略图（24 处 ×2）
  - `assets/map/` — 地图底图（按 DPR 分档）与分享封面
  - `vercel.json` — 静态托管缓存策略
- `tests/` — 自动化测试
  - `run_tests.py` — 17 组 136 条用例（自动 119 + 人工 17），Playwright + axe-core + CDP
  - `serve.py` — 带 gzip 的本地静态服务器，供性能用例模拟 CDN 压缩
- `测试方案.md` / `测试报告.md` — 测试体系与实测结果
- `代码审查报告.md` — 十轮代码审查记录

## 本地预览

```bash
cd site && python3 ../tests/serve.py 8866 .
# 打开 http://127.0.0.1:8866/
```

## 跑测试

```bash
cd tests
python3 run_tests.py          # 全量 119 条自动用例
python3 run_tests.py C N A    # 指定分组
```

## 在线地址

- 正式站点：https://yanyun.iwannawi.top/
- 仓库：https://github.com/iwannawi/yanyun

## 部署

Vercel 项目 `yanyun` 已连接本仓库：**Root Directory = `site`**，无构建命令，`main` 分支推送即自动部署。

改完站点后：

```bash
git add -A && git commit -m "说明改动" && git push
```

域名 `yanyun.iwannawi.top` 走 Cloudflare 代理指向 Vercel，`site/vercel.json` 负责缓存策略。

站点内容约定：

- 十六州州名、今地、遗迹州属均以正史与地方志为准，遗迹卡片标注「（古X州）」
- 寰州境内暂无收录实景，以城址说明代替
- 地图州界按历史范围绘制，不含易州、赤城等非十六州地名
