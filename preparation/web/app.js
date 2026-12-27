'use strict';

const $ = id => document.getElementById(id);
const editor = $('editor'), output = $('output');
const buttons = [...document.querySelectorAll('[data-step]')];
const inputs = new Map();
const panels = new Map();
const money = value => value == null ? 'Belum diketahui' : 'Rp' + Math.abs(value).toLocaleString('id-ID');
const signed = value => value == null ? 'Belum diketahui' : (value < 0 ? '−' : value > 0 ? '+' : '') + money(value);
const day = value => {
  if (!value) return 'Tanggal tidak diketahui';
  const [year, month, date] = value.split('-');
  const names = 'Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des'.split(' ');
  return [Number(date), names[Number(month) - 1], year].join(' ');
};
const last = sheet => sheet.versions.at(-1);
let config, current = null, generation = 0, dirty = false, fileStatus = null;

function node(tag, text = '', style = '') {
  const element = document.createElement(tag);
  if (text) element.textContent = text;
  if (style) element.className = style;
  return element;
}

function command(label, run, style = 'link') {
  const button = node('button', label, style);
  button.type = 'button';
  button.addEventListener('click', run);
  return button;
}

function field(group, key) {
  const [name, type] = config.fields[group][key];
  const label = node('label', name);
  const entry = node(typeof type === 'object' ? 'select' : 'input');
  entry.id = group + '-' + key;
  entry.name = group + '.' + key;
  inputs.set(entry.name, entry);
  if (entry.tagName === 'SELECT') {
    entry.add(new Option('Belum diketahui', ''));
    for (const [code, title] of Object.entries(type)) entry.add(new Option(title, code));
  } else if (type === 'date') {
    entry.type = 'date';
    entry.max = '9999-12-31';
  } else {
    entry.inputMode = 'numeric';
    entry.placeholder = type === 'money' ? 'Rp' : 'Bulan';
    entry.pattern = type === 'money' ? '[0-9]{1,15}' : '[0-9]{1,6}';
    entry.dataset.number = type;
  }
  if (entry.name === 'plan.as_of') entry.required = true;
  if (entry.tagName === 'SELECT' && Object.values(type).some(text => text.length > 25)) {
    label.className = 'wide';
  }
  label.append(entry);
  return label;
}

function section(parent, title, hint, group, keys) {
  const block = node('fieldset');
  block.append(node('legend', title));
  if (hint) block.append(node('p', hint, 'hint'));
  const grid = node('div', '', 'grid');
  for (const key of keys.split(' ')) grid.append(field(group, key));
  block.append(grid);
  parent.append(block);
  return block;
}

