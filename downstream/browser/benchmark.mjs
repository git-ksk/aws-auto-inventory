// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync, statSync} from 'node:fs';
import {tmpdir, platform, arch, totalmem} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';
import {chromium, webkit} from 'playwright';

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
  const t=performance.now();
  const rss=Number(execFileSync('python3',['-c',
    'import resource,runpy,sys; m=runpy.run_path(sys.argv[1]); rc=m["generate"](sys.argv[2],sys.argv[3],"ja"); assert rc==0; print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024))',
    join(repo,'downstream/report.py'),root,output],{encoding:'utf8'}).trim());
  const generation=performance.now()-t, size=statSync(output).size;
  console.log(JSON.stringify({platform:platform(),arch:arch(),ramBytes:totalmem(),fixture:mixed?"mixed-service":structured?"structured":"baseline",files:fileCount,records:mixed?144:fileCount*recordCount,inputBytes:input,outputBytes:size,generationMs:Math.round(generation),pythonPeakRssBytes:rss}));
  assert.ok(generation<=limits.generation,'generation limit'); assert.ok(size<=limits.output,'output limit'); assert.ok(rss<=limits.rss,'RSS limit');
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
      await context.close();
    }finally{await browser.close();}
  }
  console.log('PASS performance gates');
}finally{rmSync(temp,{recursive:true,force:true});}
