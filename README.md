# dyxw · A股多源新闻热点简报

数据源：央视网（新闻联播 / 朝闻天下 / 新闻30分）+ 财联社电报 + 财联社热点资讯榜。

- `news.html`：主页面（央视三档热点 + 财联社加红电报 + 热榜 TOP10，前端动态归因）
- `index.html`：入口跳转到 `news.html`
- `fetch_news.py`：抓取脚本，产出 `cls_latest.json`、`cctv_latest.json`、`cls_hot.json`
- `.github/workflows/update-cls.yml`：服务端定时直连接口抓取并提交快照，北京时间 08:00–15:55 每 5 分钟，其余时段每 15 分钟；单次抓取即退出，失败不覆盖旧快照

## 央视三档定稿机制（北京时间）

| 档位 | 开始抓取 | 静默定稿 | 最晚兜底 |
|---|---|---|---|
| 朝闻天下 | 06:00 | 内容连续 30 分钟无变化且 ≥2 次确认 | 12:00 |
| 新闻30分 | 12:00 | 同上 | 18:00 |
| 新闻联播 | 19:00 | 同上 | 次日 01:00 |

不写死结束时间：央视接口常在节目结束后继续补录或修订条目（如朝闻天下 09:30 后仍有多次修订、新闻联播 20:51 仍有修订），因此按内容静默自动判定定稿。`cctv_latest.json` 每档记录 `updated`（最后一次内容有变化的抓取时间）、`sig`、`quiet`、`locked`；锁定后跳过该档请求，次日新一期自动恢复。财联社电报与热榜不受影响，仍按 5 / 15 分钟节奏同步。

页面自动同步节奏与服务端对齐（5 / 15 分钟）；财联社「立即刷新」可随时手动同步。

## 访问

开启 GitHub Pages（Settings → Pages → Deploy from a branch → main / root）后：

- https://linxyes.github.io/dyxw/
- https://linxyes.github.io/dyxw/news.html