function build() {
  for (const tab of buttons) {
    const panel = node('div', '', 'panel');
    panel.id = 'panel-' + tab.dataset.step;
    tab.setAttribute('aria-controls', panel.id);
    tab.addEventListener('click', () => selectPanel(tab.dataset.step));
    panels.set(tab.dataset.step, panel);
    $('panels').append(panel);
  }
  const plan = panels.get('plan'), budget = panels.get('budget');
  const evidence = panels.get('evidence'), facility = panels.get('facility');
  section(plan, 'Permintaan saya', 'Pilih produk dari formulir. Tempat berbelanja tidak menentukan jenis kartu.',
          'plan', 'goal first relation increase bank channel use as_of when');
  section(plan, 'Keputusan saya', 'Boleh dikosongkan. Pilihan ini tidak mengubah hasil pemeriksaan.', 'plan', 'choice');
  budget.append(node('p', 'Isi rupiah bulat tanpa pemisah. Kosong berarti belum tahu. Gunakan 0 hanya jika pasti.', 'tip'));
  for (const key of ['income', 'obligations']) {
    section(budget, config.facts[key], key === 'obligations'
      ? 'Pembayaran rutin yang sudah ada. Kecualikan pembayaran baru.' : 'Gunakan angka bersih per bulan.',
      key, 'observed source on');
  }
  section(budget, 'Biaya dan dana bebas',
          'Biaya hidup mencakup cadangan untuk biaya tidak rutin. Dana bebas sudah di luar biaya dan cadangan. Jangan tambah limit atau penghasilan mendatang.',
          'budget', 'costs cash on');
  section(budget, 'Rencana pelunasan kartu',
          'Hanya belanja tambahan di luar biaya hidup. Gunakan nilai yang akan dilunasi penuh, termasuk biaya yang diketahui.',
          'budget', 'spend cycle').id = 'card-spend';
  section(evidence, 'Berkas asal',
          'Catat yang benar-benar dikirim. Mulai lembar baru jika mengulas berkas lain. Perubahan di sini tidak mengubah formulir bank.',
          'filing', 'stage product bank channel sent_on');
  const proof = node('div');
  proof.id = 'proof';
  evidence.append(proof);
  proof.append(node('p', 'Isi dari berkas yang sama. Salinan pengiriman berbeda dari konfirmasi penerbit. Tanda terima umum tidak membuktikan angka tertentu.', 'tip'));
  for (const key of ['income', 'obligations', 'permanent', 'temporary']) {
    section(proof, config.facts[key], '', key, 'submitted proof visible ack ack_on').id = 'proof-' + key;
  }
  const existing = node('div');
  existing.id = 'existing';
  facility.append(existing);
  section(existing, 'Kartu acuan atau kartu saat ini',
          'Gunakan satu kartu dan periode yang sebanding. Tunggakan adalah bagian dari total terutang.',
          'card', 'statement_on age history balance arrears');
  section(existing, config.facts.permanent, 'Jangan tambahkan limit sementara.', 'permanent', 'observed source on');
  section(existing, config.facts.temporary, 'Jangan pakai limit sementara sebagai limit permanen.',
          'temporary', 'observed source on');
  section(existing, 'Masa fasilitas', '', 'card', 'expires');
  section(facility, 'Jaminan deposito', 'Dana bebas pada Anggaran diisi sebelum blokir baru. Blokir dikurangkan satu kali.',
          'deposit', 'pledge terms on').id = 'deposit';
  section(facility, 'Penawaran KTA', 'Gunakan angka dari satu dokumen untuk bank tujuan. Angsuran tidak ditaksir.',
          'quote', 'basis bank on until need principal fees mode payment months').id = 'quote';
}

function selectPanel(name) {
  for (const tab of buttons) {
    const active = tab.dataset.step === name;
    tab.setAttribute('aria-pressed', String(active));
    panels.get(tab.dataset.step).hidden = !active;
  }
  const tabs = buttons.filter(tab => !tab.hidden);
  const next = tabs[tabs.findIndex(tab => tab.dataset.step === name) + 1];
  $('next').hidden = !next;
  if (next) {
    $('next').textContent = 'Lanjut ke ' + next.textContent.toLowerCase();
    $('next').onclick = () => {
      selectPanel(next.dataset.step);
      next.focus();
      editor.scrollIntoView({block: 'start'});
    };
  }
}

function adapt() {
  const goal = $('plan-goal').value;
  const existing = goal === 'existing';
  const show = (id, visible) => $(id).parentElement.hidden = !visible;
  show('plan-first', goal === 'first');
  show('plan-relation', existing);
  show('plan-increase', existing && $('plan-relation').value === 'same');
  $('existing').hidden = !existing;
  $('proof-permanent').hidden = $('proof-temporary').hidden = !existing;
  $('deposit').hidden = goal !== 'secured';
  $('quote').hidden = goal !== 'loan';
  $('card-spend').hidden = goal === 'loan';
  const facility = buttons.find(tab => tab.dataset.step === 'facility');
  facility.hidden = !existing && !['secured', 'loan'].includes(goal);
  const hasEvidence = [...inputs.values()].some(input =>
    (input.closest('#proof') || (input.name.startsWith('filing.') && input.id !== 'filing-stage')) && input.value);
  const details = $('filing-stage').value !== 'no' || hasEvidence;
  $('proof').hidden = !details;
  for (const name of ['product', 'bank', 'channel', 'sent_on']) show('filing-' + name, details);
  const active = buttons.find(tab => !tab.hidden && tab.getAttribute('aria-pressed') === 'true');
  selectPanel(active?.dataset.step || 'plan');
}

function jump(path) {
  const input = inputs.get(path);
  if (!input) return;
  selectPanel(input.closest('.panel').id.slice(6));
  for (let el = input.parentElement; el !== editor; el = el.parentElement) el.hidden = false;
  input.focus();
  input.scrollIntoView({block: 'center'});
}

