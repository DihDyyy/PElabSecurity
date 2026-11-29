import csv
import html
import io
import json


def safe_csv(value):
    value = str(value if value is not None else "")
    # Cả whitespace trước ký tự công thức cũng được kiểm tra.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else value


def report(analysis, format):
    # Không xuất vector lưu tùy chọn; không bao giờ có binary trong DB.
    payload = {k: v for k, v in analysis.items() if k != "vector"}
    if format == "json":
        return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), "application/json"
    if format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["Trường", "Giá trị"])
        for key, value in payload.items():
            text = json.dumps(value, ensure_ascii=False, allow_nan=False) if isinstance(value, (dict, list)) else value
            writer.writerow([safe_csv(key), safe_csv(text)])
        return "\ufeff" + output.getvalue(), "text/csv; charset=utf-8"
    escaped = html.escape(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False))
    return ("<!doctype html><html lang='vi'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
            "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            "<title>Báo cáo PE Insight Lab</title><style>body{font:16px/1.6 system-ui;margin:32px;max-width:1100px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>"
            "<h1>Báo cáo PE Insight Lab</h1><p>Chỉ phân tích tĩnh. Điểm chưa hiệu chuẩn. SHAP raw có đơn vị log-odds. Provenance và thời điểm giữ nguyên theo môi trường thực hiện.</p><pre>" + escaped + "</pre></html>"), "text/html; charset=utf-8"
