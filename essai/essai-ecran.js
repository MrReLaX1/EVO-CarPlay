// EVO-CarPlay, essai 2: runs in the 911's centre screen through the hook in content.kspkg
// (coui://uiresources/ecp/ecp.js = Saved Games\ACE\mods\uiresources\ecp\ecp.js). What does it see and get?
// Everything it learns goes to the game's log as "[ECP] ..." lines.
(() => {
  const log = (...a) => console.log('[ECP]', ...a);
  const dump = (name, v) => { try { log(name, JSON.stringify(v).slice(0, 3000)); } catch (e) { log(name, 'unreadable', e.message); } };
  const W = innerWidth, H = innerHeight;
  log('loaded', location.href, W + 'x' + H, navigator.userAgent);

  // a grid with its coordinates, to see from the seat which part of the page shows
  const grid = document.createElement('div');
  grid.style.cssText = 'position:absolute;left:0;top:0;right:0;bottom:0;z-index:999;pointer-events:none;' +
    'background-image:linear-gradient(#ff2d6f 3px,transparent 3px),linear-gradient(90deg,#ff2d6f 3px,transparent 3px);background-size:128px 128px;';
  for (let y = 0; y < H; y += 256) {
    for (let x = 0; x < W; x += 256) {
      const tag = document.createElement('div');
      tag.textContent = x + ',' + y;
      tag.style.cssText = `position:absolute;left:${x + 10}px;top:${y + 10}px;font-size:40px;font-weight:bold;color:#fff;background:#ff2d6f;padding:2px 8px;`;
      grid.appendChild(tag);
    }
  }
  document.body.appendChild(grid);

  // the wheel's display buttons: which screen is picked, and each screen's page
  let shown = '';
  setInterval(() => {
    const ins = window.ModelCurrentCar?.low_frequency?.instrumentation;
    if (!ins) return;
    const now = ins.selected_display_index + ' ' + JSON.stringify((ins.display_indexes || []).map(d => d.current_page_index));
    if (now !== shown) { shown = now; log('display buttons', now); }
  }, 500);

  // does a mouse click ever reach a car screen?
  let clicks = 0;
  addEventListener('mousedown', e => { if (clicks++ < 5) log('mouse', e.clientX, e.clientY); });

  const probe = () => {
    dump('display_htmls', window.ModelCurrentCar?.low_frequency?.display_htmls);
    for (const m of ['ModelCarsOnTrack', 'ModelUISessionState', 'ModelUIFreeRoamState', 'ModelTiming']) {
      engine.call('get' + m).then(v => dump(m, v), e => log(m, 'refused', String(e)));
    }
  };
  setTimeout(probe, 8000);
  setTimeout(probe, 60000);
})();
