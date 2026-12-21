// EVO-CarPlay: the centre screen app (styles A and B; home, map, music, settings).
// crochet.py adds one line to the car's screen page that loads this file from
// Saved Games\ACE\mods\uiresources\ecp, which the game serves as coui://uiresources/ecp/.
// Game data: ModelCurrentCar (pushed into the page), other models through engine.call('get<Model>').
// Touch: the game gives the mouse to its HUD only; pc\ecp_pc.py hands the clicks on this screen over in m-<n>.json.
(function () {
  'use strict';
  if (window.__ecp) return;
  window.__ecp = true;

  var BASE = window.ECP_BASE || 'coui://uiresources/ecp/';
  var CHART = window.ECP_CHART || 'coui://content/tracks/eifel/generated/chart/';
  var TRACKMAPS = window.ECP_TRACKMAPS || 'coui://uiresources/images/trackmaps/';
  var FONTS = window.ECP_FONTS || 'coui://uiresources/fonts/';
  var CAR = window.ECP_CAR || String(navigator.userAgent.split('|')[0] || '').trim();
  // the part of the page each car's centre screen shows, [left, top, width, height]: the UV box of the screen's triangles
  // in the car's interior mesh (read from content.kspkg); the 911's, measured in game first, is what its mesh gives too
  var RECTS = {
    ks_alfa_romeo_giulia_gtam: [12, 89, 2026, 845], ks_alfa_romeo_junior: [6, 131, 2034, 762], ks_alpine_a110_s: [182, 1, 1684, 1022],
    ks_audi_rs_3_sportback: [4, 35, 2040, 913], ks_audi_rs_6_avant: [0, 36, 2047, 917], ks_bmw_m2_coupe: [6, 168, 2036, 688],
    ks_bmw_m4_csl: [192, 80, 1664, 624], ks_bmw_m8_competition: [192, 80, 1664, 624], ks_chevrolet_camaro_zl1: [1, 209, 1023, 606],
    ks_hyundai_i30_n_hb: [0, 55, 1024, 402], ks_lamborghini_huracan_sto: [0, 202, 1024, 1637], ks_lamborghini_temerario: [2, 212, 1020, 1624],
    ks_lotus_emira: [6, 110, 2036, 804], ks_mercedes_amg_a45_s: [3, 120, 2042, 786], ks_mercedes_amg_g_63: [0, 119, 2048, 787],
    ks_mercedes_amg_gt_63: [62, 0, 1924, 2048], ks_porsche_718_cayman_gt4_rs: [0, 3, 1024, 604], ks_porsche_992_gt3_rs: [0, 128, 2048, 768],
    ks_toyota_gr86: [204, 33, 1640, 990], ks_volkswagen_golf_gti_mk8: [113, 143, 1818, 810], ks_volkswagen_golf_r_mk8: [113, 143, 1818, 810]
  };
  var R = RECTS[CAR] || [0, 0, innerWidth, innerHeight];
  // an upright screen (the Lamborghinis, the AMG GT 63) gets its own layout: ecp.css's [data-shape=tall] rules
  var TALL = R[2] / R[3] < 1.2;
  var U = TALL ? Math.min(R[2] / 100, R[3] / 160) : Math.min(R[2] / 220, R[3] / 80);
  // where the PC app asks for the four set-up clicks, in fractions of the box (the same list is in ecp_pc.py)
  var TARGETS = [[0.1, 0.15], [0.9, 0.15], [0.9, 0.85], [0.1, 0.85]];
  var PPU = 2.6;   // open world map: screen px per chart unit (a metre) at zoom 0, about 650 m across the map page
  var TILE = 512;  // chart units in one level-0 tile of the game's open world map (a 1024 px picture); level n: 512·2^n
  // zoom steps, each one twice as close (ecp-hud.js sends the other cars as far as ZMIN shows); level-0 tiles hold
  // 2 px per metre, so +2 (10.4 px) is blurry: asked for all the same
  var ZMIN = -2, ZMAX = 2;
  var ACC = '#8ab4f8';

  // the screen's own choice of style, kept between drives
  var keep = function (k, v) {
    try {
      if (v === undefined) return localStorage.getItem('ecp.' + k);
      localStorage.setItem('ecp.' + k, v);
    } catch (e) {}
    return null;
  };
  var S = { style: window.ECP_STYLE || (keep('style') === 'b' ? 'b' : 'a'), app: window.ECP_APP || 'home', calib: null,
            mode: '', track: '', song: null, art: '', cot: null, poi: [], poiKey: '', route: '', autos: '', cars: {},
            zoom: Math.max(ZMIN, Math.min(ZMAX, Math.round(+keep('zoom') || 0))) };
  var maps = [];
  var log = function () { console.log.apply(console, ['[ECP]'].concat([].slice.call(arguments))); };
  // to the PC app, through the game's log as it grows: the game writes it 4 KB at a time and cuts lines
  // near 2000 characters, so filler lines push the order out at once
  var FILL = new Array(1801).join('.');
  var send = function (line) {
    console.log('[ECP>] ' + line);
    for (var i = 0; i < 3; i++) console.log('[ECP-] ' + FILL);
  };
  var json = function (v) {
    try { return JSON.stringify(v, function (k, x) { return typeof x === 'bigint' ? String(x) : x; }); }
    catch (e) { return 'unreadable ' + e.message; }
  };
  var car = function () { return window.ModelCurrentCar || null; };
  // a native model's list may not be a real Array (the game's own code says so): index loops only
  var each = function (list, fn) { for (var i = 0; list && i < list.length; i++) fn(list[i], i); };
  var pick = function (list, key) { for (var i = 0; list && i < list.length; i++) if (list[i] && list[i][key]) return list[i]; return null; };
  var call = function (name, ok) {
    try { engine.call(name).then(ok, function () {}); } catch (e) {}
  };
  addEventListener('error', function (e) { log('error', e.message, e.filename, e.lineno); });

  // ------------------------------------------------------------ the box over the car's screen
  var place = document.createElement('style');
  place.textContent = '#ecp{left:' + R[0] + 'px;top:' + R[1] + 'px;width:' + R[2] + 'px;height:' + R[3] + 'px;opacity:0}';
  document.head.appendChild(place);
  // Gameface drops any shorthand (margin, padding, border, border-radius) holding var(): ecp.css is read as text
  // and each "calc(var(--u) * n)" written out in px for this screen
  var cx = new XMLHttpRequest();
  cx.open('GET', BASE + 'ecp.css', true);
  cx.onload = function () {
    var st = document.createElement('style');
    st.textContent = String(cx.responseText || '').replace(/calc\(var\(--u\)\s*\*\s*(-?[\d.]+)\)/g, function (s, n) {
      return +(n * U).toFixed(2) + 'px';
    }).replace(/coui:\/\/uiresources\/fonts\//g, FONTS);
    document.head.appendChild(st);
    log('css', st.textContent.length + ' chars', st.textContent.indexOf('var(') < 0 ? 'px only' : 'var() left');
  };
  cx.onerror = function () { log('css unreadable'); };
  cx.send();
  var root = document.createElement('div');
  root.id = 'ecp';
  root.setAttribute('data-shape', TALL ? 'tall' : 'wide');
  document.body.appendChild(root);
  var qa = function (sel) { return [].slice.call(root.querySelectorAll(sel)); };

  // ------------------------------------------------------------ pieces
  var I = {
    map: '<path d="M24 5 L39 41 L24 33 L9 41 Z" fill="currentColor"/>',
    music: '<path d="M19 35 V12 L38 8 V31"/><circle cx="14" cy="35" r="5" fill="currentColor"/><circle cx="33" cy="31" r="5" fill="currentColor"/>',
    set: '<path d="M8 14 H40 M8 24 H40 M8 34 H40"/><circle cx="17" cy="14" r="4" fill="currentColor"/><circle cx="31" cy="24" r="4" fill="currentColor"/><circle cx="21" cy="34" r="4" fill="currentColor"/>',
    home: '<rect x="8" y="8" width="13" height="13" rx="3.5"/><rect x="27" y="8" width="13" height="13" rx="3.5"/><rect x="8" y="27" width="13" height="13" rx="3.5"/><rect x="27" y="27" width="13" height="13" rx="3.5"/>',
    play: '<path d="M16 10 L38 24 L16 38 Z" fill="currentColor"/>',
    pause: '<rect x="13" y="10" width="7" height="28" rx="2" fill="currentColor" stroke="none"/><rect x="28" y="10" width="7" height="28" rx="2" fill="currentColor" stroke="none"/>',
    prev: '<path d="M12 11 V37"/><path d="M38 11 L17 24 L38 37 Z" fill="currentColor"/>',
    next: '<path d="M36 11 V37"/><path d="M10 11 L31 24 L10 37 Z" fill="currentColor"/>',
    target: '<circle cx="24" cy="24" r="17"/><circle cx="24" cy="24" r="6" fill="currentColor"/>',
    plus: '<path d="M24 11 V37 M11 24 H37"/>',
    minus: '<path d="M11 24 H37"/>'
  };
  // colours written out: no currentColor inside the game's SVG
  var ic = function (n, c) {
    c = c || '#fff';
    return '<svg class="ic" viewBox="0 0 48 48" fill="none" stroke="' + c + '" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round">' +
      I[n].replace(/currentColor/g, c) + '</svg>';
  };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (ch) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]; });
  };
  var playing = function () { return !!(S.song && S.song.playing); };
  var art = function (size) { return '<div class="art ' + size + '">' + ic('music', 'rgba(255,255,255,.85)') + '</div>'; };
  var words = function () {
    return '<div class="title"><span>' + esc(S.song ? S.song.title : 'Rien en lecture') + '</span></div><div class="artist"><span>' + esc(S.song && S.song.artist) + '</span></div>';
  };
  var prog = function () {
    return '<div class="prog"><div class="pbar"><div class="pfill"></div></div><div class="ptimes row"><div class="tnow"></div><div class="sp"></div><div class="tend"></div></div></div>';
  };
  var ctrls = function () {
    var dark = S.style === 'a' ? '#111' : '#0b1a33';
    return '<div class="ctrls row"><div class="cb" data-cmd="prev">' + ic('prev') + '</div><div class="cb big" data-cmd="toggle">' +
      ic(playing() ? 'pause' : 'play', dark) + '</div><div class="cb" data-cmd="next">' + ic('next') + '</div></div>';
  };
  var music = function () { return '<div class="music row">' + art('big') + '<div class="info">' + words() + prog() + ctrls() + '</div></div>'; };
  var mini = function () {
    return '<div class="mini col">' + art('small') + '<div class="mtext">' + words() + '</div><div class="cb" data-cmd="toggle">' + ic(playing() ? 'pause' : 'play') + '</div></div>';
  };
  var mapv = function (cls) {
    return '<div class="mapv ' + cls + '"><div class="chart"></div><div class="tsq"></div><div class="arrow">' + pointer(S.style === 'a' ? '#0a84ff' : ACC, '#fff') + '</div></div>';
  };
  // the map page's zoom buttons, in the open world only (a track's map shows it whole)
  var zoomer = function () {
    return S.mode !== 'freeroam' ? '' : '<div class="zoom col"><div class="zb" data-zoom="1">' + ic('plus') + '</div><div class="zb" data-zoom="-1">' + ic('minus') + '</div></div>';
  };
  // a car of the open world: ours edged in white, to stand out on the route, another one in yellow with a dark edge
  // (white, the game's own, was lost on the roads)
  var pointer = function (fill, edge) {
    return '<svg class="ic" viewBox="0 0 48 48" stroke="' + edge + '" stroke-width="4" stroke-linejoin="round">' + I.map.replace('currentColor', fill) + '</svg>';
  };
  // a point of interest's letter in the game's icon font (as its own map: anything else is the generic one)
  var GLYPH = { ParkingLot: 'a', TimeAttack: 'b', GasStation: 'c', CarGarage: 'f', SprintRace: 'g', Destination: 'h', Hotel: 'i',
                Restaurant: 'j', Statue: 'k', Checkpoint: 'm', TimeAttack_Finish: '`', SprintRace_Finish: '`' };
  var box = function (l, t, w, h, bg) {
    return '<div class="pv" style="left:' + l + '%;top:' + t + '%;width:' + w + '%;height:' + h + '%;background:' + bg + '"></div>';
  };
  var preview = function (s) {
    if (TALL) return s === 'a'
      ? box(0, 85, 100, 15, 'rgba(255,255,255,.12)') + box(14, 16, 30, 19, 'linear-gradient(155deg,#63e6be,#2156c8)') +
        box(56, 16, 30, 19, 'linear-gradient(155deg,#ff8a65,#b5179e)') + box(35, 45, 30, 19, '#7b848e')
      : box(0, 87, 100, 13, '#2a2b2f') + box(6, 4, 88, 48, '#202124') + box(6, 56, 88, 27, '#202124') +
        box(13, 61, 24, 16, 'linear-gradient(135deg,#ffb26b,#5b3cc4)');
    return s === 'a'
      ? box(0, 0, 18, 100, 'rgba(255,255,255,.12)') + box(30, 30, 14, 34, 'linear-gradient(155deg,#63e6be,#2156c8)') +
        box(52, 30, 14, 34, 'linear-gradient(155deg,#ff8a65,#b5179e)') + box(74, 30, 14, 34, '#7b848e')
      : box(0, 80, 100, 20, '#2a2b2f') + box(4, 8, 56, 66, '#202124') + box(64, 8, 32, 66, '#202124') +
        box(70, 22, 12, 26, 'linear-gradient(135deg,#ffb26b,#5b3cc4)');
  };
  var settings = function () {
    var choice = function (data, on, look, name) {
      return '<div class="schoice col' + (on ? ' on' : '') + '" ' + data + '>' + look + '<div class="sname">' + name + '</div></div>';
    };
    return '<div class="settings row"><div class="sgroup col"><div class="slabel">Style</div><div class="row">' + ['a', 'b'].map(function (s) {
      return choice('data-style="' + s + '"', S.style === s, '<div class="sprev">' + preview(s) + '</div>', s.toUpperCase());
    }).join('') + '</div></div><div class="sgroup col"><div class="slabel">Toucher</div>' +
      choice('data-cmd="calib"', S.calib != null, '<div class="sprev sq">' + ic('target') + '</div>', 'Régler') + '</div></div>';
  };

  function renderA() {
    var dock = '<div class="dock col"><div class="clock"></div><div class="col">' + ['map', 'music'].map(function (a) {
      return '<div class="dicon' + (S.app === a ? ' on' : '') + '" data-go="' + a + '"><div class="dtile t-' + a + '">' + ic(a) + '</div></div>';
    }).join('') + '</div><div class="dhome' + (S.app === 'home' ? ' on' : '') + '" data-go="home">' + ic('home') + '</div></div>';
    var main = S.app === 'map' ? mapv('withmini') + mini() + zoomer() : S.app === 'music' ? music() : S.app === 'set' ? settings()
      : '<div class="grid row">' + [['map', 'Carte'], ['music', 'Musique'], ['set', 'Réglages']].map(function (x) {
        return '<div class="app col" data-go="' + x[0] + '"><div class="aicon t-' + x[0] + '">' + ic(x[0]) + '</div><div class="alabel">' + x[1] + '</div></div>';
      }).join('') + '</div>';
    return '<div class="A fill row">' + dock + '<div class="main">' + main + '</div></div>';
  }
  function renderB() {
    var btn = function (a) { return '<div class="nbtn' + (S.app === a ? ' on' : '') + '" data-go="' + a + '">' + ic(a, S.app === a ? ACC : '#e8eaed') + '</div>'; };
    var nav = '<div class="nav row">' + btn('home') + btn('map') + btn('music') + '<div class="sp"></div>' + btn('set') + '<div class="clock"></div></div>';
    var main = S.app === 'map' ? mapv('withmini') + mini() + zoomer() : S.app === 'music' ? music() : S.app === 'set' ? settings()
      : '<div class="split row"><div class="card mapcard" data-go="map">' + mapv('') + '</div><div class="card media col"><div class="row">' + art('small') +
        '<div class="mtext">' + words() + '</div></div>' + prog() + ctrls() + '</div></div>';
    return '<div class="B fill col"><div class="main">' + main + '</div>' + nav + '</div>';
  }
  function render() {
    var t = TARGETS[S.calib];
    // during the set-up only the target shows: a click on anything else would count as a corner
    root.innerHTML = t ? '<div class="target" style="left:' + t[0] * 100 + '%;top:' + t[1] * 100 + '%">' + ic('target', '#ff375f') + '</div>'
      : S.style === 'a' ? renderA() : renderB();
    maps = qa('.mapv').map(function (el) {
      return { el: el, chart: el.querySelector('.chart'), sq: el.querySelector('.tsq'), arrow: el.querySelector('.arrow'), key: '', img: '', dots: [] };
    });
    paintClock();
    paintSong();
    paintArt();
    paintMaps();
  }
  function paintArt() {
    qa('.art').forEach(function (e) {
      e.style.backgroundImage = S.art ? "url('" + S.art + "')" : '';
      e.classList[S.art ? 'add' : 'remove']('pic');
    });
  }

  // ------------------------------------------------------------ live parts
  function paintClock() {
    var c = car(), t = '';
    if (c && c.time_of_day_hours != null) t = c.time_of_day_hours + ':' + String(c.time_of_day_minutes || 0).padStart(2, '0');
    qa('.clock').forEach(function (e) { if (e.textContent !== t) e.textContent = t; });
  }
  function mmss(s) {
    s = Math.max(0, Math.round(s || 0));
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }
  function paintSong() {
    var s = S.song, dur = s && s.dur || 0;
    var pos = s ? (s.pos || 0) + (s.playing && s.at ? (Date.now() - s.at) / 1000 : 0) : 0;  // the bar moves on its own
    if (dur) pos = Math.min(pos, dur);
    qa('.pfill').forEach(function (e) { e.style.width = (dur ? Math.min(100, pos / dur * 100) : 0) + '%'; });
    qa('.tnow').forEach(function (e) { e.textContent = dur ? mmss(pos) : ''; });
    qa('.tend').forEach(function (e) { e.textContent = dur ? '-' + mmss(dur - pos) : ''; });
  }

  // a title or an artist wider than its place is cut to end with "…"; each call takes off more until it fits
  function cut() {
    qa('.title span,.artist span').forEach(function (e) {
      var t = Array.from(e.textContent), w = e.offsetWidth, room = e.parentNode.parentNode.clientWidth;
      if (!room || w <= room || t.length < 3) return;
      e.textContent = t.slice(0, Math.min(t.length - 2, Math.floor(t.length * room / w) - 1)).join('').replace(/[\s,(]+$/, '') + '…';
    });
  }

  function paintMaps() {
    maps.forEach(function (m) {
      var w = m.el.clientWidth, h = m.el.clientHeight;
      if (!w || !h) return;
      if (S.mode === 'freeroam') roamMap(m, w, h);
      else trackMap(m, w, h);
    });
  }
  // the open world: the game's map tiles around the car, turning with it (heading up), as the HUD's mini map,
  // with the way to the place picked on the game's map, the points of interest and the other cars
  function roamMap(m, w, h) {
    var c = car(), x = c && c.coord_x, y = c && c.coord_y, hd = (c && c.car_compass) || 0;
    var ok = !!(x || y) && isFinite(x) && isFinite(y);
    m.sq.style.display = 'none';
    m.chart.style.display = ok ? 'block' : 'none';
    m.arrow.style.display = ok ? 'block' : 'none';
    if (!ok) return;
    // zoomed out, the game's coarser tiles (level n covers 2^n times the ground): always about 1300 px each
    var P = PPU * Math.pow(2, S.zoom), lv = Math.max(0, -S.zoom), T = TILE * Math.pow(2, lv);
    var ax = w / 2, ay = h * 0.62;
    var reach = Math.sqrt(ax * ax + ay * ay) / P + 1; // chart units to the farthest corner of the map
    var x0 = Math.floor((x - reach) / T), x1 = Math.floor((x + reach) / T);
    var y0 = Math.floor((y - reach) / T), y1 = Math.floor((y + reach) / T);
    var key = [S.zoom, x0, x1, y0, y1].join(',');
    if (m.key !== key) {
      m.key = key;
      m.ox = x0 * T;
      m.oy = y0 * T;
      var px = T * P, html = '';
      for (var ty = y0; ty <= y1; ty++) {
        for (var tx = x0; tx <= x1; tx++) {
          var at = 'left:' + (tx - x0) * px + 'px;top:' + (ty - y0) * px + 'px;width:' + px + 'px;height:' + px + 'px;';
          html += '<div class="tile" style="' + at + "background-image:url('" + CHART + 'background_' + lv + '_' + tx + '_' + ty + ".texture')\"></div>" +
                  '<div class="tile" style="' + at + "background-image:url('" + CHART + 'roads_' + lv + '_' + tx + '_' + ty + ".texture')\"></div>";
        }
      }
      m.chart.innerHTML = html + '<div class="marks"></div><div class="marks"></div><div class="marks"></div>';
      m.cl = m.chart.lastChild;  // cars, over the points of interest, over the route
      m.pl = m.cl.previousSibling;
      m.rl = m.pl.previousSibling;
      m.cars = [];
      m.pk = m.rk = null;
    }
    var sx = (x1 - x0 + 1) * T, sy = (y1 - y0 + 1) * T;
    if (m.rk !== S.route) {  // the route on these tiles, as wide at every zoom
      m.rk = S.route;
      m.rl.innerHTML = S.route && '<svg viewBox="' + [m.ox, m.oy, sx, sy].join(' ') + '" style="position:absolute;left:0;top:0;width:' + sx * P +
        'px;height:' + sy * P + 'px" fill="none" stroke="#0a84ff" stroke-width="' + 2.6 * U / P + '" stroke-linecap="round" stroke-linejoin="round"><path d="' + S.route + '"/></svg>';
    }
    if (m.pk !== S.poiKey) {  // the points of interest on these tiles
      m.pk = S.poiKey;
      var ph = '';
      S.poi.forEach(function (p) {
        var px = p[0] - m.ox, py = p[1] - m.oy;
        if (px < 0 || py < 0 || px > sx || py > sy) return;
        ph += '<div class="poi' + (/^Checkpoint$|_Finish$/.test(p[2]) ? ' round' : '') + (p[3] ? ' hint' : '') +
              '" style="left:' + px * P + 'px;top:' + py * P + 'px"><div class="pbox" data-poi="' + esc(p[2]) + '">' +
              (GLYPH[p[2]] || 'e') + '</div><div class="ptail">(</div></div>';
      });
      m.pl.innerHTML = ph;
      m.pois = [].slice.call(m.pl.children);
      m.phd = null;
    }
    if (m.phd !== hd) {  // each stays upright as the map turns
      m.phd = hd;
      for (var i = 0; i < m.pois.length; i++) m.pois[i].style.transform = 'rotate(' + hd + 'deg)';
    }
    var n = 0, now = Date.now();
    for (var id in S.cars) {  // moved on every frame
      var k = where(S.cars[id], now), d = m.cars[n] || (m.cars[n] = m.cl.appendChild(document.createElement('div')));
      n++;
      if (!d.firstChild) { d.className = 'car'; d.innerHTML = pointer('#ffd60a', '#1b1b1b'); }
      d.style.left = (k.x - m.ox) * P + 'px';
      d.style.top = (k.y - m.oy) * P + 'px';
      d.style.transform = 'rotate(' + k.h + 'deg)';
      d.style.display = 'block';
    }
    for (var j = n; j < m.cars.length; j++) m.cars[j].style.display = 'none';
    m.chart.style.transform = 'translate(' + ax + 'px,' + ay + 'px) rotate(' + -hd + 'deg) translate(' +
      -(x - m.ox) * P + 'px,' + -(y - m.oy) * P + 'px)';
    m.arrow.style.left = ax + 'px';
    m.arrow.style.top = ay + 'px';
  }
  // a track: the game's own map picture with every car on it (the HUD's sums: offset / 2048 + coord)
  function trackMap(m, w, h) {
    var cot = S.cot;
    var s = Math.min(w, h) * 0.94, sq = m.sq;
    m.chart.style.display = 'none';
    m.arrow.style.display = 'none';
    sq.style.display = 'block';
    sq.style.left = (w - s) / 2 + 'px';
    sq.style.top = (h - s) / 2 + 'px';
    sq.style.width = s + 'px';
    sq.style.height = s + 'px';
    var img = S.track ? "url('" + TRACKMAPS + S.track + ".texture')" : 'none';
    if (m.img !== img) { m.img = img; sq.style.backgroundImage = img; }
    var ox = (cot && cot.trackmap_offset_x || 0) / 2048, oy = (cot && cot.trackmap_offset_y || 0) / 2048, n = 0;
    each(cot && cot.cars_on_track, function (k) {
      if (!k.coord_x && !k.coord_y) return;
      var d = m.dots[n] || (m.dots[n] = sq.appendChild(document.createElement('div')));
      var cls = k.is_focused ? 'dot mine' : 'dot';
      n++;
      if (d.className !== cls) d.className = cls;
      d.style.left = (ox + k.coord_x) * 100 + '%';
      d.style.top = (oy + k.coord_y) * 100 + '%';
      d.style.display = 'block';
    });
    for (var i = n; i < m.dots.length; i++) m.dots[i].style.display = 'none';
  }

  // ------------------------------------------------------------ what the game says
  function slug(s) {
    s = String(s || '');
    try { s = s.normalize('NFKD').replace(/[̀-ͯ]/g, ''); } catch (e) {}
    return s.toLowerCase().trim().replace(/[^a-z0-9]+/g, '_').replace(/^-+|-+$/g, '');
  }
  // the track being driven, asked as the HUD's map asks it
  function askTrack() {
    if (!(window.ksUI && typeof ksUI.triggerUICommand === 'function' && window.engine && engine.on)) return;
    var h = engine.on('SeasonInfoResponseSeasonInfo', function (season) {
      if (h && h.clear) h.clear();
      var ss = season && season.sessions, cur = pick(ss, 'is_current') || (ss && ss[0]);
      var t = cur && cur.track_item;
      log('season info', t ? t.name + ' / ' + t.layout : json(season).slice(0, 300));
      if (t) S.track = slug(t.name) + '-' + slug(t.layout);
    });
    ksUI.triggerUICommand('SeasonInfoRequestSeasonInfo');
  }
  setInterval(function () {
    call('getModelUIState', function (m) {
      var mode = (m && m.gamemode) || '';
      if (mode === S.mode) return;
      S.mode = mode;
      log('game mode', mode);
      render();  // the maps start again, and the zoom buttons show in the open world only
      if (mode && mode !== 'freeroam') askTrack();
    });
  }, 2000);
  // the points of interest as the HUD's mini map shows them (no place names, no start gates), [x, y, type, hinted]:
  // copied at once, the game's list being live
  var HIDE = { Label: 1, TimeAttack_Start: 1, SprintRace_Start: 1 };
  function setPoi(list) {
    var out = [];
    each(list, function (p) {
      if (p && !HIDE[p.poi_type] && isFinite(p.pos_x) && isFinite(p.pos_z)) {
        out.push([p.pos_x, p.pos_z, String(p.poi_type), p.hinted && !p.is_discovered ? 1 : 0]);
      }
    });
    var key = json(out);
    if (key !== S.poiKey) { S.poiKey = key; S.poi = out; }
  }
  // the way to the place picked on the game's map: the game hands it as a drawing in chart units, and its HUD shows it in
  // this state only
  function setRoute(nav) {
    var d = nav && nav.state === 'OnRoute' && / d="([^"]+)"/.exec(nav.svg_content);
    d = d ? d[1] : '';
    if (d === S.route) return;
    S.route = d;
    log('route', nav && nav.state, d.length + ' chars', d.slice(0, 60));
  }
  var busy = false, poiAt = 0;
  setInterval(function () {
    if (busy || !maps.length) return;
    if (S.mode === 'freeroam') {
      if (Date.now() - poiAt < 2000) return;  // they hardly change
      poiAt = Date.now();
      busy = true;
      call('getModelUIFreeRoamState', function (m) { busy = false; setPoi(m && m.poi); setRoute(m && m.navigation); });
    } else {
      busy = true;
      call('getModelCarsOnTrack', function (m) { busy = false; S.cot = m; });
    }
    setTimeout(function () { busy = false; }, 1000);
  }, 100);

  // what plays on the PC, where this screen was clicked and the other cars: pc\ecp_pc.py writes m-<n>.json every
  // 50 ms (n = the time in 50 ms steps), each cover once as art-<id>.txt (a data: URL).
  // A name is read once only: the game hands back an old copy of a name it already read.
  function read(name, done) {
    var x = new XMLHttpRequest();
    x.open('GET', BASE + name, true);
    x.onload = function () { done(x.responseText || ''); };
    x.onerror = function () { done(''); };
    x.send();
  }
  var SLOT = 50, MISS = 2000 / SLOT, miss = 0, idle = 0, pcSeen = false, artId = '', last = 0, lastTap = 0;
  // a tap at (u, v), fractions of the box: what is there, or the nearest thing within 9 units (a mouse on a
  // screen seen in perspective, which moves a little with the camera, is never exact)
  function tap(u, v) {
    var b = root.getBoundingClientRect(), x = b.left + u * b.width, y = b.top + v * b.height, hit = null, best = 9 * U;
    qa('[data-go],[data-style],[data-cmd],[data-zoom]').forEach(function (e) {
      var r = e.getBoundingClientRect();
      var dx = Math.max(r.left - x, 0, x - r.right), dy = Math.max(r.top - y, 0, y - r.bottom), d = Math.sqrt(dx * dx + dy * dy);
      if (d <= best) { best = d; hit = e; }
    });
    var go = hit && hit.getAttribute('data-go'), style = hit && hit.getAttribute('data-style'), cmd = hit && hit.getAttribute('data-cmd');
    var zoom = hit && hit.getAttribute('data-zoom');
    log('tap', u.toFixed(3), v.toFixed(3), go || style || cmd || (zoom ? 'zoom ' + zoom : '-'));
    if (go) S.app = go;
    if (style) {
      S.style = style;
      keep('style', style);
    }
    if (cmd) send(cmd === 'calib' ? 'calib' : 'media ' + cmd);
    if (zoom) {  // the maps redraw at the next frame; the choice is kept between drives, as the style
      S.zoom = Math.max(ZMIN, Math.min(ZMAX, S.zoom + +zoom));
      keep('zoom', S.zoom);
    }
    if (go || style) render();
    var ring = document.createElement('div');
    ring.className = 'ring';
    ring.style.left = u * 100 + '%';
    ring.style.top = v * 100 + '%';
    root.appendChild(ring);
    setTimeout(function () { if (ring.parentNode) ring.parentNode.removeChild(ring); }, 300);
  }
  function setCalib(k) {
    if (k === S.calib) return;
    S.calib = k;
    render();
  }
  function setSong(v) {
    var key = function (s) { return s ? [s.title, s.artist, s.album, s.playing, s.dur, s.art].join('|') : ''; };
    var changed = key(v) !== key(S.song), id = (v && v.art) || '';
    S.song = v;
    if (id !== artId) {
      artId = id;
      S.art = '';
      if (id) read('art-' + id + '.txt', function (u) {
        if (artId !== id) return;
        S.art = u.indexOf('data:') === 0 ? u : '';
        paintArt();
      });
    }
    if (changed) render();
  }
  // the other cars, 'number,x,y,heading …' as the HUD saw them, once a second: each one goes on at the speed it had
  // between its last two places, and the gap between where it is drawn and its new place closes in 0.6 s (no jumps)
  var turn = function (a) { return ((a % 360) + 540) % 360 - 180; };
  function where(k, now) {
    var f = Math.max(0, 1 - (now - k.t) / 600), e = Math.min(now - k.t, 1500);  // no news for 1.5 s: it stops there
    return { x: k.x + k.vx * e + k.dx * f, y: k.y + k.vy * e + k.dy * f, h: k.h + k.dh * f };
  }
  function setAutos(a) {
    a = typeof a === 'string' ? a : '';
    if (a === S.autos) return;
    S.autos = a;
    var now = Date.now(), cars = {};
    a.split(' ').forEach(function (s) {
      var k = s.split(',').map(Number);
      if (k.length !== 4 || !k.every(isFinite)) return;
      var o = S.cars[k[0]], d = o && where(o, now), dt = o ? now - o.t : 0;
      // new, back after a gap, or put elsewhere by the game: drawn where it is
      var keep = o && dt > 0 && dt < 3000 && Math.abs(k[1] - d.x) + Math.abs(k[2] - d.y) < 150;
      cars[k[0]] = { x: k[1], y: k[2], h: k[3], t: now, vx: keep ? (k[1] - o.x) / dt : 0, vy: keep ? (k[2] - o.y) / dt : 0,
                     dx: keep ? d.x - k[1] : 0, dy: keep ? d.y - k[2] : 0, dh: keep ? turn(d.h - k[3]) : 0 };
    });
    S.cars = cars;
  }
  setInterval(function () {
    var n = Math.floor(Date.now() / SLOT) - 1;  // the last one the PC app has finished
    if (n === last) return;
    last = n;
    if (idle > 0) { idle--; return; }  // no PC app: one try every 2 s, each miss being a warning in the game's log
    read('m-' + n + '.json', function (t) {
      var v = null;
      try { v = JSON.parse(t); } catch (e) {}
      if (!v) {
        if (++miss === MISS) {  // 2 s without a file: a late one now and then is no absence
          log('no PC app');
          setSong(null);
          setCalib(null);
          setAutos('');
        }
        if (miss >= MISS) idle = 2000 / SLOT - 1;
        return;
      }
      if (miss >= MISS || !pcSeen) { pcSeen = true; log('PC app', json(v).slice(0, 200)); }
      miss = 0;
      // each tap is listed for a second: done once, and not if it is older than this page
      each(v.taps, function (k) {
        if (k[0] > lastTap && Date.now() - k[0] < 1500) {
          lastTap = k[0];
          tap(k[1], k[2]);
        }
      });
      setCalib(v.calib == null ? null : v.calib);
      setSong(v.title ? v : null);
      setAutos(v.autos);
    });
  }, SLOT / 2);

  // ------------------------------------------------------------ start
  var frames = 0;
  (function frame() {
    paintMaps();
    if (++frames % 4 === 0) cut();  // a text's new width is only known some frames after it changed
    requestAnimationFrame(frame);
  })();
  setInterval(function () { paintClock(); paintSong(); }, 1000);
  // in-game check (step 1): what the game gives, in its log as "[ECP] ..." lines
  function probe(tag) {
    var c = car(), lf = c && c.low_frequency;
    log(tag, 'car keys', c ? Object.keys(c).join(',') : 'none');
    log(tag, 'position', json(c && { x: c.coord_x, y: c.coord_y, compass: c.car_compass, on: lf && lf.electronics && lf.electronics.is_ignition_on }));
    log(tag, 'mode', S.mode, 'track', S.track, 'first car', json(S.cot && S.cot.cars_on_track && S.cot.cars_on_track[0]));
    call('getModelUIFreeRoamCars', function (m) { log(tag, 'free roam me', json(pick(m && m.positions, 'is_player'))); });
    call('getModelUIFreeRoamState', function (m) {
      var p = m && m.poi && m.poi[0];
      log(tag, 'free roam state', m ? Object.keys(m).join(',') : 'none', 'poi', m && m.poi ? m.poi.length : '-',
          p ? Object.keys(p).join(',') : '', 'shown', S.poi.length, 'cars', Object.keys(S.cars).length);
    });
    var sv = root.querySelector('svg');
    log(tag, 'box', root.clientWidth + 'x' + root.clientHeight, 'opacity', getComputedStyle(root).opacity, 'body', document.body.className,
        document.body.dataset.page, 'svg', sv ? sv.namespaceURI + ' ' + Math.round(sv.getBoundingClientRect().width) + 'px' : 'none');
  }
  setTimeout(function () { probe('5s'); }, 5000);
  setTimeout(function () { probe('60s'); }, 60000);
  log('start', CAR, R.join(','), 'u=' + U.toFixed(2));
  render();
  send('car ' + CAR);  // the PC app keeps one touch set-up per car
})();
