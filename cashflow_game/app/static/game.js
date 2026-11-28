/* Cashflow Simulator — mobile shell: bottom tabs + double-submit guard.
   Progressive enhancement: without JS every panel stays stacked and the
   tab bar works as plain anchors. Tab visibility is decided in CSS
   (only below the desktop breakpoint), JS just records the active tab. */
(function () {
    'use strict';

    var app = document.querySelector('.game-app');
    if (!app) return;

    var STORAGE_KEY = 'cashflow:tab';
    var DEFAULT_TAB = 'tab-jugar';
    var links = Array.prototype.slice.call(document.querySelectorAll('.mobile-tabs a[data-tab]'));
    var valid = links.map(function (link) { return link.dataset.tab; });

    function readStored() {
        try {
            var value = sessionStorage.getItem(STORAGE_KEY);
            sessionStorage.removeItem(STORAGE_KEY);
            return value;
        } catch (err) { return null; }
    }

    function remember(tab) {
        try { sessionStorage.setItem(STORAGE_KEY, tab); } catch (err) { /* private mode */ }
    }

    function activate(tab, opts) {
        if (valid.indexOf(tab) === -1) tab = DEFAULT_TAB;
        app.dataset.tab = tab;
        links.forEach(function (link) {
            if (link.dataset.tab === tab) link.setAttribute('aria-current', 'location');
            else link.removeAttribute('aria-current');
        });
        if (!opts || opts.scroll !== false) window.scrollTo(0, 0);
    }

    if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
    var hashTab = (location.hash || '').slice(1);
    var storedTab = readStored(); // always consume, so it never leaks into a later load
    activate(valid.indexOf(hashTab) !== -1 ? hashTab : (storedTab || DEFAULT_TAB));
    app.classList.add('tabs-ready');

    links.forEach(function (link) {
        link.addEventListener('click', function (event) {
            event.preventDefault();
            activate(link.dataset.tab);
            if (history.replaceState) history.replaceState(null, '', '#' + link.dataset.tab);
        });
    });

    document.querySelectorAll('.jump-strategy').forEach(function (link) {
        link.addEventListener('click', function (event) {
            event.preventDefault();
            activate(DEFAULT_TAB, { scroll: false });
            var panel = document.getElementById('strategy-panel');
            if (panel) {
                panel.open = true;
                panel.scrollIntoView({ block: 'start', behavior: 'smooth' });
            }
        });
    });

    window.addEventListener('hashchange', function () {
        var tab = (location.hash || '').slice(1);
        if (valid.indexOf(tab) !== -1) activate(tab);
    });

    // Every decision reloads the page. Goal and pace changes reopen the same
    // tab; anything that spends focus or closes a round returns to "Jugar",
    // where its feedback is rendered.
    document.addEventListener('submit', function (event) {
        var form = event.target;
        var action = form.getAttribute('action') || '';
        var keep = action.indexOf('/goal/') !== -1 || action.indexOf('/pace') !== -1;
        remember(keep ? app.dataset.tab : DEFAULT_TAB);

        if (form.dataset.submitted === 'true') {
            event.preventDefault();
            return;
        }
        form.dataset.submitted = 'true';
        var submitter = event.submitter || form.querySelector('[type="submit"]');
        if (submitter) submitter.classList.add('is-busy');
        // Defer disabling so the browser still sends this submission.
        window.setTimeout(function () {
            document.querySelectorAll('form button[type="submit"]:not(:disabled)').forEach(function (button) {
                button.disabled = true;
                button.dataset.autoDisabled = 'true';
            });
        }, 0);
        // If the navigation never happens (offline), unlock the board. The
        // server's revision check rejects a late duplicate anyway.
        unlockTimer = window.setTimeout(unlock, 25000);
    });

    var unlockTimer = null;
    window.addEventListener('pagehide', function () {
        if (unlockTimer) window.clearTimeout(unlockTimer);
    });

    function unlock() {
        document.querySelectorAll('form[data-submitted]').forEach(function (form) { delete form.dataset.submitted; });
        document.querySelectorAll('button.is-busy').forEach(function (button) { button.classList.remove('is-busy'); });
        document.querySelectorAll('button[data-auto-disabled]').forEach(function (button) {
            button.disabled = false;
            delete button.dataset.autoDisabled;
        });
    }

    // Back/forward cache restores disabled buttons; re-enable them.
    window.addEventListener('pageshow', function (event) {
        if (!event.persisted) return;
        readStored();
        unlock();
    });
})();
