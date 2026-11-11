import json
import os
import random
import sys
import unittest
from copy import deepcopy
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.join(ROOT, 'cashflow_game'))

from app import create_app, db
from app.game_engine import (
    BASE_EVENTS, PROFESSION_EVENTS, WORLD_STATES, advance_time, advance_to_decision,
    apply_action, apply_action_effects, apply_strategic_action, enrich_state,
    initialize_progression, key_moments, management_choice, metrics, new_game,
    prepare_event_for_state, preview_action, progression_view, resolve_action_amounts,
    sell_one_asset, strategy_choices, strategy_used, unlocked, update_progression,
)
from app.models import GameState
from app.routes import get_game_state, save_game_state


def stable_choice(items):
    return WORLD_STATES[1] if 'inflation' in items[0] else items[0]


def stable_game():
    rng = random.getstate()
    random.seed(1234)
    state = new_game('programador')
    random.setstate(rng)
    state.update(month=14, cash=50000, salary=5000, expenses=1000, stress=30, debts=[], assets=[], auto_advance=True)
    state['current_event'] = prepare_event_for_state({
        'id': 'test', 'title': 'Prueba', 'category': 'Income',
        'actions': {'wait': {'label': 'Esperar', 'lesson': 'Prueba'}},
    }, state)
    update_progression(state, celebrate=False)
    state['recent_milestones'] = []
    return state


class StrategicActionsTest(unittest.TestCase):
    def setUp(self):
        self.state = stable_game()

    def choice(self, action_id, state=None):
        return next(c for c in strategy_choices(state or self.state) if c['id'] == action_id)

    def test_investment_is_available_without_event_and_consumes_one_focus(self):
        before = deepcopy(self.state)
        quote = self.choice('invest')['preview']
        after = apply_strategic_action(self.state, 'invest')
        self.assertEqual(after['month'], before['month'])
        self.assertEqual(after['current_event']['id'], before['current_event']['id'])
        self.assertEqual(after['cash'], quote['cash_after'])
        self.assertGreater(metrics(after)['passive_income'], 0)
        self.assertTrue(strategy_used(after))
        again = apply_strategic_action(after, 'invest')
        self.assertEqual(again['cash'], after['cash'])
        self.assertEqual(again['strategic_actions_taken'], 1)

    def test_focus_is_shared_by_studying_resting_and_management(self):
        self.state['assets'] = [{'name': 'Fondo', 'type': 'Paper assets', 'value': 1000, 'income': 10}]
        self.state['expenses'] = 3000
        self.state['starting_expenses'] = 1000
        after = apply_strategic_action(self.state, 'study')
        for action in ('rest', 'sell_0_50', 'cut_expenses'):
            attempted = apply_strategic_action(after, action)
            self.assertEqual(attempted['cash'], after['cash'])
            self.assertEqual(attempted['stress'], after['stress'])
            self.assertEqual(attempted['expenses'], after['expenses'])

    def test_sale_also_consumes_focus(self):
        self.state['assets'] = [{'name': 'Fondo', 'type': 'Paper assets', 'value': 1000, 'income': 10}]
        quote = management_choice(self.state, 'sell_0_50')['preview']
        after = apply_strategic_action(self.state, 'sell_0_50')
        self.assertEqual(after['cash'], quote['cash_after'])
        self.assertTrue(strategy_used(after))
        self.assertEqual(apply_strategic_action(after, 'study')['education'], after['education'])

    def test_insufficient_cash_does_not_consume_focus(self):
        self.state['cash'] = 1
        self.assertFalse(self.choice('invest')['available'])
        after = apply_strategic_action(self.state, 'invest')
        self.assertEqual(after['cash'], 1)
        self.assertFalse(strategy_used(after))

    def test_education_cap_cannot_be_farmed(self):
        self.state['education'] = 10
        after = apply_strategic_action(self.state, 'study')
        self.assertEqual(after['cash'], self.state['cash'])
        self.assertFalse(strategy_used(after))

    def test_rest_is_free_but_has_an_opportunity_cost(self):
        before = deepcopy(self.state)
        after = apply_strategic_action(self.state, 'rest')
        self.assertEqual(after['cash'], before['cash'])
        self.assertEqual(after['stress'], before['stress'] - 12)
        self.assertFalse(self.choice('invest', after)['available'])

    def test_focus_renews_when_time_advances(self):
        after = apply_strategic_action(self.state, 'rest')
        advance_time(after)
        self.assertFalse(strategy_used(after))

    def test_player_selects_the_debt_without_reordering_other_debts(self):
        self.state['debts'] = [
            {'name': 'Barata', 'balance': 10000, 'payment': 100, 'rate': 0.05},
            {'name': 'Cara', 'balance': 5000, 'payment': 250, 'rate': 0.3},
        ]
        before = deepcopy(self.state)
        payment = -self.choice('repay_0')['effects']['cash']
        after = apply_strategic_action(self.state, 'repay_0')
        self.assertEqual(after['debts'][0]['balance'], before['debts'][0]['balance'] - payment)
        self.assertEqual(after['debts'][1], before['debts'][1])

    def test_full_repayment_removes_the_installment(self):
        self.state['debts'] = [{'name': 'Tarjeta', 'balance': 100, 'payment': 30, 'rate': 0.3}]
        before = metrics(self.state)['cashflow']
        after = apply_strategic_action(self.state, 'repay_0')
        self.assertEqual(after['debts'], [])
        self.assertEqual(metrics(after)['cashflow'], before + 30)

    def test_repeated_investment_merges_same_holding(self):
        after = apply_strategic_action(self.state, 'invest')
        advance_time(after)
        after = apply_strategic_action(after, 'invest')
        self.assertEqual(sum(a.get('holding_key') == 'strategic_fund' for a in after['assets']), 1)

    def test_no_moves_after_game_ends(self):
        self.state['status'] = 'lost'
        before = self.state['cash']
        self.assertEqual(apply_strategic_action(self.state, 'invest')['cash'], before)

    def test_sell_rejects_nonfinite_or_invalid_percentages(self):
        self.state['assets'] = [{'name': 'Fondo', 'type': 'Paper assets', 'value': 1000, 'income': 10}]
        for percent in (float('nan'), float('inf'), -0.5, 0, 1.1):
            self.assertIsNone(sell_one_asset(self.state, 0, percent))
        self.assertEqual(self.state['assets'][0]['value'], 1000)


