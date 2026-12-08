import pandas as pd
import streamlit as st
from decimal import Decimal, ROUND_HALF_UP

# 匯入各成員模組
from exchange_rate import get_spot_rate, rate_cache
from budget_manager import calculate_daily_budget_status
from data_storage import (
    get_supabase_client,
    save_expense,
    load_all_expense,
    save_trip_config,
    load_trip_config,
)

# ==========================================
# 頁面基本設定與 Supabase 連線初始化
# ==========================================
st.set_page_config(
    page_title="旅遊記帳與預算管理系統", page_icon="✈️", layout="wide"
)

st.title("✈️ 智慧旅遊記帳與預算看板")
st.markdown("已整合 **即時匯率快取**、**動態超支預警** 與 **Supabase 雲端同步**。")

# 初始化 Supabase Client（快取連線避免重複建立）
@st.cache_resource
def init_db():
    return get_supabase_client()

supabase = init_db()

# ==========================================
#使用者登入驗證 (st.login 與測試帳號相容機制)
# ==========================================
st.sidebar.header("👤 使用者帳號與雲端同步")

user_sub = None
# 檢查環境是否支援且已設定 st.login()
if hasattr(st, "user") and getattr(st.user, "is_logged_in", False):
    user_sub = getattr(st.user, "sub", None) or getattr(st.user, "email", "default_user")
    st.sidebar.success(f"已登入：{user_sub}")
    if st.sidebar.button("登出"):
        st.logout()
else:
    # 提供正式 OIDC 登入按鈕，同時保留手動輸入 ID 方便無 OIDC 設定時測試
    col_login1, col_login2 = st.sidebar.columns([1, 1])
    with col_login1:
        if hasattr(st, "login") and st.button("🔐 Google 登入"):
            try:
                st.login()
            except Exception:
                st.sidebar.warning("尚未設定 secrets.toml OIDC，請先使用下方測試 ID。")
    user_sub = st.sidebar.text_input("目前操作帳號 ID (user_sub)", value="demo_user_01")

# 當切換 user_sub 或初次進入時，從 Supabase 載入歷史資料與設定
if "loaded_user" not in st.session_state or st.session_state.loaded_user != user_sub:
    with st.spinner("正在從 Supabase 雲端載入帳本與設定..."):
        # 1. 載入消費紀錄
        cloud_expenses = load_all_expense(supabase, user_sub)
        if cloud_expenses is False:
            st.toast("⚠️ 雲端消費紀錄載入失敗，暫時使用本地空白帳本。", icon="⚠️")
            st.session_state.expenses = []
        elif cloud_expenses is True:
            st.session_state.expenses = []
        else:
            st.session_state.expenses = cloud_expenses

        # 2. 載入設定檔與預算
        cloud_cfg = load_trip_config(supabase, user_sub)
        if isinstance(cloud_cfg, list) and len(cloud_cfg) == 3:
            st.session_state.saved_config = cloud_cfg[0]
            st.session_state.saved_daily_budget = cloud_cfg[1]
        else:
            st.session_state.saved_config = None
            st.session_state.saved_daily_budget = {}

        st.session_state.loaded_user = user_sub

# ==========================================
#側邊欄設定匯率、手續費、刷卡回饋與每日預算
# ==========================================
st.sidebar.divider()
st.sidebar.header("⚙️ 旅遊全域設定")

saved_cfg = st.session_state.get("saved_config") or {}
init_fee = float(saved_cfg.get("海外刷卡手續費 (%)", 1.5))
init_cashback = float(saved_cfg.get("刷卡回饋 (%)", 2.0))
init_ex_rate = float(saved_cfg.get("現金匯率", 0.21))

currency_option = st.sidebar.selectbox(
    "選擇當地幣別", ["JPY (日圓)", "USD (美元)", "EUR (歐元)", "KRW (韓元)"]
)
currency_code = currency_option[:3]

use_manual_rate = st.sidebar.checkbox( "手動指定現金匯率（僅適用現金支付）", value=False)
manual_input = st.sidebar.number_input(
    f"現金匯率 (1 {currency_code} = ? TWD)",
    min_value=0.0001,
    value=init_ex_rate,
    step=0.001,
    format="%.4f",
)


# 取得 API／快取匯率，作為刷卡參考匯率
if st.sidebar.button("🔄 重新取得匯率"):
    rate_cache.pop(currency_code, None)
try:
    live_rate = get_spot_rate(currency_code)

    st.sidebar.success(
        f"🌐 API/快取匯率：1 {currency_code} = {live_rate:.4f} TWD"
    )

except (ValueError, RuntimeError) as err:
    st.sidebar.error(str(err))
    live_rate = None

# 設定現金匯率
if use_manual_rate:
    cash_rate = Decimal(str(manual_input))
else:
    cash_rate = live_rate