function readDraft() {
  const draft = {};
  for (const [path, input] of inputs) {
    const [group, name] = path.split('.');
    if (!input.validity.valid) {
      const message = input.dataset.number
        ? 'Gunakan rupiah atau bulan bulat tanpa tanda, titik atau koma.'
        : 'Periksa tanggal. Tanggal penilaian wajib diisi.';
      throw {message, path};
    }
    draft[group] ??= {};
    draft[group][name] = input.value === '' ? null : input.dataset.number ? Number(input.value) : input.value;
  }
  return draft;
}

function populate(draft) {
  for (const [path, input] of inputs) {
    const [group, name] = path.split('.');
    input.value = draft?.[group][name] ?? '';
    input.removeAttribute('aria-invalid');
  }
  adapt();
  selectPanel('plan');
}

function describe(path, value) {
  if (value == null) return 'Belum diketahui';
  const [group, name] = path.split('.');
  const [, kind] = config.fields[group][name];
  if (kind === 'money') return money(value);
  if (kind === 'date') return day(value);
  return typeof kind === 'object' ? kind[value] : String(value);
}

function item(label, value, style = '') {
  const line = node('div', '', 'line ' + style);
  line.append(node('span', label), node('strong', value));
  return line;
}

function balances(result) {
  const cash = result.cash;
  const loan = cash.basis === 'KTA';
  if (!cash.basis) return;
  const grid = node('div', '', 'pair');
  for (const [title, value, note] of [
    [loan ? 'Selisih pencairan' : 'Selisih pelunasan', cash.funding_margin_idr,
      loan ? 'Setelah biaya dan kebutuhan' : 'Dana bebas dikurangi pelunasan'],
    ['Sisa per bulan', cash.monthly_remaining_idr, 'Setelah biaya dan beban rutin']
  ]) {
    const card = node('div', '', value == null ? 'unknown' : value <= 0 ? 'risk' : 'positive');
    card.append(node('span', title), node('strong', signed(value)), node('small', note));
    grid.append(card);
  }
  output.append(grid);
  const details = node('div', '', 'sums');
  details.append(item('Sisa bulanan sebelum beban baru', signed(cash.monthly_before_idr)));
  if (loan) {
    details.append(item('Diterima saat pencairan', money(cash.received_idr)),
      item('Biaya terpisah', money(cash.separate_fees_idr)),
      item('Dana bersih setelah biaya', money(cash.net_idr)),
      item('Kebutuhan', money(cash.need_idr)),
      item('Angsuran', cash.months ? money(cash.payment_idr) + ' × ' + cash.months : 'Belum diketahui'));
  } else {
    details.append(item(result.target.route === 'R5' ? 'Dana setelah blokir' : 'Dana bebas', signed(cash.available_after_pledge_idr)),
      item('Rencana pelunasan penuh', money(cash.full_payment_idr)));
    if (cash.payment_month_remaining_idr !== cash.monthly_remaining_idr) {
      details.append(item('Sisa pada bulan pelunasan', signed(cash.payment_month_remaining_idr)));
    }
  }
  output.append(details, node('p', 'Saldo dana dan sisa bulanan dihitung terpisah. Jangan dijumlahkan.', 'hint'));
}

