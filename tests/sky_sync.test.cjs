const {readFileSync:read}=require('node:fs');
const vm=require('node:vm');
const test=require('node:test');
const assert=require('node:assert/strict');
const code=read(__dirname+'/../static/kg/acct.js','utf8');
function client(pathname, content={}) {
  class Storage {
    constructor(){this.items=new Map(Object.entries(content))}
    get length(){return this.items.size}
    key(i){return [...this.items.keys()][i]}
    getItem(k){return this.items.get(k)??null}
    setItem(k,v){this.items.set(k,v)}
    removeItem(k){this.items.delete(k)}
  }
  const localStorage=new Storage();
  const context={window:{localStorage,KG_NATIVE:{apple:true}},location:{pathname,search:''},navigator:{userAgent:''},Storage};
  vm.runInNewContext(code.slice(0,code.indexOf('  function mark()'))+'window.sync={snap,restore};})();',context);
  return {...context.window.sync,localStorage};
}
test('photos stay local and calendar colors travel across devices',()=>{
  const key='sky_2026-12', photo='data:image/jpeg;base64,'+'X'.repeat(130000);
  const day={c:['#ababab','#112233','#ff00cc'],h:14};
  const old={[key]:JSON.stringify({1:{...day,t:photo}}),sky_bgimg:photo,sky_last:photo,sky_lang:'ko',other:'unrelated'};
  const a=client('/sky/',old),b=client('/sky/');
  const saved=a.snap();
  assert.deepEqual(Object.keys(saved).sort(),[key,'sky_lang']);
  assert.deepEqual(JSON.parse(saved[key]),{1:day});
  b.restore(old);
  assert.equal(b.localStorage.getItem('sky_last'),null);
  assert.equal(b.localStorage.getItem(key),saved[key]);
  a.restore({[key]:JSON.stringify({1:day,2:day})});
  assert.equal(JSON.parse(a.localStorage.getItem(key))[1].t,photo);
  assert.equal(JSON.parse(a.localStorage.getItem(key))[2].h,14);
  assert.equal(a.localStorage.getItem('sky_bgimg'),photo);
  assert.equal(a.localStorage.getItem('other'),'unrelated');
  const game=client('/hwatu/',old);
  assert.deepEqual(Object.keys(game.snap()),['other']);
  game.restore({other:'new'});
  assert.equal(game.localStorage.getItem(key),old[key]);
});
