const {readFileSync:read}=require('node:fs');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const test=require('node:test');
for(const slug of ['sky','hwatu','majak']) test(slug+' offline launch and local scripts',async()=>{
  const root='/'+slug+'/';
  const src=path=>read(__dirname+'/../static'+path.split('?')[0],'utf8');
  const manifest=JSON.parse(src(root+'manifest.json'));
  assert.equal(manifest.id,'/'+slug);
  assert.equal(manifest.start_url,root);
  const handlers={}, cache=new Map();
  const key=r=>typeof r==='string'?r:new URL(r.url).pathname+new URL(r.url).search;
  let online=true;
  const origin='https://example.org';
  const ctx={
    self:{addEventListener:(k,f)=>handlers[k]=f,skipWaiting(){}},
    caches:{open:async()=>({put:(k,v)=>cache.set(key(k),v)}),match:async r=>cache.get(key(r))?.clone()},
    fetch:async r=>{
      if(!online)throw Error('offline');
      const path=key(r);
      return new Response(src(path===root?root+'index.html':path));
    },
    URL,Response,location:{origin},setTimeout,clearTimeout
  };
  vm.runInNewContext(src(root+'sw.js'),ctx);
  let installed;
  handlers.install({waitUntil:p=>installed=p});
  await installed;
  online=false;
  async function offline(path,mode){
    let response;
    handlers.fetch({request:{url:origin+path,method:'GET',mode},respondWith:p=>response=p});
    assert.ok(await response,path);
    return (await response).text();
  }
  for(const path of [root,...[...cache.keys()].filter(k=>k.endsWith('.html'))]){
    const html=await offline(path,'navigate');
    assert.equal(html,src(path===root?root+'index.html':path));
    for(const [,js] of html.matchAll(/<script[^>]*src="(\/[^"]+)"/g))
      assert.equal(await offline(js,'no-cors'),src(js),js);
  }
});
