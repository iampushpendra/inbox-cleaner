const { test } = require('node:test'), assert = require('node:assert/strict');
const { plan, toXml } = require('../docs/tools/filter-generator.js');

test('groups senders, removes repeats and writes Gmail properties', () => {
  const senders = Array.from({ length: 21 }, (_, i) => `a${i}@example.com`).join('\n') + '\nA0@example.com, @shop.example.org';
  const r = plan({ senders, action: 'read', label: 'News & deals' });
  assert.deepEqual(r.errors, []); assert.equal(r.senders, 22); assert.equal(r.filters.length, 2);
  const x = toXml(r.filters);
  assert.match(x, /name='from' value='a20@example\.com OR shop\.example\.org'/); assert.match(x, /name='label' value='News &amp; deals'/);
  assert.equal((x.match(/name='shouldArchive' value='true'/g) || []).length, 2); assert.equal((x.match(/<entry>/g) || []).length, 2);
});
test('rejects search syntax, empty rules and deleting without a sender', () => {
  for (const senders of ['from:x@example.com', '*', 'com', '-a@b', "x'y@example.com"]) assert.ok(plan({ senders, action: 'trash' }).errors.length, senders);
  assert.ok(plan({ action: 'archive' }).errors.length); assert.ok(plan({ subject: 'Sale', action: 'trash' }).errors.length);
  assert.ok(plan({ senders: 'a@example.com', action: 'label' }).errors.length); assert.ok(plan({ senders: 'a@example.com', action: 'nope' }).errors.length);
  assert.match(toXml(plan({ subject: `"it's" & more`, action: 'star' }).filters), /&quot;it&apos;s&quot; &amp; more/);
});
