# dyxw · A股多源新闻热点简报

数据源：央视网（新闻联播 / 朝闻天下 / 新闻30分）+ 财联社电报 + 财联社热点资讯榜。

- `news.html`：主页面（央视三档热点 + 财联社最近 10 条电报 + 当日热度 TOP + 热榜 TOP10，前端动态归因）
- `index.html`：入口跳转到 `news.html`
- `fetch_news.py`：抓取脚本，产出 `cls_latest.json`、`cctv_latest.json`、`cls_hot.json`、`cls_daily.json`
- `.github/workflows/update-cls.yml`：服务端定时直连接口抓取并提交快照，北京时间工作日 08:00–15:59 每 7 分钟，其余时段（含周末全天）每 15 分钟；单次抓取即退出，失败不覆盖旧快照

## 更新机制

央视三档与财联社电报、热榜一样，每轮定时全量抓取，不做定稿锁定，避免节目结束后补录/修订被漏掉。每档记录 `updated`（最后一次内容有变化的抓取时间），页面直接展示该具体时间。卡片展示新闻联播/朝闻天下 TOP6、新闻30分 TOP10，跨源共振/板块/风险则按三档当日全量条目（最多各 30 条）统计。

财联社电报快照保留最近 20 条（接口单页上限），页面展示最近 10 条、A/B 级加红突出；`cls_daily.json` 按北京时间累积当日电报并按财联社官方热度加权（阅读数 500 分桶 + 分享/评论 + A/B 加红 + 置顶/推送）排序取 TOP30（跨天自动重置），页面「当日热度 TOP」展示前 20 条，解决实时窗口刷新即覆盖的问题，且按热度而非时间排序。共振/板块/风险按「当日热度 TOP + 实时全量 20 条电报 + 热榜 + 央视三档」五源重算；热榜保留 TOP20。四份 JSON 内容无变化时跳过写入，工作流随之跳过 commit 与 Pages 部署，减少无意义提交。页面自动同步节奏与服务端对齐（工作日 7 / 其余 15 分钟）。

## 访问

开启 GitHub Pages（Settings → Pages → Deploy from a branch → main / root）后：

- https://linxyes.github.io/dyxw/
- https://linxyes.github.io/dyxw/news.html
