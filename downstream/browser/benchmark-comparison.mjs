// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,rmSync,statSync} from 'node:fs';
import {tmpdir,platform,arch,totalmem} from 'node:os';
import {join,dirname} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';
import {chromium,webkit} from 'playwright';

const repo=fileURLToPath(new URL('../../',import.meta.url));
const temp=mkdtempSync(join(tmpdir(),'inventory-comparison-'));
const output=join(temp,'comparison.html'),selections=[];
const mib=1024*1024,limits={generation:5000,output:4*mib,rss:256*mib,open:10000};
const relative='us-east-1/synthetic-get_settings.json';
let input=0;
try{
  for(let c=0;c<6;c++){
    const root=join(temp,'env-'+c,'2026-01-01T12-00');
    const file=join(root,relative);
    mkdirSync(dirname(file),{recursive:true});
    const data=JSON.stringify(Object.fromEntries(Array.from({length:1000},(_,i)=>['parameter'+i,'東京 value '+i+(i%10===0?' env '+c:'')])));
    writeFileSync(file,data);input+=Buffer.byteLength(data);
    selections.push(['Environment '+c,root,relative,'']);
  }
  const start=performance.now();
  const rss=Number(execFileSync('python3',['-c',
    'import json,resource,runpy,sys; m=runpy.run_path(sys.argv[1]); assert m["generate_comparison"](json.loads(sys.argv[2]),sys.argv[3],"ja")==0; print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=="darwin" else 1024))',
    join(repo,'downstream/report.py'),JSON.stringify(selections),output],{encoding:'utf8'}).trim());
  const generation=performance.now()-start,size=statSync(output).size;
  console.log(JSON.stringify({platform:platform(),arch:arch(),ramBytes:totalmem(),columns:6,rows:1000,inputBytes:input,outputBytes:size,generationMs:Math.round(generation),pythonPeakRssBytes:rss}));
  assert.ok(generation<=limits.generation);assert.ok(size<=limits.output);assert.ok(rss<=limits.rss);
  for(const [name,engine] of Object.entries({chromium,webkit})){
    const browser=await engine.launch({headless:true,timeout:30000});
    try{
      const context=await browser.newContext({offline:true,javaScriptEnabled:false,viewport:{width:800,height:600}});
      const page=await context.newPage(),requests=[];
      page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
      const t=performance.now();
      await page.goto(pathToFileURL(output).href,{waitUntil:'load',timeout:limits.open});
      const open=performance.now()-t;
      assert.equal(await page.locator('tbody tr').count(),1000);
      assert.equal(await page.locator('thead th').count(),8);
      assert.equal(await page.locator('tr[data-status=different]').count(),100);
      assert.equal(await page.locator('tr[data-status=same]').count(),900);
      assert.ok(await page.locator('.matrix').evaluate(e=>e.scrollWidth>e.clientWidth));
      await page.locator('.matrix').focus();
      assert.equal(await page.locator('.matrix').evaluate(e=>document.activeElement===e),true);
      assert.deepEqual(requests,[]);
      console.log(JSON.stringify({browser:name,version:browser.version(),openMs:Math.round(open)}));
      assert.ok(open<=limits.open);
      await context.close();
    }finally{await browser.close();}
  }
  console.log('PASS comparison performance gates');
}finally{rmSync(temp,{recursive:true,force:true});}
