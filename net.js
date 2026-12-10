/* =====================================================================
   net.js — makes online play survive real phones and real networks.
   Load it right after peerjs.min.js on every game page.

   What it fixes:
   1. Switching apps (e.g. to WhatsApp to share the code) used to drop the
      link to the connection service, and the games treated that as fatal —
      the room vanished and friends got "No game found". Now the page quietly
      reconnects with the SAME code when it comes back, and those dropped-link
      errors no longer close the room or end a game.
   2. Adds extra relay (TURN) servers, so phones on different networks —
      different mobile carriers, office Wi-Fi — can still reach each other.
   3. GameNet.join(): keeps looking for the room for ~30 seconds instead of
      giving up at the first miss, and says what actually went wrong.
   4. Games survive a dropped phone-to-phone link. A locked screen, a switch
      to another app or a network blip closes the WebRTC data channel, and
      every game used to treat that as "game over" and send both players back
      to the lobby. Now each player's link is a GameNet Link: it looks like a
      PeerJS DataConnection to the game, but when the channel drops the guest
      dials the host again, the host lets the same player back in, and any
      moves sent while the link was down are replayed in order. The game only
      sees 'close' when the other player really left (or stayed gone for
      several minutes). A small banner says what is happening meanwhile.
   ===================================================================== */
