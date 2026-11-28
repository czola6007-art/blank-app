from decimal import Decimal, ROUND_HALF_UP


def calculate_daily_budget_status(
    target_date: str,
    daily_budgets: dict,
    expenses_list: list,
) -> dict:
    budget_dec = Decimal(str(daily_budgets.get(target_date, 0)))

    spent_dec = Decimal("0")
    for item in expenses_list:
        if item.get("date") == target_date:
            spent_dec += Decimal(str(item.get("twd_amount", 0)))

    spent_dec = spent_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    diff_dec = budget_dec - spent_dec

    is_overbudget = spent_dec > budget_dec
    over_amount = (spent_dec - budget_dec) if is_overbudget else Decimal("0")
    remaining_budget = diff_dec if not is_overbudget else Decimal("0")

    # 將當日結餘或超支平攤到後續日期
    future_dates = sorted([d for d in daily_budgets.keys() if d > target_date])
    updated_budgets = {k: Decimal(str(v)) for k, v in daily_budgets.items()}

    if future_dates:
        adjustment_per_day = (diff_dec / Decimal(len(future_dates))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        for fd in future_dates:
            updated_budgets[fd] = max(Decimal("0"), updated_budgets[fd] + adjustment_per_day)

    return {
        "daily_budget": budget_dec,
        "total_spent": spent_dec,
        "remaining_budget": remaining_budget,
        "is_overbudget": is_overbudget,
        "over_amount": over_amount,
        "updated_budgets": updated_budgets,
    }