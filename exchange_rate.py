
import requests
import time
from decimal import Decimal, InvalidOperation

# 基本設定
API_URL = "https://open.er-api.com/v6/latest/{}"
CACHE_DURATION = 3600
rate_cache = {}


def get_spot_rate(currency: str, manual_rate=None) -> Decimal:

    # 整理貨幣代碼
    currency = currency.upper().strip()

    # 檢查貨幣代碼格式
    if len(currency) != 3 or not currency.isascii() or not currency.isalpha():
        raise ValueError("請輸入正確的三碼貨幣代碼，例如 JPY。")

    # 取得目前時間
    current_time = time.monotonic()

    # 檢查一小時內的快取
    if currency in rate_cache:
        cached_rate, cached_time = rate_cache[currency]

        if current_time - cached_time < CACHE_DURATION:
            print("使用快取匯率")
            return cached_rate

    try:
        # 向 API 取得資料
        url = API_URL.format(currency)
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        # 檢查 API 回傳結果
        if data.get("result") != "success":
            raise ValueError("API 回傳資料不正確")

        # 取得匯率並轉換型別
        rate = Decimal(str(data["rates"]["TWD"]))

        # 檢查匯率
        if not rate.is_finite() or rate <= 0:
            raise ValueError("匯率數值不合理")

        # 儲存匯率及時間
        rate_cache[currency] = (rate, time.monotonic())

        print("成功取得最新匯率")
        return rate

    except (requests.RequestException, ValueError,
            KeyError, InvalidOperation, TypeError) as error:

        print(f"取得匯率失敗：{error}")

        # 備用方案一：使用舊匯率
        if currency in rate_cache:
            print("改用先前儲存的匯率")
            return rate_cache[currency][0]

        # 備用方案二：使用手動匯率
        if manual_rate is not None:
            try:
                manual_rate = Decimal(str(manual_rate))
            except InvalidOperation:
                raise ValueError("手動匯率必須是有效數字")

            if not manual_rate.is_finite() or manual_rate <= 0:
                raise ValueError("手動匯率必須大於零")

            print("使用手動輸入的匯率")
            return manual_rate

        raise RuntimeError("無法取得匯率，請手動輸入匯率。")
