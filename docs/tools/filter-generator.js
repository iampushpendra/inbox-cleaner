/* Runs locally. No storage, analytics, URL state, or mailbox access. */
(function (root) {
  'use strict';
  const actions = {
    archive: [['shouldArchive', 'true']], read: [['shouldArchive', 'true'], ['shouldMarkAsRead', 'true']],
    trash: [['shouldTrash', 'true']], inbox: [['shouldNeverSpam', 'true']], star: [['shouldStar', 'true']], label: [],
  };
  const address = /^(?:[a-z0-9_%+.-]+@)?[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/i;
  const xml = value => String(value).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' })[c]);
  const clean = value => String(value == null ? '' : value).trim();
  function plan(input) {
    const errors = [];
    const senders = [...new Set(clean(input.senders).split(/[\s,;]+/).filter(Boolean).map(s => s.replace(/^@/, '').toLowerCase()))];
    const subject = clean(input.subject), label = clean(input.label), action = clean(input.action);
    const bad = senders.filter(s => !address.test(s) || s.includes('..'));
    if (bad.length) errors.push('Not an email address or domain: ' + bad.slice(0, 3).join(', ') + (bad.length > 3 ? ' and ' + (bad.length - 3) + ' more' : '') + '.');
    if (senders.length > 500) errors.push('Use 500 senders or fewer.');
    if (!senders.length && !subject) errors.push('Add at least one sender or a subject.');
    if (/[\u0000-\u001f\u007f<>]/.test(subject + label)) errors.push('Remove control characters and angle brackets.');
    if (!actions[action]) errors.push('Choose an action.');
    if (action === 'label' && !label) errors.push('Enter a label name.');
    if (action === 'trash' && !senders.length) errors.push('A filter that deletes mail needs at least one sender.');
    if (errors.length) return { errors, filters: [] };
    const groups = []; // short groups stay readable and editable in Gmail
    for (let i = 0; i < senders.length; i += 20) groups.push(senders.slice(i, i + 20).join(' OR '));
    const filters = (groups.length ? groups : ['']).map(from => [
      ...(from ? [['from', from]] : []), ...(subject ? [['subject', subject]] : []), ...(label ? [['label', label]] : []), ...actions[action],
    ]);
    return { errors, filters, senders: senders.length };
  }
  function toXml(filters) {
    return "<?xml version='1.0' encoding='UTF-8'?>\n<feed xmlns='http://www.w3.org/2005/Atom' xmlns:apps='http://schemas.google.com/apps/2006'>\n  <title>Mail Filters</title>\n" +
      filters.map(f => "  <entry>\n    <category term='filter'></category>\n    <title>Mail Filter</title>\n    <content></content>\n" +
        f.map(([name, value]) => `    <apps:property name='${name}' value='${xml(value)}'/>\n`).join('') + '  </entry>\n').join('') + '</feed>\n';
  }
  const api = { plan, toXml };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined') return;
  const form = document.getElementById('filter-form');
  if (!form) return;
  const $ = id => document.getElementById(id), output = $('filter-output'), download = $('download-filter'), copy = $('copy-filter'), status = $('action-status');
  let ready = false;
  const invalidate = () => { ready = false; download.disabled = copy.disabled = true; output.value = ''; status.textContent = ''; $('filter-errors').hidden = true; $('filter-summary').textContent = 'Choose “Create filter file” when you are ready.'; };
  form.addEventListener('input', invalidate);
  form.addEventListener('submit', event => {
    event.preventDefault(); invalidate();
    const result = plan(Object.fromEntries(new FormData(form)));
    $('filter-errors').replaceChildren(...result.errors.map(t => { const li = document.createElement('li'); li.textContent = t; return li; }));
    $('filter-errors').hidden = !result.errors.length;
    if (result.errors.length) { $('filter-summary').textContent = 'Fix this first:'; return; }
    ready = true; download.disabled = copy.disabled = false; output.value = toXml(result.filters);
    const n = result.filters.length;
    $('filter-summary').textContent = n + (n === 1 ? ' filter' : ' filters') + (result.senders ? ' for ' + result.senders + (result.senders === 1 ? ' sender' : ' senders') : '') + '. Read it below, then download it.';
  });
  download.addEventListener('click', () => {
    if (!ready) return;
    const link = document.createElement('a'), url = URL.createObjectURL(new Blob([output.value], { type: 'application/xml' }));
    link.href = url; link.download = 'mailFilters.xml'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    status.textContent = 'File saved. Now import it in Gmail with the steps below.';
  });
  copy.addEventListener('click', async () => {
    if (!ready) return;
    try { await navigator.clipboard.writeText(output.value); status.textContent = 'Copied. Save it as mailFilters.xml.'; }
    catch (_) { output.focus(); output.select(); status.textContent = 'Copy was unavailable. The text is selected; use your device’s Copy command.'; }
  });
})(typeof globalThis !== 'undefined' ? globalThis : this);