# 設定刷卡匯率
credit_card_rate = live_rate

# 分別顯示現金與刷卡匯率
if cash_rate is not None:
    st.sidebar.info(
        f"💵 現金匯率：1 {currency_code} = {cash_rate:.4f} TWD"
    )
else:
    st.sidebar.warning("請手動設定現金匯率")

if credit_card_rate is not None:
    st.sidebar.info(
        f"💳 刷卡參考匯率：1 {currency_code} = {credit_card_rate:.4f} TWD"
    )
else:
    st.sidebar.warning("目前無法取得刷卡參考匯率")


credit_card_fee = st.sidebar.slider(
    "海外刷卡手續費 (%)", min_value=0.0, max_value=5.0, value=init_fee, step=0.1
)
credit_card_cashback = st.sidebar.slider(
    "海外刷卡回饋 (%)", min_value=0.0, max_value=10.0, value=init_cashback, step=0.1
)

st.sidebar.divider()
st.sidebar.subheader("📅 旅遊天數與每日預算設定")

start_date = st.sidebar.date_input("出發日期", value=pd.Timestamp.now().date())
trip_days = st.sidebar.number_input("旅遊總天數", min_value=1, max_value=30, value=3, step=1)
base_daily_budget = st.sidebar.number_input("每日預設預算上限 (TWD)", min_value=100, value=2000, step=100)

trip_dates = [
    (pd.Timestamp(start_date) + pd.Timedelta(days=i)).strftime("%Y-%m-%d")
    for i in range(trip_days)
]

# 優先套用雲端已存的每日預算，若無則使用預設值
saved_budgets = st.session_state.get("saved_daily_budget") or {}
daily_budgets_dict = {
    d: saved_budgets.get(d, base_daily_budget) for d in trip_dates
}

selected_date = st.sidebar.selectbox("選擇當前檢視/記帳日期", trip_dates)

# 計算目前各日累積花費字典 daily_spend
daily_spend_dict = {d: 0.0 for d in trip_dates}
for rec in st.session_state.expenses:
    d_key = rec["日期"]
    daily_spend_dict[d_key] = round(daily_spend_dict.get(d_key, 0.0) + rec["換算台幣"], 2)


# 儲存設定至 Supabase 按鈕
if st.sidebar.button(
    "☁️ 儲存設定與預算至雲端",
    use_container_width=True,
    disabled=(cash_rate is None),
):
    save_res = save_trip_config(
        supabase=supabase,
        user_sub=user_sub,
        cashback=Decimal(str(credit_card_cashback)),
        handling_fee=Decimal(str(credit_card_fee)),
        cash_ex_rate=cash_rate,
        daily_budget=daily_budgets_dict,
        daily_spend=daily_spend_dict,
    )

    if save_res is False:
        st.sidebar.error("❌ 設定檔儲存失敗，請檢查 Supabase 連線或資料表結構。")
    else:
        st.sidebar.success("✅ 旅遊設定與預算已同步至雲端！")


# ==========================================
#主畫面：記帳資料輸入表單
# ==========================================
st.subheader(f"📝 新增消費記錄（記帳日：{selected_date}）")

with st.form("expense_form", clear_on_submit=True):
    col1, col2 = st.columns(2)

    with col1:
        item_name = st.text_input("消費名稱 (例如: 敘敘苑燒肉)")
        amount = st.number_input(f"金額 ({currency_code})", min_value=0.0, value=0.0, step=10.0)

    with col2:
        category = st.selectbox("消費類別", ["餐飲", "交通", "購物", "住宿", "其他"])
        payment_method = st.radio("支付方式", ["現金", "刷卡"], horizontal=True)

    submitted = st.form_submit_button("確認新增記帳")


if submitted:
    if not item_name:
        st.warning("請輸入消費名稱！")
    elif amount <= 0:
        st.warning("金額必須大於 0！")
    else:
        dec_amount = Decimal(str(amount))

        if payment_method == "刷卡":
            # 確認刷卡匯率是否存在
            if credit_card_rate is None:
                st.error("目前無法取得刷卡匯率，請稍後再試。")
                st.stop()

            # 納入海外刷卡手續費與刷卡回饋淨費率
            net_rate = Decimal("1") + (
                Decimal(str(credit_card_fee))
                - Decimal(str(credit_card_cashback))
            ) / Decimal("100")

            twd_amount = dec_amount * credit_card_rate * net_rate

        else:
            # 確認現金匯率是否存在
            if cash_rate is None:
                st.error("請先手動設定現金匯率。")
                st.stop()

            twd_amount = dec_amount * cash_rate

        twd_rounded = float(
            twd_amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )
        )


        new_record = {
            "日期": selected_date,
            "項目": item_name,
            "外幣金額": amount,
            "支付方式": payment_method,
            "類別": category,
            "換算台幣": twd_rounded,
        }

        # 1. 寫入 Supabase 雲端資料庫
        db_res = save_expense(supabase, user_sub, new_record)
        if db_res is False:
            st.error("⚠️ 雲端寫入失敗，僅暫存於本次瀏覽階段。")
        else:
            st.toast("☁️ 已同步儲存至 Supabase！", icon="☁️")


        # 2. 更新本地狀態並同步更新雲端 daily_spend
        st.session_state.expenses.append(new_record)

        daily_spend_dict[selected_date] = round(
            daily_spend_dict.get(selected_date, 0.0)
            + twd_rounded, 2
        )

        if cash_rate is not None:
            save_trip_config(
                supabase=supabase,
                user_sub=user_sub,
                cashback=Decimal(str(credit_card_cashback)),
                handling_fee=Decimal(str(credit_card_fee)),
                cash_ex_rate=cash_rate,
                daily_budget=daily_budgets_dict,
                daily_spend=daily_spend_dict,
            )
        else:
            st.warning("現金匯率尚未設定，暫未同步預算設定。")

        st.success(
            f"成功新增消費：{item_name}（淨支出 NT$ {twd_rounded:,.2f}）！"
        )



