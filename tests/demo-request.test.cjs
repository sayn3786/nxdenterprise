const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../assets/js/app.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../index.html'), 'utf8');
const handler = source.slice(source.indexOf('async function confirmDemo(){'), source.indexOf('// ── CHAT ──'));

function setup(send, validEmail = true) {
  const calls = [], messages = [], delays = [];
  const button = { disabled: false, innerHTML: 'Request Demo', style: {} };
  const els = {
    dName: { value: 'Jane' }, dOrg: { value: 'Example Bank' },
    dEmail: { value: 'jane@example.com', reportValidity: () => validEmail },
    dScope: { value: 'Payments' }, dSol: { value: 'ISO 20022' },
    calLabel: { textContent: 'December 2026' }, dConf: { style: {} },
    dConfTxt: { textContent: '' }, dError: { hidden: true }
  };
  const ctx = {
    document: {
      getElementById: id => els[id],
      querySelector: selector => ({
        '[onclick="confirmDemo()"]': button, '.cd.sel': { textContent: '10' },
        '.slot.on': { textContent: '09:00 AM' }
      })[selector]
    },
    console: { error() {}, warn() {} },
    alert: message => assert.fail(message),
    addMsg: (_, message) => messages.push(message),
    setTimeout: (fn, ms) => { delays.push(ms); fn(); },
    emailjs: { send: (_, __, params) => { calls.push(params); return send(params); } }
  };
  vm.runInNewContext(handler, ctx);
  return { run: ctx.confirmDemo, button, els, calls, messages, delays };
}

test('markup offers a request and a visible contact fallback instead of claiming a booking', () => {
  assert.match(html, /onclick="confirmDemo\(\)"[^>]*>.*Request Demo/);
  assert.match(html, /id="dError" role="alert" hidden/);
  assert.match(html, /id="dConf" role="status"/);
  assert.doesNotMatch(html, /Demo Confirmed|Confirm Demo Booking/);
});

test('waits for team notification, ignores duplicate clicks, then acknowledges the prospect', async () => {
  let resolveTeam;
  const teamResult = new Promise(resolve => { resolveTeam = resolve; });
  const s = setup(p => p.email === 'jane@example.com' ? Promise.resolve() : teamResult);
  const inFlight = s.run();
  await s.run();
  assert.deepEqual(s.calls.map(p => p.email), ['contact@nextdimensionenterprise.com']);
  assert.equal(s.els.dConf.style.display, undefined);
  resolveTeam();
  await inFlight;
  assert.deepEqual(s.calls.map(p => p.email), ['contact@nextdimensionenterprise.com', 'jane@example.com']);
  assert.equal(s.calls[0].client_email, 'jane@example.com');
  assert.equal(s.calls[0].date, 'December 10, 2026');
  assert.equal(s.calls[0].time, '09:00 AM SGT');
  assert.ok(s.delays[0] >= 1000);
  assert.match(s.els.dConfTxt.textContent, /pending confirmation/);
  assert.match(s.messages[0], /pending team confirmation/);
});

test('team failure shows retry and does not email or confirm to the prospect', async () => {
  let first = true;
  const s = setup(() => {
    if (first) { first = false; return Promise.reject(new Error('team failed')); }
    return Promise.resolve();
  });
  await s.run();
  assert.equal(s.calls.length, 1);
  assert.equal(s.els.dError.hidden, false);
  assert.equal(s.els.dConf.style.display, undefined);
  assert.equal(s.messages.length, 0);
  assert.equal(s.button.disabled, false);
  await s.run();
  assert.equal(s.els.dError.hidden, true);
  assert.equal(s.els.dConf.style.display, 'block');
  assert.equal(s.calls.length, 3);
});

test('prospect email failure preserves receipt and does not invite a duplicate', async () => {
  const s = setup(p => p.email === 'jane@example.com'
    ? Promise.reject(new Error('ack failed')) : Promise.resolve());
  await s.run();
  await s.run();
  assert.equal(s.calls.length, 2);
  assert.equal(s.els.dError.hidden, true);
  assert.equal(s.button.disabled, true);
  assert.match(s.els.dConfTxt.textContent, /do not need to submit/);
  assert.equal(s.messages.length, 1);
});

test('invalid email does not send either message', async () => {
  const s = setup(() => assert.fail('unexpected email'), false);
  await s.run();
  assert.equal(s.calls.length, 0);
  assert.equal(s.button.disabled, false);
});
