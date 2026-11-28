import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'cashflow_game'))

from app import create_app  # noqa: E402


class MobileFirstShellTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({'TESTING': True, 'SQLALCHEMY_DATABASE_URI': 'sqlite:///:memory:'})
        self.client = self.app.test_client()

    def start(self, profession='administrativo'):
        response = self.client.post('/new-game', data={'profession': profession})
        self.assertEqual(response.status_code, 302)
        return self.client.get('/game').data.decode()

    def test_base_is_installable_and_safe_area_aware(self):
        html = self.client.get('/').data.decode()
        self.assertIn('viewport-fit=cover', html)
        self.assertIn('name="theme-color"', html)
        self.assertIn('rel="manifest"', html)
        self.assertIn('rel="apple-touch-icon"', html)

    def test_manifest_is_valid_standalone_pwa(self):
        response = self.client.get('/manifest.webmanifest')
        self.assertEqual(response.status_code, 200)
        self.assertIn('manifest+json', response.headers['Content-Type'])
        data = json.loads(response.data)
        self.assertEqual(data['display'], 'standalone')
        self.assertEqual(data['start_url'], '/')
        sizes = {icon['sizes'] for icon in data['icons']}
        self.assertTrue({'192x192', '512x512'} <= sizes)
        for icon in data['icons']:
            self.assertEqual(self.client.get(icon['src']).status_code, 200, icon['src'])

    def test_game_has_bottom_tabs_pointing_to_real_panels(self):
        html = self.start()
        nav = re.search(r'<nav class="mobile-tabs".*?</nav>', html, re.S)
        self.assertIsNotNone(nav, 'falta la barra inferior de pestañas')
        targets = re.findall(r'href="#([a-z-]+)"', nav.group(0))
        self.assertEqual(targets, ['tab-jugar', 'tab-finanzas', 'tab-patrimonio', 'tab-bitacora'])
        for target in targets:
            self.assertIn(f'id="{target}"', html)

    def test_game_has_compact_hud_with_core_kpis(self):
        html = self.start()
        hud = re.search(r'<div class="hud".*?<div class="workspace"', html, re.S)
        self.assertIsNotNone(hud)
        for label in ('Caja', 'Flujo', 'Libertad', 'Estrés'):
            self.assertIn(label, hud.group(0))

    def test_event_is_presented_before_optional_initiative(self):
        html = self.start()
        self.assertLess(html.index('class="scenario-title"'), html.index('id="strategy-panel"'))
        self.assertLess(html.index('id="strategy-panel"'), html.index('class="command-grid"'))

    def test_game_script_is_served(self):
        html = self.start()
        match = re.search(r'src="(/static/game\.js[^"]*)"', html)
        self.assertIsNotNone(match)
        self.assertEqual(self.client.get(match.group(1)).status_code, 200)

    def test_profession_page_uses_accents(self):
        html = self.client.get('/').data.decode()
        self.assertIn('Comenzar simulación', html)
        self.assertIn('profesión', html)


class ProductionConfigTests(unittest.TestCase):
    def test_production_refuses_default_secret(self):
        from config import production_secret_problem
        self.assertIsNotNone(production_secret_problem(None))
        self.assertIsNotNone(production_secret_problem('dev-secret-change-me'))
        self.assertIsNotNone(production_secret_problem('corta'))
        self.assertIsNotNone(production_secret_problem(' ' * 40))
        self.assertIsNone(production_secret_problem('x' * 40))


if __name__ == '__main__':
    unittest.main()
