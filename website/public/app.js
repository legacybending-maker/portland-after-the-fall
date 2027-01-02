// data/world.json is edited by hand. data/progress.json is written by the dungeon
// master program after each round, and adds to it.
// Story and gallery sections stay hidden until that file has entries for them.
{
  const $ = id => document.getElementById(id);
  const el = (tag, props = {}, ...kids) => {
    const n = Object.assign(document.createElement(tag), props);
    n.append(...kids.filter(Boolean));
    return n;
  };

  // Animated pictures can name a still, shown to anyone who prefers less motion.
  const slug = title => String(title || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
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

  // Zooming: buttons, pinch, double-click, or Ctrl and the wheel. One finger still
  // scrolls the page until the map is zoomed in.
  const zoom = (() => {
    const chart = $('chart'), sheet = $('sheet'), MAX = 4; // the painted map turns soft beyond this
    const v = { z: 1, x: 0, y: 0 };
    const fingers = new Map();
    let travelled = 0;
    const draw = () => {
      const { clientWidth: W, clientHeight: H } = chart;
      v.x = Math.min(0, Math.max(W * (1 - v.z), v.x));
      v.y = Math.min(0, Math.max(H * (1 - v.z), v.y));
      sheet.style.transform = `translate(${v.x}px,${v.y}px) scale(${v.z})`;
      sheet.style.setProperty('--z', v.z);
      chart.classList.toggle('zoomed', v.z > 1);
      $('in').disabled = v.z >= MAX;
      $('out').disabled = v.z <= 1;
    };
    const glide = on => sheet.classList.toggle('glide', on);
    const to = (z, px = chart.clientWidth / 2, py = chart.clientHeight / 2) => {
      z = Math.min(MAX, Math.max(1, z));
      v.x = px - (px - v.x) * z / v.z;
      v.y = py - (py - v.y) * z / v.z;
      v.z = z;
      draw();
    };
    const spot = e => { const r = chart.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const hold = () => {
      const p = [...fingers.values()], [a, b = a] = p;
      return { x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2, d: p.length > 1 ? Math.hypot(a[0] - b[0], a[1] - b[1]) : 0 };
    };
    $('in').onclick = () => { glide(true); to(v.z * 1.7); };
    $('out').onclick = () => { glide(true); to(v.z / 1.7); };
    chart.addEventListener('dblclick', e => { if (!e.target.closest('button')) { glide(true); to(v.z * 1.7, ...spot(e)); } });
    chart.addEventListener('wheel', e => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      glide(false);
      to(v.z * Math.exp(-e.deltaY / 200), ...spot(e));
    }, { passive: false });
    chart.addEventListener('pointerdown', e => {
      if (e.target.closest('.zoom')) return;
      if (!fingers.size) travelled = 0;
      fingers.set(e.pointerId, spot(e));
      glide(false);
    });
    addEventListener('pointermove', e => {
      if (!fingers.has(e.pointerId)) return;
      const was = hold();
      fingers.set(e.pointerId, spot(e));
      const is = hold();
      travelled += Math.abs(is.x - was.x) + Math.abs(is.y - was.y);
      if (v.z === 1 && fingers.size < 2) return;
      v.x += is.x - was.x;
      v.y += is.y - was.y;
      to(is.d && was.d ? v.z * is.d / was.d : v.z, is.x, is.y);
    });
    for (const type of ['pointerup', 'pointercancel']) addEventListener(type, e => fingers.delete(e.pointerId));
    // A drag that ends on a pin is not a tap on it.
    chart.addEventListener('click', e => { if (travelled > 12 && e.detail && !e.target.closest('.zoom')) { e.stopPropagation(); e.preventDefault(); } }, true);
    chart.addEventListener('scroll', () => chart.scrollTo(0, 0)); // focusing a pin off screen must not shift the map
    new ResizeObserver(draw).observe(chart);
    return {
      get z() { return v.z; },
      centre(x, y) {
        glide(true);
        v.x = chart.clientWidth * (.5 - x / 100 * v.z);
        v.y = chart.clientHeight * (.5 - y / 100 * v.z);
        draw();
      }
    };
  })();

  // Stats and packs are kept by the dungeon master program, which also names them and says what they mean.
  const array = v => Array.isArray(v) ? v : [];
  // Tapping a stat or a pack tells why it last changed, with a way to the scene where that happened.
  const opened = new Set(); // stays as it is when a new turn redraws the page
  const why = (key, className, inside, game, lines, round) => {
    const said = el('div', { className: 'why' }, ...lines.map(textContent => el('p', { textContent })));
    if (array(game.rounds).some(r => r?.number === round)) {
      said.append(el('button', { type: 'button', textContent: 'Go to that scene', onclick: () => dispatchEvent(new CustomEvent('scene', { detail: round })) }));
    }
    const top = el('button', { type: 'button', className }, ...inside);
    const show = () => { said.hidden = !opened.has(key); top.setAttribute('aria-expanded', !said.hidden); };
    top.onclick = () => { if (!opened.delete(key)) opened.add(key); show(); };
    show();
    return el('div', {}, top, said);
  };
  const NEVER = 'No change recorded yet.';
  const because = v => typeof v === 'string' && v.trim() ? `: ${v.trim().replace(/[.!]*$/, x => x || '.')}` : '. The reason wasn’t written down.';
  const meter = (key, game, name, value, max, last) => {
    max = Math.min(20, Math.max(1, Math.round(max) || 1));
    value = Math.min(max, Math.max(0, Math.round(value) || 0));
    const moved = Number(last?.change), when = last?.round > 0 ? ` in round ${last.round}` : '';
    return why(key, 'meter', [el('b', { textContent: name }),
      el('span', { className: 'pips' }, ...Array.from({ length: max }, (_, i) => el('i', { className: i < value ? 'full' : '' }))),
      el('span', { textContent: `${value} of ${max}` })], game,
    [moved ? `${moved > 0 ? 'Up' : 'Down'} ${Math.abs(moved)}${when}${because(last.why)}` : NEVER], moved ? last.round : 0);
  };
  // `spot` says which part of the site this is on, so opening a stat in one leaves the others alone.
  const metersOf = (game, id, spot) => {
    const mine = game?.party?.[id];
    return mine ? array(game.stats).filter(s => s?.id in mine).map(s => meter(`${spot} ${id} ${s.id}`, game, s.name, mine[s.id], s.max, mine.last?.[s.id])) : [];
  };
  // Pictures of what's in a pack. data/items.json says which there are; without it, a pack is words alone.
  let items = null;
  const large = new Set(); // paintings someone tapped to see larger
  const itemPicture = name => {
    if (!items) return null;
    const id = slug(name), words = id.split('-');
    if (array(items.painted).includes(id)) {
      const b = el('button', { type: 'button', className: 'painted' }, el('img', { src: `art/item/painted/${id}.webp`, alt: '' }));
      const show = () => {
        b.classList.toggle('large', large.has(id));
        b.setAttribute('aria-label', `${large.has(id) ? 'Shrink' : 'Enlarge'} the picture of ${name}`);
      };
      b.onclick = () => { if (!large.delete(id)) large.add(id); show(); };
      b.firstChild.onerror = () => b.remove();
      show();
      return b;
    }
    const drawn = array(items.pictures).includes(id) ? id : array(items.words).find(([word]) => words.includes(word))?.[1] || items.other;
    if (!drawn) return null;
    const img = el('img', { src: `art/item/${drawn}.webp`, alt: '', width: 64, height: 64 });
    img.onerror = () => img.remove();
    return img;
  };
  const packOf = (game, id, spot, heading) => {
    const last = game?.party?.[id]?.last?.pack, when = last?.round > 0 ? ` in round ${last.round}` : '';
    const lines = array(last?.changes).filter(x => x?.name).map(x => `${x.change === 'gained' ? `Gained ${x.name}` : x.change === 'lost' ? `Lost ${x.name}` : `${x.name} changed`}${when}${because(x.why)}`);
    const title = el(heading, {}, why(`${spot} ${id} pack`, 'packed', ['Pack'], game || {}, lines.length ? lines : [NEVER], lines.length ? last.round : 0));
    const pack = array(game?.party?.[id]?.pack).filter(x => x?.name);
    return [title, pack.length ? el('ul', { className: items ? 'pack drawn' : 'pack' }, ...pack.map(x => el('li', {}, itemPicture(x.name), el('span', {}, el('strong', { textContent: x.name }), x.note ? `: ${x.note}` : '')))) : el('p', { textContent: 'Nothing worth noting yet.' })];
  };

  // What the visitor typed or chose stays on this device only.
  const keep = {
    get(k) { try { return localStorage.getItem('portland-' + k) || ''; } catch { return ''; } },
    set(k, value) { try { localStorage.setItem('portland-' + k, value); } catch { /* private window */ } }
  };

  // The play page: the scenes so far, whose turn it is, the box, the die and alerts.
  // The dungeon master program sends the state of the game. Its words go in as plain text.
  const play = (characters, met) => {
    const form = $('act'), said = $('said'), words = $('words'), pass = $('pass'), send = $('send');
    const EVERY = 30, ASLEEP = 25 * 60; // seconds; the program checks in at least every 10 minutes
    let open = false, seated = false, game = null, heard = 0, now = 0, alertKey = '', all = false, asking = false, drawn = '', sent = [], talk = [], mail = {}, emoji = [], chat = null, prompted = '';
    const hereRolls = {}, die = $('roll'), pip = $('pip'), rolled = $('rolled');
    const names = Object.fromEntries(characters.map(c => [c.id, c.name]));
    const list = v => Array.isArray(v) ? v : [];
    const who = () => form.elements.who.value;
    const and = ids => { const n = ids.map(id => names[id]).filter(Boolean); return n.length > 1 ? `${n.slice(0, -1).join(', ')} and ${n.at(-1)}` : n[0] || ''; };

    // Discord's **bold** and *slanted* text, and nothing else.
    const rich = t => String(t).split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/).map(x =>
      /^\*\*.+\*\*$/s.test(x) ? el('strong', { textContent: x.slice(2, -2) }) : /^\*[^*]+\*$/s.test(x) ? el('em', { textContent: x.slice(1, -1) }) : x);
    const prose = t => String(t || '').split(/\n\s*\n/).filter(x => x.trim()).map(x => el('p', {}, ...rich(x.trim())));

    $('faces').append(...characters.map(c => el('label', {},
      el('input', { type: 'radio', name: 'who', value: c.id, id: 'who-' + c.id, required: true, checked: keep.get('who') === c.id }),
      el('img', { src: c.portraitStill || c.portrait, alt: '' }), el('span', { textContent: c.name }))));
    words.value = keep.get('draft');
    pass.value = keep.get('password');
    const say = (text, bad) => { said.textContent = text; said.className = bad ? 'bad' : ''; };
    const ask = () => form.elements.kind.value === 'ask';
    form.addEventListener('change', () => {
      keep.set('who', who());
      $('wordslabel').textContent = ask() ? 'What do you want to know?' : 'What happens next?';
      draw();
    });
    words.addEventListener('input', () => keep.set('draft', words.value));

    const call = async (path, body) => {
      const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ password: pass.value, ...body }) });
      const reply = await r.json();
      if (r.ok) keep.set('password', pass.value);
      else if (r.status === 401) { keep.set('password', ''); seat(false); }
      return r.ok ? reply : { status: r.status, error: reply.error || 'That didn’t work. Try again in a minute.' };
    };
    const post = body => call('api/act', { character: who(), ...body });

    // A turn can be corrected until the scene is being written. `sent` holds this device's turns that the program
    // hasn't read yet, and `fixed` the corrections it hasn't. The program marks turns typed in Discord with web: false, since only Discord can change those.
    const fixed = {};
    const unread = t => !game?.writing && list(list(game?.rounds).at(-1)?.turns).includes(t);
    const canEdit = t => t.who === who() && t.web !== false && (sent.includes(t) || unread(t));
    const textOf = t => fixed[t.id]?.from === t.text && unread(t) ? fixed[t.id].text : t.text;

    const turnOf = (round, id) => list(round.turns).filter(t => t?.who === id);

    // Reactions and replies under a turn or question: the website's own, and Discord's from the program.
    const tell = async (to, body) => {
      if (!who()) return { error: 'Choose who you are below first.' };
      const r = await call('api/table', { to, character: who(), ...body }).catch(() => ({ error: 'No connection. Try again in a moment.' }));
      if (r.talk) ({ talk } = r);
      return r;
    };
    const talkUnder = t => {
      if (!t?.id) return null;
      const here = talk.filter(x => x?.to === t.id), away = game?.talk?.[t.id] || {}, given = new Map();
      const give = (sign, id) => given.set(sign, (given.get(sign) || new Set()).add(id));
      here.filter(x => x.emoji).forEach(x => give(x.emoji, x.who));
      list(away.reactions).forEach(x => list(x?.who).forEach(id => give(x.emoji, id)));
      const mine = sign => here.some(x => x.emoji === sign && x.who === who());
      const note = el('p', { className: 'note bad' });
      note.setAttribute('role', 'status');
      const show = r => { if (r.error) note.textContent = r.error; else { chat = null; draw(); } };
      const react = async (sign, on) => show(await tell(t.id, { talk: 'react', emoji: sign, on }));
      const chip = (sign, label, act, pressed) => {
        const b = el('button', { type: 'button', textContent: label, onclick: act });
        if (sign) b.setAttribute('aria-label', label === sign ? `React with ${sign}` : `${sign} from ${and([...given.get(sign)])}`);
        if (pressed !== undefined) b.setAttribute('aria-pressed', pressed);
        return b;
      };
      const opened = chat?.to === t.id ? chat.kind : '';
      const turnTo = kind => () => { chat = opened === kind ? null : { to: t.id, kind, text: kind === 'edit' ? textOf(t) : '', focus: true }; draw(); };
      const toggle = (kind, label) => { const b = chip('', label, turnTo(kind)); b.setAttribute('aria-expanded', opened === kind); return b; };
      const parts = [
        ...[...here.filter(x => x.text), ...list(away.replies)].map(x => el('p', { className: 'reply' }, el('b', { textContent: `${names[x?.who] || 'Someone'}: ` }), String(x?.text || ''))),
        el('div', { className: 'chips' }, ...[...given].map(([sign, ids]) => chip(sign, `${sign} ${ids.size}`, () => react(sign, !mine(sign)), mine(sign))),
          ...(sent.includes(t) ? [] : [toggle('react', 'React'), toggle('reply', 'Reply')]), canEdit(t) && toggle('edit', 'Edit'))
      ];
      if (opened === 'react') parts.push(el('div', { className: 'chips' }, ...list(emoji).map(sign => chip(sign, sign, () => react(sign, !mine(sign)), mine(sign)))));
      if (opened === 'reply') {
        const box = el('input', { type: 'text', maxLength: 300, required: true, value: chat.text, id: 'reply', autocomplete: 'off' });
        box.oninput = () => { chat.text = box.value; };
        const go = el('button', { textContent: 'Send' });
        const f = el('form', { className: 'answerback' }, el('label', { htmlFor: 'reply', textContent: 'Your reply. It isn’t a turn, just talk between players.' }), el('div', {}, box, go));
        f.onsubmit = async e => {
          e.preventDefault();
          go.disabled = true;
          show(await tell(t.id, { talk: 'reply', text: box.value }));
          go.disabled = false;
        };
        parts.push(f);
      }
      if (opened === 'edit') {
        const box = el('textarea', { rows: 4, maxLength: 1500, required: true, value: chat.text, id: 'edit' });
        box.oninput = () => { chat.text = box.value; };
        const go = el('button', { textContent: 'Save' });
        const f = el('form', { className: 'answerback' }, el('label', { htmlFor: 'edit', textContent: 'Correct your turn' }), box, el('div', {}, go));
        f.onsubmit = async e => {
          e.preventDefault();
          go.disabled = true;
          const r = await post({ kind: 'edit', id: t.id, text: box.value }).catch(() => ({ error: 'No connection. Try again in a moment.' }));
          if (r.text) {
            if (sent.includes(t)) Object.assign(t, { text: r.text, fixed: true }); else fixed[t.id] = { from: t.text, text: r.text };
            drawn = '';
          }
          show(r);
          go.disabled = false;
        };
        parts.push(f);
      }
      return el('div', { className: 'chat' }, ...parts, note);
    };
    const line = (id, text, label, turn) => {
      const c = characters.find(x => x.id === id);
      return el('div', { className: 'said' }, c && el('img', { src: c.portraitStill || c.portrait, alt: '' }),
        el('div', {}, el('b', { textContent: label || names[id] || '' }), ...prose(text), talkUnder(turn)));
    };

    // Where everyone stands as the round begins, one map for each place the party is in.
    // Squares count from the top left. The ground has a letter for each square: its color, then its marks.
    const GROUND = {
      g: ['#a9c184', '<path d="M5 15l2-5 2 5M13 9l1.5-4L16 9" stroke="#7f9c5c"/>'],
      t: ['#8fae76', '<circle cx="7" cy="8" r="5" fill="#4f7a4d"/><circle cx="14" cy="13" r="5" fill="#40683f"/>'],
      w: ['#86b8c4', '<path d="M2 7q4-4 8 0t8 0M2 14q4-4 8 0t8 0" stroke="#5d96a5"/>'],
      p: ['#cbc4b2', '<path d="M0 10H20M10 0V10M5 10V20M15 10V20" stroke="#b3ab96"/>'],
      d: ['#c9a474', '<path d="M3 6H11M9 14H17" stroke="#a98453"/>'],
      s: ['#e2d2a0', '<path d="M4 6h.1M13 4h.1M9 11h.1M16 13h.1M5 16h.1" stroke="#b39f66"/>'],
      b: ['#6d5f55', '<path d="M0 0H20M0 10H20M10 0V10M4 10V20M16 10V20" stroke="#4a3f38"/>'],
      r: ['#b5aa9b', '<path d="M3 15l3-6 5 2 1 4ZM11 8l3-4 4 3-2 3Z" fill="#857a6d"/>'],
      h: ['#e08a4a', '<path d="M10 3q6 6 4 11a4 4 0 0 1-8 0q-1-4 2-6 1 2 2 2 1-3 0-7Z" fill="#fbd06b"/>'],
      o: ['#3f3a4c', '']
    };
    const terrain = rows => `<svg viewBox="0 0 ${rows[0].length * 20} ${rows.length * 20}" fill="none" stroke-width="1.6" stroke-linecap="round" aria-hidden="true">${
      rows.flatMap((row, y) => row.map((letter, x) => `<g transform="translate(${x * 20} ${y * 20})"><path fill="${GROUND[letter][0]}" d="M0 0H20.5V20.5H0Z"/>${GROUND[letter][1]}</g>`)).join('')}</svg>`;
    const whole = (v, least, most) => Number.isInteger(v) && v >= least && v <= most;
    const KINDS = ['character', 'person', 'exit', 'hazard', 'place']; // also who gets a label first when space is short
    // Whose picture to show for a name on the map, however it is worded. "Pim the newsboy" and "Young Pim" are Pim,
    // "Prewitt" is Lucian Prewitt and "Stranded sturgeon in the mud" is The Giant Sturgeon. But "Pim's mother",
    // "Friend of Pim" and "Prewitt's winch" are something else, so what counts is the last word before any detail.
    const metAs = ({ name, kind }) => {
      const plain = v => String(v).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/^(the|an?) /, '').trim();
      const head = plain(name).split(/[,(:;–—]| (?:the|and|with|in|on|at|by|of|from|near|under|who|is) /)[0].trim(), last = head.split(' ').pop();
      return met.find(m => {
        const full = plain(m.name), words = full.split(' ');
        return last === words.at(-1) || (!/^the /i.test(m.name) && head === words[0])
          || (kind === 'person' && head.startsWith(full + ' ') && !/['’]s\b/.test(head));
      });
    };
    // "Giant sturgeon's pool" shows the sturgeon, as long as the map doesn't show it somewhere else as well.
    const HOME = /(?:['’]s?)? (?:pool|pond|den|lair|nest|cave|burrow|home|house|hut|camp|stall|shop)$/i;
    const livesAt = (t, things) => {
      const name = String(t.name).split(/[,(]/)[0].trim(), owner = t.kind !== 'person' && HOME.test(name) && metAs({ name: name.replace(HOME, ''), kind: t.kind });
      return owner && !things.some(x => x !== t && x.kind !== 'character' && metAs(x) === owner) ? owner : null;
    };
    const facing = (t, things) => t.kind !== 'exit' && (metAs(t) || livesAt(t, things));
    const faceOn = (icon, t, things) => {
      const known = facing(t, things);
      if (known) {
        const face = el('img', { src: `art/character/${slug(known.name)}${known.face ? '-face' : known.still ? '-still' : ''}.webp`, alt: '', draggable: false });
        face.onload = () => icon.replaceChildren(face); // the icon stays if there is no picture
      }
      return icon;
    };
    const views = {}; // how far each map is zoomed and what is chosen. A new turn keeps it; a new round or a redrawn map starts again
    const mapView = (map, round) => {
      if (!map || !whole(map.cols, 3, 40) || !whole(map.rows, 3, 40)) return null;
      const { cols, rows } = map;
      const stands = t => t.kind === 'character' || t.kind === 'person';
      const span = (v, room) => Math.min(whole(v, 1, 40) ? v : 1, room);
      const things = list(map.things)
        .filter(t => KINDS.includes(t?.kind) && whole(t.x, 0, cols - 1) && whole(t.y, 0, rows - 1) && (t.kind === 'character' ? names[t.who] : t.name))
        .map(t => ({ ...t, name: names[t.who] || String(t.name), w: stands(t) ? 1 : span(t.w, cols - t.x), h: stands(t) ? 1 : span(t.h, rows - t.y) }))
        .sort((a, b) => KINDS.indexOf(a.kind) - KINDS.indexOf(b.kind));
      if (!things.length) return null;
      const ground = Array.from({ length: rows }, (_, y) => Array.from({ length: cols }, (_, x) => {
        const letter = String(list(map.ground)[y] || '')[x];
        return Object.hasOwn(GROUND, letter || '') ? letter : 'g';
      }));
      const me = things.find(t => t.kind === 'character' && t.who === who());

      // How far something is from this player's character, to its nearest square. The program's own numbers
      // come first, so Discord and this page always agree. Bare ground and older maps are worked out here.
      const feet = map.feet > 0 ? map.feet : Number(/(\d+)\s*(?:feet|foot|ft)\b/i.exec(map.scale || '')?.[1]) || 0;
      const from = t => {
        const gap = (at, start, size) => at < start ? start - at : at >= start + size ? start + size - 1 - at : 0;
        const dx = gap(me.x, t.x, t.w), dy = gap(me.y, t.y, t.h), far = Math.hypot(dx, dy);
        const way = ['east', 'southeast', 'south', 'southwest', 'west', 'northwest', 'north', 'northeast'][(Math.round(Math.atan2(dy, dx) / (Math.PI / 4)) + 8) % 8];
        const told = list(me.near).find(n => n?.name === t.name && n.kind === t.kind)?.feet;
        if (Number.isFinite(told)) return { far: told && Math.max(far, 1), way, length: `${told} feet` };
        const length = feet ? Math.max(feet, Math.round(far * feet / 5) * 5) : Math.round(far);
        return { far, way, length: `${length} ${feet ? 'feet' : length === 1 ? 'square' : 'squares'}` };
      };
      const near = t => {
        if (!me || t === me) return '';
        const { far, way, length } = from(t);
        return !far ? 'where you are' : `${length} ${way}`;
      };
      const tell = t => {
        if (t === me) return `${t.name}. This is you.`;
        if (!me) return `${t.name}.`;
        const { far, way, length } = from(t);
        return !far ? `${t.name}, right where you are.` : `${t.name}. About ${length} ${way} of you${far < 1.5 ? ', right next to you' : ''}.`;
      };

      const look = t => t.kind === 'place' ? 'spot' : t.kind; // the big map has the class name "place"
      const mark = t => {
        if (t.kind !== 'character') {
          return faceOn(el('i', { className: look(t), textContent: t.icon || t.name[0] }), t, things);
        }
        const c = characters.find(c => c.id === t.who), img = el('img', { src: c.portraitStill || c.portrait, alt: '', draggable: false });
        img.style.borderColor = c.colour;
        return img;
      };
      const plan = el('div', { className: 'plan' });
      plan.style.setProperty('--cols', cols);
      plan.style.setProperty('--rows', rows);
      plan.innerHTML = terrain(ground); // only the fixed drawings above, never the program's text
      const put = (node, x, y, w = 1, h = 1) => { node.style.gridArea = `${y + 1} / ${x + 1} / span ${h} / span ${w}`; plan.append(node); return node; };
      const taken = new Set(things.filter(stands).map(t => `${t.x},${t.y}`));
      const icons = []; // the squares that labels must keep clear of
      for (const t of things) {
        if (stands(t)) { put(mark(t), t.x, t.y); icons.push([t.x, t.y]); continue; }
        // The outline covers the whole thing. Its icon goes where nobody stands, so neither hides the other.
        const squares = Array.from({ length: t.w * t.h }, (_, i) => [t.x + i % t.w, t.y + Math.floor(i / t.w)]);
        const free = squares.find(([x, y]) => !taken.has(`${x},${y}`));
        put(el('b', { className: `area ${look(t)}` }), t.x, t.y, t.w, t.h);
        if (!free) continue;
        // A picture says little in one small square, so it takes four where there's room.
        const four = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => [free[0] + x, free[1] + y]);
        const big = facing(t, things) && four.every(([x, y]) => x < t.x + t.w && y < t.y + t.h && !taken.has(`${x},${y}`));
        for (const s of big ? four : [free]) { taken.add(String(s)); icons.push(s); }
        put(faceOn(el('i', { textContent: t.icon || t.name[0] }), t, things), ...free, ...(big ? [2, 2] : []));
      }
      const ring = put(el('b', { className: 'ring', hidden: true }), 0, 0), labels = el('div', { className: 'labels' });
      plan.append(labels);
      plan.setAttribute('role', 'img');
      plan.setAttribute('aria-label', `Map, north at the top. The list below says who and what is on it${me ? ' and how far each is from you' : ''}.`);

      const view = views[`${round} ${JSON.stringify(map)}`] ||= { z: 1, left: 0, top: 0, x: -1, y: -1, close: true };
      const pane = el('div', { className: 'pane', tabIndex: 0 }, plan), told = el('p', { className: 'told' });
      pane.setAttribute('aria-label', 'Map. Scroll to move around when zoomed in.');
      pane.setAttribute('role', 'group');
      pane.style.aspectRatio = `${cols} / ${rows}`;
      told.setAttribute('role', 'status');

      // Names go on the map wherever they fit without covering anything. Zooming in makes room for more.
      const label = cell => {
        labels.replaceChildren();
        const size = Math.max(cell, 28), width = cols * cell, height = rows * cell;
        const full = icons.map(([x, y]) => [(x + .5) * cell - size / 2, (y + .5) * cell - size / 2, size, size]);
        for (const t of things) {
          const n = el('span', { textContent: t.name });
          labels.append(n);
          const w = n.offsetWidth, h = n.offsetHeight, x = t.x * cell, y = t.y * cell, tw = t.w * cell, th = t.h * cell;
          const out = stands(t) ? (size - cell) / 2 : 0, across = Math.min(width - w, Math.max(0, x + tw / 2 - w / 2)), middle = y + th / 2 - h / 2;
          const spots = [[across, y + th + out], [across, y - h - out], [x + tw + out, middle], [x - w - out, middle]];
          if (!stands(t)) spots.unshift([across, middle], [across, y + th - h - 3], [across, y + 3]);
          const spot = spots.find(([l, u]) => l >= 0 && u >= 0 && l + w <= width && u + h <= height && !full.some(([a, b, c, d]) => l < a + c && a < l + w && u < b + d && b < u + h));
          if (!spot) { n.remove(); continue; }
          n.style.left = `${spot[0]}px`;
          n.style.top = `${spot[1]}px`;
          full.push([...spot, w, h]);
        }
      };
      const most = () => Math.max(2, 76 * cols / (pane.clientWidth || 1));
      // When everyone stands in one part of the map, it opens there (view.close): all of them and one square around,
      // as large as fits. A player who zooms or moves it is in charge from then on.
      const crowd = things.filter(stands);
      const edge = (k, size, end) => end ? Math.min(size, Math.max(...crowd.map(t => t[k])) + 2) : Math.max(0, Math.min(...crowd.map(t => t[k])) - 1);
      const box = crowd.length && { x: edge('x', cols), y: edge('y', rows), right: edge('x', cols, true), foot: edge('y', rows, true) };
      const closeUp = () => {
        if (!box) return null;
        const width = pane.clientWidth, whole = width * rows / cols, wide = box.right - box.x, high = box.foot - box.y;
        const cell = Math.min(width / wide, Math.max(whole, screen.height * .55) / high, 76);
        if (cell * cols / width < 1.25) return null; // hardly closer than the whole map
        const height = Math.max(whole, high * cell);
        return { z: cell * cols / width, height, left: (box.x + wide / 2) * cell - width / 2, top: (box.y + high / 2) * cell - height / 2 };
      };
      const buttons = {}, zoomed = el('span', { textContent: ' Zoomed in on where everyone is.', hidden: true });
      const lay = () => {
        if (!pane.clientWidth) return;
        const near = closeUp();
        if (view.close) Object.assign(view, near ? { z: near.z, left: near.left, top: near.top } : { z: 1, left: 0, top: 0 });
        view.z = Math.min(most(), Math.max(1, view.z));
        const whole = pane.clientWidth * rows / cols;
        pane.style.aspectRatio = 'auto'; // only until the height is known, or it would set the width
        pane.style.height = `${Math.min(whole * view.z, near ? near.height : whole)}px`;
        const { left, top } = view, cell = pane.clientWidth * view.z / cols;
        plan.style.width = `${view.z * 100}%`;
        plan.style.setProperty('--cell', `${cell}px`);
        label(cell);
        pane.scrollTo(left, top);
        Object.assign(view, { left: pane.scrollLeft, top: pane.scrollTop });
        zoomed.hidden = !(near && view.close);
        buttons.all.hidden = !near;
        buttons.all.textContent = view.z > 1 ? 'Whole map' : 'Show everyone';
        buttons.out.disabled = view.z <= 1;
        buttons.in.disabled = view.z >= most() - .01;
      };
      const zoomTo = (z, x = pane.clientWidth / 2, y = pane.clientHeight / 2) => {
        const to = Math.min(most(), Math.max(1, z)), by = to / view.z;
        Object.assign(view, { close: false, z: to, left: (pane.scrollLeft + x) * by - x, top: (pane.scrollTop + y) * by - y });
        lay();
      };
      const centre = t => {
        const cell = pane.clientWidth * view.z / cols;
        Object.assign(view, { close: false, left: (t.x + t.w / 2) * cell - pane.clientWidth / 2, top: (t.y + t.h / 2) * cell - pane.clientHeight / 2 });
        lay();
      };
      const choose = (t, x = t.x, y = t.y) => {
        Object.assign(view, { x, y, name: t.name });
        ring.hidden = false;
        put(ring, t.x, t.y, t.w, t.h);
        told.textContent = tell(t);
      };
      const button = (id, text, name, onclick) => {
        buttons[id] = el('button', { type: 'button', textContent: text, onclick });
        if (name) buttons[id].setAttribute('aria-label', name);
        return buttons[id];
      };
      const tools = el('div', { className: 'chips' }, button('in', '+', 'Zoom in', () => zoomTo(view.z * 1.6)), button('out', '−', 'Zoom out', () => zoomTo(view.z / 1.6)),
        button('all', 'Whole map', '', () => { if (view.z > 1) zoomTo(1); else { view.close = true; lay(); } }),
        me && button('me', 'Find me', '', () => { view.z = Math.max(view.z, Math.min(most(), 48 * cols / pane.clientWidth)); centre(me); choose(me); }));

      const at = e => { const b = plan.getBoundingClientRect(); return [(e.clientX - b.left - plan.clientLeft) / b.width * cols, (e.clientY - b.top - plan.clientTop) / b.height * rows, b.width / cols]; };
      let dragged = false, drag = null, pinch = null;
      plan.addEventListener('click', e => {
        if (dragged) return;
        const [x, y, cell] = at(e), reach = Math.max(.5, 16 / cell); // small faces get a finger-sized target
        const off = t => Math.hypot(t.x + .5 - x, t.y + .5 - y);
        const square = { x: Math.min(cols - 1, Math.floor(x)), y: Math.min(rows - 1, Math.floor(y)), w: 1, h: 1 };
        const someone = things.filter(t => stands(t) && off(t) <= reach).sort((a, b) => off(a) - off(b))[0];
        const something = things.find(t => !stands(t) && square.x >= t.x && square.x < t.x + t.w && square.y >= t.y && square.y < t.y + t.h);
        const name = String(game?.ground?.[ground[square.y][square.x]]?.name || 'open ground');
        choose(someone || something || { ...square, name: name[0].toUpperCase() + name.slice(1) });
      });
      // Touch scrolls by itself. A mouse drags, and two fingers zoom.
      pane.addEventListener('scroll', () => {
        if (Math.hypot(pane.scrollLeft - view.left, pane.scrollTop - view.top) > 2 && view.close) { view.close = false; zoomed.hidden = true; }
        Object.assign(view, { left: pane.scrollLeft, top: pane.scrollTop });
      });
      pane.addEventListener('pointerdown', e => { dragged = false; if (e.pointerType === 'mouse' && e.button === 0) drag = [e.clientX, e.clientY, pane.scrollLeft, pane.scrollTop]; });
      pane.addEventListener('pointermove', e => {
        if (!drag || !e.buttons) { drag = null; return; }
        const dx = e.clientX - drag[0], dy = e.clientY - drag[1];
        if (Math.hypot(dx, dy) > 4) dragged = true;
        if (dragged) pane.scrollTo(drag[2] - dx, drag[3] - dy);
      });
      const spread = ([a, b]) => {
        const box = pane.getBoundingClientRect();
        return [Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), (a.clientX + b.clientX) / 2 - box.left, (a.clientY + b.clientY) / 2 - box.top];
      };
      pane.addEventListener('touchstart', e => { pinch = e.touches.length === 2 ? [spread([...e.touches])[0], view.z] : null; }, { passive: true });
      pane.addEventListener('touchmove', e => {
        if (!pinch || e.touches.length !== 2) return;
        e.preventDefault();
        const [size, x, y] = spread([...e.touches]);
        zoomTo(pinch[1] * size / pinch[0], x, y);
      }, { passive: false });
      pane.addEventListener('wheel', e => {
        if (!e.ctrlKey) return; // a laptop's pinch arrives like this
        e.preventDefault();
        const box = pane.getBoundingClientRect();
        zoomTo(view.z * Math.exp(-e.deltaY / 200), e.clientX - box.left, e.clientY - box.top);
      }, { passive: false });
      new ResizeObserver(lay).observe(pane);

      const was = things.find(t => t.name === view.name);
      if (was) choose(was);
      else told.textContent = me ? 'Tap anything to see how far it is from you.' : 'Tap anything to see what it is.';
      const key = el('ul', {}, ...things.map(t => el('li', {}, el('button', { type: 'button', onclick: () => { choose(t); if (view.z > 1) centre(t); } },
        mark(t), el('span', {}, t === me ? `${t.name} (you)` : t.name, near(t) && el('small', { textContent: near(t) }))))));
      const used = [...new Set(ground.flat())].map(letter => [letter, game?.ground?.[letter]?.name]).filter(([, name]) => name);
      return el('figure', { className: 'minimap' }, map.name && el('figcaption', { textContent: map.name }),
        el('p', { className: 'compass', textContent: `North is up. ${map.scale || ''}`.trim() }, zoomed), pane, tools, told, key,
        used.length && el('ul', { className: 'grounds' }, ...used.map(([letter, name]) => {
          const swatch = el('i', { innerHTML: terrain([[letter]]) });
          return el('li', {}, swatch, el('span', { textContent: name }));
        })));
    };
    const mapsView = r => {
      const maps = list(r.maps).map(m => mapView(m, r.number)).filter(Boolean);
      const shown = new Set(list(r.maps).flatMap(m => list(m?.things).map(t => t?.who)));
      const away = Object.keys(game?.players || {}).filter(id => names[id] && !shown.has(id));
      return maps.length ? [...maps, away.length && el('p', { textContent: `Elsewhere: ${and(away)}.` })] : [];
    };
    // Rolls the dungeon master is still waiting for. The program may take half a minute to read one made here.
    const rolledHere = id => hereRolls[`${list(game?.rounds).at(-1)?.number} ${id}`];
    const toRoll = () => (game?.started && !game.writing ? Object.keys(game.to_roll || {}).filter(id => names[id]) : []);
    const rollFor = id => `${names[id]}, roll ${game.to_roll[id] || ''}`.trim().replace(/[.!]*$/, '') + '.';
    const rollsView = () => toRoll().length ? [el('section', { className: 'rolls' }, el('h3', { textContent: 'The dungeon master asked for a roll' }),
      ...toRoll().map(id => {
        const n = rolledHere(id);
        return el('div', {}, el('p', { textContent: n ? `${names[id]} rolled ${n}. The dungeon master will use it.` : rollFor(id) }),
          !n && id === who() && el('button', { type: 'button', className: 'big', textContent: 'Roll the die', onclick: () => {
            die.scrollIntoView({ block: 'center' });
            die.focus({ preventScroll: true });
            die.click();
          } }));
      }))] : [];
    const roundView = r => el('section', { className: 'round' },
      el('h2', { textContent: `Round ${r.number}`, id: `round-${r.number}`, tabIndex: -1 }), ...mapsView(r), ...prose(r.scene),
      ...(r === list(game.rounds).at(-1) ? rollsView() : []),
      ...list(r.answers).flatMap(a => [...list(a?.asked).map(q => line(q?.who, q?.text, `${names[q?.who] || 'Someone'} asked`, q)),
        a?.answer ? el('div', { className: 'answer' }, el('b', { textContent: 'The dungeon master answered' }), ...prose(a.answer)) : null].filter(Boolean)),
      ...list(r.turns).filter(t => t).map(t => line(t.who, textOf(t), '', t)),
      ...(r === list(game.rounds).at(-1) ? sent.map(t => line(t.who, t.text, `${names[t.who]} (just sent)`, t)) : []),
      ...Object.entries(r.rolls || {}).map(([id, n]) => line(id, `rolled **${n}**`)));

    // One plain sentence on what is needed, for whoever this device plays.
    const need = () => {
      if (!game) return 'The story will appear here once the dungeon master’s program connects.';
      if (now - heard > ASLEEP) return 'The dungeon master’s computer seems to be off. You can still send your turn, and it will count when the computer is back on.';
      const id = who(), round = list(game.rounds).at(-1) || {}, me = game.players?.[id];
      if (game.resting) return 'The dungeon master needs a breather. The story carries on by itself in a while.';
      if (game.writing) return 'The dungeon master is writing the next scene. It takes a minute or two.';
      if (!game.started) return id && !me ? 'The story hasn’t started yet. Join the game below.' : 'The story hasn’t started yet.';
      const others = list(game.waiting).filter(x => x !== id);
      const rolling = toRoll().filter(x => x !== id && !rolledHere(x));
      const rest = [rolling.length ? `The dungeon master asked ${and(rolling)} for a roll.` : '', others.length ? `Still waiting for ${and(others)}.` : '', game.closes ? `The round closes by ${new Date(game.closes * 1000).toLocaleString([], { weekday: 'long', hour: 'numeric', minute: '2-digit' })}.` : ''].filter(Boolean).join(' ');
      const mine = !id ? 'Choose who you are below.'
        : !me ? `${names[id]} hasn’t joined yet. Join below, or just take a turn.`
        : id in (game.to_roll || {}) && !rolledHere(id) ? `${names[id]}, the dungeon master wants a roll ${game.to_roll[id] || ''}`.trim().replace(/[.!]*$/, '') + '. Tap the die.'
        : !turnOf(round, id).length && (rolledHere(id) || round.rolls?.[id]) ? `Your roll is in, ${names[id]}. You can add what you do until the round closes.`
        : turnOf(round, id).length ? `Your turn is in, ${names[id]}. You can add more until the round closes.`
        : me.skipping || me.away ? `${names[id]} is busy in the background. Take a turn whenever you’re back.`
        : `It’s your turn, ${names[id]}.`;
      return `${mine} ${rest}`.trim();
    };

    const draw = () => {
      $('door').hidden = !open || seated;
      form.hidden = $('turn').hidden = open && !seated;
      const id = who(), me = game?.players?.[id];
      $('join').hidden = !(open && game && id && !me);
      $('begin').hidden = !(open && game && !game.started && me);
      $('more').hidden = !(open && game?.started && me);
      $('alerts').hidden = !(open && seated && alertKey);
      drawNotes();
      drawChat();
      if (!open) return;
      $('state').hidden = !seated;
      $('scenes').hidden = !seated;
      $('state').textContent = need();
      const rounds = list(game?.rounds);
      $('earlier').hidden = !seated || all || rounds.length < 2;
      const read = rounds.flatMap(r => list(r.turns)).filter(t => t?.id), here = sent.filter(t => read.some(x => x.id === t.id));
      for (const t of here) { // a correction may take the program another moment
        const { text } = read.find(x => x.id === t.id);
        if (t.fixed && text !== t.text) fixed[t.id] = { from: text, text: t.text };
      }
      if (here.length) {
        sent = sent.filter(t => !here.includes(t));
        say('The dungeon master has your turn.');
      }
      // Someone may be correcting a turn at the very moment its scene gets written.
      const turns = [...read, ...sent];
      if (chat?.kind === 'edit' && !turns.some(t => t.id === chat.to && canEdit(t))) {
        chat = null;
        say('The dungeon master started on the scene before you saved your correction. Put it in your next turn.', true);
      }
      const key = JSON.stringify([game, all, id, seated, talk, sent, chat && [chat.to, chat.kind], hereRolls]);
      if (key === drawn) return;
      drawn = key;
      const wanted = seated && toRoll().includes(id) && !rolledHere(id) ? rollFor(id) : '';
      if (wanted !== prompted && !die.disabled) {
        if (wanted || rolled.textContent === prompted) rolled.textContent = wanted || 'When the dungeon master asks you for a roll, tap the die.';
        prompted = wanted;
      }
      board();
      dispatchEvent(new CustomEvent('table', { detail: seated ? game : null }));
      if (!seated) return;
      const busy = list(game?.background?.[id]), box = document.activeElement, typing = ['reply', 'edit'].includes(box?.id) && [box.id, box.selectionStart, box.selectionEnd];
      $('scenes').replaceChildren(...[
        game?.recap && (all || !rounds.length) && el('section', { className: 'round' }, el('h2', { textContent: 'The story so far' }), ...prose(game.recap)),
        ...(all ? rounds : rounds.slice(-1)).map(roundView),
        busy.length && el('section', { className: 'round' }, el('h2', { textContent: `While ${names[id]} was busy` }), el('ul', {}, ...busy.map(t => el('li', {}, ...rich(t)))))
      ].filter(Boolean));
      const field = $('reply') || $('edit');
      if (field && (typing || chat?.focus)) field.focus();
      if (field && typing && typing[0] === field.id) field.setSelectionRange(typing[1], typing[2]); // new talk arriving must not interrupt someone writing
      if (chat) chat.focus = false;
    };

    // Everyone's stats, with this device's own character first.
    const board = () => {
      const has = c => game?.party?.[c.id], mine = who();
      const cards = characters.filter(has).sort((a, b) => (b.id === mine) - (a.id === mine));
      $('board').hidden = !(open && seated && cards.length);
      $('mine').replaceChildren(...(open && seated && mine ? metersOf(game, mine, 'mine') : []));
      $('shared').replaceChildren(...array(game?.shared).map(s => el('div', {}, meter(`shared ${s?.name}`, game, s?.name, s?.value, s?.max, s?.last), el('p', { textContent: s?.about || '' }))));
      $('cards').replaceChildren(...cards.map(c => el('article', {}, el('img', { src: c.portraitStill || c.portrait, alt: '' }),
        el('div', {}, el('h3', { textContent: c.name }), ...metersOf(game, c.id, 'cards'), ...packOf(game, c.id, 'cards', 'h4')))));
      $('meaning').replaceChildren(...array(game?.stats).flatMap(s => [el('dt', { textContent: s?.name || '' }), el('dd', { textContent: s?.about || '' })]));
    };

    const seat = yes => {
      const arrived = yes && !seated && ['#notes', '#chat'].includes(location.hash);
      seated = yes;
      draw();
      if (arrived && location.hash === '#chat') fold(false);
      if (arrived) $(location.hash.slice(1)).scrollIntoView();
    };
    const refresh = async () => {
      if (asking) return;
      asking = true;
      try {
        const r = await call('api/table', {});
        if (r.error) { if (!seated) $('knock').textContent = r.error; }
        else {
          ({ table: game, heard, now, alertKey, talk = [], mail = {}, emoji = [] } = r);
          setChat(list(r.chat), r.earlier);
          $('knock').textContent = '';
          seat(true);
        }
      } catch { if (!seated) $('knock').textContent = 'No connection. Try again in a moment.'; }
      asking = false;
    };
    const visiting = () => open && seated && !$('play').hidden && !document.hidden;
    $('door').onsubmit = e => { e.preventDefault(); refresh(); };
    $('earlier').onclick = () => { all = true; draw(); };
    let going = 0; // the round someone asked to see
    const arrive = () => {
      if (!going) return;
      if (list(game?.rounds).at(-1)?.number !== going) all = true;
      draw();
      const scene = $(`round-${going}`);
      going = 0;
      scene?.scrollIntoView();
      scene?.focus({ preventScroll: true });
    };
    addEventListener('scene', e => {
      going = e.detail;
      if (location.hash === '#play') arrive(); else location.hash = '#play';
    });
    setInterval(() => { if (visiting()) refresh(); }, EVERY * 1000);
    document.addEventListener('visibilitychange', () => { if (visiting()) refresh(); });
    addEventListener('hashchange', () => setTimeout(() => { arrive(); if (visiting()) refresh(); }));
    fetch('api/act').then(r => r.ok ? r.json() : {}).catch(() => ({})).then(r => {
      open = !!r.ready;
      draw();
      if (!open) say('This box opens once the website is connected to the game.');
      else if (pass.value) refresh();
    });

    // The real number comes from the server. The browser only spins the die.
    const any = () => 1 + Math.floor(Math.random() * 20);
    die.addEventListener('click', async () => {
      if (open && !who()) {
        rolled.textContent = 'Choose who you are first, then roll.';
        form.elements.who[0].focus();
        return;
      }
      die.disabled = true;
      die.classList.add('rolling');
      rolled.textContent = 'Rolling…';
      const wanted = toRoll().includes(who()) && !rolledHere(who()), slot = `${list(game?.rounds).at(-1)?.number} ${who()}`;
      const spin = setInterval(() => { pip.textContent = any(); }, 70);
      const [reply] = await Promise.all([
        open ? post({ kind: 'roll' }).catch(() => ({ error: 'No connection, so that roll may not have counted. Look for it above in a minute before you try again.' })) : { roll: any() },
        new Promise(r => setTimeout(r, 1100))
      ]);
      clearInterval(spin);
      die.classList.remove('rolling');
      die.disabled = false;
      const n = reply.roll;
      pip.textContent = n || '?';
      const cheer = n === 20 ? 'A natural 20! ' : n === 1 ? 'A natural 1. Oh dear. ' : n ? `You rolled ${n}. ` : '';
      rolled.textContent = cheer + (reply.error || (!open ? 'Just for practice: rolls count once the website is connected to the game.' : wanted ? 'The dungeon master will use it.' : 'Nobody asked for a roll, so this one is just for fun.'));
      if (n && wanted && open) { hereRolls[slot] = n; draw(); }
    });

    form.addEventListener('submit', async e => {
      e.preventDefault();
      if (!open) return say('This box opens once the website is connected to the game.', true);
      send.disabled = true;
      say('Sending…');
      try {
        const text = words.value.trim(), asked = ask();
        const reply = await post({ kind: form.elements.kind.value, text });
        if (reply.error) say(reply.error, true);
        else {
          keep.set('draft', '');
          words.value = '';
          if (!asked && reply.id) { sent.push({ id: reply.id, who: who(), text }); draw(); }
          say(asked ? 'Asked. The answer will appear above in a few minutes.' : reply.id && list(game?.rounds).length ? 'Sent. You can still edit it above until the next scene is being written.' : 'Sent. This will say so when the dungeon master has it.');
          setTimeout(refresh, 25000);
        }
      } catch { say('No connection. Your words are still here, so try again in a moment.', true); }
      send.disabled = false;
    });

    const DONE = {
      join: 'You’re in. This page will catch up in a minute.', start: 'The dungeon master is setting the scene. Give it a few minutes.',
      skip: 'You’ll sit this round out.', away: 'Take your time. Send a turn when you’re back.', around: 'Rounds won’t wait for you now, but you can always join in.',
      wait: 'Rounds will wait for you again.', go: 'Asked to move on with whoever has taken a turn.'
    };
    const press = async (button, kind) => {
      button.disabled = true;
      const r = await post({ kind }).catch(() => ({ error: 'No connection. Try again in a moment.' }));
      say(r.error || DONE[kind], r.error);
      button.disabled = false;
      if (!r.error) setTimeout(refresh, 25000);
    };
    $('join').onclick = e => press(e.target, 'join');
    $('begin').onclick = e => press(e.target, 'start');
    for (const b of $('more').querySelectorAll('button')) b.onclick = () => press(b, b.dataset.kind);

    // Notes. The journal comes from the program and holds what a character wrote down in the story. A player's own
    // notes open with their secret word, which is kept only while the page is open unless they ask for more.
    const notebook = { word: {}, notes: {}, received: {}, mail: {}, editing: 0, dirty: false, drafts: {}, tried: {}, drawn: '' };
    const tellNotes = (text, bad) => { $('notesaid').textContent = text; $('notesaid').classList.toggle('bad', !!bad); };
    const day = at => new Date(at * 1000).toLocaleDateString([], { month: 'long', day: 'numeric' });
    const plain = t => String(t || '').split('\n').flatMap((x, i) => i ? [el('br'), x] : [x]);
    const askNotes = async (id, word, body) => {
      const r = await call('api/notes', { character: id, word, ...body }).catch(() => ({ error: 'No connection. Nothing is lost, so try again in a moment.' }));
      if (r.notes) {
        notebook.notes[id] = r.notes;
        notebook.received[id] = list(r.received);
        notebook.mail[id] = mail[id];
        keep.set('mail-' + id, mail[id] || '');
      }
      return r;
    };
    const compose = note => { // a note to correct, or nothing for a new one
      notebook.editing = note?.id || 0;
      notebook.dirty = false;
      $('notetext').value = note?.text || '';
      const to = note?.to || [];
      $('writenote').elements.to.value = to === 'party' ? 'party' : to.length ? 'some' : 'me';
      $('notereaders').replaceChildren(...characters.filter(c => c.id !== who()).map(c => el('label', { className: 'tick' },
        el('input', { type: 'checkbox', value: c.id, checked: to.includes(c.id) }), c.name)));
      $('notereaders').hidden = to === 'party' || !to.length;
      $('notelabel').textContent = notebook.editing ? 'Change your note' : 'New note';
      $('notecancel').hidden = !notebook.editing;
      if (note) $('notetext').focus();
    };
    const readers = () => {
      const { value } = $('writenote').elements.to;
      return value === 'some' ? [...$('notereaders').querySelectorAll(':checked')].map(x => x.value) : value === 'party' ? value : [];
    };
    const lockNotes = id => { delete notebook.word[id]; delete notebook.notes[id]; delete notebook.received[id]; keep.set('word-' + id, ''); };
    let writer = who();
    const journalOf = id => list(game?.journal?.[id]).filter(n => n?.text).toReversed();
    const entry = n => el('article', {}, n.title && el('h4', { textContent: n.title }), el('p', {}, ...plain(n.text)),
      list(game?.rounds).some(r => r?.number === n.round) ? el('button', { type: 'button', className: 'plain', textContent: `Go to round ${n.round}`, onclick: () => dispatchEvent(new CustomEvent('scene', { detail: n.round })) })
        : n.round > 0 && el('small', { textContent: `Round ${n.round}` }));
    const drawNotes = () => {
      const id = who(), shown = open && seated;
      $('notes').hidden = $('shortcuts').hidden = !shown;
      if (id !== writer) { // someone else is at this device now, so the last player's private notes go away
        if (writer && !keep.get('word-' + writer)) lockNotes(writer);
        if (notebook.dirty) notebook.drafts[writer] = { id: notebook.editing, text: $('notetext').value, to: readers() };
        writer = id;
        const draft = notebook.drafts[id];
        delete notebook.drafts[id];
        compose(draft);
        notebook.dirty = !!draft;
        $('noteword').value = '';
        $('claimnotes').hidden = true;
        tellNotes('');
      }
      if (!shown) return;
      if (id && !notebook.tried[id] && keep.get('word-' + id)) {
        notebook.tried[id] = true;
        openNotes(id, keep.get('word-' + id));
      }
      if (notebook.notes[id] && notebook.mail[id] !== mail[id]) { // someone sent a note while the notebook was open
        notebook.mail[id] = mail[id];
        askNotes(id, notebook.word[id], { action: 'list' }).then(drawNotes);
      }
      const news = id && !notebook.notes[id] && mail[id] && String(mail[id]) !== keep.get('mail-' + id);
      $('shortcuts').lastChild.textContent = news ? 'Your notes (someone sent you one)' : 'Your notes';
      const key = JSON.stringify([id, game?.journal, game?.rounds?.map(r => r?.number), notebook.notes[id], notebook.received[id], news]);
      if (key === notebook.drawn) return;
      notebook.drawn = key;
      const mine = notebook.notes[id], written = journalOf(id);
      $('notesfor').textContent = id ? `This is ${names[id]}’s notebook.${news ? ' Someone sent you a note. Open your notes to read it.' : ''}` : 'Choose who you are above to open your notebook.';
      $('journal').replaceChildren(...(written.length ? written.map(entry)
        : [el('p', { textContent: id ? `Nothing yet. When ${names[id]} writes something down in the story, the dungeon master puts it here.` : 'What your character writes down in the story appears here.' })]));
      $('unlocknotes').hidden = !id || !!mine;
      $('writenote').hidden = $('closenotes').hidden = !mine;
      $('received').replaceChildren(...list(mine && notebook.received[id]).map(n => el('article', { className: 'sent' }, el('h4', { textContent: `From ${names[n.who]}` }),
        el('p', {}, ...plain(n.text)), el('small', { textContent: `${day(n.at)}. Only you and the players ${names[n.who]} chose can read this.` }))));
      $('mynotes').replaceChildren(...list(mine).map(n => {
        const change = el('button', { type: 'button', className: 'plain', textContent: 'Edit', onclick: () => {
          if (notebook.dirty) return tellNotes('Save or clear what you’re writing first.', true);
          tellNotes('');
          compose(n);
        } });
        const drop = el('button', { type: 'button', className: 'plain', textContent: 'Delete' });
        drop.onclick = async () => {
          if (drop.textContent === 'Delete') { drop.textContent = 'Delete it for good?'; return; }
          drop.disabled = true;
          const r = await askNotes(id, notebook.word[id], { action: 'delete', id: n.id });
          drop.disabled = false;
          tellNotes(r.error || 'Deleted.', r.error);
          if (!r.error) { forget({ kind: 'note', id: n.id }); if (notebook.editing === n.id) compose(); }
          drawNotes();
        };
        return el('article', {}, el('p', {}, ...(n.lost ? ['This note was locked with an older key, so it can’t be opened.'] : plain(n.text))),
          el('small', { textContent: `${day(n.at)}. ${n.to === 'party' ? 'On the party table' : n.to.length ? `You sent this to ${and(n.to)}` : 'Only you can read this'}.` }), !n.lost && change, drop);
      }));
      const theirs = characters.filter(c => c.id !== id).map(c => [c, journalOf(c.id)]).filter(([, wrote]) => wrote.length);
      const unfolded = new Set([...$('partynotes').querySelectorAll('details[open]')].map(d => d.dataset.who));
      $('partynotes').replaceChildren(...(theirs.length ? [el('h3', { textContent: 'What the others wrote down in the story' }), ...theirs.map(([c, wrote]) => {
        const d = el('details', { open: unfolded.has(c.id) }, el('summary', { textContent: `${c.name} (${wrote.length})` }), ...wrote.map(entry));
        d.dataset.who = c.id;
        return d;
      })] : []));
    };
    const openNotes = async (id, word, remember, action = 'list') => {
      const r = await askNotes(id, word, { action });
      if (id !== who()) { delete notebook.notes[id]; return; }
      $('claimnotes').hidden = r.claimed !== false;
      if (r.error) tellNotes(r.error, true);
      else if (!r.claimed) tellNotes(`Nobody has opened ${names[id]}’s notes before. They’ll lock to the word you just made up: “${word}”. Write it down. It opens ${names[id]}’s character page too. Is it right?`);
      else {
        notebook.word[id] = word;
        if (remember) keep.set('word-' + id, word);
        $('noteword').value = '';
        tellNotes('');
      }
      drawNotes();
    };
    const holding = async (form, work) => {
      const button = form.querySelector('button');
      button.disabled = true;
      await work();
      button.disabled = false;
    };
    $('unlocknotes').onsubmit = e => {
      e.preventDefault();
      holding(e.target, () => openNotes(who(), $('noteword').value.trim(), $('noteremember').checked));
    };
    $('claimnotes').onclick = () => holding($('unlocknotes'), () => openNotes(who(), $('noteword').value.trim(), $('noteremember').checked, 'claim'));
    $('noteword').oninput = () => { $('claimnotes').hidden = true; };
    $('noteto').onchange = () => { $('notereaders').hidden = $('writenote').elements.to.value !== 'some'; };
    $('writenote').onsubmit = e => {
      e.preventDefault();
      const to = readers();
      if (!to.length && e.target.elements.to.value === 'some') return tellNotes('Choose at least one player to send it to.', true);
      holding(e.target, async () => {
        const id = who(), text = $('notetext').value, changed = notebook.editing;
        const r = await askNotes(id, notebook.word[id], { action: 'save', id: changed, text, to });
        if (id !== who()) return;
        if (r.error) {
          if (r.status === 404) { notebook.editing = 0; $('notelabel').textContent = 'New note'; $('notecancel').hidden = true; }
          return tellNotes(r.error, true);
        }
        compose();
        tellNotes(to === 'party' ? 'Saved, and on the party table.' : to.length ? `Saved, and sent to ${and(to)}.` : 'Saved. Only you can read it.');
        drawNotes();
        if (to === 'party' || changed) refresh();
      });
    };
    $('notetext').oninput = () => { notebook.dirty = $('notetext').value.trim() !== ''; };
    $('notecancel').onclick = () => { compose(); tellNotes(''); };
    $('closenotes').onclick = () => {
      if (notebook.dirty) return tellNotes('Save or clear what you’re writing first.', true);
      lockNotes(who());
      compose();
      tellNotes('Locked. You’ll need your secret word to open them again.');
      drawNotes();
    };
    addEventListener('beforeunload', e => { if (notebook.dirty) e.preventDefault(); });
    compose();

    // The party table: chat, the notes shared with everyone and Discord's table talk, oldest first.
    // The server sends the newest messages with the table. Older ones come when someone asks for them.
    const FEW = 8, STEP = 20;
    const table = { all: new Map(), earlier: false, shown: FEW, found: null, folded: keep.get('folded') === 'yes', drawn: '', seen: false };
    const keyOf = x => x.kind + x.id;
    const byTime = (a, b) => a.at - b.at;
    const setChat = (newest, earlier) => {
      if (!newest.some(x => table.all.has(keyOf(x)))) table.all.clear(); // so much is new that there may be a gap
      const from = newest[0]?.at ?? 0;
      for (const [k, x] of table.all) if (x.at >= from) table.all.delete(k);
      if (!table.all.size) table.earlier = !!earlier;
      for (const x of newest) table.all.set(keyOf(x), x);
    };
    const askChat = body => call('api/table', { character: who(), ...body }).catch(() => ({ error: 'No connection. Nothing is lost, so try again in a moment.' }));
    const marked = (text, words) => {
      const sought = words.split(/\s+/).filter(Boolean).map(x => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
      return sought.length ? String(text).split(new RegExp(`(${sought.join('|')})`, 'gi')).flatMap((x, i) => i % 2 ? [el('mark', { textContent: x })] : plain(x)) : plain(text);
    };
    const drawChat = () => {
      const id = who(), { found, folded } = table;
      $('chat').hidden = !(open && seated);
      if ($('chat').hidden) return;
      $('foldchat').setAttribute('aria-expanded', !folded);
      $('chatbody').hidden = folded;
      $('linked').hidden = !Array.isArray(game?.chat);
      const everything = [...table.all.values()].filter(x => names[x.who]).sort(byTime);
      if (table.seen && !document.hidden) keep.set('table', Math.max(0, ...everything.map(x => x.at)));
      const fresh = everything.filter(x => x.who !== id && x.at > Number(keep.get('table'))).length;
      $('shortcuts').firstChild.textContent = fresh ? `Party table (${fresh} new)` : 'Party table';
      $('chatnews').hidden = !folded || !fresh;
      $('chatnews').textContent = `${fresh} new ${fresh === 1 ? 'message' : 'messages'}`;
      const key = JSON.stringify([id, table.shown, table.earlier, found, everything]);
      if (key === table.drawn) return;
      table.drawn = key;
      $('clearchat').hidden = !found;
      $('morefound').hidden = !found?.earlier;
      $('olderchat').hidden = !!found || (everything.length <= table.shown && !table.earlier);
      $('fewerchat').hidden = !!found || table.shown === FEW;
      $('chatfound').textContent = !found ? '' : found.list.length ? `${found.list.length}${found.earlier ? ' or more' : ''} ${found.list.length === 1 && !found.earlier ? 'message' : 'messages'} with “${found.words}”, newest first.` : `No messages with “${found.words}”.`;
      const showing = found ? found.list : everything.slice(-table.shown);
      $('chatter').replaceChildren(...(showing.length || found ? showing.map(x => {
        const c = characters.find(y => y.id === x.who), note = x.kind === 'note';
        const drop = x.who === id && x.kind === 'chat' && el('button', { type: 'button', className: 'plain', textContent: 'Delete' });
        if (drop) drop.onclick = async () => {
          if (drop.textContent === 'Delete') { drop.textContent = 'Delete it for good?'; return; }
          drop.disabled = true;
          if (!(await sayChat({ chat: 'remove', id: x.id })).error) forget(x);
          drop.disabled = false;
        };
        return el('div', { className: note ? 'said shared' : 'said' }, c && el('img', { src: c.portraitStill || c.portrait, alt: '' }),
          el('div', {}, el('b', { textContent: note ? `${names[x.who]} shared a note` : names[x.who] }), el('p', {}, ...marked(x.text, found?.words || '')),
            el('small', { textContent: new Date(x.at * 1000).toLocaleString([], { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) + (x.kind === 'discord' ? ', in Discord' : '') }), drop));
      }) : [el('p', { textContent: 'Nobody has said anything yet.' })]));
    };
    const forget = x => {
      table.all.delete(keyOf(x));
      if (table.found) table.found.list = table.found.list.filter(y => keyOf(y) !== keyOf(x));
      drawChat();
    };
    const sayChat = async body => {
      const r = await askChat(body);
      if (r.chat) setChat(r.chat, r.earlier);
      $('chatsaid').textContent = r.error || '';
      drawChat();
      return r;
    };
    const waiting = async (button, work) => {
      button.disabled = true;
      await work();
      button.disabled = false;
    };
    const fold = folded => { table.folded = folded; drawChat(); };
    $('foldchat').onclick = () => { fold(!table.folded); keep.set('folded', table.folded ? 'yes' : ''); };
    $('olderchat').onclick = () => waiting($('olderchat'), async () => {
      const wanted = table.shown + STEP;
      if (table.all.size < wanted && table.earlier) {
        const r = await askChat({ chat: 'find', before: Math.min(...[...table.all.values()].map(x => x.at)) });
        $('chatfound').textContent = r.error || '';
        if (r.error) return;
        for (const x of r.chat) if (!table.all.has(keyOf(x))) table.all.set(keyOf(x), x);
        table.earlier = r.earlier;
      }
      table.shown = wanted;
      drawChat();
    });
    $('fewerchat').onclick = () => { table.shown = FEW; drawChat(); $('chat').scrollIntoView(); };
    const endSearch = () => { table.found = null; $('chatwords').value = ''; drawChat(); };
    $('clearchat').onclick = endSearch;
    $('chatwords').oninput = () => { if (table.found && !$('chatwords').value) endSearch(); };
    const search = async (words, before) => {
      const r = await askChat({ chat: 'find', words, before });
      if (r.error) { $('chatfound').textContent = r.error; return; }
      const had = before ? table.found.list : [];
      table.found = { words, earlier: r.earlier, list: [...had, ...r.chat.reverse().filter(x => names[x.who] && !had.some(y => keyOf(y) === keyOf(x)))] };
      drawChat();
    };
    $('findchat').onsubmit = e => {
      e.preventDefault();
      const words = $('chatwords').value.trim();
      if (words) holding(e.target, () => search(words)); else endSearch();
    };
    $('morefound').onclick = () => waiting($('morefound'), () => search(table.found.words, table.found.list.at(-1).at));
    $('chatform').onsubmit = e => {
      e.preventDefault();
      if (!who()) { $('chatsaid').textContent = 'Choose who you are above first.'; return; }
      holding(e.target, async () => {
        if ((await sayChat({ chat: 'say', text: $('chattext').value })).error) return;
        $('chattext').value = '';
        if (table.found) endSearch();
      });
    };
    addEventListener('hashchange', () => { if (location.hash === '#chat') fold(false); });
    new IntersectionObserver(([x]) => { table.seen = x.isIntersecting; drawChat(); }).observe($('chatform'));

    // Alerts use the browser's own push service, so there is no address or number to give.
    const bell = $('bell'), rang = $('rang');
    const can = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
    const current = async () => (await navigator.serviceWorker.getRegistration())?.pushManager.getSubscription();
    const label = on => { bell.textContent = on ? 'Turn off alerts' : 'Turn on alerts'; };
    if (can) current().then(s => label(!!s)).catch(() => {});
    else {
      bell.hidden = true;
      rang.textContent = /iPhone|iPad/.test(navigator.userAgent) ? 'On an iPhone or iPad, first use Share, then Add to Home Screen, and open the game from there.' : 'This browser can’t show alerts.';
    }
    bell.onclick = async () => {
      if (!who()) { rang.textContent = 'Choose who you are first.'; return; }
      bell.disabled = true;
      try {
        const old = await current();
        if (old) {
          await call('api/table', { alerts: 'off', endpoint: old.endpoint });
          await old.unsubscribe();
          label(false);
          rang.textContent = 'Alerts are off on this device.';
        } else if (await Notification.requestPermission() !== 'granted') rang.textContent = 'Alerts are blocked for this site. You can allow them in the browser’s settings.';
        else {
          await navigator.serviceWorker.register('sw.js');
          const worker = await navigator.serviceWorker.ready;
          const key = Uint8Array.from(atob(alertKey.replace(/-/g, '+').replace(/_/g, '/')), x => x.charCodeAt(0));
          const s = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
          const r = await call('api/table', { alerts: 'on', endpoint: s.endpoint, character: who() });
          if (r.error) await s.unsubscribe();
          label(!r.error);
          rang.textContent = r.error || `This device will hear about ${names[who()]}’s news.`;
        }
      } catch (e) { console.error(e); rang.textContent = 'Alerts couldn’t be turned on here. Try again, or use another browser.'; }
      bell.disabled = false;
    };
  };

  // A character's page: what the dungeon master sees in them, and the player's own words.
  // Everything typed by a player or written by the program goes in as plain text.
  const paragraphs = t => t.split(/\n\s*\n/).map(x => el('p', { textContent: x.trim() }));

  const pages = w => {
    const page = $('page'), title = document.title, made = {};
    let sheets = {}, open = false, dirty = false, game = null;
    const loaded = fetch('api/sheets').then(r => r.ok ? r.json() : {}).catch(() => ({})).then(r => { sheets = r.sheets || {}; open = !!r.open; });

    const words = (c, box) => {
      const said = sheets[c.id]?.words || {};
      const answered = w.questions.filter(q => said[q.id]);
      box.replaceChildren(...(answered.length
        ? answered.map(q => el('section', {}, el('h3', { textContent: q.ask }), ...paragraphs(said[q.id])))
        : [el('p', { textContent: `${c.name}’s player hasn’t written anything here yet.` })]));
    };

    const editor = (c, box) => {
      const id = n => `${c.id}-${n}`;
      const note = el('p', { className: 'note', role: 'status' });
      const say = (t, bad) => { note.textContent = t; note.classList.toggle('bad', !!bad); };
      const field = (n, label, hint, props) => [el('label', { htmlFor: id(n), textContent: label }), hint && el('small', { textContent: hint }),
        el(props.type ? 'input' : 'textarea', { id: id(n), ...props })].filter(Boolean);
      const send = async body => {
        try {
          const r = await fetch('api/sheet', { method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ character: c.id, password: $(id('family')).value, word: $(id('word')).value, ...body }) });
          const reply = await r.json();
          if (r.ok) keep.set('password', $(id('family')).value);
          return r.ok ? reply : { error: reply.error };
        } catch { return { error: 'No connection. Nothing is lost, so try again in a moment.' }; }
      };
      const unlock = el('form', {},
        ...field('family', 'Family password', '', { type: 'password', autocomplete: 'off', required: true, value: keep.get('password') }),
        ...field('word', 'Your own secret word', 'At least 6 characters. The first time, make one up. It keeps this page yours, so don’t share it.', { type: 'password', autocomplete: 'off', required: true, minLength: 6 }),
        el('button', { className: 'big', textContent: 'Open my page' }));
      const write = el('form', { hidden: true },
        el('p', { className: 'warn', textContent: 'Anyone can read this page. Write about your character, not your real life.' }),
        ...w.questions.flatMap(q => field(q.id, q.ask, q.hint, { rows: 3, maxLength: 1200 })),
        ...field('secret', 'Only the dungeon master sees this', 'A secret, a wish for the story, or something to avoid. It never appears on this page or in Discord.', { rows: 3, maxLength: 2000 }),
        el('button', { className: 'big', textContent: 'Save my page' }));
      const busy = (form, on) => { form.querySelector('button').disabled = on; };
      unlock.onsubmit = async e => {
        e.preventDefault();
        busy(unlock, true);
        const r = await send({ action: 'open' });
        busy(unlock, false);
        if (r.error) return say(r.error, true);
        for (const q of w.questions) $(id(q.id)).value = r.words[q.id] || '';
        $(id('secret')).value = r.secret;
        if (!r.notes) for (const x of [$(id('secret')), $(id('secret')).previousSibling, $(id('secret')).previousSibling.previousSibling]) x.hidden = true;
        unlock.hidden = true;
        write.hidden = false;
        say(r.claimed ? '' : `You’re the first to open this page. When you save, it locks to the secret word you just made up: “${$(id('word')).value.trim()}”. Write it down.`);
      };
      write.oninput = () => { dirty = true; };
      write.onsubmit = async e => {
        e.preventDefault();
        busy(write, true);
        say('Saving…');
        const r = await send({ action: 'save', words: Object.fromEntries(w.questions.map(q => [q.id, $(id(q.id)).value])), secret: $(id('secret')).value });
        busy(write, false);
        if (r.error) return say(r.error, true);
        dirty = false;
        sheets[c.id] = { words: r.words };
        words(c, box);
        say('Saved. The dungeon master will read it before the next scene.');
      };
      return el('div', { className: 'editor' }, unlock, note, write);
    };

    const build = c => {
      const art = el('div', { className: 'art' });
      art.style.setProperty('--c', c.colour);
      if (c.portrait) art.append(picture(c.portrait, c.portraitStill, `Portrait of ${c.name}`));
      // Stats show only on a device that has given the family password.
      const carried = el('div', { className: 'band carried', hidden: true });
      const carry = () => {
        const meters = metersOf(game, c.id, 'page');
        carried.hidden = !game?.party?.[c.id];
        if (!carried.hidden) carried.replaceChildren(el('h2', { textContent: 'Right now' }), ...meters, ...packOf(game, c.id, 'page', 'h3'),
          el('p', { className: 'small', textContent: 'The dungeon master keeps this up to date. Only people with the family password see it.' }));
      };
      addEventListener('table', carry);
      carry();
      const you = w.portraits[c.id], box = el('div', { className: 'words' });
      const change = el('button', { type: 'button', className: 'big', textContent: `I play ${c.name}: write or change this` });
      change.onclick = async () => {
        change.disabled = true;
        await loaded;
        if (!open) change.replaceWith(el('p', { className: 'note', textContent: 'Players can write here once the website is live.' }));
        else { const form = editor(c, box); change.replaceWith(form); form.querySelector('input').focus(); }
      };
      loaded.then(() => words(c, box));
      return [
        el('div', { className: 'band sheettop' }, art, el('div', {},
          el('a', { href: '#party', textContent: 'Back to the party' }), el('h1', { textContent: c.name }), el('b', { textContent: c.role }),
          el('h2', { textContent: 'Who you are in this world' }),
          ...(you ? paragraphs(you) : [el('p', { textContent: c.about }), el('p', { textContent: 'The dungeon master will write more here as the story gets to know you.' })]),
          c.companion && el('p', { className: 'pal', textContent: c.companion }),
          c.companionArt && el('figure', {}, picture(`art/character/${slug(c.companionArt.name)}.webp`, '', c.companionArt.alt)),
          c.action && el('figure', {}, picture(c.action.image, c.action.still, c.action.alt)))),
        carried,
        el('div', { className: 'band inwords' }, el('h2', { textContent: 'In your words' }), box, change)
      ];
    };

    addEventListener('table', e => { game = e.detail; }, { capture: true });
    const route = () => {
      const c = w.characters.find(x => '#' + x.id === location.hash);
      const spot = ['#notes', '#chat'].find(x => x === location.hash)?.slice(1), table = spot || location.hash === '#play', was = $('home').hidden;
      page.hidden = !c;
      $('play').hidden = !table;
      $('home').hidden = $('top').hidden = !!c || table;
      document.title = c ? `${c.name} · ${title}` : table ? `Play · ${title}` : title;
      if (c) {
        page.replaceChildren(...(made[c.id] ||= build(c))); // kept, so going back never loses typing
        scrollTo(0, 0);
      } else if (spot && !$(spot).hidden) $(spot).scrollIntoView();
      else if (table) scrollTo(0, 0);
      else if (was) $(location.hash.slice(1))?.scrollIntoView();
    };
    addEventListener('hashchange', route);
    addEventListener('beforeunload', e => { if (dirty) e.preventDefault(); });
    route();
  };

  const start = w => {
    pages(w);
    play(w.characters, [...(w.met || []), ...(w.companions || []), ...w.characters.map(c => c.companionArt).filter(Boolean)]); // whose pictures the mini-map can use
    for (const n of document.querySelectorAll('[data-needs]')) n.hidden = !(w[n.dataset.needs] || []).length;

    $('heroes').append(...w.characters.map(c => {
      const art = el('div', { className: 'art' });
      art.style.setProperty('--c', c.colour);
      if (c.portrait) art.append(picture(c.portrait, c.portraitStill, `Portrait of ${c.name}`));
      else {
        art.innerHTML = `<svg viewBox="0 0 300 400" aria-hidden="true">${EMBLEMS[c.id] || ''}</svg>`;
        art.append(el('em', { textContent: c.portraitNote || 'Portrait to come' }));
      }
      return el('a', { className: 'who', href: '#' + c.id }, art, el('h3', { textContent: c.name }), el('b', { textContent: c.role }),
        el('p', { textContent: c.about }), c.companion && el('p', { className: 'pal', textContent: c.companion }));
    }));

    // Pins use real coordinates, so a new place only needs lat and lon.
    const b = w.bounds;
    let now = 0;
    const at = p => [(p.lon - b.west) / (b.east - b.west) * 100, (b.north - p.lat) / (b.north - b.south) * 100];
    // Landmark pictures and other scenery sit on the map and grow as it zooms.
    // A place's picture stays faint until the party has been there or it is chosen.
    const scene = (p, src) => {
      const img = el('img', { alt: '', draggable: false, src });
      const [x, y] = at(p.artAt || p);
      Object.assign(img.style, { left: x + '%', top: y + '%', width: (p.artWidth || 12) + '%' });
      $('scenery').append(img);
      return img;
    };
    (w.scenery || []).forEach(s => scene(s, s.image));
    const marks = w.places.map(p => {
      const img = p.art && scene(p, p.art);
      if (img) img.onerror = () => { img.remove(); p.art = ''; if (p === w.places[now]) $('place').querySelector('img')?.remove(); };
      return img;
    });

    const pins = w.places.map((p, i) => {
      const [x, y] = at(p);
      const n = el('button', { type: 'button', className: 'pin' + (p.visited ? ' visited' : '') + (x > 78 || p.label === 'left' ? ' left' : ''), onclick: () => show(i) }, el('span', { textContent: p.name }));
      n.style.left = Math.min(95, Math.max(5, x)) + '%'; // clear of the painted frame
      n.style.top = Math.min(95, Math.max(5, y)) + '%';
      return n;
    });
    $('pins').append(...pins);

    const show = i => {
      now = (i + w.places.length) % w.places.length;
      const p = w.places[now];
      pins.forEach((n, k) => n.setAttribute('aria-pressed', k === now));
      marks.forEach((m, k) => m && m.classList.toggle('faint', !(w.places[k].visited || k === now)));
      const clear = w.places.filter((q, k) => q.visited || k === now).map(q => {
        const [x, y] = at(q);
        return `radial-gradient(circle at ${x}% ${y}%,#000 12%,transparent 27%)`;
      }).join(',');
      $('found').style.webkitMaskImage = $('found').style.maskImage = clear;
      $('place').replaceChildren(...[
        p.art && el('img', { src: p.art, alt: '' }),
        el('small', { textContent: p.visited ? 'Visited by the party' : 'Known from the old maps' }),
        el('h3', { textContent: p.name }), el('p', { textContent: p.about }),
        el('div', {}, el('button', { type: 'button', id: 'prev', textContent: 'Previous', onclick: () => step(-1, 'prev') }),
          el('button', { type: 'button', id: 'next', textContent: 'Next place', onclick: () => step(1, 'next') }))].filter(Boolean));
      if (zoom.z > 1) zoom.centre(...at(p));
    };
    const step = (d, id) => { show(now + d); $(id).focus({ preventScroll: true }); };
    if (pins.length) show(0);

    // Pictures named after a chapter's title or a character's name show up by themselves.
    const art = (kind, name, alt, width, height, still) => {
      if (!slug(name)) return null;
      const img = el('img', { alt, loading: 'lazy', width, height, src: `art/${kind}/${slug(name)}.webp` });
      img.onerror = () => img.remove();
      return still ? el('picture', {}, el('source', { srcset: `art/${kind}/${slug(name)}-still.webp`, media: '(prefers-reduced-motion: reduce)' }), img) : img;
    };
    $('folk').append(...(w.met || []).map(m => el('article', {}, art('character', m.name, `Portrait of ${m.name}`, 720, 960, m.still),
      el('div', {}, el('h3', { textContent: m.name }), m.role && el('b', { textContent: m.role }), m.about && el('p', { textContent: m.about })))));
    $('chapters').append(...(w.story || []).map(s => el('article', {}, s.title && el('h3', { textContent: s.title }), art('scene', s.title, `An illustration of “${s.title}”`, 1200, 800),
      ...s.text.split(/\n\s*\n/).map(t => el('p', { textContent: t.trim() })),
      // More pictures of the same chapter come after its text.
      ...(w.moments || []).filter(m => slug(m.chapter) === slug(s.title)).map(m => el('figure', {}, art('scene', m.title, m.alt || m.caption, 1200, 800, m.still), el('figcaption', { textContent: m.caption }))))));
    $('pics').append(...(w.gallery || []).map(g => el('figure', { className: g.wide ? 'wide' : '' }, picture(g.image, g.still, g.caption), el('figcaption', { textContent: g.caption }))));
  };

  // The program's file may be missing, or wrong in places. Keep only what makes sense.
  const merge = (w, p) => {
    const list = v => Array.isArray(v) ? v.filter(x => x && typeof x === 'object') : [];
    const text = v => typeof v === 'string' ? v.trim() : '';
    const b = w.bounds;
    const visited = Array.isArray(p?.visited) ? p.visited : [];
    const places = w.places.map(q => visited.includes(q.id) ? { ...q, visited: true } : q);
    for (const q of list(p?.places)) {
      const inside = q.lat <= b.north && q.lat >= b.south && q.lon >= b.west && q.lon <= b.east;
      if (text(q.id) && text(q.name) && inside && !places.some(o => o.id === q.id)) {
        const place = { id: q.id, name: text(q.name), about: text(q.about), lat: q.lat, lon: q.lon, visited: true };
        // A picture named after the place shows up by itself, above the pin or below it near the top edge.
        if (/^[a-z0-9-]+$/.test(q.id)) {
          const gap = (b.north - b.south) * .1;
          place.art = `art/map/${q.id}.webp`;
          place.artAt = { lat: q.lat + (q.lat + 2 * gap > b.north ? -gap : gap), lon: q.lon };
        }
        places.push(place);
      }
    }
    const story = list(p?.story).map(c => ({ title: text(c.title), text: text(c.text) })).filter(c => c.text);
    const portraits = Object.fromEntries(Object.entries(p?.portraits || {}).map(([id, v]) => [id, text(v)]));
    return { ...w, places, portraits, story: [...(w.story || []), ...story] };
  };

  const load = file => fetch(file, { cache: 'no-cache' }).then(r => r.ok ? r.json() : Promise.reject(r.status));
  Promise.all([load('data/world.json'), load('data/progress.json').catch(() => null), load('data/items.json').catch(() => null)])
    .then(([w, p, i]) => { items = i; return start(merge(w, p)); }).catch(e => { console.error(e); fail(); });
}
