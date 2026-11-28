import json
import math
from uuid import uuid4

from flask import flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import update

from app import db
from .game_engine import (
    MILESTONES, apply_action, apply_strategic_action, enrich_state, final_report,
    initialize_progression, new_game, prepare_event_for_state, profession_choices,
    start_month, update_progression,
)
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
        state = json.loads(row.data)
        g.game_state_data = row.data
        g.game_state_id = game_id
        before = json.dumps(state)
        initialize_progression(state)
        update_progression(state, celebrate=False)
        if json.dumps(state) != before and not save_game_state(state):
            return None
        return state
    except (ValueError, TypeError):
        return None


def save_game_state(state):
    game_id = session.get('game_id') or uuid4().hex
    row = db.session.get(GameState, game_id)
    # View-only previews are rebuilt, not copied into the persistent game JSON.
    view_fields = {"metrics", "display_age", "investor_profile", "phase", "status_badges", "alerts", "display_labels", "progression", "strategy_used", "strategic_choices", "sell_choices", "cut_choice", "report"}
    payload = {key: value for key, value in state.items() if key not in view_fields}
    previous_revision = json.loads(row.data).get('revision', 0) if row is not None else 0
    payload["revision"] = max(state.get("revision", 0), previous_revision) + 1
    data = json.dumps(payload)
    expected = getattr(g, 'game_state_data', None) if getattr(g, 'game_state_id', None) == game_id else None
    if row is None:
        if expected is not None:
            return None
        db.session.add(GameState(id=game_id, data=data))
    elif expected is not None:
        result = db.session.execute(update(GameState).where(GameState.id == game_id, GameState.data == expected).values(data=data), execution_options={"synchronize_session": False})
        if result.rowcount != 1:
            db.session.rollback()
            flash('La ronda cambió en otra ventana. Revisa el tablero antes de decidir.', 'warning')
            return None
    else:
        row.data = data
    db.session.commit()
    state['revision'] = payload['revision']
    g.game_state_data = data
    g.game_state_id = game_id
    session['game_id'] = game_id
    session.modified = True
    return game_id


def current_round(state):
    if request.form.get('revision') != str(state.get('revision', 0)):
        flash('Esa decisión pertenece a una ronda anterior. No se aplicó ningún cambio.', 'warning')
        return False
    return True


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
            save_game_state(state)
        if state.get('status') != 'playing':
            return redirect(url_for('report'))
        # Upgrade legacy offers once; never reroll an existing quoted amount.
        if not state['current_event'].get('options'):
            state['current_event'] = prepare_event_for_state(state['current_event'], state)
            save_game_state(state)
        return render_template('game.html', state=enrich_state(state))

    @app.route('/action/<action_id>', methods=['POST'])
    def action(action_id):
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        if not current_round(state):
            return redirect(url_for('game'))
        state = apply_action(state, action_id)
        save_game_state(state)
        if state.get('status') == 'playing':
            return redirect(url_for('game'))
        return redirect(url_for('report'))

    @app.route('/strategy/<action_id>', methods=['POST'])
    def strategic_action(action_id):
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        if current_round(state) and state.get('status') == 'playing':
            state = apply_strategic_action(state, action_id)
            save_game_state(state)
        return redirect(url_for('game' if state.get('status') == 'playing' else 'report'))

    @app.route('/goal/<goal_id>', methods=['POST'])
    def select_goal(goal_id):
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        valid = any(goal['id'] == goal_id for goal in MILESTONES)
        if current_round(state) and state.get('status') == 'playing' and valid and goal_id not in state['milestones']:
            state['active_goal'] = goal_id
            save_game_state(state)
        return redirect(url_for('game'))

    @app.route('/pace', methods=['POST'])
    def change_pace():
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        if current_round(state) and state.get('status') == 'playing':
            state['auto_advance'] = not state['auto_advance']
            save_game_state(state)
        return redirect(url_for('game'))

    @app.route('/sell-asset', methods=['POST'])
    def sell_asset_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if not current_round(state):
            return redirect(url_for('game'))
        try:
            asset_index = int(request.form.get('asset_index', -1))
            percent = float(request.form.get('percent', 0.5))
        except (ValueError, TypeError):
            return redirect(url_for('game'))
        if not math.isfinite(percent) or percent not in {0.5, 1.0} or asset_index < 0:
            return redirect(url_for('game'))
        state = apply_strategic_action(state, f'sell_{asset_index}_{int(percent * 100)}')
        save_game_state(state)
        return redirect(url_for('game' if state.get('status') == 'playing' else 'report'))

    @app.route('/cut-expenses', methods=['POST'])
    def cut_expenses_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if not current_round(state):
            return redirect(url_for('game'))
        state = apply_strategic_action(state, 'cut_expenses')
        save_game_state(state)
        return redirect(url_for('game' if state.get('status') == 'playing' else 'report'))

    @app.route('/pay-debt', methods=['POST'])
    def pay_debt_route():
        state = get_game_state()
        if not state or state.get('status') != 'playing':
            return redirect(url_for('index'))
        if not current_round(state) or not state.get('debts'):
            return redirect(url_for('game'))
        index = max(range(len(state['debts'])), key=lambda i: state['debts'][i].get('rate', 0))
        state = apply_strategic_action(state, f'repay_{index}')
        save_game_state(state)
        return redirect(url_for('game' if state.get('status') == 'playing' else 'report'))

    @app.route('/report')
    def report():
        state = get_game_state()
        if not state:
            return redirect(url_for('index'))
        state = enrich_state(state)
        state["report"] = final_report(state)
        return render_template('report.html', state=state)

    @app.route('/manifest.webmanifest')
    def manifest():
        icon = lambda name, size, purpose='any': {  # noqa: E731
            'src': url_for('static', filename=f'icons/{name}'), 'sizes': size, 'type': 'image/png', 'purpose': purpose,
        }
        data = {
            'name': 'Cashflow Simulator',
            'short_name': 'Cashflow',
            'description': 'Simulador de estrategia financiera: escapa de la carrera de la rata mes a mes.',
            'lang': 'es',
            'start_url': '/',
            'scope': '/',
            'display': 'standalone',
            'orientation': 'portrait',
            'background_color': '#07111f',
            'theme_color': '#07111f',
            'icons': [
                icon('icon-192.png', '192x192'),
                icon('icon-512.png', '512x512'),
                icon('icon-maskable-512.png', '512x512', 'maskable'),
            ],
        }
        response = app.response_class(json.dumps(data, ensure_ascii=False), mimetype='application/manifest+json')
        response.headers['Cache-Control'] = 'public, max-age=3600'
        return response

    @app.route('/healthz')
    def healthz():
        response = app.response_class('ok', mimetype='text/plain')
        response.headers['Cache-Control'] = 'no-store'
        return response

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
