// Everything that changes during the game lives in data/world.json.
// Story and gallery sections stay hidden until that file has entries for them.
{
  const $ = id => document.getElementById(id);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids.filter(Boolean));
    return n;
  };

  // Animated pictures can name a still, shown to anyone who prefers less motion.
  const picture = (src, still, alt) => {
    const img = el('img', { alt, loading: 'lazy', src });
    return still ? el('picture', {}, el('source', { srcset: still, media: '(prefers-reduced-motion: reduce)' }), img) : img;
  };

  // Emblems hold the space until real portraits arrive. They show each
  // character's craft, never an invented likeness.
  const EMBLEMS = {
    erika: '<path d="M150 345Q142 220 150 95" stroke="#10372f" stroke-width="7" fill="none"/>' +
      [[290, 1], [250, -1], [210, 1], [170, -1], [130, 1]].map(([y, s]) =>
        `<path fill="#1f5a3f" d="M150 ${y}q${s * 26}-58 ${s * 88}-56q-14 56 ${s * -88} 56Z"/><path fill="#d9ecb0" d="M150 ${y}q${s * 44}-14 ${s * 88}-56q${s * -64} 10 ${s * -88} 56Z"/>`).join('') +
      '<circle cx="150" cy="88" r="22" fill="#e5486b"/><circle cx="150" cy="88" r="9" fill="#ffe2a8"/>',
    jeff: `<g transform="translate(150 200)">${Array.from({ length: 12 }, (_, i) => `<rect x="-13" y="-112" width="26" height="34" rx="4" fill="#7a4a1c" transform="rotate(${i * 30})"/>`).join('')}<circle r="92" fill="#7a4a1c"/><circle r="70" fill="#fff3d6"/><path fill="#a81f45" d="M0-60L15 0H-15Z"/><path fill="#10372f" d="M0 60L15 0H-15Z"/><circle r="8" fill="#e9b44c"/></g>`,
    maegen: '<path fill="#10372f" d="M62 290H238V312H62ZM80 312h14v28H80ZM206 312h14v28h-14Z"/><path fill="#e9b44c" d="M124 290q-8-24 12-40q2 14 12 14q2-18 14-26q18 26 10 52Z"/><path fill="#a81f45" d="M84 150H216L230 236H70Z"/><path fill="#d63a5e" d="M84 150h66v86H70Z"/><path fill="#a81f45" d="M222 176q36-6 40-42l14 4q-6 58-50 66Z"/><path d="M96 146Q150 62 204 146" fill="none" stroke="#10372f" stroke-width="9"/><path fill="#10372f" d="M92 140H208v12H92Z"/><circle cx="150" cy="134" r="9" fill="#10372f"/>',
    quinlan: `<path d="M56 96Q150 40 240 104" stroke="#4d2c1d" stroke-width="9" fill="none"/><path fill="#2f7a4b" d="M150 74q-50-24-92 14q10 18 2 40q30-6 42 14q14-26 44-24Z"/><path fill="#5fae62" d="M150 74q-50-24-92 14q50-8 88 30Z"/>${[[120, 170], [158, 170], [196, 170], [138, 205], [177, 205], [120, 238], [158, 240], [194, 236], [140, 273], [177, 273], [158, 306]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="22" fill="#4b2a78"/><circle cx="${x - 7}" cy="${y - 7}" r="7" fill="#c9b2ee"/>`).join('')}`,
    william: '<g transform="rotate(38 150 200)"><path fill="#10372f" d="M134 110H166V320Q150 340 134 320Z"/><path fill="#2a6358" d="M134 110h14v222Q138 330 134 320Z"/><path fill="#10372f" d="M106 62q-14 58 44 66q58-8 44-66l-22-6v36l-22 10l-22-10V56Z"/></g><g fill="#a81f45"><ellipse cx="84" cy="150" rx="20" ry="14" transform="rotate(-18 84 150)"/><path d="M96 144V70l44-14v18L104 86v58Z"/></g>'
  };

  const fail = () => { $('place').textContent = 'The map notes did not load. Refresh the page to try again.'; };

  const start = w => {
    for (const n of document.querySelectorAll('[data-needs]')) n.hidden = !(w[n.dataset.needs] || []).length;

    $('heroes').append(...w.characters.map(c => {
      const art = el('div', { className: 'art' });
      art.style.setProperty('--c', c.colour);
      if (c.portrait) art.append(picture(c.portrait, c.portraitStill, `Portrait of ${c.name}`));
      else {
        art.innerHTML = `<svg viewBox="0 0 300 400" aria-hidden="true">${EMBLEMS[c.id] || ''}</svg>`;
        art.append(el('em', { textContent: c.portraitNote || 'Portrait to come' }));
      }
      return el('article', { className: 'who' }, art, el('h3', { textContent: c.name }), el('b', { textContent: c.role }),
        el('p', { textContent: c.about }), c.companion && el('p', { className: 'pal', textContent: c.companion }));
    }));

    // Pins use real coordinates, so a new place only needs lat and lon.
    const b = w.bounds;
    const at = p => [(p.lon - b.west) / (b.east - b.west) * 100, (b.north - p.lat) / (b.north - b.south) * 100];
    let now = 0;
    const pins = w.places.map((p, i) => {
      const [x, y] = at(p);
      const n = el('button', { type: 'button', className: 'pin' + (p.visited ? ' visited' : '') + (x > 78 || p.label === 'left' ? ' left' : ''), onclick: () => show(i) }, el('span', { textContent: p.name }));
      n.style.left = x + '%';
      n.style.top = y + '%';
      return n;
    });
    $('pins').append(...pins);

    const show = i => {
      now = (i + w.places.length) % w.places.length;
      const p = w.places[now];
      pins.forEach((n, k) => n.setAttribute('aria-pressed', k === now));
      const clear = w.places.filter((q, k) => q.visited || k === now).map(q => {
        const [x, y] = at(q);
        return `radial-gradient(circle at ${x}% ${y}%,#000 12%,transparent 27%)`;
      }).join(',');
      $('found').style.webkitMaskImage = $('found').style.maskImage = clear;
      $('place').replaceChildren(
        el('small', { textContent: p.visited ? 'Visited by the party' : 'Known from the old maps' }),
        el('h3', { textContent: p.name }), el('p', { textContent: p.about }),
        el('div', {}, el('button', { type: 'button', id: 'prev', textContent: 'Previous', onclick: () => step(-1, 'prev') }),
          el('button', { type: 'button', id: 'next', textContent: 'Next place', onclick: () => step(1, 'next') })));
    };
    const step = (d, id) => { show(now + d); $(id).focus(); };
    if (pins.length) show(0);

    $('chapters').append(...(w.story || []).map(s => el('article', {}, el('h3', { textContent: s.title }), el('p', { textContent: s.text }))));
    $('pics').append(...(w.gallery || []).map(g => el('figure', { className: g.wide ? 'wide' : '' }, picture(g.image, g.still, g.caption), el('figcaption', { textContent: g.caption }))));
  };

  fetch('data/world.json').then(r => r.ok ? r.json() : Promise.reject(r.status)).then(start).catch(e => { console.error(e); fail(); });
}
