import json
from pathlib import Path

LOCAL_STORE_PATH = Path("/tmp/trip_budget_local_store.json")


def _load_store() -> dict:
    if not LOCAL_STORE_PATH.exists():
        return {}
    try:
        return json.loads(LOCAL_STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_store(data: dict) -> bool:
    try:
        LOCAL_STORE_PATH.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    except Exception:
        return False


def get_supabase_client():
    # 目前先回傳本地儲存物件，待 Supabase 設定完成後可替換為真實 client
    return {"mode": "local_fallback"}


def save_expense(supabase, user_sub: str, record: dict) -> bool:
    store = _load_store()
    user_data = store.setdefault(user_sub, {"expenses": [], "config": None})
    user_data["expenses"].append(record)
    return _save_store(store)


def load_all_expense(supabase, user_sub: str):
    store = _load_store()
    user_data = store.get(user_sub)
    if not user_data:
        return []
    return list(user_data.get("expenses", []))


def save_trip_config(
    supabase,
    user_sub: str,
    cashback,
    handling_fee,
    cash_ex_rate,
    daily_budget: dict,
    daily_spend: dict,
) -> bool:
    store = _load_store()
    user_data = store.setdefault(user_sub, {"expenses": [], "config": None})
    config_dict = {
        "刷卡回饋 (%)": float(cashback),
        "海外刷卡手續費 (%)": float(handling_fee),
        "現金匯率": float(cash_ex_rate),
    }
    user_data["config"] = [config_dict, dict(daily_budget), dict(daily_spend)]
    return _save_store(store)


def load_trip_config(supabase, user_sub: str):
    store = _load_store()
    user_data = store.get(user_sub)
    if not user_data or not user_data.get("config"):
        return None
    return user_data["config"]
    