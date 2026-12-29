
/* pages.js : the pages, the navigation and the router. */
(function () {
  'use strict';
  const { $, $$, esc, t } = W;
  const app = (html) => { $('#app').innerHTML = `<div class="page">${html}</div>`; };
  let cleanups = [];
  let cur = 0;                    // changes at every page change, so a slow answer from the server cannot draw an old page
  const onLeave = (fn) => cleanups.push(fn);
  const go = (hash) => { location.hash = hash; };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const arrow = '<span class="arrow">→</span>';
  const mmss = (ms) => Math.floor(ms / 60000) + ':' + String(Math.floor((ms % 60000) / 1000)).padStart(2, '0');
  const fmt = (ts) => new Date(ts).toLocaleString(W.lang() === 'ar' ? 'ar-EG' : 'en-GB', { dateStyle: 'medium', timeStyle: 'short' });
  const icons = {
    sun: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
    moon: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
    click: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 3l10 8-4.5 1 2.5 5-2.5 1.2-2.5-5L8 16z"/></svg>',
    tag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12V3h9l9 9-9 9z"/><circle cx="7.5" cy="7.5" r="1.2"/></svg>',
    clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    cam: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>',
    bell: '<svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4z"/><path d="M10 21a2 2 0 0 0 4 0"/></svg>',
  };

  /* ---------------------------------------------------------------- shared bits */
  const statusClass = (s) => (['delivered', 'returned'].includes(s) ? 'done' : ['cancelled', 'rejected'].includes(s) ? 'bad' : 'active');
  const badge = (s) => `<span class="status ${statusClass(s)}">${t('s_' + s)}</span>`;
  const routeText = (o) => `${esc(W.placeName(o.pickup))} ${arrow} ${esc(W.placeName(o.dest))}`;

  function carPlace(o) {
    const g = W.routeBetween('GARAGE', o.pickup), r = W.routeBetween(o.pickup, o.dest);
    switch (o.status) {
      case 'confirmed': return { pts: g.pts, t: 0 };
      case 'heading_to_pickup': return { pts: g.pts, t: 0.6 };
      case 'picked_up': return { pts: r.pts, t: 0 };
      case 'in_transit': return { pts: r.pts, t: 0.6 };
      case 'arrived': case 'delivered': return { pts: r.pts, t: 1 };
      default: return null;
    }
  }
  function drawOrderOnMap(ctl, o) {
    const g = W.routeBetween('GARAGE', o.pickup), r = W.routeBetween(o.pickup, o.dest);
    ctl.select(o.pickup, o.dest);
    ctl.setRoutes([{ pts: g.pts, pre: true }, { pts: r.pts }], false);
    const c = carPlace(o);
    if (c) ctl.setCar(c.pts, c.t); else ctl.hideCar();
  }

  const MAIN = ['created', 'confirmed', 'heading_to_pickup', 'picked_up', 'in_transit', 'arrived', 'delivered'];
  function timelineHTML(o) {
    const when = (s) => { const h = [...o.history].reverse().find((x) => x.status === s); return h ? `<small>${fmt(h.at)}</small>` : ''; };
    let items;
    if (MAIN.includes(o.status)) {
      const cur = MAIN.indexOf(o.status);
      items = MAIN.map((s, i) => `<li class="${i < cur ? 'done' : i === cur ? 'now' : ''}"><i>${i < cur ? '✓' : ''}</i>${t('s_' + s)}${when(s)}</li>`);
      if (o.history.some((h) => h.status === 'photo_review')) items.splice(1, 0, `<li class="done"><i>✓</i>${t('s_photo_review')}${when('photo_review')}</li>`);
    } else {
      const seen = [];
      o.history.forEach((h) => { if (!seen.includes(h.status)) seen.push(h.status); });
      items = seen.map((s, i) => `<li class="${i < seen.length - 1 ? 'done' : 'now'}"><i>${i < seen.length - 1 ? '✓' : ''}</i>${t('s_' + s)}${when(s)}</li>`);
    }
    return `<ul class="timeline">${items.join('')}</ul>`;
  }

  /* ---------------------------------------------------------------- navigation */
  function renderNav(active) {
    const u = W.user();
    const link = (h, key, id) => `<a href="${h}" class="${active === id ? 'active' : ''}">${t(key)}</a>`;
    $('#nav').innerHTML = link('#/', 'nav_home', '') + link('#/products', 'nav_products', 'products') + link('#/new', 'nav_new', 'new') + (u ? link('#/orders', 'nav_orders', 'orders') : '') +
      link('#/track', 'nav_track', 'track') + (u && u.role === 'admin' ? link('#/admin', 'nav_admin', 'admin') : '');
    const th = document.documentElement.dataset.theme;
    $('#tools').innerHTML = `
      <button class="icon-btn" id="btnLang" title="${t('language')}" aria-label="${t('language')}">${W.lang() === 'ar' ? 'EN' : 'ع'}</button>
      <button class="icon-btn" id="btnTheme" title="${t('theme')}" aria-label="${t('theme')}">${th === 'dark' ? icons.sun : icons.moon}</button>
      ${u ? `<span class="user-chip"><b>${esc(u.name)}</b></span><button class="btn ghost small" id="btnOut">${t('logout')}</button>`
          : `<a class="btn ghost small" href="#/login">${t('login')}</a><a class="btn small" href="#/signup">${t('signup')}</a>`}`;
    $('#btnLang').onclick = () => { const s = W.state(); s.lang = W.lang() === 'ar' ? 'en' : 'ar'; W.save(); W.applyLang(); route(); };
    $('#btnTheme').onclick = () => { const s = W.state(); s.theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; W.save(); W.applyTheme(); renderNav(active); };
    const out = $('#btnOut');
    if (out) out.onclick = async () => { try { await W.api('/logout', { method: 'POST' }); } catch (e) { /* the server clears the cookie; ignore */ } W.me = null; W.toast(t('loggedout')); if (location.hash === '#/' || !location.hash) route(); else go('#/'); };
    $('#footer').innerHTML = `<span>© Wasel · واصل</span><span>${t('footer_support')}: wasel.support.38@gmail.com</span><span>${t('footer_note')}</span>`;
    if (W.chatRefresh) W.chatRefresh();
  }

  /* ---------------------------------------------------------------- home */
  const DEMO_PAIRS = [['N6', 'N2'], ['N1', 'N5'], ['N3', 'N4'], ['N2', 'N6'], ['N4', 'N1'], ['N5', 'N3']];
  async function demoLoop(ctl, svg, caption) {
    let i = 0;
    while (svg.isConnected) {
      const [a, b] = DEMO_PAIRS[i++ % DEMO_PAIRS.length];
      const g = W.routeBetween('GARAGE', a), r = W.routeBetween(a, b);
      ctl.select(a, b);
      ctl.setRoutes([{ pts: g.pts, pre: true }, { pts: r.pts }], true);
      ctl.setCar(g.pts, 0);
      caption.innerHTML = `${esc(W.placeName(a))} ${arrow} ${esc(W.placeName(b))} · <b>${r.km} ${t('km')}</b>`;
      await sleep(900);
      await ctl.animateCar(g.pts, 0, 1, 2200);
      await ctl.animateCar(r.pts, 0, 1, 3200);
      await sleep(1400);
    }
  }
  function pageHome() {
    const feats = [['click', 'f1'], ['tag', 'f2'], ['clock', 'f3'], ['cam', 'f4']];
    app(`
      <section class="hero">
        <div>
          <div class="eyebrow">${t('hero_eyebrow')}</div>
          <h1>${t('hero_title')}</h1>
          <p class="lead">${t('hero_lead')}</p>
          <div class="row"><a class="btn" href="#/new">${t('cta_send')}</a><a class="btn ghost" href="#/track">${t('cta_track')}</a></div>
          <div class="stats">
            <div class="stat"><b>24/7</b><span>${t('stat_hours')}</span></div>
            <div class="stat"><b>3 ${t('kg')}</b><span>${t('stat_weight')}</span></div>
            <div class="stat"><b>30 ${t('cm')}</b><span>${t('stat_size')}</span></div>
            <div class="stat"><b>15 ${t('min')}</b><span>${t('stat_free')}</span></div>
          </div>
        </div>
        <div><div id="heroMap"></div><div class="chips" style="margin-top:12px;justify-content:center"><span class="chip" id="heroCap"></span></div></div>
      </section>
      <div class="section-title">${t('f1_t')} · ${t('f2_t')} · ${t('f3_t')}</div>
      <div class="features">${feats.map(([ic, k]) => `<div class="feature"><div class="ico">${icons[ic]}</div><h3>${t(k + '_t')}</h3><p class="muted">${t(k + '_d')}</p></div>`).join('')}</div>
      <div class="section-title">${t('how_title')}</div>
      <div class="steps">${[1, 2, 3, 4].map((n) => `<div class="step"><h3>${t('h' + n + '_t')}</h3><p class="muted">${t('h' + n + '_d')}</p></div>`).join('')}</div>`);
    const ctl = W.createMap($('#heroMap'), { caption: t('map_live') });
    demoLoop(ctl, ctl.svg, $('#heroCap'));
  }

  /* ---------------------------------------------------------------- auth */
  // The server checks the password and sets an HttpOnly cookie. The page never sees the cookie and never keeps the password.
  async function pageLogin() {
    const my = cur;
    let cfg = { demo: false, demo_accounts: [] };
    try { cfg = await W.api('/config'); } catch (e) { /* the form still works */ }
    if (my !== cur) return;
    app(`<form class="card auth" id="f" novalidate>
      <h2>${t('login_title')}</h2><p class="muted">${t('login_sub')}</p>
      <div class="field"><label>${t('email')}</label><input class="input" name="email" type="email" autocomplete="username" dir="ltr"></div>
      <div class="field"><label>${t('password')}</label><input class="input" name="password" type="password" autocomplete="current-password" dir="ltr"></div>
      <div class="err" id="err"></div>
      <button class="btn" style="width:100%">${t('login')}</button>
      ${cfg.demo && cfg.demo_accounts.length ? `<div class="divider">${t('login_demo_title')}</div>
      <div class="demo-accounts">${cfg.demo_accounts.map((u, i) => `<button type="button" data-i="${i}"><span><b>${esc(u.name)}</b><br><span class="small muted" dir="ltr">${esc(u.email)}</span></span><span class="chip">${u.role === 'admin' ? t('demo_admin') : t('demo_user')}</span></button>`).join('')}</div>` : ''}
      <div class="divider">${t('or_signup')}</div><a class="btn ghost" href="#/signup" style="width:100%">${t('signup')}</a></form>`);
    $$('[data-i]').forEach((b) => (b.onclick = () => {
      const f = $('#f'); f.email.value = cfg.demo_accounts[b.dataset.i].email; f.password.value = cfg.demo_password; f.password.focus();
    }));
    $('#f').onsubmit = async (e) => {
      e.preventDefault();
      const f = e.target, btn = f.querySelector('button.btn');
      if (!f.email.value.trim() || !f.password.value) return ($('#err').textContent = t('err_required'));
      btn.disabled = true;
      try {
        W.me = await W.api('/login', { method: 'POST', body: { email: f.email.value, password: f.password.value } });
        W.toast(t('welcome', { name: W.me.name })); go(W.me.role === 'admin' ? '#/admin' : '#/orders');
      } catch (err) { $('#err').textContent = err.msg; btn.disabled = false; f.password.value = ''; }
    };
  }
  function pageSignup() {
    app(`<form class="card auth" id="f" novalidate>
      <h2>${t('signup_title')}</h2><p class="muted small">${t('proto_note')}</p>
      <div class="field"><label>${t('name')}</label><input class="input" name="name" autocomplete="name"></div>
      <div class="field"><label>${t('phone')}</label><input class="input" name="phone" inputmode="tel" autocomplete="tel" dir="ltr"></div>
      <div class="field"><label>${t('email')}</label><input class="input" name="email" type="email" autocomplete="email" dir="ltr"></div>
      <div class="field"><label>${t('password')}</label><input class="input" name="password" type="password" autocomplete="new-password" dir="ltr"><small class="muted">${t('password_hint')}</small></div>
      <div class="field"><label>${t('password_confirm')}</label><input class="input" name="password2" type="password" autocomplete="new-password" dir="ltr"></div>
      <div class="err" id="err"></div>
      <button class="btn" style="width:100%">${t('create_account')}</button>
      <div class="divider">·</div><a class="btn ghost" href="#/login" style="width:100%">${t('have_account')}</a></form>`);
    $('#f').onsubmit = async (e) => {
      e.preventDefault();
      const f = Object.fromEntries(new FormData(e.target)), btn = e.target.querySelector('button.btn');
      if (!f.name.trim() || !f.phone.trim() || !f.email.trim() || !f.password) return ($('#err').textContent = t('err_required'));
      if (!/^\+?\d{8,15}$/.test(f.phone.replace(/[\s-]/g, ''))) return ($('#err').textContent = t('err_phone'));
      if (f.password !== f.password2) return ($('#err').textContent = t('err_match'));
      btn.disabled = true;
      try {
        W.me = await W.api('/users', { method: 'POST', body: { name: f.name.trim(), phone: f.phone.trim(), email: f.email.trim(), password: f.password } });
        W.toast(t('welcome', { name: W.me.name })); go('#/new');
      } catch (err) { $('#err').textContent = err.msg; btn.disabled = false; }
    };
  }

  /* ---------------------------------------------------------------- new request (wizard) */
  let draft = null;
  const freshDraft = () => ({ step: 1, pickup: '', dest: '', size: 'small', weight: '1', fragile: false, email: '', photo: { state: 'none', attempts: 0, url: '', kind: '', filename: '', label: '' } });
  const SAMPLE_IMG = W.SAMPLE_IMG;

  function pageNew() {
    if (!W.user()) return go('#/login');
    if (!draft) draft = freshDraft();
    app(`<h1>${t('new_title')}</h1><div id="stepper" class="stepper"></div>
      <div class="grid-2"><div class="card" id="wiz"></div><div><div id="map"></div><p class="small muted" id="mapHint" style="margin-top:10px"></p></div></div>`);
    const ctl = W.createMap($('#map'), { interactive: true });

    const km = () => (draft.pickup && draft.dest ? W.routeBetween(draft.pickup, draft.dest).km : 0);
    const drawRoute = (animate) => {
      ctl.select(draft.pickup, draft.dest);
      if (draft.pickup && draft.dest) {
        const g = W.routeBetween('GARAGE', draft.pickup), r = W.routeBetween(draft.pickup, draft.dest);
        ctl.setRoutes([{ pts: g.pts, pre: true }, { pts: r.pts }], animate);
        ctl.setCar(g.pts, 0);
      } else { ctl.setRoutes([]); ctl.hideCar(); }
    };
    const setHint = () => { $('#mapHint').textContent = draft.step !== 1 ? '' : !draft.pickup ? t('click_hint_1') : !draft.dest ? t('click_hint_2') : t('click_hint_3'); };
    const pick = (id) => {
      if (draft.step !== 1) return;
      if (!draft.pickup) draft.pickup = id;
      else if (!draft.dest) { if (id === draft.pickup) return W.toast(t('same_place'), true); draft.dest = id; }
      else { if (id === draft.pickup) return W.toast(t('same_place'), true); draft.dest = id; }
      drawRoute(true); setHint(); renderStep();
    };
    ctl.onNode = pick;

    const stepper = () => {
      const names = ['step_route', 'step_package', 'step_photo', 'step_confirm'];
      $('#stepper').innerHTML = names.map((n, i) => `<div class="s ${draft.step === i + 1 ? 'on' : draft.step > i + 1 ? 'done' : ''}"><i>${draft.step > i + 1 ? '✓' : i + 1}</i>${t(n)}</div>`).join('');
    };
    const opts = (sel) => `<option value="">${t('choose')}</option>` + W.placeIds.map((id) => `<option value="${id}" ${sel === id ? 'selected' : ''}>${esc(W.placeName(id))}</option>`).join('');

    function renderStep() {
      const box = $('#wiz'); if (!box) return;
      stepper(); setHint();
      if (draft.step === 1) {
        const k = km();
        box.innerHTML = `
          <div class="picks">
            <div class="field"><label>${t('pickup')} (A)</label><select class="input" id="selP">${opts(draft.pickup)}</select></div>
            <button class="btn ghost swap" id="swap" title="${t('swap')}" aria-label="${t('swap')}">⇄</button>
            <div class="field"><label>${t('destination')} (B)</label><select class="input" id="selD">${opts(draft.dest)}</select></div>
          </div>
          ${k ? `<div class="notice ok"><b>${t('route_ready')}</b><div class="chips" style="margin-top:8px">
              <span class="chip">${t('distance')}: <b>${k} ${t('km')}</b></span>
              <span class="chip">${t('price_from')}: <b>${W.priceFor(k, 'small', false).total} ${t('egp')}</b></span></div>
              <p class="small muted" style="margin:8px 0 0">${t('estimate_note')}</p></div>` : `<div class="notice">${t('click_hint_1')}</div>`}
          <div class="wiz-actions"><button class="btn ghost" id="reset">${t('reset')}</button><button class="btn" id="next" ${k ? '' : 'disabled'}>${t('next')}</button></div>`;
        $('#selP').onchange = (e) => { if (e.target.value && e.target.value === draft.dest) { W.toast(t('same_place'), true); return renderStep(); } draft.pickup = e.target.value; drawRoute(true); renderStep(); };
        $('#selD').onchange = (e) => { if (e.target.value && e.target.value === draft.pickup) { W.toast(t('same_place'), true); return renderStep(); } draft.dest = e.target.value; drawRoute(true); renderStep(); };
        $('#swap').onclick = () => { [draft.pickup, draft.dest] = [draft.dest, draft.pickup]; drawRoute(true); renderStep(); };
        $('#reset').onclick = () => { draft.pickup = ''; draft.dest = ''; drawRoute(false); renderStep(); };
        $('#next').onclick = () => { draft.step = 2; renderStep(); };
      }
      if (draft.step === 2) {
        const sizeCard = (s, px) => `<div class="size-card ${draft.size === s ? 'on' : ''}" data-size="${s}"><div class="box" style="width:${px}px;height:${px}px"></div><b>${t(s)}</b><span class="small muted">${t('upto')} ${W.SIZES[s].cm} ${t('cm')}</span><br><span class="small">${W.SIZES[s].fee ? '+' + W.SIZES[s].fee + ' ' + t('egp') : '+0'}</span></div>`;
        box.innerHTML = `
          <div class="label">${t('size')}</div><div class="size-cards">${sizeCard('small', 18)}${sizeCard('medium', 26)}${sizeCard('large', 34)}</div>
          <p class="small muted" style="margin:8px 0 18px">${t('limits_note')}</p>
          <div class="field"><label>${t('weight')}</label><input class="input" id="weight" type="number" step="0.1" min="0.1" max="3" value="${esc(draft.weight)}" dir="ltr"></div>
          <div class="field"><label class="switch"><input type="checkbox" id="fragile" ${draft.fragile ? 'checked' : ''}><i></i><span>${t('fragile')}</span></label></div>
          <div class="field"><label>${t('receiver_email')}</label><input class="input" id="remail" type="email" autocomplete="off" value="${esc(draft.email)}" dir="ltr" placeholder="name@example.com"></div>
          <div class="err" id="err"></div>
          <div class="wiz-actions"><button class="btn ghost" id="back">${t('back')}</button><button class="btn" id="next">${t('next')}</button></div>`;
        $$('.size-card').forEach((c) => (c.onclick = () => { draft.size = c.dataset.size; $$('.size-card').forEach((x) => x.classList.toggle('on', x === c)); }));
        $('#back').onclick = () => { draft.step = 1; renderStep(); };
        $('#next').onclick = () => {
          const w = Number($('#weight').value), em = $('#remail').value.trim();
          if (!(w > 0 && w <= 3)) return ($('#err').textContent = t('err_weight'));
          if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(em)) return ($('#err').textContent = t('err_email'));
          Object.assign(draft, { weight: String(w), email: em, fragile: $('#fragile').checked, step: 3 }); renderStep();
        };
      }
      if (draft.step === 3) renderPhoto(box);
      if (draft.step === 4) renderConfirm(box);
    }

    /* photo step: the photo is checked on the server by YOLO (photo_check.py) */
    let checking = 0;
    async function startCheck(url, filename) {
      draft.photo = { ...draft.photo, state: 'scanning', url, filename };
      renderStep();
      const tok = ++checking;
      let verdict;
      try { [verdict] = await Promise.all([W.api('/photo-check', { method: 'POST', body: { image: url, filename } }), sleep(1200)]); }
      catch (e) { if (tok !== checking) return; draft.photo = { ...draft.photo, state: 'none', url: '' }; renderStep(); return W.toast(e.msg, true); }
      if (tok !== checking || !$('#wiz') || draft.step !== 3) return;
      draft.photo.label = verdict.label;
      if (verdict.result === 'rejected') { draft.photo.kind = 'bad'; draft.photo.state = 'rejected'; }
      else if (verdict.result === 'unclear') { draft.photo.kind = 'unclear'; draft.photo.attempts += 1; draft.photo.state = draft.photo.attempts >= 3 ? 'review' : 'unclear'; }
      else { draft.photo.kind = 'ok'; draft.photo.state = 'approved'; }
      renderStep();
      if (draft.photo.state === 'review') setTimeout(() => { if ($('#wiz') && draft.step === 3) placeOrder(); }, 2200);
    }
    function renderPhoto(box) {
      const p = draft.photo;
      let body = '';
      if (p.state === 'none') {
        body = `<div class="dropzone" id="drop"><div style="font-size:2rem">📷</div><p class="muted" style="margin:6px 0 0">${t('photo_hint')}</p><input type="file" id="file" accept="image/*" class="hidden"></div>
          <p class="small muted" style="margin:14px 0 8px">${t('try_sample')}</p>
          <div class="row"><button class="btn ghost small" data-k="ok">${t('sample_ok')}</button><button class="btn ghost small" data-k="unclear">${t('sample_unclear')}</button><button class="btn ghost small" data-k="bad">${t('sample_bad')}</button></div>`;
      } else {
        const lab = p.state === 'scanning' ? '' : (p.label || '');
        const cls = p.kind === 'bad' ? 'bad' : p.kind === 'unclear' ? 'mid' : '';
        body = `<div class="photo-wrap"><img src="${p.url}" alt="">${p.state === 'scanning' ? '<div class="scan"></div>' : `<div class="detect-box ${cls}"><span>${esc(lab)}</span></div>`}</div>`;
        if (p.state === 'scanning') body += `<p class="muted" style="margin-top:10px">${t('scanning')}</p>`;
        if (p.state === 'approved') body += `<div class="notice ok" style="margin-top:12px">${t('photo_ok')}</div>`;
        if (p.state === 'unclear') body += `<div class="notice warn" style="margin-top:12px">${t('photo_unclear')} <b>${t('photo_attempt', { n: p.attempts })}</b></div>`;
        if (p.state === 'rejected') body += `<div class="notice bad" style="margin-top:12px">${t('photo_bad')}</div>`;
        if (p.state === 'review') body += `<div class="notice warn" style="margin-top:12px">${t('photo_unclear')} <b>${t('photo_attempt', { n: 3 })}</b><br>${t('photo_to_admin')}</div>`;
        if (['unclear', 'rejected'].includes(p.state)) body += `<button class="btn ghost small" id="again" style="margin-top:12px">${t('photo_retake')}</button>`;
      }
      box.innerHTML = `<h3>${t('photo_title')}</h3>${body}<p class="small muted" style="margin-top:14px">${t('photo_sim')}</p>
        <div class="wiz-actions"><button class="btn ghost" id="back">${t('back')}</button><button class="btn" id="next" ${p.state === 'approved' ? '' : 'disabled'}>${t('next')}</button></div>`;
      $('#back').onclick = () => { draft.step = 2; renderStep(); };
      $('#next').onclick = () => { draft.step = 4; renderStep(); };
      const again = $('#again'); if (again) again.onclick = () => { draft.photo = { ...draft.photo, state: 'none', url: '' }; renderStep(); };
      const drop = $('#drop');
      if (drop) {
        const file = $('#file');
        const take = (f) => { if (!f) return; const rd = new FileReader(); rd.onload = async () => startCheck(await W.shrink(rd.result), f.name); rd.readAsDataURL(f); };
        drop.onclick = () => file.click();
        file.onchange = () => take(file.files[0]);
        drop.ondragover = (e) => { e.preventDefault(); drop.classList.add('over'); };
        drop.ondragleave = () => drop.classList.remove('over');
        drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove('over'); take(e.dataTransfer.files[0]); };
        const SAMPLES = { ok: 'parcel-ok.jpg', unclear: 'parcel-blurry.jpg', bad: 'parcel-person.jpg' };
        $$('[data-k]').forEach((b) => (b.onclick = async () => {      // the samples are real image files served with the site
          try {
            const blob = await (await fetch('samples/' + SAMPLES[b.dataset.k])).blob();
            const url = await new Promise((ok) => { const rd = new FileReader(); rd.onload = () => ok(rd.result); rd.readAsDataURL(blob); });
            startCheck(url, SAMPLES[b.dataset.k]);
          } catch (e) { W.toast(t('api_down'), true); }
        }));
      }
    }

    /* confirm step: the price comes from the server, so it is always the one that will be charged */
    async function renderConfirm(box) {
      box.innerHTML = `<h3>${t('confirm_title')}</h3><p class="muted">${t('loading')}</p>`;
      let q;
      try { q = await W.api(`/quote?pickup=${draft.pickup}&destination=${draft.dest}&size=${draft.size}`); }
      catch (e) { box.innerHTML = `<h3>${t('confirm_title')}</h3><div class="notice bad">${esc(e.msg)}</div><div class="wiz-actions"><button class="btn ghost" id="back">${t('back')}</button></div>`; $('#back').onclick = () => { draft.step = 3; renderStep(); }; return; }
      if (draft.step !== 4 || !$('#wiz')) return;
      box.innerHTML = `<h3>${t('confirm_title')}</h3>
        <dl class="kv"><dt>${t('via')}</dt><dd>${esc(W.placeName(draft.pickup))} ${arrow} ${esc(W.placeName(draft.dest))}</dd>
          <dt>${t('distance')}</dt><dd>${q.distance_km} ${t('km')}</dd><dt>${t('size')}</dt><dd>${t(draft.size)} · ${draft.weight} ${t('kg')}</dd>
          <dt>${t('fragile')}</dt><dd>${draft.fragile ? t('yes') : t('no')}</dd><dt>${t('receiver_email')}</dt><dd dir="ltr">${esc(draft.email)}</dd></dl>
        <div class="price-lines">
          <div><span>${t('price_start')}</span><span>${q.start_fee} ${t('egp')}</span></div>
          <div><span>${t('price_distance')}</span><span>${q.distance_fee} ${t('egp')}</span></div>
          <div><span>${t('price_size')}</span><span>${q.size_fee} ${t('egp')}</span></div>
          ${q.first_trip ? `<div style="color:var(--ok)"><span>${t('price_discount')}</span><span>−${q.discount} ${t('egp')}</span></div>` : ''}
          <div class="total"><span>${t('price_total')}</span><span>${q.total} ${t('egp')}</span></div></div>
        <p class="small muted">${t('pay_note')}</p>
        <div class="wiz-actions"><button class="btn ghost" id="back">${t('back')}</button><button class="btn" id="pay">${t('pay_demo')}</button></div>`;
      $('#back').onclick = () => { draft.step = 3; renderStep(); };
      $('#pay').onclick = () => placeOrder();
    }

    // The server checks everything again (weight, email, places, photo) and writes the order to the database.
    async function placeOrder() {
      const btn = $('#pay'); if (btn) btn.disabled = true;
      try {
        const o = await W.api('/orders', { method: 'POST', body: {
          pickup: draft.pickup, destination: draft.dest, size: draft.size, weight_kg: Number(draft.weight), fragile: draft.fragile, receiver_email: draft.email,
          photo: { image: draft.photo.url, filename: draft.photo.filename || '', attempts: Math.min(3, Math.max(1, draft.photo.attempts || 1)) } } });
        draft = null;
        W.toast(t(o.status === 'photo_review' ? 'order_review' : 'order_created', { id: o.id })); go('#/orders/' + o.id);
      } catch (e) {
        W.toast(e.msg, true);
        if (btn) btn.disabled = false;
        if (draft && draft.photo.state === 'review') { draft.photo = { ...draft.photo, state: 'none', url: '', attempts: 0 }; renderStep(); }
      }
    }

    drawRoute(false); renderStep();
  }

  /* ---------------------------------------------------------------- my orders */
  async function pageOrders() {
    const my = cur;
    if (!W.user()) return go('#/login');
    app(`<h1>${t('orders_title')}</h1><div class="card empty">${t('loading')}</div>`);
    let list;
    try { list = (await W.api('/orders')).orders.map(W.norm); } catch (e) { if (my !== cur) return; return app(`<div class="card empty">${esc(e.msg)}</div>`); }
    if (my !== cur) return;
    app(`<div class="row" style="justify-content:space-between"><h1>${t('orders_title')}</h1><a class="btn" href="#/new">${t('nav_new')}</a></div>
      ${list.length ? `<div class="order-list">${list.map((o) => `<a class="order-card" href="#/orders/${o.id}">
        <div class="id mono">#${o.id}</div><div><div class="route-line">${routeText(o)}</div><div class="small muted">${fmt(o.createdAt)} · ${t(o.size)}</div></div>
        <div style="text-align:end">${badge(o.status)}<div class="mono" style="margin-top:6px;font-weight:700">${o.price} ${t('egp')}</div></div></a>`).join('')}</div>`
      : `<div class="card empty">${t('orders_empty')}</div>`}`);
    // the chatbot may change an order: look again every few seconds
    const sigOf = (l) => l.map((o) => o.id + o.status + o.price).join();
    const sig = sigOf(list);
    const timer = setInterval(async () => {
      try { const now = (await W.api('/orders')).orders.map(W.norm); if (sigOf(now) !== sig && my === cur) pageOrders(); } catch (e) { /* try again next time */ }
    }, 4000);
    onLeave(() => clearInterval(timer));
  }

  /* ---------------------------------------------------------------- one order */
  async function pageOrder(id) {
    const my = cur, u = W.user(); if (!u) return go('#/login');
    app(`<div class="card empty">${t('loading')}</div>`);
    let o;
    try { o = W.norm(await W.api('/orders/' + encodeURIComponent(id))); }
    catch (e) { if (my !== cur) return; return app(`<div class="card empty">${e.reason === 'not_found' ? t('not_found') : esc(e.msg)}</div>`); }
    if (my !== cur) return;
    app(`<div class="row" style="justify-content:space-between"><h1>${t('order')} #${o.id}</h1><a class="btn ghost small" href="#/orders">${t('nav_orders')}</a></div>
      <div class="grid-2"><div class="card" id="info"></div><div><div id="map"></div></div></div>`);
    const ctl = W.createMap($('#map'));
    drawOrderOnMap(ctl, o);
    let busy = false;
    const R = 42, C = 2 * Math.PI * R;
    const sigOf = (x) => [x.status, x.dest, x.price, x.fee, x.history.length].join();
    async function reload() { o = W.norm(await W.api('/orders/' + o.id)); drawOrderOnMap(ctl, o); renderInfo(); }

    const ringHTML = () => {
      if (!o.confirmedAt || !['confirmed', 'heading_to_pickup'].includes(o.status)) return '';
      const left = W.windowLeft(o), frac = left / 900000, mm = Math.floor(left / 60000), ss = String(Math.floor((left % 60000) / 1000)).padStart(2, '0');
      return `<div class="ring-wrap"><div class="ring"><svg viewBox="0 0 100 100"><circle class="bg" cx="50" cy="50" r="${R}"/><circle class="fg ${frac < 0.15 ? 'late' : frac < 0.4 ? 'warn' : ''}" id="ringFg" cx="50" cy="50" r="${R}" stroke-dasharray="${C}" stroke-dashoffset="${C * (1 - frac)}"/></svg><div class="time mono" id="ringTime">${left ? mm + ':' + ss : '0:00'}</div></div>
        <div><b>${t('free_window')}</b><div class="small muted" id="ringNote">${left ? t('ring_note') : t('window_over')}</div></div></div>`;
    };
    const reviewHTML = () => {
      if (o.status === 'photo_review') {
        const left = W.reviewLeft(o);
        return `<div class="notice warn" style="margin:12px 0"><b>${t('review_wait_title')}</b><div class="mono big-time" id="revTime">${mmss(left)}</div>
          <div class="bar"><i id="revBar" style="width:${(left / W.REVIEW_MS) * 100}%"></i></div><p class="small" style="margin:8px 0 0">${t('review_wait_note')}</p></div>`;
      }
      if (o.status === 'rejected' && o.rejectReason) {
        return `<div class="notice bad" style="margin:12px 0"><b>${t('reject_title')}</b><br>${t('reject_reason')}: ${t('rr_' + o.rejectReason)}${o.rejectNote ? ' · ' + esc(o.rejectNote) : ''}</div>`;
      }
      return '';
    };
    const rules = () => ({ cancel: W.cancelRule(o), change: W.changeRule(o) });

    function renderInfo() {
      const { cancel, change } = rules();
      const mine = o.senderId === u.id;
      const nextStep = { confirmed: 'heading_to_pickup', heading_to_pickup: 'picked_up', picked_up: 'in_transit', in_transit: 'arrived' }[o.status];
      $('#info').innerHTML = `
        <div class="row" style="justify-content:space-between">${badge(o.status)}${o.discount ? `<span class="chip">${t('price_discount')}</span>` : ''}</div>
        <h3 style="margin-top:12px">${routeText(o)}</h3>
        <div class="chips"><span class="chip">${o.km} ${t('km')}</span><span class="chip">${t(o.size)} · ${o.weight} ${t('kg')}</span>${o.fragile ? `<span class="chip">${t('fragile')}</span>` : ''}</div>
        ${ringHTML()}
        ${reviewHTML()}
        ${o.status === 'heading_to_pickup' && mine && o.pickupOtp ? `<div class="notice warn" style="margin:12px 0"><b>${t('pickup_otp')}</b><div class="otp-box">${o.pickupOtp.split('').map((d) => `<span>${d}</span>`).join('')}</div><span class="small">${t('pickup_otp_note')}</span></div>` : ''}
        <dl class="kv"><dt>${t('price')}</dt><dd class="mono">${o.price} ${t('egp')}${o.fee ? ` (+${o.fee} ${t('egp')})` : ''}</dd><dt>${t('receiver')}</dt><dd><span dir="ltr">${esc(o.receiverEmail)}</span>${mailNote(o)}</dd><dt>${t('created')}</dt><dd>${fmt(o.createdAt)}</dd></dl>
        <div class="row">
          ${o.status === 'created' && mine ? `<button class="btn" id="payNow">${t('pay_now')}</button>` : ''}
          ${mine ? `<button class="btn ghost small" id="chg" ${change.ok ? '' : 'disabled'} title="${change.ok ? '' : t(change.reason)}">${t('change_dest')}</button>
          <button class="btn danger small" id="cnl" ${cancel.ok ? '' : 'disabled'} title="${cancel.ok ? '' : t(cancel.reason)}">${t('cancel_order')}</button>` : ''}
        </div>
        ${mine && (!change.ok || !cancel.ok) && !['delivered', 'cancelled', 'rejected', 'returned'].includes(o.status) ? `<p class="small muted" style="margin-top:8px">${!cancel.ok ? t(cancel.reason) : t(change.reason)}</p>` : ''}
        <div class="section-title" style="margin-top:22px">${t('timeline')}</div>${timelineHTML(o)}
        <p class="small muted">${t('eta_note')}</p>
        <div class="row small muted" style="margin-top:8px"><span>${t('track_link', { id: o.id })}</span><button class="btn ghost small" id="copy">${t('copy_link')}</button></div>
        ${mine || u.role === 'admin' ? `<div class="demo-panel"><h4>${t('demo_title')}</h4><p class="small muted">${t('demo_hint')}</p>
          <button class="btn small" id="adv" ${nextStep ? '' : 'disabled'}>${nextStep ? t('demo_next') : t('demo_none')}</button></div>` : ''}`;
      const q = (s) => $(s);
      if (q('#payNow')) q('#payNow').onclick = async () => {
        try { o = W.norm(await W.api(`/orders/${o.id}/pay`, { method: 'POST' })); W.toast(t('order_created', { id: o.id })); drawOrderOnMap(ctl, o); renderInfo(); }
        catch (e) { W.toast(e.msg, true); reload().catch(() => {}); }
      };
      if (q('#cnl')) q('#cnl').onclick = openCancel;
      if (q('#chg')) q('#chg').onclick = openChange;
      if (q('#copy')) q('#copy').onclick = () => { const url = location.origin + location.pathname + '#/track?id=' + o.id; (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject()).catch(() => {}); W.toast(t('copied')); };
      if (q('#adv')) q('#adv').onclick = advance;
    }

    // The server has the last word: it asks the same question again inside a locked transaction.
    async function openCancel() {
      let r;
      try { r = await W.api(`/orders/${o.id}/cancel-preview`); } catch (e) { return W.toast(e.msg, true); }
      if (!r.ok) { W.toast(W.apiMsg(r), true); return reload().catch(() => {}); }
      const m = W.modal(`<h3>${t('cancel_order')} #${o.id}</h3><p>${r.fee_egp ? t('cancel_fee', { id: o.id, fee: r.fee_egp }) : t('cancel_free', { id: o.id })}</p>
        <div class="row" style="justify-content:flex-end"><button class="btn ghost" id="no">${t('confirm_no')}</button><button class="btn danger" id="yes">${t('confirm_yes')}</button></div>`);
      m.el.querySelector('#no').onclick = m.close;
      m.el.querySelector('#yes').onclick = async () => {
        m.close();
        try {
          const res = await W.api(`/orders/${o.id}/cancel`, { method: 'POST', body: { agreed_fee: r.fee_egp } });
          if (!res.ok) { W.toast(W.apiMsg(res), true); await reload(); return res.reason === 'terms_changed' ? openCancel() : undefined; }
          W.toast(r.fee_egp ? t('cancel_done_fee', { id: o.id, fee: r.fee_egp }) : t('cancel_done', { id: o.id })); await reload();
        } catch (e) { W.toast(e.msg, true); }
      };
    }

    function openChange() {
      const choices = W.placeIds.filter((p) => p !== o.pickup && p !== o.dest);
      const m = W.modal(`<h3>${t('change_dest')} #${o.id}</h3>
        <div class="field"><label>${t('change_pick')}</label><select class="input" id="sel"><option value="">${t('choose')}</option>${choices.map((p) => `<option value="${p}">${esc(W.placeName(p))}</option>`).join('')}</select></div>
        <div id="sum" class="notice hidden"></div>
        <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn ghost" id="no">${t('confirm_no')}</button><button class="btn" id="yes" disabled>${t('confirm_yes')}</button></div>`);
      let target = '', agreed = 0;
      m.el.querySelector('#sel').onchange = async (e) => {
        target = e.target.value; const sum = m.el.querySelector('#sum'), yes = m.el.querySelector('#yes');
        yes.disabled = true;
        if (!target) { sum.classList.add('hidden'); return; }
        sum.classList.remove('hidden'); sum.textContent = t('loading');
        try {
          const r = await W.api(`/orders/${o.id}/change-preview?destination=${target}`);
          if (target !== e.target.value) return;
          if (!r.ok) { sum.textContent = W.apiMsg(r); return; }
          agreed = r.new_price_egp;
          sum.textContent = t('change_summary', { km: r.distance_km, old: r.old_price_egp, new: r.new_price_egp });
          yes.disabled = false;
          const g = W.routeBetween('GARAGE', o.pickup), rt = W.routeBetween(o.pickup, target);
          ctl.select(o.pickup, target); ctl.setRoutes([{ pts: g.pts, pre: true }, { pts: rt.pts }], true);
        } catch (err) { sum.textContent = err.msg; }
      };
      const restore = () => drawOrderOnMap(ctl, o);
      m.el.querySelector('#no').onclick = () => { m.close(); restore(); };
      m.el.querySelector('#yes').onclick = async () => {
        m.close();
        try {
          const res = await W.api(`/orders/${o.id}/change`, { method: 'POST', body: { destination: target, agreed_price: agreed } });
          if (!res.ok) { W.toast(W.apiMsg(res), true); return reload().catch(() => restore()); }
          W.toast(t('change_done', { id: o.id, place: W.placeName(target), price: agreed })); await reload();
        } catch (err) { W.toast(err.msg, true); restore(); }
      };
    }

    async function advance() {
      if (busy) return; busy = true; $('#adv').disabled = true;
      const g = W.routeBetween('GARAGE', o.pickup), r = W.routeBetween(o.pickup, o.dest);
      const move = {
        confirmed: () => ctl.animateCar(g.pts, 0, 0.6, 2200),
        heading_to_pickup: async () => { await ctl.animateCar(g.pts, 0.6, 1, 1400); ctl.setCar(r.pts, 0); },
        picked_up: () => ctl.animateCar(r.pts, 0, 0.6, 2400),
        in_transit: () => ctl.animateCar(r.pts, 0.6, 1, 2200),
      }[o.status];
      try {
        if (move) await move();
        o = W.norm(await W.api(`/orders/${o.id}/advance`, { method: 'POST' }));
        if (o.status === 'arrived') W.toast(t('car_here'));
      } catch (e) { W.toast(e.msg, true); }
      busy = false; if (my === cur) { drawOrderOnMap(ctl, o); renderInfo(); }
    }

    renderInfo();
    let tick = 0, polling = false;
    const timer = setInterval(async () => {
      tick++;
      const rt = $('#revTime');
      if (rt) { const left = W.reviewLeft(o); rt.textContent = mmss(left); $('#revBar').style.width = (left / W.REVIEW_MS) * 100 + '%'; }
      const fg = $('#ringFg');
      if (fg) {
        const left = W.windowLeft(o), frac = left / 900000;
        fg.setAttribute('stroke-dashoffset', C * (1 - frac)); fg.setAttribute('class', 'fg ' + (frac < 0.15 ? 'late' : frac < 0.4 ? 'warn' : ''));
        $('#ringTime').textContent = Math.floor(left / 60000) + ':' + String(Math.floor((left % 60000) / 1000)).padStart(2, '0');
        if (left === 0 && !busy) renderInfo();
      }
      // every 3 seconds (or at once when a countdown ends) ask the server whether anything changed: a chat cancel, an admin decision...
      const due = tick % 3 === 0 || (o.status === 'photo_review' && W.reviewLeft(o) === 0);
      if (!due || busy || polling || document.querySelector('.overlay')) return;
      polling = true;
      try {
        const fresh = W.norm(await W.api('/orders/' + o.id));
        if (my === cur && !busy && sigOf(fresh) !== sigOf(o)) { o = fresh; drawOrderOnMap(ctl, o); renderInfo(); }
      } catch (e) { /* try again */ }
      polling = false;
    }, 1000);
    onLeave(() => clearInterval(timer));
  }

  // Under the receiver's email on the order page: has the OTP email gone out yet?
  const mailNote = (o) => o.receiverNotified ? `<br><span class="small muted">${t('mail_sent')}</span>`
    : ['confirmed', 'heading_to_pickup', 'picked_up', 'in_transit', 'arrived'].includes(o.status) ? `<br><span class="small muted">${t('mail_later')}</span>` : '';

  /* ---------------------------------------------------------------- receiver tracking (no account: order number + receiver email) */
  const digits = (s) => String(s).replace(/\D/g, '');
  function otpPopup(o) {
    W.beep();
    const m = W.modal(`<div class="otp-modal"><div class="bell">${icons.bell}</div><h2>${t('otp_title')}</h2><p class="muted">${t('otp_sub')}</p>
      <div class="otp-box">${o.deliveryOtp.split('').map((d) => `<span>${d}</span>`).join('')}</div><button class="btn" id="ok">${t('ok')}</button></div>`);
    m.el.querySelector('#ok').onclick = m.close;
  }
  function boxSVG(open) {
    return `<svg class="box-open ${open ? 'open' : ''}" viewBox="0 0 60 50"><rect x="8" y="28" width="44" height="18" rx="2" fill="var(--accent)"/><g class="lid"><rect x="6" y="22" width="48" height="8" rx="2" fill="var(--sand)"/></g>${open ? '<path d="M30 24 l-4 -8 h8z" fill="var(--ok)"/>' : ''}</svg>`;
  }
  function pageTrack(q) {
    const my = cur;
    app(`<div class="grid-2"><div><h1>${t('track_title')}</h1><p class="muted">${t('track_sub')}</p>
      <form class="card" id="tf" novalidate><div class="field"><label>${t('order_id')}</label><input class="input" id="tid" inputmode="numeric" dir="ltr" value="${esc(q.get('id') || '')}"></div>
      <div class="field"><label>${t('email')}</label><input class="input" id="tph" type="email" dir="ltr" value="${esc(q.get('email') || '')}" placeholder="name@example.com"></div>
      <button class="btn">${t('find')}</button><p class="small muted" style="margin:12px 0 0">${t('track_demo_hint')}</p></form><div id="result" style="margin-top:18px"></div></div>
      <div><div id="map"></div></div></div>`);
    const ctl = W.createMap($('#map'));
    let current = null, shownOtp = null, asked = { id: '', email: '' };
    const toOrder = (a) => ({ id: a.id, status: a.status, pickup: a.pickup.id, dest: a.destination.id, deliveryOtp: a.delivery_otp,
      history: a.history.map((h) => ({ status: h.status, at: Date.parse(h.at) })) });
    const notFound = (e) => {
      current = null; $('#result').innerHTML = `<div class="notice bad">${!e || e.reason === 'not_found' ? t('not_found') : esc(e.msg)}</div>`;
      ctl.setRoutes([]); ctl.hideCar(); ctl.select('', '');
    };

    function show(o) {
      current = o;
      const arrived = o.status === 'arrived';
      $('#result').innerHTML = `<div class="card">
        <div class="row" style="justify-content:space-between">${badge(o.status)}<span class="chip">${t('to')} ${esc(W.placeName(o.dest))}</span></div>
        ${timelineHTML(o)}<p class="small muted">${t('eta_note')}</p>
        ${arrived ? `<button class="btn ghost small" id="showCode">${t('show_code')}</button>
          <div class="section-title" style="margin-top:20px">${t('keypad_title')}</div><p class="small muted">${t('keypad_sub')}</p>
          <div class="keypad-screen" id="screen">&nbsp;</div>
          <div class="keypad">${[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `<button data-n="${n}">${n}</button>`).join('')}<button data-n="clear">${t('clear')}</button><button data-n="0">0</button><button data-n="ok">OK</button></div>
          <div class="err" id="kerr" style="text-align:center"></div>` : ''}
        ${o.status === 'delivered' ? `<div style="text-align:center">${boxSVG(true)}<h3>${t('delivered_title')}</h3><p class="muted">${t('delivered_sub')}</p></div>` : ''}</div>`;
      const c = carPlace(o); drawOrderOnMap(ctl, o);
      if (!c) ctl.hideCar();
      if (arrived) {
        if (shownOtp !== o.id + ':' + o.status) { shownOtp = o.id + ':' + o.status; otpPopup(o); }
        $('#showCode').onclick = () => otpPopup(o);
        let code = '';
        $$('.keypad button').forEach((b) => (b.onclick = async () => {
          const n = b.dataset.n;
          if (n === 'clear') code = ''; else if (n === 'ok') {
            const sent = code; code = '';
            try {
              await W.api('/track/verify', { method: 'POST', body: { id: String(o.id), email: asked.email, code: sent } });
              await lookup(true);
              W.modal(`<div class="otp-modal">${boxSVG(false)}<h2>${t('delivered_title')}</h2><p class="muted">${t('delivered_sub')}</p><button class="btn" id="ok">${t('ok')}</button></div>`).el.querySelector('#ok').onclick = function () { this.closest('.overlay').remove(); };
              setTimeout(() => { const bx = document.querySelector('.overlay .box-open'); if (bx) bx.classList.add('open'); }, 150);
              return;
            } catch (e) { const k = $('#kerr'); if (k) k.textContent = e.msg; }
          } else if (code.length < 4) code += n;
          const sc = $('#screen'); if (sc) sc.textContent = code.padEnd(4, '·').split('').join(' ') || ' ';
        }));
      }
    }
    async function lookup(again) {
      const id = again ? asked.id : $('#tid').value.trim(), em = again ? asked.email : $('#tph').value.trim();
      if (!/^\d+$/.test(id) || !em) return notFound();
      asked = { id, email: em };
      try {
        const a = await W.api(`/track?id=${encodeURIComponent(id)}&email=${encodeURIComponent(em)}`);
        if (my === cur) show(toOrder(a));
      } catch (e) { if (my === cur) notFound(e); }
    }
    $('#tf').onsubmit = (e) => { e.preventDefault(); shownOtp = null; lookup(false); };
    if (q.get('id') && q.get('email')) lookup(false);
    let busy = false;
    const timer = setInterval(async () => {
      if (!current || busy) return;
      busy = true;
      try {
        const a = await W.api(`/track?id=${encodeURIComponent(asked.id)}&email=${encodeURIComponent(asked.email)}`);
        if (my === cur && current && a.status !== current.status) show(toOrder(a));
      } catch (e) { /* try again */ }
      busy = false;
    }, 2000);
    onLeave(() => clearInterval(timer));
  }

  /* ---------------------------------------------------------------- admin (photo review + all orders) */
  async function pageAdmin() {
    cleanups.forEach((f) => f()); cleanups = [];
    const my = cur, u = W.user();
    if (!u) return go('#/login');
    if (u.role !== 'admin') return app(`<div class="card empty">${t('admin_only')}</div>`);
    const load = async () => {
      const [rv, all] = await Promise.all([W.api('/admin/reviews'), W.api('/orders?all=true')]);
      return { review: rv.reviews.map(W.norm), orders: all.orders.map(W.norm) };
    };
    const sig = (d) => d.review.map((o) => o.id).join() + '|' + d.orders.map((o) => o.id + o.status).join();
    let data;
    try { data = await load(); } catch (e) { if (my !== cur) return; return app(`<div class="card empty">${esc(e.msg)}</div>`); }
    if (my !== cur) return;
    const { review, orders } = data, shown = sig(data);
    app(`<h1>${t('admin_title')}</h1>
      <div class="card"><h3>${t('admin_review')}</h3><p class="small muted">${t('photo_deleted_note')}</p>
        ${review.length ? `<div class="order-list">${review.map((o) => `<div class="review-card">
          <img class="thumb" src="${o.photo || ''}" data-zoom="${o.id}" alt="${t('photo_zoom')} #${o.id}" title="${t('photo_zoom')}">
          <div><div class="route-line"><b>#${o.id}</b> · ${routeText(o)}</div>
            <div class="small muted">${t('sender')}: ${esc(o.senderName || '')} · ${t(o.size)} · ${t('attempts')}: ${o.photoAttempts || 3}</div>
            <div class="chips" style="margin-top:6px"><span class="chip">${esc(o.photoLabel || '')}</span></div></div>
          <div class="rv-side"><div class="small muted">${t('time_left')}</div><div class="countdown mono" data-left="${o.id}">${mmss(W.reviewLeft(o))}</div>
            <div class="row" style="margin-top:8px"><button class="btn small" data-a="ok" data-id="${o.id}">${t('approve')}</button><button class="btn danger small" data-a="no" data-id="${o.id}">${t('reject')}</button></div></div></div>`).join('')}</div>`
        : `<p class="muted">${t('admin_none')}</p>`}</div>
      <div class="card" style="margin-top:20px"><h3>${t('admin_all')}</h3><div style="overflow:auto"><table class="tbl"><thead><tr><th>#</th><th>${t('sender')}</th><th>${t('via')}</th><th>${t('status')}</th><th>${t('price')}</th></tr></thead>
        <tbody>${orders.map((o) => `<tr><td class="mono"><a href="#/orders/${o.id}">${o.id}</a></td><td>${esc(o.senderName || '')}</td><td>${routeText(o)}</td><td>${badge(o.status)}</td><td class="mono">${o.price} ${t('egp')}</td></tr>`).join('')}</tbody></table></div></div>`);

    $$('[data-zoom]').forEach((img) => (img.onclick = () => {
      const o = review.find((x) => String(x.id) === img.dataset.zoom); if (!o) return;
      W.modal(`<h3>${t('photo_zoom')} · #${o.id}</h3><img class="zoom-img" src="${o.photo}" alt=""><p class="small muted">${esc(o.photoLabel || '')}</p>`);
    }));
    $$('[data-a]').forEach((b) => (b.onclick = async () => {
      const id = b.dataset.id;
      if (b.dataset.a === 'ok') {
        try { await W.api(`/admin/reviews/${id}/approve`, { method: 'POST' }); W.toast(t('approved_note')); } catch (e) { W.toast(e.msg, true); }
        return pageAdmin();
      }
      const m = W.modal(`<h3>${t('reject')} #${id}</h3>
        <div class="field"><label>${t('reject_reason')}</label><select class="input" id="why">${['prohibited', 'person', 'oversized', 'other'].map((r) => `<option value="${r}">${t('rr_' + r)}</option>`).join('')}</select></div>
        <div class="field"><label>${t('reject_note')}</label><input class="input" id="note" maxlength="140"></div>
        <div class="row" style="justify-content:flex-end"><button class="btn ghost" id="no">${t('confirm_no')}</button><button class="btn danger" id="yes">${t('reject_confirm')}</button></div>`);
      m.el.querySelector('#no').onclick = m.close;
      m.el.querySelector('#yes').onclick = async () => {
        const body = { reason: m.el.querySelector('#why').value, note: m.el.querySelector('#note').value.trim() };
        m.close();
        try { await W.api(`/admin/reviews/${id}/reject`, { method: 'POST', body }); W.toast(t('rejected_note')); } catch (e) { W.toast(e.msg, true); }
        pageAdmin();
      };
    }));

    let tick = 0, polling = false;
    const timer = setInterval(async () => {
      tick++;
      let expired = false;
      $$('[data-left]').forEach((el) => {
        const o = review.find((x) => String(x.id) === el.dataset.left); if (!o) return;
        const left = W.reviewLeft(o); el.textContent = mmss(left); el.classList.toggle('low', left < 120000);
        if (left === 0) expired = true;
      });
      // every 3 seconds (or when a timer ends) look at the database: a new request may have arrived, or someone else decided
      if ((tick % 3 !== 0 && !expired) || polling || document.querySelector('.overlay')) return;
      polling = true;
      try { const now = await load(); if (my === cur && sig(now) !== shown) { polling = false; return pageAdmin(); } } catch (e) { /* try again */ }
      polling = false;
    }, 1000);
    onLeave(() => clearInterval(timer));
  }

  /* ---------------------------------------------------------------- products: sellers add, buyers only view */
  async function pageProducts(tab) {
    const my = cur, sell = tab === 'sell';
    const head = `<h1>${t('prod_title')}</h1><div class="row prod-tabs">
      <a class="btn small ${sell ? 'ghost' : ''}" href="#/products">${t('prod_browse')}</a>
      <a class="btn small ${sell ? '' : 'ghost'}" href="#/products/sell">${t('prod_sell')}</a></div>`;
    if (!sell) {
      app(head + '<div class="products" id="list"></div>');
      try {
        const { products } = await W.api('/products');
        if (my !== cur) return;
        $('#list').innerHTML = products.length ? products.map(W.productCard).join('') : `<p class="muted">${t('prod_none')}</p>`;
      } catch (e) { if (my === cur) $('#list').innerHTML = `<p class="err">${esc(e.msg)}</p>`; }
      return;
    }
    if (!W.user()) return app(head + `<div class="card"><p>${t('prod_login')}</p><a class="btn" href="#/login">${t('login')}</a></div>`);
    app(head + `<form class="card prod-form" id="prodForm" novalidate>
      <div class="field"><label for="pType">${t('prod_type')}</label><input class="input" id="pType" maxlength="60" placeholder="${t('prod_type_ph')}"></div>
      <div class="field"><label for="pName">${t('prod_name')}</label><input class="input" id="pName" maxlength="100" placeholder="${t('prod_name_ph')}"></div>
      <div class="field"><label for="pImage">${t('prod_image')}</label><input class="input" id="pImage" type="file" accept="image/png,image/jpeg,image/webp"><img id="pPreview" class="prod-preview hidden" alt=""></div>
      <div class="field"><label for="pDesc">${t('prod_desc')}</label><textarea class="input" id="pDesc" rows="4" maxlength="1000" placeholder="${t('prod_desc_ph')}"></textarea></div>
      <div class="field"><label for="pPrice">${t('prod_price')}</label><input class="input" id="pPrice" type="number" min="1" step="any" inputmode="decimal"></div>
      <p class="err" id="pErr" aria-live="polite"></p><button class="btn" id="pSend">${t('prod_add')}</button></form>`);
    let image = '';
    $('#pImage').onchange = (e) => {
      const f = e.target.files[0];
      image = ''; $('#pPreview').classList.add('hidden');
      if (!f) return;
      const rd = new FileReader();
      rd.onload = async () => { image = await W.shrink(rd.result); if (my !== cur) return; $('#pPreview').src = image; $('#pPreview').classList.remove('hidden'); };
      rd.readAsDataURL(f);
    };
    $('#prodForm').onsubmit = async (e) => {
      e.preventDefault();
      const body = { type: $('#pType').value.trim(), name: $('#pName').value.trim(), description: $('#pDesc').value.trim(), price: Number($('#pPrice').value), image };
      if (!body.type || !body.name || !body.description || !(body.price > 0) || !image) { $('#pErr').textContent = t('prod_missing'); return; }
      $('#pErr').textContent = ''; $('#pSend').disabled = true;
      try { await W.api('/products', { method: 'POST', body }); W.toast(t('prod_added')); if (my === cur) go('#/products'); }
      catch (err) { if (my === cur) { $('#pErr').textContent = err.msg; $('#pSend').disabled = false; } }
    };
  }

  /* ---------------------------------------------------------------- router */
  let booted = false;
  async function boot() {
    W.load(); W.applyLang(); W.applyTheme();
    try { W.me = await W.api('/me'); } catch (e) { W.me = null; }      // 401 = nobody is logged in
    booted = true;
  }
  async function route() {
    cleanups.forEach((f) => f()); cleanups = [];
    const my = ++cur;
    if (!booted) await boot();
    if (my !== cur) return;
    const [path, qs] = location.hash.replace(/^#\/?/, '').split('?');
    const parts = path.split('/').filter(Boolean), q = new URLSearchParams(qs || '');
    const page = parts[0] || '';
    renderNav(page === 'login' || page === 'signup' ? '' : page);
    if (page === 'new') pageNew();
    else if (page === 'orders') (parts[1] ? pageOrder(parts[1]) : pageOrders());
    else if (page === 'track') pageTrack(q);
    else if (page === 'admin') pageAdmin();
    else if (page === 'products') pageProducts(parts[1]);
    else if (page === 'login') pageLogin();
    else if (page === 'signup') pageSignup();
    else pageHome();
    window.scrollTo(0, 0);
  }

  // The chat bubble calls this after every answer, because the assistant may have cancelled or changed an order.
  // The session ended (expired, or logged out in another tab): go back to the login page.
  W.onLoggedOut = () => { W.toast(t('session_over'), true); go('#/login'); };
  W.afterChat = () => { if (/^#\/(orders|admin)/.test(location.hash)) route(); };
  window.addEventListener('hashchange', route);
  route();
})();
