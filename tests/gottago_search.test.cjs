const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const source = fs.readFileSync(path.join(__dirname, '../gottago_v1.py'), 'utf8');
function setup() {
  const pending = [];
  const element = { classList: { add() {}, remove() {} } };
  const ctx = vm.createContext({
    GO: {}, HB: element, GOTXT: () => 'Locate', navigator: {},
    MODE: 'ph', free: 0, wc: 0, pub: 0, seat: 0,
    BACK: element, MAPEL: element, OUT: {}, T: s => s, esc: s => s, fillChips() {},
    document: { getElementById: () => element },
    fetch: () => new Promise((resolve, reject) => pending.push({
      finish: () => resolve({json: () => ({ok:true, covered:true, items:[]})}),
      uncovered: () => resolve({json: () => ({ok:true, covered:false, nearest:'Old city'})}),
      reject
    }))
  });
  for (const pattern of [/^var MODE=.*$/m, /^function home\([\s\S]*?^}/m, /^function query\([\s\S]*?^}/m, /^GO\.onclick=function\([\s\S]*?^};/m]) {
    vm.runInContext(source.match(pattern)[0], ctx);
  }
  ctx.MODE = 'ph';
  ctx.query(37, 127, true);
  return {ctx, pending};
}
const flush = () => new Promise(resolve => setImmediate(resolve));
test('late location callbacks cannot reopen results or replace a new search', () => {
  const {ctx, pending} = setup();
  let found, denied;
  ctx.navigator.geolocation = {getCurrentPosition(ok, fail) { found = ok; denied = fail; }};
  ctx.GO.onclick();
  ctx.home();
  assert.equal(ctx.GO.disabled, false);
  found({coords: {latitude: 30, longitude: 120}});
  assert.equal(pending.length, 1);
  assert.equal(ctx.last, null);
  ctx.GO.onclick();
  ctx.query(35, 127, true);
  denied();
  assert.match(ctx.OUT.innerHTML, /Searching/);
  assert.equal(ctx.GO.disabled, false);
  ctx.GO.onclick();
  found({coords: {latitude: 31, longitude: 122}});
  assert.equal(ctx.last[0], 31);
  assert.equal(pending.length, 3);
});
for (const outcome of ['uncovered', 'reject']) {
  test('ignore late pharmacy ' + outcome + ' after switching to restrooms', async () => {
    const {ctx, pending} = setup();
    ctx.MODE = 'wc';
    ctx.query(37, 127, true);
    pending[1].finish();
    await flush();
    assert.match(ctx.OUT.innerHTML, /Nothing within/);
    pending[0][outcome]();
    await flush();
    assert.match(ctx.OUT.innerHTML, /Nothing within/);
  });
}
test('returning home invalidates the current request', async () => {
  const {ctx, pending} = setup();
  ctx.home();
  pending[0].reject();
  await flush();
  assert.match(ctx.OUT.innerHTML, /Tap the button/);
});
