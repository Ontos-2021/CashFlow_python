"""Persistent, optional challenges. Rewards unlock choices, never free money."""

from .metrics import debt_balance, metrics


MILESTONES = [
    {"id": "first_income", "title": "Tu dinero empieza a trabajar", "description": "Consigue tu primer ingreso pasivo.", "reward": "Desbloquea la cartera de rentas", "unlock": "income_portfolio"},
    {"id": "reserve_3", "title": "Colchón de seguridad", "description": "Reúne tres meses de obligaciones en caja.", "reward": "Desbloquea avance ágil de hasta seis meses", "unlock": "long_horizon"},
    {"id": "debt_free", "title": "Sin acreedores", "description": "Liquida tus deudas activas.", "reward": "Desbloquea crear un pequeño negocio", "unlock": "business"},
    {"id": "education_3", "title": "Invertir con criterio", "description": "Alcanza educación financiera 3.", "reward": "Desbloquea análisis de inversiones", "unlock": "investment_analysis"},
    {"id": "freedom_25", "title": "Constructor de libertad", "description": "Cubre el 25% de tus obligaciones con ingreso pasivo.", "reward": "Título: Constructor de libertad"},
    {"id": "reserve_6", "title": "Reserva blindada", "description": "Reúne seis meses de obligaciones en caja.", "reward": "Título: Reserva blindada"},
    {"id": "freedom_50", "title": "Mitad del camino", "description": "Cubre el 50% de tus obligaciones con ingreso pasivo.", "reward": "Título: Mitad del camino"},
    {"id": "freedom_100", "title": "Libertad sostenible", "description": "Cubre tus obligaciones con ingreso pasivo y conserva seis meses de reserva.", "reward": "Título: Financieramente libre"},
]


def initialize_progression(state):
    """Additive migration: old games keep their money, events and outcomes."""
    state.setdefault("revision", 0)
    state.setdefault("auto_advance", True)
    state.setdefault("milestones", {})
    state.setdefault("recent_milestones", [])
    state.setdefault("starting_debt", debt_balance(state))
    state.setdefault("strategic_actions_taken", 0)
    state.setdefault("decisions_taken", 0)
    state.setdefault("automatic_months", 0)
    state.setdefault("action_used_this_month", {"sell": False, "cut_expenses": False, "pay_debt": False})
    if "strategy_used_month" not in state:
        used = any(state.get("action_used_this_month", {}).values())
        state["strategy_used_month"] = state["month"] if used else None
    state.setdefault("active_goal", "first_income")


def milestone_progress(state, goal_id):
    data = metrics(state)
    if goal_id == "first_income":
        return 1 if data["passive_income"] > 0 else 0
    if goal_id == "debt_free":
        if not state["debts"]:
            return 1
        return max(0, 1 - data["debt_balance"] / max(1, state.get("starting_debt", data["debt_balance"])))
    if goal_id == "education_3":
        return state["education"] / 3
    if goal_id == "reserve_3":
        return data["runway"] / 3
    if goal_id == "reserve_6":
        return data["runway"] / 6
    if goal_id == "freedom_100":
        return min(data["freedom_ratio"], data["runway"] / 6)
    target = {"freedom_25": 0.25, "freedom_50": 0.5}[goal_id]
    return data["freedom_ratio"] / target


def update_progression(state, celebrate=True):
    initialize_progression(state)
    earned = []
    for goal in MILESTONES:
        if goal["id"] not in state["milestones"] and milestone_progress(state, goal["id"]) >= 1:
            state["milestones"][goal["id"]] = state["month"]
            earned.append(goal["id"])
    if celebrate:
        state["recent_milestones"] = list(dict.fromkeys(state["recent_milestones"] + earned))
    if state["active_goal"] in state["milestones"]:
        state["active_goal"] = next((g["id"] for g in MILESTONES if g["id"] not in state["milestones"]), None)
    return earned


def unlocked(state, feature):
    return any(goal.get("unlock") == feature and goal["id"] in state.get("milestones", {}) for goal in MILESTONES)


def strategy_used(state):
    return state.get("strategy_used_month") == state["month"] or any(state.get("action_used_this_month", {}).values())


def progression_view(state):
    goals = []
    for goal in MILESTONES:
        completed = goal["id"] in state["milestones"]
        goals.append({
            **goal,
            "completed": completed,
            "month": state["milestones"].get(goal["id"]),
            "progress": 100 if completed else round(max(0, min(1, milestone_progress(state, goal["id"]))) * 100, 1),
        })
    return {
        "goals": goals,
        "active": next((g for g in goals if g["id"] == state.get("active_goal")), None),
        "completed": [g for g in goals if g["completed"]],
        "recent": [g for g in goals if g["id"] in state.get("recent_milestones", [])],
        "count": len(state["milestones"]),
        "total": len(MILESTONES),
        "analysis_unlocked": unlocked(state, "investment_analysis"),
        "horizon": 6 if unlocked(state, "long_horizon") else 3,
    }