class ProgressionAndPreviewTest(unittest.TestCase):
    def setUp(self):
        self.state = stable_game()

    def test_milestones_never_create_financial_rewards(self):
        self.state['milestones'] = {}
        self.state['education'] = 3
        before = {key: deepcopy(self.state[key]) for key in ('cash', 'assets', 'debts', 'salary', 'expenses')}
        update_progression(self.state)
        self.assertTrue(self.state['recent_milestones'])
        self.assertEqual(before, {key: self.state[key] for key in before})

    def test_unlocks_persist_when_conditions_are_no_longer_met(self):
        self.state['assets'] = [{'name': 'Activo', 'type': 'Paper assets', 'value': 1000, 'income': 20}]
        update_progression(self.state)
        self.assertTrue(unlocked(self.state, 'income_portfolio'))
        self.state['assets'] = []
        update_progression(self.state)
        self.assertTrue(unlocked(self.state, 'income_portfolio'))

    def test_goal_progress_is_fractional_and_can_be_tracked_independently(self):
        self.state['milestones'] = {}
        self.state['cash'] = 1500
        update_progression(self.state, celebrate=False)
        goal = next(g for g in progression_view(self.state)['goals'] if g['id'] == 'reserve_3')
        self.assertEqual(goal['progress'], 50)

    def test_old_state_migration_keeps_financial_state_and_used_focus(self):
        legacy = deepcopy(self.state)
        for key in ('milestones', 'revision', 'strategy_used_month', 'auto_advance', 'active_goal'):
            legacy.pop(key, None)
        legacy['action_used_this_month']['sell'] = True
        before = legacy['cash']
        initialize_progression(legacy)
        self.assertEqual(legacy['cash'], before)
        self.assertTrue(strategy_used(legacy))

    def test_previews_do_not_draw_random_numbers_or_mutate_state(self):
        before = deepcopy(self.state)
        rng = random.getstate()
        action = {'cash': {'factor': -0.2, 'min': -2000, 'max': -100}, 'salary_risk': 0.5}
        quote = preview_action(self.state, action)
        self.assertEqual(random.getstate(), rng)
        self.assertEqual(self.state, before)
        self.assertEqual(quote['cashflow_after'], metrics(self.state)['cashflow'])
        self.assertTrue(quote['risks'])

    def test_displayed_cost_includes_scaling_and_is_not_applied_twice(self):
        self.state['cash'] = 60000
        action = resolve_action_amounts({'label_fmt': 'Pagar ${cash:,.0f}', 'cash': -1000, 'stress': 10}, self.state)
        self.assertEqual(action['cash'], -1500)
        self.assertIn('1,500', action['label'])
        quote = preview_action(self.state, action)
        before = self.state['cash']
        apply_action_effects(self.state, action)
        self.assertEqual(self.state['cash'], before - 1500)
        self.assertEqual(self.state['cash'], quote['cash_after'])

    def test_quotes_survive_changes_in_salary_and_wealth(self):
        event = prepare_event_for_state(deepcopy(BASE_EVENTS[0]), self.state)
        original = event['options']['invest']['cash']
        self.state['salary'] *= 2
        self.state['cash'] *= 3
        refreshed = prepare_event_for_state(event, self.state)
        self.assertEqual(refreshed['options']['invest']['cash'], original)

    def test_affordability_checks_the_actual_scaled_price(self):
        self.state['cash'] = 1200
        self.state['assets'] = [{'name': 'Propiedad', 'value': 100000, 'income': 100, 'type': 'Real estate'}]
        event = prepare_event_for_state({'id': 'price', 'actions': {'buy': {'label': 'Comprar', 'cash': -1000}}}, self.state)
        self.assertNotIn('buy', event['actions'])
        self.assertIn('1,500', event['locked_actions']['buy']['lock_reason'])

    def test_locked_options_remain_visible_and_unlock_after_studying(self):
        self.state['education'] = 2
        self.state['current_event'] = prepare_event_for_state({
            'id': 'education_test', 'title': 'Oportunidad', 'category': 'Investment',
            'actions': {'wait': {'label': 'Esperar'}, 'premium': {'label': 'Analizar', 'cash': -300, 'requires_education': 3}},
        }, self.state)
        self.assertIn('premium', self.state['current_event']['locked_actions'])
        quote = self.state['current_event']['locked_actions']['premium']['cash']
        after = apply_strategic_action(self.state, 'study')
        self.assertIn('premium', after['current_event']['actions'])
        self.assertEqual(after['current_event']['actions']['premium']['cash'], quote)

    def test_direct_call_cannot_buy_locked_option(self):
        self.state['education'] = 1
        self.state['current_event'] = prepare_event_for_state({
            'id': 'locked', 'title': 'Prueba', 'category': 'Investment',
            'actions': {'buy': {'label': 'Avanzado', 'requires_education': 5, 'cash': -100}},
        }, self.state)
        before = self.state['cash']
        after = apply_action(self.state, 'buy')
        self.assertEqual(after['cash'], before)
        self.assertEqual(after['month'], 14)

    def test_all_event_quotes_can_render_without_side_effects(self):
        rng = random.getstate()
        for event in BASE_EVENTS + PROFESSION_EVENTS:
            prepared = prepare_event_for_state(deepcopy(event), self.state)
            for option in prepared['options'].values():
                self.assertIn('effects', preview_action(self.state, option))
        # Event generation may draw RNG; rendering those resolved quotes must not.
        prepared = prepare_event_for_state(deepcopy(BASE_EVENTS[0]), self.state)
        rng = random.getstate()
        for option in prepared['options'].values():
            preview_action(self.state, option)
        self.assertEqual(random.getstate(), rng)

    def test_single_history_entry_always_has_a_report_impact(self):
        result = key_moments({'history': [{'month': 1, 'title': 'Iniciativa', 'cash_delta': -504}]})
        self.assertEqual(result[0]['impact'], -504)
        legacy = key_moments({'history': [{'month': 1, 'title': 'Decisión antigua'}]})
        self.assertEqual(legacy[0]['impact'], 0)

    def test_report_ranks_actual_decision_cost_not_following_month_income(self):
        result = key_moments({'history': [{'cash_after': 100000, 'cash_delta': 10}, {'cash_after': 500, 'cash_delta': -2000}]})
        self.assertEqual(result[0]['impact'], -2000)