df_expenses = (
    pd.DataFrame(st.session_state.expenses)
    if st.session_state.expenses
    else pd.DataFrame(columns=["日期", "項目", "外幣金額", "支付方式", "類別", "換算台幣"])
)


# ==========================================
# 成員 C 的警示結果與預算控制
# ==========================================
st.divider()
st.subheader(f"📊 {selected_date} 預算與財務狀況")

formatted_expenses = [
    {"date": rec["日期"], "twd_amount": rec["換算台幣"]}
    for rec in st.session_state.expenses
]

budget_status = calculate_daily_budget_status(
    target_date=selected_date,
    daily_budgets=daily_budgets_dict,
    expenses_list=formatted_expenses,
)

current_budget = float(budget_status["daily_budget"])
total_spent = float(budget_status["total_spent"])
remaining_budget = float(budget_status["remaining_budget"])
is_over_budget = budget_status["is_overbudget"]
over_amount = float(budget_status["over_amount"])
updated_budgets = budget_status["updated_budgets"]

if is_over_budget:
    st.error(f"🚨 【超支警告】{selected_date} 預算已超支 NT$ {over_amount:,.0f} 元！請控制後續開銷。")
    st.metric(
        label="當日總花費 / 預算上限",
        value=f"NT$ {total_spent:,.2f}",
        delta=f"-NT$ {over_amount:,.2f} (已超支)",
        delta_color="inverse",
    )
else:
    progress_val = min(total_spent / current_budget, 1.0) if current_budget > 0 else 0.0

    if progress_val >= 0.8:
        st.warning(f"⚠️ 注意：今日預算已使用 {progress_val * 100:.0f}%，即將達到上限！")
    else:
        st.success("✅ 財務狀況良好，繼續保持！")

    st.text(f"可用餘額進度條 (剩餘: NT$ {remaining_budget:,.2f} / 上限: NT$ {current_budget:,.0f})")
    st.progress(progress_val)
    st.metric(
        label="當日總花費 / 預算上限",
        value=f"NT$ {total_spent:,.2f}",
        delta=f"NT$ {remaining_budget:,.2f} 可用",
    )

future_dates = [d for d in sorted(updated_budgets.keys()) if d > selected_date]
if future_dates:
    with st.expander("🔮 查看後續天數自動調整後的可用預算（結餘增減平攤）", expanded=True):
        future_df = pd.DataFrame([
            {
                "未來日期": d,
                "原始預算 (TWD)": f"NT$ {daily_budgets_dict[d]:,.0f}",
                "調整後預算 (TWD)": f"NT$ {float(updated_budgets[d]):,.0f}",
                "每日增減幅度": f"{float(updated_budgets[d]) - daily_budgets_dict[d]:+,.0f}",
            }
            for d in future_dates
        ])
        st.dataframe(future_df, use_container_width=True, hide_index=True)


# ==========================================
# 5. 製作視覺化圖表與明細、匯出 CSV
# ==========================================
st.divider()
st.subheader("📈 花費視覺化與歷史明細")

if not df_expenses.empty:
    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        st.markdown("#### 依消費類別統計（全旅程）")
        category_df = df_expenses.groupby("類別")["換算台幣"].sum().reset_index()
        st.bar_chart(category_df.set_index("類別"))

    with col_chart2:
        st.markdown("#### 記帳明細列表")
        st.dataframe(df_expenses, use_container_width=True)

    csv_data = df_expenses.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        label="📥 下載匯出 CSV 帳本",
        data=csv_data,
        file_name=f"trip_expenses_{user_sub}.csv",
        mime="text/csv",
    )
else:
    st.info("目前尚無記帳資料，請在上方表單新增第一筆消費！")
