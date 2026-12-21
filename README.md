# dyxw · A股多源新闻热点简报

数据源：央视网（新闻联播 / 朝闻天下 / 新闻30分）+ 财联社电报。

- `news.html`：主页面（央视三档各 TOP6 提炼热点 + 财联社 TOP10，前端动态归因）
- `index.html`：入口跳转到 `news.html`
- `fetch_news.py`：抓取脚本，产出 `cls_latest.json`、`cctv_latest.json`
- `.github/workflows/update-cls.yml`：仅北京时间 08:00–20:30 每 5 分钟抓取并提交快照

页面自动同步窗口同为 08:00–20:30（每 5 分钟），其余时段暂停；财联社「立即刷新」可随时手动同步。

## 访问

开启 GitHub Pages（Settings → Pages → Deploy from a branch → main / root）后：

- https://linxyes.github.io/dyxw/
- https://linxyes.github.io/dyxw/news.html
