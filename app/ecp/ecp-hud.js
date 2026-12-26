// EVO-CarPlay, HUD side: crochet.py adds one line to the game's uiresources\hud.html that loads this file.
// The game gives the mouse to its HUD only, never to a car's screen: each left click goes to the PC app
// (pc\ecp_pc.py) through the game's log, which it reads as it grows; it knows where the car's screen is.
// The other cars of the open world and their players' names go the same way: the car's screen can't read them.
(function () {
  'use strict';
  if (window.__ecpHud) return;
  window.__ecpHud = true;
  // the game writes its log 4 KB at a time and cuts lines near 2000 characters: filler lines push each line out at once
  var FILL = new Array(1801).join('.');
  var say = function (line) {
    console.log('[ECP>] ' + line);
    for (var i = 0; i < 3; i++) console.log('[ECP-] ' + FILL);
  };
  document.addEventListener('mousedown', function (e) {
    if (e.button > 0) return;
    say('clic ' + Math.round(e.clientX) + ' ' + Math.round(e.clientY) + ' ' + innerWidth + ' ' + innerHeight);
  }, true);
  // The HUD hides the cursor (body.hide-mouse) 3 s after the mouse stops and shows it again only past a 100 px move;
  // clicks made while it is hidden never reached this page (essai 13: « − » is 25 px below « + »). Any move past
  // 6 px shows it again; the HUD hides it 3 s later as before. Each change goes to the log, to check that.
  var still = null, hidden = false;
  var mark = function (h, why) {
    if (h !== hidden) { hidden = h; console.log('[ECP] hud cursor ' + (h ? 'hidden' : 'shown') + why); }
  };
  document.addEventListener('mousemove', function (e) {
    var b = document.body;
    if (!b || !b.classList.contains('hide-mouse')) { still = null; return; }
    if (!still) { still = [e.clientX, e.clientY]; return; }
    if (Math.abs(e.clientX - still[0]) > 6 || Math.abs(e.clientY - still[1]) > 6) {
      b.classList.remove('hide-mouse');
      still = null;
      mark(false, ' (moved)');
    }
  }, true);
  // once a second, the other cars within 1800 m (chart units are metres; the screen's map shows that far zoomed
  // out) as number,x,y,heading (the number lets the screen move each one smoothly): nothing with nobody around,
  // since each line costs the log about 5 KB.
  // The names, by the same number, only as they change: 'noms' alone when this page starts, then 'noms number,name …' (encoded:
  // neither space nor comma), without a name for a player who left
  var names = {};
  var enc = function (s) { try { return encodeURIComponent(s); } catch (e) { return ''; } };
  say('noms');
  setInterval(function () {
    mark(!!(document.body && document.body.classList.contains('hide-mouse')), '');
    var M = window.ModelUIFreeRoamCars, p = M && M.positions, det = M && M.details, mx = null, my = 0, all = [], out = [], here = {}, line = '';
    for (var i = 0; p && i < p.length; i++) {
      var c = p[i], dc = det && det[i];  // live elements (positions and details share the index): read at once, never kept
      var n = dc && dc.car_number != null ? dc.car_number : i;
      if (c && !c.is_player && dc && dc.player_name) here[n] = dc.player_name;
      if (!c || (!c.coord_x && !c.coord_y)) continue;
      if (c.is_player) { mx = c.coord_x; my = c.coord_y; }
      else all.push([n, c.coord_x, c.coord_y, c.car_angle || 0]);
    }
    all.forEach(function (k) {
      if (mx !== null && Math.abs(k[1] - mx) < 1800 && Math.abs(k[2] - my) < 1800) out.push(k.map(Math.round).join(','));
    });
    if (out.length) say('autos ' + out.slice(0, 80).join(' '));  // 80 fit in one line
    for (var k in names) if (!(k in here)) here[k] = '';
    for (k in here) {
      if (names[k] === here[k]) continue;
      var s = ' ' + k + ',' + enc(here[k]);
      if (line.length + s.length > 1700) break;  // the rest a second later
      line += s;
      if (here[k]) names[k] = here[k];
      else delete names[k];
    }
    if (line) say('noms' + line);
  }, 1000);
  console.log('[ECP] hud ' + innerWidth + 'x' + innerHeight);
})();
