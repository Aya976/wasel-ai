/* chat.js : the Wasel AI chat bubble. It talks to POST /chat (the same chatbot as the terminal one).
   The chatbot reads and changes the SAME database as this website, so after every answer the page looks again. */
(function () {
  'use strict';
  const { $, esc, t } = W;
  const SID_KEY = 'wasel.chat.session';
  const sid = () => {
    let v = sessionStorage.getItem(SID_KEY);
    if (!v) { v = Math.random().toString(36).slice(2, 10); sessionStorage.setItem(SID_KEY, v); }
    return v;
  };

  let box = null, open = false, busy = false, owner = null, full = false, photo = '', draft = '';     // owner = the user the visible conversation belongs to
  let log = [];                                                  // [{who:'me'|'bot'|'note', text, image?, products?}]

  function build() {
    box = document.createElement('div');
    box.id = 'chat';
    document.body.appendChild(box);
  }

  function render() {
    if (!box) build();
    const lang = W.lang();
    box.dir = lang === 'ar' ? 'rtl' : 'ltr';
    if ($('#chatInput')) draft = $('#chatInput').value;                 // keep what is being typed
    const bubble = (m) => {
      const found = m.products || [];
      const text = found.length ? m.text.split('\n')[0] : m.text;        // the cards show the details
      const pic = m.image ? (typeof m.image === 'string' ? `<img class="msg-photo" src="${esc(m.image)}" alt="${t('chat_photo')}">` : `<span>📷 ${t('chat_photo')}</span> `) : '';
      return `<div class="msg ${m.who}">${pic}${esc(text)}</div>${found.map(W.productCard).join('')}`;
    };
    const bubbles = log.map(bubble).join('')
      + (busy ? `<div class="msg bot typing"><i></i><i></i><i></i><span class="sr">${t('chat_thinking')}</span></div>` : '');
    box.innerHTML = `
      <button class="chat-fab ${open ? 'hidden' : ''}" id="chatFab" aria-label="${t('chat_open')}" title="${t('chat_open')}">
        <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 11h7M8.5 14h4"/></svg>
      </button>
      <section class="chat-panel ${open ? '' : 'hidden'} ${full ? 'full' : ''}" role="dialog" aria-label="${t('chat_title')}">
        <header><div><b>${t('chat_title')}</b><small>${t('chat_sub')}</small></div>${W.user() && log.some((m) => m.who === 'me') ? `<button class="btn ghost small" id="chatNew" ${busy ? 'disabled' : ''}>${t('chat_new')}</button>` : ''}<button class="icon-btn" id="chatFull" aria-label="${t(full ? 'chat_shrink' : 'chat_expand')}" title="${t(full ? 'chat_shrink' : 'chat_expand')}">${full ? '🗗' : '⛶'}</button><button class="icon-btn" id="chatClose" aria-label="${t('chat_close')}">✕</button></header>
        <div class="chat-log" id="chatLog">${bubbles}</div>
        ${log.some((m) => m.who === 'me') ? '' : `<div class="chat-chips">${['chat_q1', 'chat_q2', 'chat_q3'].map((k) => `<button data-q="${k}">${t(k)}</button>`).join('')}</div>`}
        ${photo ? `<div class="chat-attach"><img src="${esc(photo)}" alt="${t('chat_photo')}"><button type="button" class="icon-btn" id="chatUnattach" aria-label="${t('chat_remove')}">✕</button></div>` : ''}
        <form id="chatForm" autocomplete="off"><input type="file" id="chatFile" accept="image/png,image/jpeg,image/webp" hidden><button type="button" class="icon-btn" id="chatPick" aria-label="${t('chat_attach')}" title="${t('chat_attach')}" ${busy ? 'disabled' : ''}>📷</button><input id="chatInput" class="input" maxlength="2000" placeholder="${t('chat_placeholder')}" ${busy ? 'disabled' : ''}><button class="btn small" ${busy ? 'disabled' : ''}>${t('chat_send')}</button></form>
      </section>`;
    $('#chatInput').value = draft;
    const lg = $('#chatLog'); if (lg) lg.scrollTop = lg.scrollHeight;
    if (lg) lg.querySelectorAll('img').forEach((i) => (i.onload = () => { lg.scrollTop = lg.scrollHeight; }));
    $('#chatFull').onclick = () => { full = !full; render(); };
    $('#chatPick').onclick = () => $('#chatFile').click();
    $('#chatFile').onchange = (e) => {
      const f = e.target.files[0];
      if (!f) return;
      const rd = new FileReader();
      rd.onload = async () => { photo = await W.shrink(rd.result); render(); };
      rd.readAsDataURL(f);
    };
    if ($('#chatUnattach')) $('#chatUnattach').onclick = () => { photo = ''; render(); };
    $('#chatFab').onclick = () => { open = true; render(); const i = $('#chatInput'); if (i) i.focus(); };
    $('#chatClose').onclick = () => { open = false; render(); };
    if ($('#chatNew')) $('#chatNew').onclick = async () => {      // start a new saved conversation
      try { await fetch(W.API + '/chat/history', { method: 'DELETE', credentials: 'same-origin' }); } catch (e) { return; }
      log = [{ who: 'bot', text: t('chat_welcome') }]; render();
    };
    $('#chatForm').onsubmit = (e) => { e.preventDefault(); const v = $('#chatInput').value.trim(); if (v || photo) send(v); };
    box.querySelectorAll('[data-q]').forEach((b) => (b.onclick = () => send(t(b.dataset.q))));
  }

  async function send(text) {
    if (busy) return;
    const image = photo;
    log.push({ who: 'me', text, image }); busy = true; photo = ''; draft = '';
    if ($('#chatInput')) $('#chatInput').value = '';
    render();
    const me = W.user();
    try {
      const headers = { 'Content-Type': 'application/json' };
      const res = await fetch(W.API + '/chat', { method: 'POST', headers, credentials: 'same-origin', body: JSON.stringify({ message: text, image: image || null, lang: W.lang(), session_id: sid() }) });
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      log.push({ who: 'bot', text: data.reply, products: data.products });
    } catch (e) {
      log.push({ who: 'note', text: t('chat_error') });
    }
    busy = false; render();
    if (W.afterChat) W.afterChat();       // the assistant may have cancelled or changed an order
  }

  async function loadHistory(id) {
    try {
      const res = await fetch(W.API + '/chat/history', { credentials: 'same-origin' });
      if (!res.ok || owner !== id) return;
      const saved = await res.json();
      if (saved.length && !busy) { log = saved.map((m) => ({ who: m.role === 'user' ? 'me' : 'bot', text: m.text, image: m.image, products: m.products })); render(); }
    } catch (e) { /* no history: the welcome message stays */ }
  }

  // Called by the navigation after every page change (and when the language or the user changes).
  W.chatRefresh = () => {
    const me = W.user(), id = me ? me.id : 0;
    if (owner !== id) {                    // another person logged in: their own conversation, so nobody sees someone else's
      owner = id; log = []; photo = ''; draft = ''; if ($('#chatInput')) $('#chatInput').value = ''; sessionStorage.removeItem(SID_KEY);
      log.push({ who: 'bot', text: t('chat_welcome') });
      if (!me) log.push({ who: 'note', text: t('chat_guest') });
      else loadHistory(id);                // a logged-in user's conversation is saved on the server
    }
    render();
    const i = $('#chatInput'); if (open && i && !busy) i.focus();
  };
})();
