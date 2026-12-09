/* =====================================================================
   crazy.js — CrazyGames SDK v3 glue for Game Room games.
   Safe to load everywhere: without the SDK (GitHub Pages) every call is a no-op.
   The CrazyGames build (tools/build_crazygames.py) adds
     <script src="https://sdk.crazygames.com/crazygames-sdk-v3.js"></script>
   before this file.

   CG.ready                 -> Promise<boolean>   true when running on CrazyGames (or its local test mode)
   CG.on                    -> boolean            same, once ready
   CG.gameplayStart()/Stop()                      tell CrazyGames when real play starts/stops (deduped)
   CG.room(code, joinable)                        report the room this player is in (null code = left)
   CG.inviteUrl(code)       -> string | null      CrazyGames invite link for a room code
   CG.inviteCode()          -> string | null      room code from the link the game was started with
   CG.onJoinRoom(fn)                              fn(code) when the player accepts an invite while playing
   CG.instantMultiplayer    -> boolean            started from "Play with friends": go straight to a private room
   CG.chatDisabled          -> boolean            free-text chat must be hidden
   Also follows the platform's muteAudio setting while it is on.
   ===================================================================== */
(function () {
  'use strict';
  const sdk = () => (window.CrazyGames && window.CrazyGames.SDK) || null;
  const game = () => { const s = sdk(); return s && s.game; };
  const safe = (fn, fallback) => { try { return fn(); } catch (e) { return fallback; } };

  let on = false, playing = false, lastRoom = null;
  const joinFns = [];
  const codeOf = p => {
    const v = p && (p.room != null ? p.room : p.roomId);
    return v == null ? null : String(v).toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 5) || null;
  };

  const ready = (async () => {
    const s = sdk();
    if (!s || typeof s.init !== 'function') return false;
    // the SDK adds elements to <body>, and this file loads in <head>
    if (!document.body) await new Promise(r => document.addEventListener('DOMContentLoaded', r, { once: true }));
    try { await s.init(); } catch (e) { console.warn('CrazyGames SDK init failed', e); return false; }
    on = s.environment === 'crazygames' || s.environment === 'local';
    if (!on) return false;
    const g = game();
    if (g && typeof g.addJoinRoomListener === 'function') {
      safe(() => g.addJoinRoomListener(p => { const c = codeOf(p); if (c) joinFns.forEach(f => safe(() => f(c))); }));
    }
    if (g && typeof g.addSettingsChangeListener === 'function') {
      safe(() => g.addSettingsChangeListener(() => applyChat()));
    }
    applyChat();
    return true;
  })();

  let mutedBefore = null;
  function applyChat() {      // applies CrazyGames' settings: disableChat and muteAudio
    if (window.Social && Social.setFreeChat) Social.setFreeChat(!CG.chatDisabled);
    const mute = on && !!safe(() => game().settings.muteAudio, false);
    if (window.Kit && Kit.setMuted) {
      if (mute && mutedBefore === null) { mutedBefore = Kit.muted(); Kit.setMuted(true); }
      else if (!mute && mutedBefore !== null) { Kit.setMuted(mutedBefore); mutedBefore = null; }
    }
  }

  const CG = {
    ready,
    get on() { return on; },
    gameplayStart() {
      if (!on || playing) return;
      playing = true; safe(() => game().gameplayStart());
    },
    gameplayStop() {
      if (!on || !playing) return;
      playing = false; safe(() => game().gameplayStop());
    },
    room(code, joinable) {
      if (!on) return;
      const g = game(); if (!g) return;
      if (!code) {
        if (lastRoom !== null) { lastRoom = null; safe(() => g.leftRoom()); }
        return;
      }
      const key = code + '|' + !!joinable;
      if (key === lastRoom) return;
      lastRoom = key;
      safe(() => g.updateRoom({ roomId: code, isJoinable: !!joinable, inviteParams: { room: code } }));
    },
    inviteUrl(code) {
      if (!on || !code) return null;
      return safe(() => String(game().inviteLink({ room: code })), null);
    },
    inviteCode() {
      if (!on) return null;
      const g = game(); if (!g) return null;
      const p = safe(() => g.inviteParams, null);
      if (p) return codeOf(p);
      return codeOf({ room: safe(() => g.getInviteParam('room'), null) });
    },
    onJoinRoom(fn) { joinFns.push(fn); },
    get instantMultiplayer() { return on && !!safe(() => game().isInstantMultiplayer, false); },
    get chatDisabled() { return on && !!safe(() => game().settings.disableChat, false); }
  };
  window.CG = CG;
})();
