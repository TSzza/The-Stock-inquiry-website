"""BaoStock stock lookup API. Run: python stock_viewer.py"""
from __future__ import annotations

import json
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API_HOST = "0.0.0.0"  # Set to 0.0.0.0 when exposing the API from a server.
API_PORT = 2077  # Update frontend/index.html API_BASE_URL to match this port.
MAX_QUERY_ROWS = 20_000
CORS_ALLOW_ORIGIN = "*"  # For deployment, replace with the exact frontend origin.

def normalize_code(raw: str) -> tuple[str, str]:
    """Return BaoStock symbol and display exchange from common A-share forms."""
    code = (raw or "").strip().lower().replace(" ", "")
    code = code.replace(".", ".")
    if code.startswith(("sh.", "sz.")):
        exchange, number = code.split(".", 1)
    elif code.endswith((".sh", ".sz")):
        number, exchange = code.split(".", 1)
    else:
        number = code
        if len(number) != 6 or not number.isdigit():
            raise ValueError("代码格式不正确。请输入 6 位沪深 A 股代码，如 600519、000001 或 sh.600519。")
        exchange = "sh" if number.startswith(("5", "6", "9")) else "sz"
    if len(number) != 6 or not number.isdigit() or exchange not in ("sh", "sz"):
        raise ValueError("代码格式不正确。支持 6 位代码、sh.600519、sz.000001、600519.SH 等形式。")
    return f"{exchange}.{number}", exchange.upper()


def query_stock(raw_code: str, frequency: str = "d", start_date: str | None = None,
                end_date: str | None = None) -> dict:
    try:
        import baostock as bs
    except ImportError as exc:
        raise RuntimeError("尚未安装 BaoStock。请在终端运行：python -m pip install baostock") from exc

    code, exchange = normalize_code(raw_code)
    if frequency not in ("d", "w", "m"):
        raise ValueError("目前支持日线、周线和月线；BaoStock 分钟历史数据暂不在此演示版中提供。")
    today = date.today()
    if start_date or end_date:
        if not start_date or not end_date:
            raise ValueError("开始日期和结束日期需要同时提供。")
        try:
            start = date.fromisoformat(start_date)
            end = date.fromisoformat(end_date)
        except ValueError as exc:
            raise ValueError("日期格式无效，请使用 YYYY-MM-DD。") from exc
        if start > end:
            raise ValueError("开始日期不能晚于结束日期。")
        if end > today:
            raise ValueError("结束日期不能晚于今天。")
        if frequency == "m" and (end - start).days < 90:
            raise ValueError("月线查询区间至少需要 3 个月。")
        if frequency == "w" and (end - start).days < 7:
            raise ValueError("周线查询区间至少需要 7 天。")
    else:
        lookback = {"d": 370, "w": 370 * 3, "m": 370 * 5}[frequency]
        start = today - timedelta(days=lookback)
        end = today
    login = bs.login()
    if getattr(login, "error_code", "1") != "0":
        raise RuntimeError(f"BaoStock 登录失败：{getattr(login, 'error_msg', '未知错误')}")
    try:
        rs = bs.query_history_k_data_plus(
            code,
            "date,code,open,high,low,close,volume,pctChg",
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            frequency=frequency,
            adjustflag="2",  # 前复权
        )
        if getattr(rs, "error_code", "1") != "0":
            raise RuntimeError(f"BaoStock 查询失败：{getattr(rs, 'error_msg', '未知错误')}")
        rows = []
        while rs.next():
            if len(rows) >= MAX_QUERY_ROWS:
                raise RuntimeError("<ERROR> 查询数据量过大，请切换显示模式")
            raw = dict(zip(rs.fields, rs.get_row_data()))
            rows.append({
                "date": raw.get("date", ""), "open": raw.get("open", ""),
                "high": raw.get("high", ""), "low": raw.get("low", ""),
                "close": raw.get("close", ""), "volume": raw.get("volume", ""),
                "pct": raw.get("pctChg", ""),
            })
        if not rows:
            raise RuntimeError(f"无法查询 {code}：接口未返回行情记录。请检查代码是否有效，或稍后重试。")

        # Query the basic company profile for the display name.
        name = ""
        try:
            basic = bs.query_stock_basic(code=code)
            if getattr(basic, "error_code", "1") == "0" and basic.next():
                item = dict(zip(basic.fields, basic.get_row_data()))
                name = item.get("code_name", "")
        except Exception:
            pass
        return {"code": code, "exchange": exchange, "name": name, "frequency": frequency,
                "start": rows[0]["date"], "end": rows[-1]["date"], "rows": rows}
    finally:
        bs.logout()


class Handler(BaseHTTPRequestHandler):
    def send_body(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", CORS_ALLOW_ORIGIN)
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_body(204, "text/plain; charset=utf-8", b"")

    def do_GET(self) -> None:
        if self.path == "/health":
            self.send_body(200, "application/json; charset=utf-8", b'{"status":"ok"}')
        else:
            self.send_body(405, "application/json; charset=utf-8", b'{"error":"POST /api/stock required"}')

    def do_POST(self) -> None:

        if self.path == "/health":
            self.send_body(200, "application/json; charset=utf-8", b'{"status":"ok"}')
            return

        if self.path != "/api/stock":
            self.send_body(404, "application/json; charset=utf-8", b'{"error":"Not found"}')
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                raise ValueError("请求内容无效。")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("请求内容必须是 JSON 对象。")
            result = query_stock(payload.get("code", ""), payload.get("frequency", "d"),
                                 payload.get("start_date"), payload.get("end_date"))
            status = 200
        except (ValueError, json.JSONDecodeError) as exc:
            result, status = {"error": str(exc)}, 400
        except Exception as exc:
            result, status = {"error": str(exc)}, 502
        self.send_body(status, "application/json; charset=utf-8",
                       json.dumps(result, ensure_ascii=False).encode("utf-8"))

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")


if __name__ == "__main__":
    server = ThreadingHTTPServer((API_HOST, API_PORT), Handler)
    print(f"股票查询 API 已启动：http://{API_HOST}:{API_PORT}")
    print(f"健康检查：http://{API_HOST}:{API_PORT}/health")
    print("Ctrl+C 停止服务。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAPI 服务已停止。")
    finally:
        server.server_close()
