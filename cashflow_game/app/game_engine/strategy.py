"""Player-initiated moves: one shared focus before closing the monthly event."""

from .actions import action_lock_reason, preview_action
from .progression import strategy_used, unlocked


def strategy_choices(state, with_previews=True):
    salary = state["salary"]
    investment = round(max(200, min(5000, salary * 0.3)))
    tuition = round(max(150, min(1500, salary * 0.12)))
    portfolio = round(max(1000, min(12000, salary * 0.8)))
    business = round(max(1500, min(15000, salary * 1.2)))
    choices = [
        {
            "id": "invest", "title": "Invertir en un fondo", "symbol": "↗", "description": "Construye ingreso pasivo sin esperar una carta de oportunidad.",
            "effects": {"cash": -investment, "asset": {"name": "Fondo de inversión periódica", "type": "Paper assets", "value": investment, "income": round(investment * 0.006, 2), "risk": "market", "holding_key": "strategic_fund"}},
        },
        {
            "id": "study", "title": "Formarte", "symbol": "◇", "description": "Sube un nivel de educación. Con nivel 3 accedes a análisis y con nivel 5 a opciones avanzadas.",
            "requirement": "Ya alcanzaste educación 10." if state["education"] >= 10 else None,
            "effects": {"cash": -tuition, "education": 1, "stress": 4},
        },
        {
            "id": "rest", "title": "Recuperar energía", "symbol": "☀", "description": "Reduce 12 de estrés sin gastar caja. Sacrificas el foco que podrías usar para crecer.",
            "requirement": "Tu energía ya está recuperada." if state["stress"] <= 10 else None,
            "effects": {"stress": -12},
        },
        {
            "id": "income_portfolio", "title": "Cartera de rentas", "symbol": "▥", "description": "Un aporte mayor, con más ingreso pasivo y exposición al mercado.",
            "requirement": None if unlocked(state, "income_portfolio") else "Completa «Tu dinero empieza a trabajar».",
            "effects": {"cash": -portfolio, "asset": {"name": "Cartera de rentas", "type": "Paper assets", "value": portfolio, "income": round(portfolio * 0.009, 2), "risk": "market", "holding_key": "income_portfolio"}},
        },
        {
            "id": "business", "title": "Crear un pequeño negocio", "symbol": "▱", "description": "Más flujo potencial, pero exige energía y puede tener meses de ingresos reducidos.",
            "requirement": None if unlocked(state, "business") else "Completa «Sin acreedores».",
            "effects": {"cash": -business, "stress": 8, "asset": {"name": "Negocio propio", "type": "Small business", "value": business, "income": round(business * 0.018, 2), "risk": "execution", "holding_key": "strategic_business"}},
        },
    ]
    for index, debt in enumerate(state["debts"]):
        payment = round(min(debt["balance"], max(100, salary * 0.25)), 2)
        choices.append({
            "id": f"repay_{index}", "title": f"Amortizar · {debt['name']}", "symbol": "↓", "description": "Elige qué deuda atacar. La cuota desaparece al liquidarla; un abono parcial reduce saldo e intereses.",
            "effects": {"cash": -payment, "pay_debt": payment, "pay_debt_index": index, "credit_score": 3},
        })
    return [_prepare_choice(state, choice, with_previews) for choice in choices]


def management_choice(state, action_id):
    """Selling and expense cuts consume the same focus as investing or resting."""
    if action_id == "cut_expenses":
        allowed = state["expenses"] > state.get("starting_expenses", state["expenses"]) * 1.05
        choice = {
            "id": action_id, "title": "Recortar gastos", "description": "Reduce gastos un 8%, a cambio de 12 de estrés.",
            "requirement": None if allowed else "Tus gastos ya están ajustados.",
            "effects": {"expenses": -round(state["expenses"] * 0.08, 2), "stress": 12},
        }
    else:
        parts = action_id.split("_")
        if len(parts) != 3 or parts[0] != "sell" or not parts[1].isdigit() or parts[2] not in {"50", "100"}:
            return None
        index, percent = int(parts[1]), int(parts[2]) / 100
        if index >= len(state["assets"]):
            return None
        asset = state["assets"][index]
        if asset.get("type") == "Education" or (percent == 1 and asset.get("type") != "Paper assets"):
            return None
        choice = {"id": action_id, "title": f"Vender {int(percent * 100)}% · {asset['name']}", "description": "Convierte patrimonio en caja. Hay un descuento por liquidez y perderás parte del ingreso pasivo.", "effects": {"sell_asset_index": index, "sell_percent": percent}}
    return _prepare_choice(state, choice)


def _prepare_choice(state, choice, with_preview=True):
    choice["effects"].update({"_effects_resolved": True, "label": choice["title"], "interpretation": choice["description"], "lesson": "Elegir también es renunciar"})
    reason = choice.get("requirement") or action_lock_reason(state, choice["effects"])
    if strategy_used(state):
        reason = "Foco utilizado. Resuelve el evento para abrir una nueva ronda."
    if state.get("status") != "playing":
        reason = "La partida ha terminado."
    choice["lock_reason"] = reason
    choice["available"] = not reason
    if with_preview:
        choice["preview"] = preview_action(state, choice["effects"])
    return choice
