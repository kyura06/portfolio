#!/usr/bin/env python3
"""
يحدّث prices.json بأسعار الأسهم والصناديق والعملات.

القواعد:
- لا يكتب قيمة جديدة إلا إذا جاءت من المصدر وكانت رقماً موجباً.
- عند فشل رمز أو المصدر كله، يحتفظ بالقيمة القديمة مع تاريخها.
- يكتب الملف بطريقة آمنة (ملف مؤقت ثم استبدال) حتى لا يتلف عند انقطاع.
- لا يستخدم أي مكتبة خارجية، فيعمل بدون تثبيت.
"""
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.abspath(__file__))
SYMBOLS_FILE = os.path.join(ROOT, "symbols.json")   # قائمة الرموز التي تتابعها
PRICES_FILE = os.path.join(ROOT, "prices.json")
RIYADH = timezone(timedelta(hours=3))
UA = "Mozilla/5.0 (portfolio-tracker)"
TIMEOUT = 15


def log(msg):
    print(f"[{datetime.now(RIYADH):%Y-%m-%d %H:%M}] {msg}", file=sys.stderr)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json_atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def fetch_yahoo_price(symbol):
    """يعيد آخر سعر إغلاق أو سعر السوق كرقم موجب، أو None عند الفشل."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/"
           + urllib.parse.quote(symbol) + "?range=5d&interval=1d")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            data = json.load(r)
        meta = data["chart"]["result"][0]["meta"]
        price = meta.get("regularMarketPrice")
        if isinstance(price, (int, float)) and price > 0:
            return float(price)
        return None
    except Exception as e:  # الشبكة أو تغيّر شكل الاستجابة: نسجّل ونتابع
        log(f"فشل {symbol}: {e.__class__.__name__}")
        return None


def valid_price(p):
    return isinstance(p, (int, float)) and not isinstance(p, bool) and p == p and 0 < p < float('inf')


def main():
    symbols = load_json(SYMBOLS_FILE, {"symbols": []})["symbols"]
    current = load_json(PRICES_FILE, {"prices": {}, "asOf": None, "perSymbol": {}})
    prices = dict(current.get("prices", {}))
    per_symbol = dict(current.get("perSymbol", {}))

    updated, failed = [], []
    for sym in symbols:
        yahoo = sym.get("yahoo")
        key = sym.get("key")
        if not yahoo or not key:
            continue
        price = fetch_yahoo_price(yahoo)
        # تحقق ثانٍ قبل الكتابة: لا يدخل إلى الملف إلا رقم موجب ومنتهٍ
        if not valid_price(price):
            failed.append(key)
            continue  # نُبقي القيمة القديمة كما هي
        prices[key] = round(price, 4)
        per_symbol[key] = datetime.now(RIYADH).strftime("%Y-%m-%d %H:%M")
        updated.append(key)

    if not updated and failed:
        # لا شيء تحدّث: لا نغيّر ملف الأسعار ولا تاريخه، فيبقى التنبيه صادقاً
        log("لم يتحدث أي سعر، يبقى الملف كما هو")
        return 0

    out = {
        "asOf": datetime.now(RIYADH).strftime("%Y-%m-%d %H:%M"),
        "prices": prices,
        "perSymbol": per_symbol,
        "failed": failed,
    }
    save_json_atomic(PRICES_FILE, out)
    log(f"تحدّث {len(updated)} سعر، فشل {len(failed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
