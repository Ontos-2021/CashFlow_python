# Cashflow Game

Cashflow Game is a strategic financial life simulator where players try to escape the rat race by making monthly financial decisions under pressure. It is realistic in its financial model, professional in its interface, and gamified through consequences, progression, investor profiles, and shareable run stories.

The current implementation is a Flask solo-mode prototype focused on 15-20 minute sessions. Players balance income, expenses, debt, assets, risk, stress, liquidity, and time while navigating realistic life events and imperfect opportunities.

See `GAME_DESIGN.md` for the v2 product direction, `ROADMAP.md` for the implementation plan, and the `Visual Design System` section in `GAME_DESIGN.md` for the UI specification.

## Descripcion General

Simulador de vida financiera en modo solo. El jugador elige una profesion y recorre un arco de 10 a 25 anos en sesiones de 15 a 20 minutos. Cada turno es un mes: llega el ingreso, se pagan gastos y deudas, los activos generan rentas, el mercado se mueve y aparecen decisiones tensas. La meta es construir ingreso pasivo y reserva suficientes para alcanzar la libertad financiera sostenible.

No es una calculadora: es un tablero profesional gamificado donde cada decision tiene tradeoff, riesgo, consecuencia inmediata, interpretacion y principio. La derrota enseña a traves del postmortem, no de la culpa.

## Pantallas

- `/` Seleccion de profesion y descripcion del juego.
- `/game` Cockpit fullscreen: header con arco emocional, tira de KPIs, area de trabajo en tres columnas (Condicion / Escenario / Riqueza) y consola con alertas e historial.
- `/report` Reporte final con perfil de inversor, barra de libertad, metricas clave, decisiones clave y postmortem compartible.

## Mobile first

Bajo 1100 px el cockpit se convierte en una app de celular:

- HUD fijo arriba con profesión, mes, fase y cuatro números clave (caja, flujo, libertad, estrés).
- Barra inferior con cuatro pestañas: **Jugar** (evento y decisiones), **Finanzas** (hitos, estado, flujo mensual, shocks), **Patrimonio** (activos, deudas, ventas) y **Bitácora** (alertas, historial y ritmo).
- El evento aparece antes de la iniciativa opcional; cada decisión es una tarjeta táctil con botón de 44 px o más.
- Sin JavaScript todo sigue funcionando: los paneles quedan apilados y las pestañas son anclas.
- Instalable como app (manifest + íconos, `display: standalone`), respeta `safe-area` del iPhone y evita doble envío de formularios.
- En escritorio (≥ 1100 px) se mantiene el cockpit de tres columnas.

## Modelo Financiero

- 6 profesiones con perfil financiero distinto.
- 4 estados del mundo: Expansion, Estable, Recesion, Recuperacion, con inflacion, drift de activos, riesgo laboral y credito.
- 4 tipos de activos: papel, inmobiliario, pequena empresa, education.
- 6 tipos de deudas con interes, pago, plazo, impacto en estres y credito.
- Metricas derivadas: deuda/ingreso, ingreso/activo, inflacion de estilo de vida, riesgo de insolvencia, preparacion para oportunidades, estado financiero.
- Condiciones de victoria y derrota, ademas de finales parciales (burnout, overleveraged collapse, high net worth low liquidity, etc.).

## Sistema Visual

Un sistema de design compartido en `cashflow_game/app/static/style.css` rige las tres pantallas:

- Paleta semantica: verde (positivo), rojo (insolvencia), oro (cautela), azul (neutro).
- Tipografia y espaciado con tokens unicos.
- Componentes reutilizables: `kpi-card`, `progress-bar`, `phase-ribbon`, `chip`, `command-tile`, `toast`, `ticker`, `surface`.
- Regla focal: el panel Escenario es la unica superficie elevada; demas paneles son contexto.

## Stack

- Python 3.
- Flask con sesiones firmadas y persistencia server-side en SQLite (estado por partida, sin auth).
- Jinja2 para templates.
- gunicorn como servidor de produccion (WSGI), Dockerfile listo para Coolify.
- CSS puro, sin frameworks. Un único `static/game.js` (≈3 KB) para pestañas móviles y anti doble envío; el juego funciona sin él.

## Estructura

```
cashflow_game/
  app/
    __init__.py        # Fabrica de la app Flask.
    config.py          # Configuracion.
    routes.py          # Rutas: / /new-game /game /action /report /reset.
    game_engine/       # Motor dividido por responsabilidad.
      __init__.py      # Re-exports: mantiene compatibilidad con imports existentes.
      constants.py     # 6 profesiones, 4 estados del mundo, liquidacion por tipo.
      events.py        # 67 eventos base + 18 de profesion + 15 menores (datos puros).
      metrics.py       # Calculos derivados, fase de sesion, edad mostrada, snapshots.
      actions.py       # Efectos de acciones, venta, corte de gastos, pagar deuda, normalize.
      strategy.py      # Iniciativas propias y foco compartido.
      progression.py   # Desafios persistentes y desbloqueos sin dinero gratis.
      simulation.py    # Loop de juego: new_game, apply_action, quiet months, finales.
      ui.py            # enrich_state, badges, alertas, feedback, perfil de inversor.
      report.py        # Postmortem: patrones, consejos, key_moments, benchmarks, final_report.
    templates/         # base, index, game, report.
    static/style.css   # Design system.
  run.py               # Punto de entrada.
tests/test_game_engine.py  # Pruebas del motor.
GAME_DESIGN.md         # Spec v2 (incluye el Sistema Visual).
ROADMAP.md             # Plan de implementacion.
```

## Como correrlo

```bash
cp .env.example .env
pip install -r requirements.txt
python cashflow_game/run.py
```

Abrir `http://127.0.0.1:5000/` en el navegador.