function facts(result, draft) {
  const area = node('section', '', 'facts');
  area.append(node('h3', 'Bukti untuk tujuan ini'));
  const filing = draft.filing;
  const status = {
    MATCHED: 'Berkas cocok dengan tujuan.',
    NOT_SENT: 'Belum ada pengiriman yang dicatat.',
    OTHER_FILE: 'Berkas asal disimpan terpisah. Isinya tidak dipakai untuk tujuan baru.',
    UNKNOWN: 'Kaitan berkas belum diketahui.'
  };
  area.append(node('p', status[result.filing_match], 'hint'));
  if (filing.stage === 'sent') {
    area.append(node('p', [describe('filing.product', filing.product), describe('filing.bank', filing.bank),
      describe('filing.channel', filing.channel), day(filing.sent_on)].join(' · '), 'origin'));
  }
  for (const [key, fact] of Object.entries(result.facts)) {
    const group = node('div', '', 'fact');
    group.append(node('h4', config.facts[key]));
    for (const [label, name, basis, fieldName] of [
      ['Saya amati', 'observed', 'source', 'observed'],
      ['Terkirim', 'submitted', 'proof', 'submitted'],
      ['Dikonfirmasi penerbit', 'issuer', 'ack', 'visible']
    ]) {
      const row = node('div', '', 'reading');
      const value = fact.for_target[name], record = fact[name];
      const term = node('div', label);
      if (record.source || record.value != null || record.on) {
        const info = [describe(key + '.' + basis, record.source), day(record.on)];
        if (record.value != null && value == null) info.unshift('Catatan asal ' + money(record.value));
        term.append(node('small', info.join(' · ')));
      }
      const shown = record.status === 'NOT_SENT' ? 'Belum dikirim' : value == null ? 'UNKNOWN' : money(value);
      const edit = command(shown, () => jump(key + '.' + fieldName),
                           value == null ? 'unknown-value' : 'edit-value');
      edit.setAttribute('aria-label', 'Periksa ' + config.facts[key] + ' · ' + label + ' · ' + edit.textContent);
      row.dataset.reading = key + '.' + name;
      row.append(term, edit);
      group.append(row);
    }
    if (filing.stage === 'sent') {
      const timing = {BEFORE: 'Pengamatan sebelum tanggal kirim.', AFTER: 'Pengamatan setelah tanggal kirim.',
        SAME_DAY: 'Tanggal sama. Urutan dalam hari tidak diketahui.', UNKNOWN: 'Urutan waktu belum diketahui.'};
      group.append(node('small', timing[fact.observation_vs_filing]));
    }
    area.append(group);
  }
  area.append(node('p', 'UNKNOWN berarti belum ada bukti memadai untuk tujuan ini. Satu angka yang dikonfirmasi tidak membuktikan angka lain.', 'hint'));
  output.append(area);
}

function tryAnother(product, channel) {
  $('plan-first').value = product;
  $('plan-channel').value = channel;
  $('plan-first').dispatchEvent(new Event('input', {bubbles: true}));
  jump('plan-first');
  $('notice').textContent = 'Simulasi pilihan lain. Hanya produk dan kanal tujuan berubah. Berkas asal tetap tersimpan.';
  output.append(node('p', 'Berkas asal tetap terpisah. Periksa lembar untuk melihat hasil simulasi.', 'tip'));
}

