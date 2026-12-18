const test = require('node:test');
const assert = require('node:assert/strict');
const {gb, candidates, defaultModel, progress} = require('../dist/loader.js');
const models = [
  {id:'large', kind:'text', fits:false, recommended:true},
  {id:'image', kind:'image', fits:true, recommended:true},
  {id:'fast', kind:'text', fits:true, recommended:true},
  {id:'smaller', kind:'text', fits:true}
];
test('only fitting chat models are offered', () => assert.deepEqual(candidates(models).map(m=>m.id), ['fast','smaller']));
test('recommendation and previous selection cannot select an incompatible model', () => {
  assert.equal(defaultModel(models, 'large').id, 'fast');
  assert.equal(defaultModel(models, 'smaller').id, 'smaller');
  assert.equal(defaultModel([], null), null);
});
test('unknown bytes not misreported as zero', () => { assert.equal(gb(null), 'Unknown'); assert.equal(gb(2e9),'2.0 GB'); });
test('real progress, bounds and absent totals', () => {
  assert.equal(progress({phase:'download',done:5,total:10}).percent,50);
  assert.equal(progress({phase:'download',done:12,total:10}).percent,100);
  assert.equal(progress({phase:'download',done:-1,total:10}).percent,0);
  assert.equal(progress({phase:'download',done:0,total:0}).percent,null);
  assert.equal(progress(null).percent,null);
});

test('first launch scans, validates changes, requests consent, installs and pauses', async () => {
  const vm = require('node:vm');
  const fs = require('node:fs');
  const path = require('node:path');
  const elements = new Map(), commands = [];
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      value: '', checked: false, hidden: false, disabled: false, textContent: '',
      style: {}, children: [], classList: {toggle() {}}, removeAttribute() {}, setAttribute() {},
      replaceChildren() {this.children=[]; this.value='';},
      appendChild(child) {this.children.push(child); if (this.children.length === 1) this.value=child.value;}
    });
    return elements.get(id);
  }
  element('backend').value='auto'; element('ctx').value='0';
  let status = {key:'not_set_up'}, nextPoll;
  const preview = {
    models:[{id:'fast', name:'Fast model', kind:'text', fits:true, recommended:true, download_gb:2}],
    hardware:{os:{platform:'linux'}, cpu:{name:'CPU'}, memory:{total:16e9,available:12e9}, disk:{free_bytes:20e9,warnings:[]},gpu:{}},
    backend:'auto', storage:'/home/rehan/models'
  };
  const invoke = async (name, args) => {
    commands.push([name,args]);
    if (name === 'status') return status;
    if (name === 'setup_scan') {status={key:'setup_ready'}; return;}
    if (name === 'setup_snapshot') return {preview,progress:{phase:'download',done:1,total:2}};
    if (name === 'setup_install') {status={key:'setup_installing'}; return;}
    if (name === 'setup_cancel') {status={key:'setup_cancelled'}; return;}
    throw Error(name);
  };
  const settled = () => new Promise(resolve=>setImmediate(resolve));
  const tick = async () => {assert.equal(typeof nextPoll,'function'); await nextPoll(); await settled();};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../dist/loader.js'),'utf8'),{
    document:{getElementById:element,createElement:()=>({value:'',textContent:''})},
    window:{__TAURI_INTERNALS__:{invoke}},
    setTimeout:fn=>{nextPoll=fn;}
  });
  await settled(); assert.equal(commands[1][0],'setup_scan');
  await tick(); assert.equal(element('model').value,'fast'); assert.equal(element('install').disabled,true);
  element('agree').checked=true; element('agree').onchange(); assert.equal(element('install').disabled,false);
  element('storage').value='/other'; element('storage').oninput(); assert.equal(element('install').disabled,true);
  await element('scan').onclick(); await tick();
  element('agree').checked=true; element('agree').onchange(); await element('install').onclick(); await tick();
  const request=commands.find(([name])=>name==='setup_install')[1];
  assert.equal(request.model,'fast'); assert.equal(request.consent,true); assert.equal(request.ctx,0);
  assert.equal(element('percent').textContent,'50.0%');
  await element('cancel').onclick(); await tick(); assert.match(element('message').textContent,/paused/i);
});