El estado de cada partida se persiste en SQLite (`cashflow_game/instance/cashflow.db`), asi que sobrevive reinicios y workers multiples.

## Como jugar: rondas estrategicas

- **Una iniciativa opcional por ronda:** abre «Tu iniciativa» para invertir en un fondo, formarte, descansar o elegir una deuda para amortizar. Vender activos y recortar gastos consumen el mismo foco. El foco no se acumula.
- **Resuelve el evento para continuar:** compara el efecto inmediato sobre caja, flujo, reserva, energia y educacion. Los riesgos se muestran aparte; las proyecciones no garantizan resultados futuros.
- **Ocho hitos persistentes:** elige que desafio seguir. Los logros desbloquean decisiones y herramientas, nunca dinero gratis: primer ingreso pasivo → cartera de rentas; reserva de tres meses → horizonte automatico de seis meses; sin deudas → crear un negocio; educacion 3 → analisis de inversiones.
- **Avance agil o mes a mes:** cambia el ritmo desde la consola. En avance agil se simulan hasta tres meses (seis con el desbloqueo), pagando gastos, intereses e inflacion cada mes. Se pausa ante cambios importantes, consecuencias pendientes, hitos o finales. No se automatican compras ni decisiones.
- **Opciones bloqueadas visibles:** puedes ver los requisitos que te faltan. Estudiar o vender puede habilitar una opcion del mismo evento sin cambiar su precio cotizado.

Las partidas anteriores se actualizan de forma aditiva al abrirlas: se conservan dinero, activos, deudas y eventos. Los formularios incluyen la revision de la partida para evitar repetir decisiones desde otra pestaña; los POST de juego requieren el campo `revision` que entrega `/game`.

Los 15–20 minutos siguen siendo una meta de diseño, no una duracion garantizada. El ritmo y la dificultad se verifican con simulaciones y partidas humanas.

## Produccion

La app corre con gunicorn; el punto de entrada es `cashflow_game/wsgi.py`. Variables de entorno:

| Variable | Descripcion | Default |
| --- | --- | --- |
| `SECRET_KEY` | Clave para firmar las cookies de sesion (generar con `secrets.token_hex(32)`). | `dev-secret-change-me` |
| `PORT` | Puerto de escucha. | `5000` (dev) / `8000` (Docker) |
| `DATABASE_URL` | URI de SQLAlchemy (ej: `postgresql://...`). | SQLite local |
| `SESSION_COOKIE_SECURE` | `true` solo-detras-de-HTTPS. | `false` |
| `TRUST_PROXY` | `true` si hay un proxy reverso delante. | `true` |

```bash
gunicorn --bind 0.0.0.0:8000 --workers 2 --threads 2 wsgi:app
```

### Docker

```bash
docker build -t cashflow-game .
docker run -d -p 8000:8000 -e SECRET_KEY=tu-clave-aleatoria \
  -v cashflow_data:/app/cashflow_game/instance cashflow-game
```

O con docker compose (usa el volumen `cashflow_data` para persistir la base):

```bash
cp .env.example .env
docker compose up -d
```

### Despliegue en Coolify

1. En Coolify, crea un proyecto nuevo con fuente **Git** (o Dockerfile) apuntando a este repositorio.
2. Elige **Dockerfile** como build pack (ya incluye el `Dockerfile`, `HEALTHCHECK` en `/healthz` y gunicorn).
3. En **Configuration → Environment Variables** agrega:
   - `SECRET_KEY` (obligatoria; cualquier valor aleatorio largo).
   - `SESSION_COOKIE_SECURE=true` si Coolify expone HTTPS.
4. En **Storage → Volumes**, agrega un volumen persistente montado en `/app/cashflow_game/instance` para que las partidas sobrevivan a redeploys y reinicios.
5. El puerto interno del contenedor es `8000`; Coolify lo expone/encadena automaticamente.

## Pruebas

```bash
pip install pytest
python -m pytest tests/ -q
```

Sin pytest tambien se puede ejecutar `python -m unittest discover -s tests -q`.
Para evaluar balance con bots que usan las iniciativas: `python scripts/balance_sim.py --runs 10`.
El harness usa semillas estables y reporta, ademas del resultado, rondas, iniciativas y meses automaticos por profesion. Los bots no sustituyen pruebas de diversion con jugadores.

## Contribucion

1. Haz un fork del repositorio.
2. Crea una rama para tu feature: `git checkout -b feature-nueva-funcionalidad`.
3. Realiza un commit con tus cambios.
4. Haz push a la rama.
5. Abre un Pull Request.

## Licencia

Este proyecto esta licenciado bajo la Licencia MIT - consulta el archivo LICENSE.md para mas detalles.

## Creditos

- Jose Mercado: idea original, diseño del juego y desarrollo.
- Inspiracion: el juego de mesa Cashflow de Robert Kiyosaki.
- Comunidad Open Source: herramientas y recursos utilizados.


## Producción (Coolify)

- Build pack Dockerfile, puerto 8000, health check `GET /healthz`.
- Variables: `SECRET_KEY` obligatoria (≥ 32 caracteres; el contenedor no arranca con una clave vacía, de ejemplo o corta). `SESSION_COOKIE_SECURE=true` y `TRUST_PROXY=true` vienen por defecto en la imagen.
- Almacenamiento persistente montado en `/app/cashflow_game/instance` (SQLite con las partidas).
- El contenedor arranca como root solo para dar al usuario `cashflow` (`uid 10001`) permiso sobre el volumen y luego baja de privilegios antes de iniciar gunicorn.
- Publicar solo por HTTPS: con `SESSION_COOKIE_SECURE=true` el navegador descarta la cookie por HTTP y la partida no persiste.
