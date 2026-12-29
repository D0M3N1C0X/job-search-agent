/* The CV for one posting: the person's own, with what the posting asks for first. Which lines answer it, the order and
   the language of the dates, the engine says by rule (jsa/tailor.py); what stays, goes or is said better, the person does.

   Nothing of it is kept on the device or sent. A draft lives in `S.resumes` while the page is open, because it is the CV:
     {id, p, parts, name, contact, headline, summary, roles, skills, asked, education, languages, certificates}
   where every part is {text, from, on, said}: `text` as the CV has it, `from` the language it is still in when that is not
   the application's, `said` the person's own words for it, or null.

   JSA_RESUME.pages(words, page)   how many pages that many words take, from one up
   JSA_RESUME.file(draft)          what the Word file is made of, from the parts that are on
   JSA_RESUME.make(tools)          the screen, with app.js's own helpers: {open(id, posting, language), unsaved()} */
(function () {
'use strict';

const words = (item) => (item.said ?? item.text).replace(/\s+/g, ' ').trim();
const untold = (item) => Boolean(item.from && (item.said == null || item.said.trim() === item.text));
const pages = (count, page) => Math.max(1, Math.ceil(count / page - 0.1));

function file(draft) {
  const on = (list) => list.filter((x) => x.on && words(x)).map(words);
  return {
    language: draft.parts.language, name: draft.name.trim(), contact: draft.contact.trim(),
    headline: words(draft.headline), summary: draft.summary.on ? words(draft.summary) : '',
    skills: [...on(draft.skills), ...on(draft.asked)],
    roles: draft.roles.filter((r) => r.on).map((r) => ({title: words(r), company: r.company, location: r.location, dates: r.dates, lines: on(r.lines)})),
    education: draft.education.filter((x) => x.on).map((x) => ({title: [words(x), x.grade].filter(Boolean).join(', '), where: x.where, date: x.date})),
    languages: on(draft.languages), certifications: on(draft.certificates),
  };
}

function make({$, el, T, S, I18N, num, icon, askOf, ask, settings, language, takeTurns, back, signature, refused, accept, download, fileName, showDialog}) {
  const LANGS = ['it', 'en'];
  const keyOf = (lang, id) => `${S.side} ${lang} ${id}`;
  const item = (text, from = '', on = true) => ({text, from, on, said: null});

  function tongue(code, lang) {
    try {
      const name = new Intl.DisplayNames([lang], {type: 'language'}).of(code) || code;
      return name[0].toUpperCase() + name.slice(1);
    } catch { return code; }
  }

  function begin(id, p, parts, before = null) {
    const {sender} = parts, said = signature();
    return {id, p, parts, touched: Boolean(before && before.touched), kept: false,
      name: said.name ?? sender.name, contact: said.contact ?? [sender.location, sender.email, sender.phone].filter(Boolean).join(' · '),
      headline: item(parts.headline.text, parts.headline.from),
      summary: item(parts.summary.text, parts.summary.from, Boolean(parts.summary.text)),
      roles: parts.roles.map((r) => ({...item(r.said_title, r.from), was: r.title, company: r.company, location: r.location,
        dates: [r.start, r.end].filter(Boolean).join(' – '), lines: r.lines.map((l) => ({...item(l.text, l.from, l.on), why: l.why}))})),
      skills: parts.skills.map((s) => ({...item(s.text, s.from), said: s.said || null, asked: s.asked})),
      asked: parts.not_said.map((s) => item(s, '', false)),
      education: parts.education.map((e) => ({...item(e.text, e.from), where: e.where, grade: e.grade, date: e.date})),
      languages: parts.languages.map((l) => item(`${tongue(l.code, parts.language)}: ${l.level === 'native' ? I18N[parts.language].level_native : l.level}`)),
      certificates: parts.certifications.map((c) => item(c.text, c.from))};
  }

  const everything = (draft) => [draft.headline, draft.summary, ...draft.skills, ...draft.roles.flatMap((r) => (r.on ? [r, ...r.lines] : [])), ...draft.education, ...draft.certificates];
  const left = (draft) => everything(draft).filter((x) => x.on && x.text && untold(x));

  async function open(id, p, lang = null) {
    const parts = await askOf('resume', {id, settings: settings(), language: lang || S.resumeLang[id] || null});
    if (!parts) return;
    const key = keyOf(parts.language, id);
    const before = S.resumes[key];
    if (!before || (!before.parts.has_cv && parts.has_cv)) S.resumes[key] = begin(id, p, parts, before);
    S.resumeLang[id] = parts.language;
    show(S.resumes[key]);
  }

  function show(draft) {
    $('#d-body').replaceChildren(...view(draft));
    if (draft.parts.has_cv) draw(draft);
    showDialog();
    takeTurns(['resume_tab_write', 'resume_tab_read'], T('resume_tabs'), draft.parts.has_cv);
    $('#d-title').focus();
  }

  /* ---------------------------------------------------------- the parts */
  function view(draft) {
    const {id, p, parts} = draft;
    const lang = parts.language;
    const changed = () => { draft.touched = true; draft.kept = false; draw(draft); };
    let n = 0;

    // One thing of the CV to take or leave, with its words to change behind a button: a page of open boxes is a form.
    const choice = (x, {why = [], up = null, note = ''} = {}) => {
      n += 1;
      const key = `r-${n}`;
      const label = el('label', {for: key, lang: untold(x) ? x.from : lang, text: words(x)});
      const waits = el('span', {class: 'l-tongue', hidden: !untold(x), text: x.from ? T('resume_still_in', {lang: language(x.from)}) : ''});
      const box = el('textarea', {id: `${key}-t`, rows: '2', hidden: true, lang, 'aria-label': T('resume_words_of', {line: x.text}), oninput: (e) => {
        x.said = e.target.value;
        label.textContent = words(x) || x.text;
        waits.hidden = !untold(x);
        changed();
      }});
      box.value = words(x);
      const edit = el('button', {type: 'button', class: 'as-link r-edit', 'aria-expanded': 'false', 'aria-controls': `${key}-t`, onclick: () => {
        box.hidden = !box.hidden;
        edit.setAttribute('aria-expanded', String(!box.hidden));
        if (!box.hidden) box.focus();
      }}, T('resume_edit'), el('span', {class: 'visually-hidden', text: `: ${x.text}`}));
      return el('li', {class: 'choice'}, el('input', {type: 'checkbox', id: key, checked: x.on, onchange: (e) => { x.on = e.target.checked; changed(); }}), label,
        el('div', {class: 'small'}, note ? el('span', {text: note}) : null, why.length ? el('span', {class: 'r-why', text: T('resume_why', {list: why.join(', ')})}) : null, waits,
          el('span', {class: 'r-do'}, edit, up ? el('button', {type: 'button', class: 'as-link r-up', onclick: up}, T('resume_up'), el('span', {class: 'visually-hidden', text: `: ${x.text}`})) : null)),
        box);
    };
    const part = (key, help, ...content) => el('section', {class: 'part', 'aria-labelledby': `r-h-${key}`},
      el('h3', {id: `r-h-${key}`, text: T(`resume_${key}_h`)}), help ? el('p', {class: 'small', text: help}) : null, content);
    const field = (key, value, onvalue, attrs = {}) => {
      const input = el('input', {type: 'text', id: `r-${key}`, autocomplete: 'off', ...attrs, oninput: (e) => { onvalue(e.target.value); changed(); }});
      input.value = value;
      return el('div', {class: 'r-field'}, el('label', {for: `r-${key}`, text: T(`resume_${key}`)}), input);
    };
    const list = (items) => el('ul', {class: 'choices'}, items);

    // The lines of one job. A line moved up is drawn again where it went, and keeps the focus.
    const role = (r) => {
      const lines = list([]);
      const fill = (focus = -1) => {
        lines.replaceChildren(...r.lines.map((x, i) => choice(x, {why: x.why, up: i ? () => {
          [r.lines[i - 1], r.lines[i]] = [r.lines[i], r.lines[i - 1]];
          changed();
          fill(i - 1);
        } : null})));
        if (focus >= 0) (lines.children[focus].querySelector('.r-up') || lines.children[focus].querySelector('input')).focus();
      };
      fill();
      n += 1;
      const key = `r-${n}`;
      const title = el('input', {type: 'text', id: `${key}-title`, autocomplete: 'off', lang, 'aria-label': T('resume_title_of', {title: r.was}), oninput: (e) => { r.said = e.target.value; changed(); }});
      title.value = words(r);
      const body = el('div', {class: 'r-role-in', hidden: !r.on}, title, r.lines.length ? lines : el('p', {class: 'small', text: T('resume_no_lines')}));
      return el('div', {class: 'r-role'}, el('div', {class: 'r-role-top'},
        el('input', {type: 'checkbox', id: key, checked: r.on, onchange: (e) => { r.on = e.target.checked; body.hidden = !r.on; changed(); }}),
        el('label', {for: key}, el('strong', {text: r.was}), el('span', {class: 'small', text: [r.company, r.dates].filter(Boolean).join(', ')}))), body);
    };

    // A skill is a word: a chip to press, the ones the posting names marked, and those in another language too.
    const chip = (x, mark = false) => el('button', {type: 'button', class: `r-chip${mark ? ' asked' : ''}${untold(x) ? ' still' : ''}`, 'aria-pressed': String(x.on), onclick: (e) => {
      x.on = !x.on;
      e.currentTarget.setAttribute('aria-pressed', String(x.on));
      changed();
    }}, el('span', {lang: untold(x) ? x.from : null, text: words(x)}), x.said && x.said !== x.text ? el('span', {class: 'r-was', text: ` (${x.text})`}) : null,
    mark ? el('span', {class: 'visually-hidden', text: ` ${T('resume_asked')}`}) : null);

    const skills = () => {
      const chips = el('div', {class: 'r-chips'}, draft.skills.map((s) => chip(s, s.asked)));
      const word = el('input', {type: 'text', id: 'r-skill', autocomplete: 'off', maxlength: '80', lang});
      const add = (e) => {
        e.preventDefault();
        const text = word.value.replace(/\s+/g, ' ').trim();
        word.value = '';
        word.focus();
        if (!text || [...draft.skills, ...draft.asked].some((s) => s.on && words(s).toLowerCase() === text.toLowerCase())) return;
        draft.skills.push({...item(text), asked: false});
        chips.append(chip(draft.skills.at(-1)));
        changed();
      };
      const foreign = draft.skills.find(untold);
      return [draft.skills.some((s) => s.asked) ? el('p', {class: 'small', text: T('resume_skills_help')}) : null, chips,
        foreign ? el('p', {class: 'small r-still', text: T('resume_skills_still', {lang: language(foreign.from)})}) : null,
        draft.asked.length ? el('div', {class: 'r-ask'}, el('p', {text: T('resume_not_said')}), el('div', {class: 'r-chips'}, draft.asked.map((s) => chip(s)))) : null,
        el('form', {class: 'r-field r-add', onsubmit: add}, el('label', {for: 'r-skill', text: T('resume_add')}), word, el('button', {type: 'submit', class: 'btn btn-light', text: T('resume_add_btn')}))];
    };

    const head = [
      el('div', {class: 'l-bar'},
        el('button', {type: 'button', class: 'tile l-back', onclick: () => back(id)}, icon('back'), T('letter_back')),
        el('div', {class: 'l-langs', role: 'group', 'aria-label': T('resume_lang')}, LANGS.map((code) => el('button', {type: 'button', class: 'tile',
          'data-cv-lang': code, 'aria-pressed': String(code === lang), lang: code, onclick: () => { if (code !== lang) open(id, p, code); }}, I18N[code].lang_name)))),
      el('h2', {id: 'd-title', tabindex: '-1', text: T('resume_h', {company: parts.company})}),
      el('p', {class: 'meta l-note', text: parts.role}),
      el('p', {class: 'small l-note', text: T('resume_private')}),
    ];
    if (!parts.has_cv) return [...head, chooseCv(draft)];

    const waiting = left(draft);
    return [...head, el('div', {class: 'l-grid'},
      el('div', {class: 'l-parts'},
        waiting.length ? translateNote(draft, waiting) : null,
        draft.translated ? el('p', {id: 'r-translated', class: 'note', tabindex: '-1', text: T('resume_translated')}) : null,
        part('experience', T('resume_experience_help'), draft.roles.map(role)),
        part('skills', null, skills()),
        part('top', null, el('div', {class: 'pair'},
          field('name', draft.name, (v) => { draft.name = signature().name = v; }, {autocomplete: 'name'}),
          field('contact', draft.contact, (v) => { draft.contact = signature().contact = v; })),
          field('headline', words(draft.headline), (v) => { draft.headline.said = v; }, {lang}),
          draft.summary.text ? list([choice(draft.summary, {note: T('resume_summary')})]) : null),
        draft.education.length ? part('education', null, list(draft.education.map((x) => choice(x, {note: [x.where, x.date].filter(Boolean).join(', ')})))) : null,
        draft.languages.length || draft.certificates.length ? part('more', null, list([...draft.languages, ...draft.certificates].map((x) => choice(x)))) : null),
      el('div', {class: 'l-side'},
        el('section', {class: 'sheet r-sheet', tabindex: '0', 'aria-labelledby': 'r-h-sheet'}, el('h3', {id: 'r-h-sheet', class: 'visually-hidden', text: T('resume_preview')}),
          el('div', {id: 'r-sheet', lang})),
        el('p', {id: 'r-left', class: 'quiet', role: 'status'}),
        el('p', {id: 'l-count', class: 'small'}),
        el('div', {class: 'l-actions'},
          el('button', {type: 'button', id: 'r-docx', class: 'btn btn-accent', onclick: () => word(draft)}, T('letter_docx')),
          el('button', {type: 'button', id: 'r-copy', class: 'btn btn-light', onclick: () => copy(draft)}, T('letter_copy')),
          el('p', {id: 'l-said', class: 'small', role: 'status'}))))];
  }

  // After a reload the CV is gone: it is asked for again, read for this alone, and the search stays as it is.
  function chooseCv(draft) {
    return el('div', {class: 'l-cv'}, el('p', {text: T('resume_none')}),
      el('input', {type: 'file', id: 'r-cv', class: 'file', accept, onchange: async (e) => {
        const input = e.target, given = input.files[0], error = $('#r-cv-error');
        if (!given) return;
        error.textContent = refused(given);
        if (error.textContent) return;
        try {
          const data = new Uint8Array(await given.arrayBuffer());
          const out = await askOf('letterCv', {name: given.name, data, id: draft.id, settings: settings(), language: draft.parts.language, what: 'resume'}, [data.buffer]);
          if (!out.ok) { error.textContent = refused(null, out.reason); return; }
          if (!out.letter.has_cv) { error.textContent = T('resume_empty'); return; }
          const next = begin(draft.id, draft.p, out.letter);
          S.resumes[keyOf(out.letter.language, draft.id)] = next;
          if ($('#r-cv') === input) show(next);
        } catch (problem) {
          error.textContent = T('error', {msg: problem.message});
        } finally {
          input.value = '';
        }
      }}),
      el('label', {class: 'btn btn-light', for: 'r-cv', text: T('letter_cv_btn')}),
      el('p', {id: 'r-cv-error', class: 'field-error', role: 'alert'}));
  }

  /* ---------------------------------------------------------- translating, on the device alone (as in the letter) */
  function translateNote(draft, waiting) {
    const to = draft.parts.language;
    const from = [...new Set(waiting.map((x) => x.from))];
    const button = el('button', {type: 'button', id: 'r-translate', class: 'btn btn-light small-btn', hidden: true, onclick: () => translate(draft)}, T('resume_translate_btn'));
    const said = el('p', {id: 'r-translate-said', class: 'small', role: 'status'});
    if ('Translator' in window) {
      Promise.all(from.map((code) => window.Translator.availability({sourceLanguage: code, targetLanguage: to})))
        .then((states) => { button.hidden = states.includes('unavailable'); if (!button.hidden) said.textContent = T('letter_translate_how'); })
        .catch(() => { /* a browser that says it can and cannot: the note is enough */ });
    }
    return el('div', {class: 'note l-translate'}, el('p', {text: T('resume_translate', {lang: from.map(language).join(', ')})}), button, said);
  }

  async function translate(draft) {
    const to = draft.parts.language;
    const button = $('#r-translate');
    const note = (text) => { const box = $('#r-translate-said'); if (box) box.textContent = text; };
    button.disabled = true;
    note(T('letter_translating'));
    try {
      const all = everything(draft).filter((x) => x.text && untold(x));
      for (const code of new Set(all.map((x) => x.from))) {
        const translator = await window.Translator.create({sourceLanguage: code, targetLanguage: to, monitor: (m) => {
          m.addEventListener('downloadprogress', (e) => note(T('letter_translate_load', {n: num(Math.round(e.loaded * 100))})));
        }});
        for (const x of all.filter((y) => y.from === code)) {
          const said = await translator.translate(x.text);
          if (untold(x)) { x.said = said; x.from = ''; }       // unless the person wrote it meanwhile
        }
        if (translator.destroy) translator.destroy();
      }
      Object.assign(draft, {touched: true, kept: false});
      if (S.resumes[keyOf(to, draft.id)] !== draft || !$('#r-sheet')) return;      // the person has gone elsewhere
      draft.translated = true;
      show(draft);
      $('#r-translated').focus();
    } catch {
      button.disabled = false;
      note(T('letter_translate_failed'));
    }
  }

  /* ---------------------------------------------------------- the sheet */
  function draw(draft) {
    const {parts} = draft, heads = parts.headings;
    const say = (x, tag = 'span') => el(tag, {}, untold(x) ? el('mark', {lang: x.from, text: words(x)}) : words(x));
    const on = (items) => items.filter((x) => x.on && words(x));
    const section = (key, ...content) => (content.flat().length ? [el('h4', {text: heads[key]}), ...content.flat()] : []);
    const skills = on([...draft.skills, ...draft.asked]);
    const top = (left, right) => el('p', {class: 'r-line'}, el('strong', {}, left), right ? el('span', {text: right}) : null);
    $('#r-sheet').replaceChildren(...[
      draft.name.trim() ? el('p', {class: 'l-name', text: draft.name}) : null,
      words(draft.headline) ? el('p', {class: 'r-head'}, say(draft.headline)) : null,
      draft.contact.trim() ? el('p', {class: 'l-contact', text: draft.contact}) : null,
      ...section('summary', draft.summary.on && words(draft.summary) ? [say(draft.summary, 'p')] : []),
      ...section('skills', skills.length ? [el('p', {}, skills.flatMap((x, i) => (i ? [' · ', say(x)] : [say(x)])))] : []),
      ...section('experience', draft.roles.filter((r) => r.on).flatMap((r) => [
        top([say(r), r.company ? `, ${r.company}` : ''], r.dates), r.location ? el('p', {class: 'r-place', text: r.location}) : null,
        on(r.lines).length ? el('ul', {}, on(r.lines).map((x) => say(x, 'li'))) : null].filter(Boolean))),
      ...section('education', on(draft.education).flatMap((x) => [top([say(x), x.grade ? `, ${x.grade}` : ''], x.date), x.where ? el('p', {class: 'r-place', text: x.where}) : null].filter(Boolean))),
      ...section('languages', on(draft.languages).length ? [el('p', {text: on(draft.languages).map(words).join(' · ')})] : []),
      ...section('certifications', on(draft.certificates).length ? [el('ul', {}, on(draft.certificates).map((x) => say(x, 'li')))] : [])].filter(Boolean));
    const count = $('#r-sheet').innerText.split(/\s+/).filter(Boolean).length || $('#r-sheet').textContent.split(/\s+/).filter(Boolean).length;
    const long = pages(count, parts.words_a_page);
    $('#l-count').textContent = `${T(long === 1 ? 'resume_page' : 'resume_pages', {n: num(long)})}${long > 2 ? ` ${T('resume_too_long')}` : ''}`;
    const waiting = left(draft).length;
    const wait = waiting ? T(waiting === 1 ? 'resume_left_one' : 'resume_left', {n: num(waiting)}) : '';
    if ($('#r-left').textContent !== wait) $('#r-left').textContent = wait;
    $('#l-said').textContent = '';
  }

  async function word(draft) {
    const made = await ask('resumeFile', {resume: file(draft)});
    const named = [fileName(draft.name), fileName(draft.parts.company)].filter(Boolean).join('-');
    download(`cv${named ? `-${named}` : ''}.docx`, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      Uint8Array.from(window.atob(made), (c) => c.charCodeAt(0)));
    draft.kept = true;
    $('#l-said').textContent = T('resume_saved');
  }

  async function copy(draft) {
    const cv = file(draft), heads = draft.parts.headings;
    const block = (key, lines) => (lines.length ? `${heads[key].toUpperCase()}\n${lines.join('\n')}` : '');
    const text = [[cv.name, cv.headline, cv.contact].filter(Boolean).join('\n'), block('summary', [cv.summary].filter(Boolean)), block('skills', cv.skills.length ? [cv.skills.join(', ')] : []),
      block('experience', cv.roles.map((r) => [[[r.title, r.company].filter(Boolean).join(', '), r.dates, r.location].filter(Boolean).join(' | '), ...r.lines.map((l) => `- ${l}`)].join('\n'))),
      block('education', cv.education.map((x) => [x.title, x.where, x.date].filter(Boolean).join(' | '))), block('languages', cv.languages), block('certifications', cv.certifications)];
    try {
      await navigator.clipboard.writeText(text.filter(Boolean).join('\n\n'));
      draft.kept = true;
      $('#l-said').textContent = T('letter_copied');
    } catch {
      $('#l-said').textContent = T('letter_no_copy');
    }
  }

  return {open, unsaved: () => Object.values(S.resumes).some((d) => d.touched && !d.kept)};
}

window.JSA_RESUME = {pages, file, make};
}());