class AutomaticPacingTest(unittest.TestCase):
    def setUp(self):
        self.state = stable_game()
        self.rng = mock.patch('app.game_engine.simulation.random', return_value=0.99)
        self.choice = mock.patch('app.game_engine.simulation.choice', side_effect=stable_choice)
        self.rng.start()
        self.choice.start()
        self.addCleanup(self.rng.stop)
        self.addCleanup(self.choice.stop)

    def test_automatic_months_apply_cashflow_and_inflation_month_by_month(self):
        before = self.state['cash']
        advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 20)
        expected = sum(5000 - 1000 * 1.002 ** i for i in range(6))
        self.assertAlmostEqual(self.state['cash'] - before, expected, places=1)
        self.assertEqual(self.state['automatic_months'], 5)
        self.assertNotEqual(self.state['current_event']['category'], 'Quiet')

    def test_manual_pacing_keeps_monthly_control(self):
        self.state['auto_advance'] = False
        advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 15)
        self.assertEqual(self.state['automatic_months'], 0)

    def test_basic_horizon_is_three_months_until_unlocked(self):
        self.state['cash'] = 2000
        self.state['milestones'].pop('reserve_3', None)
        self.assertEqual(progression_view(self.state)['horizon'], 3)
        self.state['cash'] = 4000
        update_progression(self.state)
        self.assertEqual(progression_view(self.state)['horizon'], 6)

    def test_pending_shock_interrupts_at_due_month(self):
        self.state['schedule'] = [{'due_month': 15, 'label': 'Emergencia', 'effect': {'cash': -100}}]
        advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 15)
        self.assertEqual(self.state['schedule'], [])
        self.assertNotEqual(self.state['current_event']['category'], 'Quiet')

    def test_salary_shock_interrupts_immediately(self):
        with mock.patch('app.game_engine.simulation.random', return_value=0):
            advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 15)
        self.assertTrue(self.state['last_advance']['notices'])

    def test_new_milestone_interrupts_and_is_celebrated(self):
        self.state['milestones'].pop('reserve_6')
        self.state['cash'] = 5900
        advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 15)
        self.assertIn('reserve_6', self.state['recent_milestones'])

    def test_game_over_stops_before_simulating_beyond_limit(self):
        self.state['month'] = 240
        before = self.state['cash']
        advance_to_decision(self.state)
        self.assertEqual(self.state['month'], 241)
        self.assertEqual(self.state['status'], 'ended')
        self.assertEqual(self.state['cash'], before)

    def test_feedback_separates_event_effects_from_later_months(self):
        self.state['current_event'] = prepare_event_for_state({
            'id': 'gift', 'title': 'Prima', 'category': 'Income', 'actions': {'take': {'label': 'Cobrar', 'cash': 100}},
        }, self.state)
        after = apply_action(self.state, 'take')
        self.assertIn('Caja: +100', after['last_feedback']['changes'])
        self.assertGreater(after['last_advance']['cash_delta'], 100)


class GameplayRoutesTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'gameplay-tests', 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})
        self.client = self.app.test_client()
        self.client.post('/new-game', data={'profession': 'programador'})
        self.client.get('/game')

    def load(self):
        with self.client.session_transaction() as session:
            game_id = session['game_id']
        with self.app.app_context():
            return json.loads(db.session.get(GameState, game_id).data)

    def save_fixture(self, state):
        update_progression(state, celebrate=False)
        with self.client.session_transaction() as session:
            game_id = session['game_id']
        with self.app.app_context():
            db.session.get(GameState, game_id).data = json.dumps(state)
            db.session.commit()

    def test_game_shows_goals_strategies_previews_and_revision(self):
        response = self.client.get('/game')
        for fragment in ('Tu iniciativa', 'Tu próximo hito', 'Flujo / mes', 'name="revision"', 'Avance ágil'):
            self.assertIn(fragment, response.data.decode())

    def test_strategy_post_stays_in_month_and_persists_focus(self):
        state = self.load()
        self.client.post('/strategy/invest', data={'revision': state['revision']})
        after = self.load()
        self.assertEqual(after['month'], state['month'])
        self.assertEqual(after['strategic_actions_taken'], 1)
        self.assertLess(after['cash'], state['cash'])

    def test_missing_or_stale_revisions_cannot_apply_moves(self):
        before = self.load()
        self.client.post('/strategy/invest')
        self.assertEqual(self.load()['cash'], before['cash'])
        self.client.post('/strategy/invest', data={'revision': before['revision']})
        after = self.load()
        self.client.post('/strategy/study', data={'revision': before['revision']})
        self.assertEqual(self.load()['education'], after['education'])
        self.assertEqual(self.load()['strategic_actions_taken'], 1)

    def test_old_event_form_cannot_resolve_a_new_round(self):
        state = self.load()
        action_id = next(iter(state['current_event']['actions']))
        self.client.post('/action/' + action_id, data={'revision': state['revision']})
        after = self.load()
        self.client.post('/action/' + action_id, data={'revision': state['revision']})
        self.assertEqual(self.load()['decisions_taken'], after['decisions_taken'])

    def test_completed_focus_cannot_be_bypassed_via_old_endpoints(self):
        state = self.load()
        state['assets'] = [{'name': 'Fondo', 'type': 'Paper assets', 'value': 1000, 'income': 10}]
        state['expenses'] = state['starting_expenses'] * 1.2
        self.save_fixture(state)
        self.client.post('/strategy/rest', data={'revision': self.load()['revision']})
        after = self.load()
        for endpoint, extra in (('/sell-asset', {'asset_index': 0, 'percent': 0.5}), ('/cut-expenses', {}), ('/pay-debt', {})):
            self.client.post(endpoint, data={**extra, 'revision': self.load()['revision']})
            self.assertEqual(self.load()['cash'], after['cash'])
            self.assertEqual(self.load()['expenses'], after['expenses'])

    def test_player_can_choose_goal_without_consuming_focus(self):
        before = self.load()
        self.client.post('/goal/freedom_50', data={'revision': before['revision']})
        after = self.load()
        self.assertEqual(after['active_goal'], 'freedom_50')
        self.assertFalse(strategy_used(after))
        self.assertEqual(after['cash'], before['cash'])

    def test_pace_toggle_is_persistent(self):
        before = self.load()
        self.client.post('/pace', data={'revision': before['revision']})
        self.assertFalse(self.load()['auto_advance'])

    def test_new_game_never_reuses_an_old_form_revision(self):
        before = self.load()
        self.client.post('/new-game', data={'profession': 'docente'})
        self.assertGreater(self.load()['revision'], before['revision'])

    def test_invalid_sale_percentages_leave_state_unchanged(self):
        before = self.load()
        for percent in ('nan', 'inf', '-1', '2', 'bad'):
            self.client.post('/sell-asset', data={'revision': before['revision'], 'asset_index': 0, 'percent': percent})
            self.assertEqual(self.load()['cash'], before['cash'])

    def test_existing_save_migrates_without_losing_money(self):
        state = self.load()
        for key in ('milestones', 'recent_milestones', 'strategy_used_month', 'revision', 'auto_advance'):
            state.pop(key, None)
        with self.client.session_transaction() as session:
            game_id = session['game_id']
        with self.app.app_context():
            db.session.get(GameState, game_id).data = json.dumps(state)
            db.session.commit()
        response = self.client.get('/game')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.load()['cash'], state['cash'])
        self.assertIn('milestones', self.load())

    def test_view_previews_are_not_persisted_in_game_json(self):
        state = self.load()
        self.assertNotIn('strategic_choices', state)
        self.assertNotIn('sell_choices', state)
        self.assertNotIn('progression', state)

    def test_optimistic_save_does_not_overwrite_another_decision(self):
        with self.client.session_transaction() as session:
            game_id = session['game_id']
        with self.app.test_request_context('/'):
            from flask import session
            session['game_id'] = game_id
            stale = get_game_state()
            updated = deepcopy(stale)
            updated['cash'] += 321
            db.session.get(GameState, game_id).data = json.dumps(updated)
            db.session.commit()
            stale['cash'] -= 999
            self.assertIsNone(save_game_state(stale))
            self.assertEqual(json.loads(db.session.get(GameState, game_id).data)['cash'], updated['cash'])

    def test_report_includes_persistent_achievements(self):
        response = self.client.get('/report')
        self.assertEqual(response.status_code, 200)
        self.assertIn('hitos conquistados', response.data.decode())

    def test_report_renders_after_exactly_one_initiative(self):
        state = self.load()
        self.client.post('/strategy/study', data={'revision': state['revision']})
        self.assertEqual(len(self.load()['history']), 1)
        response = self.client.get('/report')
        self.assertEqual(response.status_code, 200)
        self.assertIn('moment-impact', response.data.decode())

    def test_report_renders_after_exactly_one_event(self):
        state = self.load()
        action_id = next(iter(state['current_event']['actions']))
        self.client.post('/action/' + action_id, data={'revision': state['revision']})
        response = self.client.get('/report')
        self.assertEqual(response.status_code, 200)


if __name__ == '__main__':
    unittest.main()
