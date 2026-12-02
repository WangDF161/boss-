# BOSS 直聘自动打招呼

基于 [DrissionPage](https://github.com/g1879/DrissionPage) 的 BOSS 直聘自动打招呼脚本：按关键词、城市、薪资分页抓取职位，逐个建立沟通并发送固定招呼语。

> 仅供个人求职学习使用。使用前请阅读并遵守 BOSS 直聘的用户协议，控制发送频率，因不当使用造成的账号风险由使用者自行承担。

## 功能

- 复用浏览器登录态，无需手动复制 Cookie
- 通过站内 API 分页抓取职位列表（职位名、公司、薪资、BOSS 信息、技能标签）
- 自动建立沟通并直达聊天页，发送固定招呼语
- 发送间隔随机停顿，降低请求频率

## 环境要求

- Windows / macOS / Linux
- Python 3.10+
- 本地已安装 Chrome 或 Edge

## 安装

```bash
pip install -r requirements.txt
```

## 配置

打开 `boss-自动打招呼.py`，修改顶部配置区：

| 配置项 | 说明 |
| --- | --- |
| `GREETING` | 招呼语，改成你自己的自我介绍 |
| `SEARCH_PARAMS.city` | 城市编码，如 `101020100` 上海、`101280600` 深圳、`100010000` 全国 |
| `SEARCH_PARAMS.query` | 搜索关键词，如 `java` |
| `SEARCH_PARAMS.salary` | 薪资段编码：`404`=5-10K、`405`=10-20K、`406`=20-30K、`407`=30-50K |
| `API_PAGES` | 抓取页数 |
| `START_PAGE` | 起始页 |

城市编码可参考项目内的 `city_code.json`。

## 运行

```bash
python boss-自动打招呼.py
```

1. 脚本会启动浏览器并打开 BOSS 直聘搜索页
2. 在浏览器中手动登录 BOSS 直聘
3. 登录完成后回到终端按回车，脚本自动抓取职位并发送招呼语

## 免责声明

本项目仅用于学习交流与个人求职，请勿用于批量骚扰、商业营销等用途。
