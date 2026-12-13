// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync, statSync, readdirSync} from 'node:fs';
import {tmpdir, platform, arch, totalmem} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';
import {chromium, webkit} from 'playwright';
import {baseline} from './baseline.mjs';

const repo=fileURLToPath(new URL('../../',import.meta.url));
const temp=mkdtempSync(join(tmpdir(),'inventory-benchmark-'));
const mixed=process.argv[2]==='--mixed-service';
const root=join(temp,(mixed?'organization-':'')+'2026-01-01T12-00'), output=join(temp,'inventory.html');
const structured=process.argv[2]==='--structured';
const fileCount=mixed?96:structured?200:1000, recordCount=20, regions=['us-east-1','ap-northeast-1'];
const mib=1024*1024, limits={generation:15000,output:40*mib,open:20000,search:3000,rss:512*mib};
let input=0;
try {
  if(mixed){
    input=Number(execFileSync('python3',['-c',
      'import runpy,sys; from pathlib import Path; root=runpy.run_path(sys.argv[1])["mixed_service_fixture"](Path(sys.argv[2])); print(sum(p.stat().st_size for p in root.rglob("*.json")))',
      join(repo,'downstream/demo/build_demo.py'),temp],{encoding:'utf8'}).trim());
  }else for(let i=0;i<fileCount;i++){
    const p=join(root,regions[i%2], 'synthetic-service-describe_records_'+i+'.json');
    mkdirSync(dirname(p),{recursive:true});
    const rows=Array.from({length:recordCount},(_,j)=>({id:'fictional-'+i+'-'+j,enabled:j%2===0,settings:{name:'東京 example',tags:[{Key:'Environment',Value:'synthetic'},{Key:'Marker',Value:i===777?'unique-search-marker':'normal'}],limits:[1,2,3],description:'Synthetic configuration '.repeat(4)}}));
    const data=JSON.stringify(structured?Object.fromEntries(Array.from({length:20},(_,j)=>["parameter"+j,i===177&&j===0?"unique-search-marker":"東京 example "+j])):rows);
    writeFileSync(p,data); input+=Buffer.byteLength(data);
  }
  const released=baseline(repo,temp), candidate=join(repo,'downstream/report.py');
  const multiOutput=join(temp,'multi');
  function measure(renderer,mode,path){
    const t=performance.now();
    const rss=Number(execFileSync('python3',['-c',
      'import resource,runpy,sys; m=runpy.run_path(sys.argv[1]); rc=m[sys.argv[4]](sys.argv[2],sys.argv[3],"ja"); assert rc==0; print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024))',
      renderer,root,path,mode==='multi'?'generate_multi':'generate'],{encoding:'utf8'}).trim());
    const generation=performance.now()-t;
    const size=mode==='multi'?readdirSync(path).reduce((n,f)=>n+statSync(join(path,f)).size,0):statSync(path).size;
    return {generation,size,rss};
  }
  const runs={released:[],single:[],multi:[]};
  for(let i=0;i<3;i++){
    for(const kind of ['released','single','multi']){
      const path=kind==='single'&&i===2?output:kind==='multi'&&i===2?multiOutput:join(temp,kind+'-'+i+(kind==='multi'?'':'.html'));
      const result=measure(kind==='released'?released:candidate,kind,path);
      runs[kind].push(result);
      console.log(JSON.stringify({fixture:mixed?'mixed-service':structured?'structured':'baseline',kind,run:i+1,files:fileCount,inputBytes:input,...result}));
      assert.ok(result.generation<=limits.generation,'generation limit');
      assert.ok(result.size<=limits.output,'output limit');
      assert.ok(result.rss<=limits.rss,'RSS limit');
      if(!(i===2&&kind!=='released'))rmSync(path,{recursive:true,force:true});
    }
  }
  const median=(kind,key)=>runs[kind].map(x=>x[key]).sort((a,b)=>a-b)[1];
  const base={generation:median('released','generation'),size:median('released','size'),rss:median('released','rss')};
  const single={generation:median('single','generation'),size:median('single','size'),rss:median('single','rss')};
  const multi={generation:median('multi','generation'),size:median('multi','size'),rss:median('multi','rss')};
  console.log(JSON.stringify({platform:platform(),arch:arch(),ramBytes:totalmem(),fixture:mixed?"mixed-service":structured?"structured":"baseline",base,single,multi}));
  assert.ok(single.size<=base.size*1.10+64*1024,'relative single bytes');
  assert.ok(single.generation<=base.generation*1.25+250,'relative single generation');
  assert.ok(single.rss<=base.rss*1.20+16*mib,'relative single RSS');
  assert.ok(multi.generation<=base.generation*2+500,'relative multi generation');
  assert.ok(multi.rss<=base.rss*1.25+32*mib,'relative multi RSS');
  const detailPages=readdirSync(multiOutput).filter(n=>/^p-\d{5}\.html$/.test(n));
  assert.equal(detailPages.length,mixed?56:2);
  for(const [name,engine] of Object.entries({chromium,webkit})){
    const browser=await engine.launch({headless:true,timeout:30000});
    try{
      const context=await browser.newContext({offline:true});
      const page=await context.newPage();
      const start=performance.now();
      await page.goto(pathToFileURL(output).href,{waitUntil:'load',timeout:limits.open});
      const open=performance.now()-start;
      assert.equal(await page.locator('article').count(),fileCount);
      if(structured||mixed) assert.equal(await page.locator('.structured[data-view-panel=parameters]:visible').count(),fileCount);
      if(mixed){
        assert.equal(await page.locator('[data-service-aware]:visible').count(),48);
        assert.equal(await page.locator('article .structured[data-view-panel=parameters]:not([data-service-aware]):visible').count(),48);
        const sg=page.locator('article[data-operation=describe_security_groups]').first();
        assert.equal(await sg.locator('.record-detail').count(),3);
        assert.ok(await sg.locator('.nested-sheet:visible').count()>0);
        assert.ok((await sg.locator('.record-detail:visible').innerText()).includes('2001:db8::/64'));
      }
      let now=performance.now();
      await page.locator('#q').fill('unique-search-marker');
      await page.waitForFunction(()=>document.querySelectorAll('article:not([hidden])').length===1,{},{timeout:limits.search});
      const search=performance.now()-now;
      now=performance.now();
      await page.locator('#q').fill('');
      await page.waitForFunction(n=>document.querySelectorAll('article:not([hidden])').length===n,fileCount,{timeout:limits.search});
      const reset=performance.now()-now;
      console.log(JSON.stringify({browser:name,version:browser.version(),openMs:Math.round(open),searchMs:Math.round(search),resetMs:Math.round(reset),matches:1}));
      assert.ok(open<=limits.open,'open limit'); assert.ok(search<=limits.search,'search limit'); assert.ok(reset<=limits.search,'reset limit');
      if(!structured&&!mixed){
        const first=page.locator('article[data-operation=describe_records_0]');
        const second=page.locator('article[data-operation=describe_records_1]');
        now=performance.now();
        await first.locator('button[data-lazy]').click();
        await first.locator('.lazy details').first().locator('summary').first().click();
        await first.locator('.lazy').getByText('"fictional-0-0"',{exact:true}).waitFor({timeout:limits.search});
        const lazy=performance.now()-now;
        assert.ok(lazy<=limits.search,'lazy expansion limit');
        const last=first.locator('.lazy > dl > dd > details').last();
        await last.locator('summary').first().click();
        await last.getByText('"fictional-0-19"',{exact:true}).waitFor({timeout:limits.search});
        await second.locator('button[data-lazy]').click();
        assert.equal(await page.locator('.lazy:visible').count(),1);
        assert.equal(await first.locator('pre').isVisible(),true);
        assert.ok(await page.locator('[data-lazy-row]').count()<=2000);
        console.log(JSON.stringify({browser:name,lazyExpansionMs:Math.round(lazy),firstLastVerified:true}));
      }
      const indexStart=performance.now();
      await page.goto(pathToFileURL(join(multiOutput,'index.html')).href,{waitUntil:'load',timeout:limits.open});
      const indexMs=performance.now()-indexStart;
      assert.equal(await page.locator('#contents a').count(),detailPages.length);
      assert.ok(indexMs<=limits.open,'multi index load');
      const allIds=new Set();
      let markerMatches=0, maxLoad=0, maxSearch=0, maxReset=0, multiLazy=0;
      for(const file of detailPages){
        const t=performance.now();
        await page.goto(pathToFileURL(join(multiOutput,file)).href,{waitUntil:'load',timeout:limits.open});
        maxLoad=Math.max(maxLoad,performance.now()-t);
        const ids=await page.locator('article').evaluateAll(es=>es.map(e=>e.id));
        for(const id of ids){assert.ok(!allIds.has(id),'duplicate multi source');allIds.add(id);}
        assert.ok(ids.length>0);
        let now=performance.now();
        await page.locator('#q').fill('unique-search-marker');
        markerMatches+=await page.locator('article:visible').count();
        maxSearch=Math.max(maxSearch,performance.now()-now);
        now=performance.now();
        await page.locator('#reset').click();
        assert.equal(await page.locator('article:visible').count(),ids.length);
        maxReset=Math.max(maxReset,performance.now()-now);
        if(!structured&&!mixed){
          const card=page.locator('article[data-operation=describe_records_0]');
          if(await card.count()){
            now=performance.now();
            await card.locator('button[data-lazy]').click();
            await card.locator('.lazy details').first().locator('summary').first().click();
            await card.locator('.lazy').getByText('"fictional-0-0"',{exact:true}).waitFor({timeout:limits.search});
            multiLazy=performance.now()-now;
            assert.ok(multiLazy<=limits.search,'multi lazy expansion limit');
            await card.locator('.lazy > dl > dd > details').last().locator('summary').first().click();
            await card.locator('.lazy').getByText('"fictional-0-19"',{exact:true}).waitFor({timeout:limits.search});
          }
        }
      }
      if(!structured&&!mixed)assert.ok(multiLazy>0,'multi lazy not measured');
      assert.equal(allIds.size,fileCount);assert.equal(markerMatches,1);
      assert.ok(maxLoad<=limits.open&&maxSearch<=limits.search&&maxReset<=limits.search,'multi browser limits');
      console.log(JSON.stringify({browser:name,multiPages:detailPages.length,indexMs,maxLoad,maxSearch,maxReset,markerMatches,multiLazy}));
      await context.close();
    }finally{await browser.close();}
  }
  console.log('PASS performance gates');
}finally{rmSync(temp,{recursive:true,force:true});}