function render(sheet) {
  const result = sheet.result, target = result.target, draft = last(sheet).draft;
  const titles = {REVIEW_REQUIRED: 'Perjelas bukti dulu', WAIT_IMPROVE: 'Tunggu dan perbaiki',
    ABSTAIN: 'Perjelas permintaan', PROCEED_WITH_ACTIONS: 'Lanjutkan persiapan'};
  const label = [target.route, target.label].filter(Boolean).join(' · ');
  output.replaceChildren(node('p', label, 'eyebrow'), node('h2', titles[result.state]),
    node('p', [describe('plan.bank', target.bank), target.channel_label, day(target.as_of)].join(' · '), 'muted'));
  output.dataset.state = result.state;
  const purpose = target.use ? describe('plan.use', target.use) + ' · ' : '';
  output.append(node('small', purpose + (target.when ? 'Kebutuhan pada ' + day(target.when) : 'Tanggal kebutuhan belum diketahui')));
  output.append(node('p', target.question, 'question'));
  balances(result);
  const actions = node('section', '', 'actions');
  actions.append(node('h3', 'Yang bisa saya lakukan'), node('p', target.action));
  const checks = [...result.checks].sort((a,b) => Number(a.level === 'note') - Number(b.level === 'note'));
  for (const check of checks) {
    const row = node('div', '', 'check ' + check.level);
    row.dataset.check = check.code;
    const edit = command('Periksa isian', () => jump(check.field));
    if (check.level === 'note') row.append(node('p', check.text));
    else row.append(node('p', check.text), edit);
    actions.append(row);
  }
  actions.append(node('h4', 'Pertanyaan untuk kanal resmi'), node('p', result.ask, 'ask'));
  actions.append(node('h4', 'Alternatif'), node('p', target.alternative));
  if (target.product === 'plain') {
    actions.append(command('Coba co-brand lewat mitra', () => tryAnother('partner', 'partner')));
  } else if (target.product === 'partner') {
    actions.append(command('Coba kartu biasa lewat kantor bank', () => tryAnother('plain', 'branch')));
  }
  const choice = command(target.choice ? 'Pilihan saya · ' + describe('plan.choice', target.choice)
    : 'Pilih langkah saya', () => jump('plan.choice'), 'border');
  actions.append(choice);
  if (result.chosen_step && ['wait', 'prepare'].includes(target.choice)) {
    actions.append(node('p', result.chosen_step, 'hint'));
  }
  output.append(actions);
  if (result.facility) {
    const facility = result.facility;
    const block = node('section', '', 'sums');
    block.append(node('h3', 'Fasilitas yang tercatat'),
      item('Limit permanen', money(facility.permanent_idr)),
      item('Limit sementara, total', money(facility.temporary_total_idr)),
      item('Tanggal akhir sementara', day(facility.temporary_end)),
      item('Total terutang', money(facility.balance_idr)),
      item('Bagian menunggak', money(facility.arrears_idr)),
      item('Terutang di atas limit permanen', money(facility.balance_over_permanent_idr)));
    output.append(block);
  }
  facts(result, draft);
  if (sheet.changes.length) {
    const changes = node('section', '', 'changes');
    changes.append(node('h3', 'Perubahan terakhir di lembar ini'));
    for (const {field, before, after} of sheet.changes) {
      const [group, key] = field.split('.');
      const title = [config.facts[group], config.fields[group][key][0]].filter(Boolean).join(' · ');
      changes.append(item(title, describe(field, before) + ' → ' + describe(field, after)));
    }
    output.insertBefore(changes, actions);
  }
  output.append(node('p', result.boundary, 'foot'));
  $('version').textContent = 'Revisi ' + sheet.versions.length;
  $('saveTop').hidden = $('saveTools').hidden = false;
  $('copy').hidden = sheet.versions.length < config.max_versions;
}

function withdraw(message, hint = 'Periksa kembali setelah mengubah isian.') {
  ++generation;
  $('saveTop').hidden = $('saveTools').hidden = true;
  $('copy').hidden = true;
  $('restore').hidden = !current;
  $('version').textContent = 'Belum diperiksa';
  $('notice').textContent = '';
  $('error').textContent = '';
  delete output.dataset.state;
  output.replaceChildren(node('h2', message), node('p', hint, 'muted'));
}

function start(sample) {
  if (!canReplace()) return;
  current = null;
  dirty = false;
  fileStatus = null;
  populate(sample ? config.sample : null);
  $('revision').textContent = 'Belum ada revisi';
  withdraw('Mulai dari tujuan Anda', 'Lembar ini memisahkan tiga pertanyaan.');
  const list = node('ol', '', 'guide');
  for (const [title, description] of [
    ['Jalur mana yang tepat?', 'Cocokkan produk, bank tujuan dan kanal.'],
    ['Apakah dananya cukup?', 'Periksa dana bebas dan sisa anggaran bulanan secara terpisah.'],
    ['Apa yang bisa dibuktikan?', 'Bedakan pengamatan, salinan pengiriman, dan konfirmasi penerbit.']
  ]) {
    const line = node('li');
    line.append(node('strong', title), node('p', description));
    list.append(line);
  }
  output.append(list);
  if (sample) submit();
}

function canReplace() {
  return (!dirty && (!current || fileStatus === 'opened')) ||
    window.confirm(fileStatus === 'requested' && !dirty
      ? 'Pastikan unduhan sudah tersimpan. Ganti lembar ini?'
      : 'Ganti isian di tab ini? Perubahan yang belum diunduh akan hilang.');
}

function accept(sheet, opening) {
  const identical = current && last(current).digest === last(sheet).digest;
  current = sheet;
  if (opening) fileStatus = 'opened';
  else if (!identical) fileStatus = null;
  dirty = false;
  if (opening) populate(last(sheet).draft);
  $('restore').hidden = true;
  $('revision').textContent = 'Revisi ' + sheet.versions.length + ' · ' +
    (fileStatus === 'opened' ? 'Dibuka dari file' : fileStatus === 'requested' ? 'Unduhan diminta' : 'Belum diunduh');
  render(sheet);
  $('notice').textContent = opening ? 'Lembar dibuka dan dihitung ulang.' : '';
  if (window.matchMedia('(max-width: 860px)').matches) {
    $('reviewBox').focus({preventScroll: true});
    $('reviewBox').scrollIntoView({block: 'start'});
  } else {
    $('workspace').scrollIntoView({block: 'start'});
  }
}