(function () {
  'use strict';
  if (typeof window.Peer !== 'function') return;
  const Base = window.Peer;

  /* ---------- ICE servers (STUN finds your address, TURN relays when direct fails) ---------- */
  const ICE = [
    { urls: ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478'] },
    { urls: ['turn:eu-0.turn.peerjs.com:3478', 'turn:us-0.turn.peerjs.com:3478'], username: 'peerjs', credential: 'peerjsp' }
  ];
  // Open Relay (metered.ca) free TURN with "static auth": short-lived credentials made from a public shared secret.
  const RELAY_HOST = 'staticauth.openrelay.metered.ca', RELAY_SECRET = 'openrelayprojectsecret';
  const relayReady = (async () => {
    try {
      if (!(window.crypto && crypto.subtle)) return;
      const user = (Math.floor(Date.now() / 1000) + 12 * 3600) + ':gameroom';
      const enc = new TextEncoder();
      const key = await crypto.subtle.importKey('raw', enc.encode(RELAY_SECRET), { name: 'HMAC', hash: 'SHA-1' }, false, ['sign']);
      const sig = new Uint8Array(await crypto.subtle.sign('HMAC', key, enc.encode(user)));
      let bin = ''; sig.forEach(b => bin += String.fromCharCode(b));
      ICE.push({
        urls: ['turn:' + RELAY_HOST + ':80', 'turn:' + RELAY_HOST + ':80?transport=tcp', 'turn:' + RELAY_HOST + ':443', 'turns:' + RELAY_HOST + ':443?transport=tcp'],
        username: user, credential: btoa(bin)
      });
    } catch (e) { /* relay is a bonus; the defaults still work */ }
  })();

  /* ---------- a Peer that reconnects instead of dying ---------- */
  const live = new Set();
  const QUIET = new Set(['network', 'server-error', 'socket-error', 'socket-closed', 'disconnected']);

  class GameRoomPeer extends Base {
    constructor(id, opts) {
      if (id && typeof id === 'object') { opts = id; id = undefined; }
      opts = Object.assign({ debug: 1 }, opts || {});
      opts.config = Object.assign({ iceServers: ICE.slice() }, opts.config || {});
      super(id, opts);
      this._wasOpen = false;
      this._lastRc = 0;
      this._rcTimer = null;
      live.add(this);
      this.on('open', () => { this._wasOpen = true; });
      this.on('disconnected', () => this._soon(1500));
      this.on('close', () => live.delete(this));
    }
    destroy() {
      // A Link that is closing on purpose sends a short "leaving" note first; give it a moment to get out.
      const wait = (this._linger || 0) - Date.now();
      if (wait > 0 && !this._gnDying) { this._gnDying = true; setTimeout(() => super.destroy(), wait); return; }
      super.destroy();
    }
    _soon(ms) {
      clearTimeout(this._rcTimer);
      this._rcTimer = setTimeout(() => this.reconnect(), ms);
    }
    reconnect() {
      if (this.destroyed || !this.disconnected) return;
      const now = Date.now();
      if (now - this._lastRc < 3000) { this._soon(3000 - (now - this._lastRc)); return; }
      this._lastRc = now;
      try { super.reconnect(); } catch (e) { /* not ready yet; try again later */ this._soon(4000); }
    }
    emit(ev, err, ...rest) {
      if (ev === 'error' && err && this._wasOpen) {
        // Losing the link to the connection service after we were online is not fatal:
        // games already in progress talk phone-to-phone, and the room code can be re-registered.
        if (QUIET.has(err.type)) { this._soon(2000); return false; }
        // Coming back after a pause can briefly find our own old code still "taken" — wait and retry, keep the code.
        if (err.type === 'unavailable-id') { this._soon(5000); return false; }
      }
      return super.emit(ev, err, ...rest);
    }
  }
  function wake() {
    live.forEach(p => { if (p.destroyed) live.delete(p); else if (p.disconnected) p.reconnect(); });
    links.forEach(l => l._wake());
  }

  /* ---------- Link: a game connection that comes back after a drop ----------
     Looks like a PeerJS DataConnection to the game: on('open'|'data'|'close'|'error'),
     send(m), close(), .open, .peer. Underneath it is a series of real DataConnections.
     Frames on the wire: {__gn:'h', tok, rx} hello, {__gn:'m', s, m} message,
     {__gn:'k', rx} ack, {__gn:'p'}/{__gn:'q'} ping/pong, {__gn:'x'} leaving for good.
     A peer running an old version (plain messages, no hello) is passed straight through.
  ------------------------------------------------------------------------- */
  const PING_MS = 4000, DEAD_MS = 15000, GIVEUP_MS = 3 * 60 * 1000, REDIAL_MS = 2500, ATTEMPT_MS = 9000;
  const links = new Set();
  const rid = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), b => (b % 36).toString(36)).join('');

  class Link {
    constructor(o) {
      this.role = o.role; this._peer = o.peer; this._target = o.target || null;
      this.tok = o.tok || rid();
      this.peer = o.remote || null;           // the other player's peer id
      this.conn = null; this.up = false; this.alive = true; this.started = false; this.legacy = false;
      this.tx = 0; this.rx = 0; this.buf = [];
      this.lastRx = 0; this.downAt = 0; this._connAt = 0;
      this._ev = {}; this._ackT = null; this._redialT = null; this._giveT = null;
      links.add(this);
    }
    get open() { return this.alive && this.started; }
    on(ev, fn) { (this._ev[ev] || (this._ev[ev] = [])).push(fn); return this; }
    off(ev, fn) { const a = this._ev[ev]; if (a) this._ev[ev] = fn ? a.filter(f => f !== fn) : []; return this; }
    _emit(ev, ...args) { (this._ev[ev] || []).slice().forEach(f => { try { f(...args); } catch (e) { console.error(e); } }); }

    use(c) {                                  // adopt a new underlying DataConnection
      const old = this.conn;
      this.conn = c; this._connAt = Date.now(); this.up = false;
      if (!this.peer) this.peer = c.peer;
      if (old && old !== c) { try { old.close(); } catch (e) {} }
      const opened = () => { if (c === this.conn && !this.legacy) this._raw({ __gn: 'h', tok: this.tok, rx: this.rx }); };
      if (c.open) opened(); else c.on('open', opened);
      c.on('data', f => { if (c === this.conn) this._frame(f); });
      c.on('close', () => { if (c === this.conn) this._dropped(); });
      c.on('error', () => {});
    }
    _raw(f) {
      const c = this.conn;
      if (c && c.open) { try { c.send(f); return true; } catch (e) {} }
      return false;
    }
    _frame(f) {
      this.lastRx = Date.now();
      if (!f || typeof f !== 'object' || !f.__gn) {         // other side runs an old version
        if (!this.started) { this.legacy = this.started = this.up = true; this._emit('open'); }
        if (this.legacy) this._emit('data', f);
        return;
      }
      switch (f.__gn) {
        case 'h': {
          this._trim(f.rx);
          this.up = true;
          this.buf.forEach(x => this._raw({ __gn: 'm', s: x.s, m: x.m }));   // replay what they missed
          clearTimeout(this._redialT); this._redialT = null;
          clearTimeout(this._giveT); this._giveT = null;
          const first = !this.started;
          this.started = true;
          const wasDown = !!this.downAt; this.downAt = 0;
          paint(wasDown);
          this._emit(first ? 'open' : 'up');
          break;
        }
        case 'm':
          if (f.s === this.rx + 1) { this.rx++; this._ackSoon(); this._emit('data', f.m); }
          else if (f.s > this.rx + 1) this._kill();          // out of step: reconnect and replay
          break;
        case 'k': this._trim(f.rx); break;
        case 'p': this._raw({ __gn: 'q' }); break;
        case 'x': this._end(); break;
      }
    }
    _trim(rx) { rx = rx | 0; if (this.buf.length && this.buf[0].s <= rx) this.buf = this.buf.filter(x => x.s > rx); }
    _ackSoon() {
      if (this._ackT) return;
      this._ackT = setTimeout(() => { this._ackT = null; if (this.up) this._raw({ __gn: 'k', rx: this.rx }); }, 500);
    }
    send(m) {
      if (!this.alive) return;
      if (this.legacy) { this._raw(m); return; }
      const s = ++this.tx;
      this.buf.push({ s, m });
      if (this.up) this._raw({ __gn: 'm', s, m });
    }
    _dropped() {                              // the underlying channel closed
      if (!this.alive) return;
      if (this.legacy) { this._end(); return; }
      this.conn = null; this.up = false;
      if (!this.started) return;              // still joining: GameNet.join handles retries
      if (!this.downAt) {
        this.downAt = Date.now();
        paint();
        this._emit('down');
        if (this.role === 'host') this._giveT = setTimeout(() => this._end(), GIVEUP_MS);
      }
      if (this.role === 'guest') this._redial(300);
    }
    _kill() {                                 // drop a channel that looks dead, then recover
      const c = this.conn;
      this._dropped();
      if (c) { try { c.close(); } catch (e) {} }
    }
    _redial(ms) {
      if (!this.alive || this.up || this.role !== 'guest') return;
      clearTimeout(this._redialT);
      this._redialT = setTimeout(() => {
        this._redialT = null;
        if (!this.alive || this.up) return;
        if (Date.now() - this.downAt > GIVEUP_MS) { this._end(); return; }
        const p = this._peer;
        if (!p || p.destroyed) { this._end(); return; }
        if (p.disconnected || !p.open) { try { p.reconnect(); } catch (e) {} }
        else if (!this.conn || Date.now() - this._connAt > ATTEMPT_MS) {
          try { this.use(p.connect(this._target, { reliable: true })); } catch (e) {}
        }
        this._redial(REDIAL_MS);
      }, ms);
    }
    _wake() {                                 // page visible again / back online
      if (!this.alive || this.legacy || !this.started) return;
      if (this.up) {
        const pc = this.conn && this.conn.peerConnection;
        const st = pc && (pc.connectionState || pc.iceConnectionState);
        if (st === 'failed' || st === 'closed') { this._kill(); return; }
        this.lastRx = Math.max(this.lastRx, Date.now() - DEAD_MS + 6000);   // give it a few seconds to answer
        this._raw({ __gn: 'p' });
      } else if (this.role === 'guest') this._redial(0);
    }
    _beat(now) {
      if (!this.alive || this.legacy || !this.up) return;
      this._raw({ __gn: 'p' });
      if (!document.hidden && now - this.lastRx > DEAD_MS) this._kill();
    }
    _end() {                                  // gone for good: tell the game
      if (!this.alive) return;
      this._stop();
      const c = this.conn; this.conn = null;
      if (c) { try { c.close(); } catch (e) {} }
      paint();
      this._emit('close');
    }
    close() {                                 // we are leaving on purpose
      if (!this.alive) return;
      this._stop();
      const c = this.conn; this.conn = null;
      if (c && c.open && !this.legacy) {
        try { c.send({ __gn: 'x' }); } catch (e) {}
        if (this._peer) this._peer._linger = Date.now() + 300;
        setTimeout(() => { try { c.close(); } catch (e) {} }, 250);
      } else if (c) { try { c.close(); } catch (e) {} }
      paint();
    }
    _stop() {
      this.alive = false; this.up = false;
      clearTimeout(this._ackT); clearTimeout(this._redialT); clearTimeout(this._giveT);
      links.delete(this);
      if (this._onDead) this._onDead();
    }
  }
  setInterval(() => { const now = Date.now(); links.forEach(l => l._beat(now)); }, PING_MS);

  /* ---------- the "reconnecting…" banner ---------- */
  let bannerEl = null, bannerT = null;
  function paint(recovered) {
    const down = [...links].filter(l => l.alive && l.started && !l.legacy && l.downAt);
    let text = '';
    if (down.length) {
      text = down.some(l => l.role === 'guest') ? 'Connection dropped — reconnecting…'
        : down.length > 1 ? down.length + ' players dropped — waiting for them to come back…'
        : 'Your friend dropped — waiting for them to come back…';
    } else if (recovered) text = 'Reconnected ✓';
    if (!text) { if (bannerEl && !bannerT) bannerEl.style.display = 'none'; return; }
    if (!bannerEl) {
      bannerEl = document.createElement('div');
      bannerEl.setAttribute('role', 'status'); bannerEl.setAttribute('aria-live', 'polite');
      bannerEl.style.cssText = 'position:fixed;top:max(10px,env(safe-area-inset-top));left:50%;transform:translateX(-50%);z-index:2147483000;' +
        'background:#1b1a17;color:#fff;font:600 14px/1.3 system-ui,sans-serif;padding:9px 16px;border-radius:999px;box-shadow:0 4px 18px rgba(0,0,0,.25);' +
        'pointer-events:none;max-width:calc(100vw - 24px);text-align:center';
      document.body.appendChild(bannerEl);
    }
    clearTimeout(bannerT); bannerT = null;
    bannerEl.textContent = text; bannerEl.style.display = 'block';
    if (!down.length) bannerT = setTimeout(() => { bannerT = null; paint(); }, 1800);
  }

  document.addEventListener('visibilitychange', () => { if (!document.hidden) wake(); });
  window.addEventListener('online', wake);
  window.addEventListener('pageshow', wake);
  window.Peer = GameRoomPeer;

  /* ---------- GameNet.join: patient joining with honest messages ----------
     GameNet.join(peer, targetId, {
       code,                 // what the player typed, for messages
       onLink(link),         // called once with a Link (looks like a DataConnection, survives drops) — preferred
       onConn(conn),         // or: called for each raw attempt (handlers only fire for the one that opens)
       onStatus(text),       // progress text for the lobby
       onFail(text)          // give up (show this message)
     }) -> { cancel() }
  ------------------------------------------------------------------------- */
  const GameNet = {
    ready: relayReady,
    join(peer, targetId, cb) {
      const code = cb.code || '';
      const SEARCH_MS = 32000, CONNECT_MS = 28000;
      const t0 = Date.now();
      let done = false, found = false, foundAt = 0, attempt = 0, current = null, poll = null, retryT = null;
      const link = cb.onLink ? new Link({ role: 'guest', peer, target: targetId }) : null;
      if (link) cb.onLink(link);
      const status = t => { if (!done && cb.onStatus) cb.onStatus(t); };
      const finish = (ok, text) => {
        if (done) return; done = true;
        clearInterval(poll); clearTimeout(retryT); peer.off('error', onErr);
        if (!ok && cb.onFail) cb.onFail(text);
      };
      function tryOnce() {
        if (done) return;
        attempt++;
        const c = peer.connect(targetId, { reliable: true });
        current = c;
        c.on('open', () => { if (c === current) finish(true); });
        if (link) link.use(c);
        if (cb.onConn) cb.onConn(c);
      }
      function onErr(err) {
        if (done || !err) return;
        if (err.type === 'peer-unavailable') {
          if (Date.now() - t0 > SEARCH_MS) {
            finish(false, 'No game found with code ' + code + '. Check the code, make sure you\'re both in the same game, and ask your friend to keep the game screen open while you join.');
            return;
          }
          status(attempt < 2 ? 'Looking for game ' + code + '…' : 'Still looking for ' + code + '… ask your friend to open the game screen');
          clearTimeout(retryT);
          retryT = setTimeout(tryOnce, 2500);
        }
      }
      peer.on('error', onErr);
      poll = setInterval(() => {
        if (done) return;
        const pc = current && current.peerConnection;
        if (pc && pc.remoteDescription && !found) { found = true; foundAt = Date.now(); status('Found the game — connecting…'); }
        const ice = pc && (pc.iceConnectionState || pc.connectionState);
        if (found && (ice === 'failed' || Date.now() - foundAt > CONNECT_MS)) {
          finish(false, 'Found your friend\'s game, but your two networks couldn\'t link up. Try again — and if it keeps failing, switch one phone between Wi-Fi and mobile data.');
        } else if (!found && Date.now() - t0 > SEARCH_MS + 4000) {
          finish(false, 'Your friend\'s phone didn\'t answer. Ask them to keep the game screen open (not minimised) while you join, then try again.');
        }
      }, 500);
      status('Looking for game ' + code + '…');
      tryOnce();
      return { cancel() { finish(true); } };
    },

    /* GameNet.listen(peer, onLink): host side. Calls onLink(link) once per player;
       a player coming back after a drop is quietly attached to their existing Link. */
    listen(peer, onLink) {
      const known = new Map();
      peer.on('connection', c => {
        if (peer._gnDying) return;
        let handled = false, timer = null;
        const asLegacy = first => {           // guest runs an old version: hand over the raw connection
          if (handled) return; handled = true; clearTimeout(timer);
          onLink(c); c.emit('open');
          if (first !== undefined) c.emit('data', first);
        };
        c.on('open', () => { timer = setTimeout(() => asLegacy(), 4000); });
        c.on('data', f => {
          if (handled) return;
          if (!(f && f.__gn === 'h' && typeof f.tok === 'string')) { asLegacy(f); return; }
          handled = true; clearTimeout(timer);
          let l = known.get(f.tok);
          if (!l || !l.alive) {
            l = new Link({ role: 'host', peer, tok: f.tok, remote: c.peer });
            known.set(f.tok, l);
            l._onDead = () => { if (known.get(f.tok) === l) known.delete(f.tok); };
            onLink(l);
            if (!l.alive) return;
          }
          l.use(c);
          l._frame(f);
        });
      });
    },
    get links() { return [...links]; },   // for debugging

    // Room codes start with the game's letter, so a code typed on the home page finds its game.
    GAMES: { T: 'tictactoe.html', B: 'bingo.html', D: 'dots.html', C: 'uno.html', L: 'ludo.html', S: 'snakes.html' },
    code(letter) {
      const A = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';
      let s = letter || '';
      for (const n of crypto.getRandomValues(new Uint8Array(5 - s.length))) s += A[n % A.length];
      return s;
    }
  };
  window.GameNet = GameNet;
})();
