# 股票代码查询

前后端分离的 BaoStock 股票查询小程序。

## 本地运行

先安装后端依赖：

```powershell
python -m pip install baostock
```

在项目根目录打开第一个终端，启动 API：

```powershell
python stock_viewer.py
```

再打开第二个终端，启动静态网页：

```powershell
python -m http.server 5500 --directory frontend
```

浏览器访问 `http://127.0.0.1:5500`。API 健康检查地址为 `http://127.0.0.1:8001/health`。

## 部署时需要修改

- `frontend/index.html` 顶部的 `API_BASE_URL`：改成云服务器 API 的可访问地址。
- `stock_viewer.py` 顶部的 `API_HOST`：部署到服务器时设为 `0.0.0.0`；`API_PORT` 设置为实际监听端口。
- `stock_viewer.py` 中的 `CORS_ALLOW_ORIGIN`：部署时建议设置为前端网站的精确来源，例如 `https://your-site.example`，不要长期使用 `*`。
- 如果网页使用 HTTPS，API 也必须通过 HTTPS 提供，否则浏览器会拦截混合内容请求。可用 Nginx/Caddy 为 Python API 配置 HTTPS 反向代理。
- 云服务器安全组只需开放网页访问端口以及 API 端口（或只开放 HTTPS 反向代理端口）。不要把数据库、SSH 等管理端口开放给所有来源。

前端以 `POST /api/stock` 发送 JSON，字段为 `code`、`frequency`，以及可选的 `start_date`、`end_date`。API 返回 JSON 行情数据。