function problem(error, opening = false) {
  const text = error?.code || error?.path ? error.message : '';
  $('error').textContent = text || 'Pemeriksaan gagal. Periksa file, koneksi lokal dan isian, lalu coba lagi.';
  if (opening) {
    $('error').textContent = 'File tidak dibuka. Isian di tab ini tetap ada. ' + $('error').textContent;
  }
  if (!opening && inputs.has(error?.path)) {
    inputs.get(error.path).setAttribute('aria-invalid', 'true');
    jump(error.path);
  } else {
    $('error').scrollIntoView({block: 'center'});
  }
  output.replaceChildren(node('h2', 'Belum ada hasil baru'), node('p', $('error').textContent, 'muted'));
}

async function send(url, body) {
  const ticket = generation;
  try {
    const response = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body});
    const data = await response.json();
    if (ticket !== generation) return;
    if (!response.ok) throw data.error;
    accept(data, url === '/open');
  } catch (error) {
    if (ticket === generation) problem(error, url === '/open');
  }
}

function submit() {
  withdraw('Memeriksa lembar…', 'Hasil berlaku untuk isian saat ini.');
  try {
    const draft = readDraft();
    send('/prepare', JSON.stringify({draft, base: current, expected: current ? last(current).digest : null}));
  } catch (error) {
    problem(error);
  }
}

editor.addEventListener('input', event => {
  event.target.removeAttribute('aria-invalid');
  dirty = true;
  withdraw('Isian berubah');
  $('revision').textContent = current ? 'Mengubah revisi ' + current.versions.length : 'Isian baru';
  adapt();
});
editor.addEventListener('submit', event => { event.preventDefault(); submit(); });
$('example').onclick = () => start(true);
$('new').onclick = () => start(false);
$('restore').onclick = () => {
  ++generation;
  $('error').textContent = $('notice').textContent = '';
  populate(last(current).draft);
  accept(current, false);
};
$('copy').onclick = () => {
  if (!canReplace()) return;
  current = null;
  fileStatus = null;
  dirty = true;
  $('revision').textContent = 'Salinan tanpa riwayat';
  withdraw('Salinan baru', 'Periksa isian sebelum menyimpan lembar tanpa riwayat lama.');
};
$('open').onclick = () => $('file').click();
$('file').onchange = () => {
  const [file] = $('file').files;
  $('file').value = '';
  if (!file || !canReplace()) return;
  withdraw('Membuka lembar…', 'Isi dan riwayat akan diperiksa sebelum ditampilkan.');
  if (!file.size || file.size > config.max_bytes) {
    problem({code: 'SIZE', message: 'Pilih file JSON tidak kosong hingga 512 KiB.'}, true);
    return;
  }
  // Send the original bytes. JSON.parse in the browser would discard duplicate keys.
  send('/open', file);
};
$('saveTop').onclick = $('download').onclick = () => {
  if (dirty || !current || $('saveTools').hidden) return;
  const url = URL.createObjectURL(new Blob([JSON.stringify(current, null, 2)], {type: 'application/json'}));
  const link = node('a');
  link.href = url;
  link.download = 'lembar-' + last(current).digest.slice(0, 10) + '-r' + current.versions.length + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  if (fileStatus !== 'opened') fileStatus = 'requested';
  $('revision').textContent = 'Revisi ' + current.versions.length + ' · Unduhan diminta';
  $('notice').textContent = 'Cek file JSON di folder unduhan. Semua revisi di lembar ini ikut tersimpan.';
};
$('print').onclick = () => window.print();

async function initialize() {
  try {
    const response = await fetch('/fields');
    if (!response.ok) throw Error();
    config = await response.json();
    build();
    start(false);
    $('workspace').hidden = false;
  } catch {
    $('notice').textContent = '';
    $('error').textContent = 'Lembar tidak dapat dimuat. Periksa server lokal dan muat ulang.';
  }
}
initialize();
