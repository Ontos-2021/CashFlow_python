import json
from uuid import uuid4

from flask import redirect, render_template, request, session, url_for

from app import db
from .game_engine import apply_action, cut_expenses, enrich_state, final_report, new_game, pay_down_debt_action, profession_choices, sell_one_asset, start_month
from .models import GameState


def get_game_state():
    legacy_state = session.pop('game_state', None)
    if legacy_state:
        save_game_state(legacy_state)
        return legacy_state

    game_id = session.get('game_id')
    if not game_id:
        return None
    row = db.session.get(GameState, game_id)
    if row is None:
        return None
    try:
        return json.loads(row.data)
    except (ValueError, TypeError):
        return None


def save_game_state(state):
    game_id = session.get('game_id') or uuid4().hex
    row = db.session.get(GameState, game_id)
    data = json.dumps(state)
    if row is None:
        db.session.add(GameState(id=game_id, data=data))
    else:
        row.data = data
    db.session.commit()
    session['game_id'] = game_id
    session.modified = True
    return game_id


def init_routes(app):
    @app.route('/')
    def index():
        return render_template('index.html', professions=profession_choices())

    @app.route('/new-game', methods=['POST'])
    def new_game_route():
        profession_id = request.form.get('profession')
        valid_professions = {profession['id'] for profession in profession_choices()}
        if profession_id not in valid_professions:
            profession_id = 'administrativo'
        save_game_state(new_game(profession_id))
        return redirect(url_for('game'))

    @app.route('/game')
    def game():
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        if state.get('status') != 'playing':
            return redirect(url_for('report'))
        if not state.get('current_event'):
            start_month(state)
            state = enrich_state(state)
            save_game_state(state)
        return render_template('game.html', state=state)

    @app.route('/action/<action_id>', methods=['POST'])
    def action(action_id):
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        state = apply_action(state, action_id)
        save_game_state(state)
        if state.get('status') == 'playing':
            return redirect(url_for('game'))
        return redirect(url_for('report'))

    @app.route('/sell-asset', methods=['POST'])
    def sell_asset_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if state.get('action_used_this_month', {}).get('sell'):
            return redirect(url_for('game'))
        try:
            asset_index = int(request.form.get('asset_index', -1))
            percent = float(request.form.get('percent', 0.5))
        except (ValueError, TypeError):
            return redirect(url_for('game'))
        percent = max(0.1, min(1.0, percent))
        result = sell_one_asset(state, asset_index, percent)
        if result:
            state.setdefault('action_used_this_month', {})['sell'] = True
            state['last_discretionary_feedback'] = {
                'title': 'Activo vendido',
                'message': f'Vendiste {int(percent * 100)}% de {result["name"]} por ${result["proceeds"]:,.0f}.',
            }
            save_game_state(enrich_state(state))
        return redirect(url_for('game'))

    @app.route('/cut-expenses', methods=['POST'])
    def cut_expenses_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if state.get('action_used_this_month', {}).get('cut_expenses'):
            return redirect(url_for('game'))
        result = cut_expenses(state)
        if result:
            state.setdefault('action_used_this_month', {})['cut_expenses'] = True
            state['last_discretionary_feedback'] = {
                'title': 'Gastos recortados',
                'message': f'Recortaste ${result["reduction"]:,.0f} de gastos mensuales. Stress +12.',
            }
            save_game_state(enrich_state(state))
        return redirect(url_for('game'))

    @app.route('/pay-debt', methods=['POST'])
    def pay_debt_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if state.get('action_used_this_month', {}).get('pay_debt'):
            return redirect(url_for('game'))
        result = pay_down_debt_action(state)
        if result:
            state.setdefault('action_used_this_month', {})['pay_debt'] = True
            state['last_discretionary_feedback'] = {
                'title': 'Deuda reducida',
                'message': f'Pagaste ${result["payment"]:,.0f} de {result["name"]}. Credito +3.',
            }
            save_game_state(enrich_state(state))
        return redirect(url_for('game'))

    @app.route('/report')
    def report():
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        state = enrich_state(state)
        state["report"] = final_report(state)
        return render_template('report.html', state=state)

    @app.route('/healthz')
    def healthz():
        return 'ok'

    @app.route('/reset', methods=['POST'])
    def reset():
        game_id = session.pop('game_id', None)
        if game_id:
            row = db.session.get(GameState, game_id)
            if row:
                db.session.delete(row)
                db.session.commit()
        session.pop('game_state', None)
        return redirect(url_for('index'))