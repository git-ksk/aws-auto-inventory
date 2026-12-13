// SPDX-License-Identifier: Apache-2.0
// Frozen 0.2.7 matrix. Only fixed fictional snapshots, offline contexts.
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {chromium,webkit} from 'playwright';
import {baseline} from './baseline.mjs';

const repo=fileURLToPath(new URL('../../',import.meta.url));
const temp=mkdtempSync(join(tmpdir(),'inventory-027-acceptance-'));
const candidate=join(repo,'downstream/report.py');
const demo=join(repo,'downstream/demo/build_demo.py');
const kinds=['vpcs','subnets','route_tables','security_groups','instances','volumes'];
const pdfDir=process.env.INVENTORY_PDF_EVIDENCE||join(temp,'pdf');
const entries={};
let pdfCount=0;
const pdfOptions={format:'A4',printBackground:true,margin:{top:'12mm',bottom:'12mm',left:'10mm',right:'10mm'}};
async function pdf(page,name,expected,excluded=[]){
  const file=join(pdfDir,name+'.pdf');
  const bytes=await page.pdf({...pdfOptions,path:file});
  assert.equal(bytes.subarray(0,5).toString(),'%PDF-');
  assert.ok(bytes.length>1000);
  const text=execFileSync('pdftotext',['-layout',file,'-'],{encoding:'utf8'});
  for(const term of expected)assert.ok(text.replace(/\s/g,'').includes(term.replace(/\s/g,'')),name+' missing PDF text '+term);
  for(const term of excluded)assert.ok(!text.replace(/\s/g,'').includes(term.replace(/\s/g,'')),name+' unexpected PDF text '+term);
  pdfCount++;
  console.log(JSON.stringify({pdf:name,bytes:bytes.length,pages:text.split('\f').filter(x=>x.trim()).length}));
}
async function activate(page,locator,keyboard){
  assert.ok(await locator.isVisible(),'navigation target not visible');
  if(keyboard){await locator.focus();await page.keyboard.press('Enter');}
  else await locator.click();
}
async function arrived(page,id,hash='#'+id,context=''){
  // In-article record-list selection deliberately keeps browser history
  // unchanged (both 0.2.6 and 0.2.7); native/direct anchors do not.
  try{
    await page.waitForFunction(({id,hash})=>{
      const node=document.getElementById(id);
      if(!node||location.hash!==hash)return false;
      const heading=node.matches('.record-detail,article')?node.querySelector('h2,h3')||node:node;
      const r=heading.getBoundingClientRect();
      return r.top>=-2&&r.top<innerHeight&&r.bottom>0;
    },{id,hash},{timeout:5000});
  }catch(error){
    const observed=await page.evaluate(id=>{
      const node=document.getElementById(id),r=node?.getBoundingClientRect();
      return {hash:location.hash,top:r?.top,bottom:r?.bottom,hidden:node?.hidden,viewport:innerHeight};
    },id);
    throw new Error(context+' arrival '+id+' expected hash '+hash+' observed '+JSON.stringify(observed),{cause:error});
  }
}
async function inspect(page,id,expected,js){
  const card=page.locator('#'+id);
  assert.equal(await card.count(),1);
  assert.ok(await card.isVisible());
  assert.equal(await card.locator('pre.raw').textContent(),expected);
  if(!js)assert.ok(await card.locator('pre.raw').isVisible());
  assert.ok(await card.locator('.provenance').innerText());
  const geometry=await page.evaluate(()=>({width:innerWidth,document:document.documentElement.scrollWidth,
    toc:document.querySelector('#contents')&&getComputedStyle(document.querySelector('#contents')).overflowY}));
  assert.ok(geometry.document<=geometry.width+2,JSON.stringify(geometry));
  return card;
}
try{
  mkdirSync(pdfDir,{recursive:true});
  const released=baseline(repo,temp);
  const fixtures=JSON.parse(execFileSync('python3',['-c',
    'import runpy,sys,json;from pathlib import Path; d=runpy.run_path(sys.argv[1]); print(json.dumps({k:str(v) for k,v in d["fixtures"](Path(sys.argv[2])).items()}))',demo,temp],{encoding:'utf8'}));
  for(const [layout,root] of Object.entries(fixtures)){
    entries[layout]=JSON.parse(execFileSync('python3',['-c',
      'import runpy,sys,json;from pathlib import Path;m=runpy.run_path(sys.argv[1]); r=Path(sys.argv[2]); e=m["read_snapshot"](r); gs=m["classified_groups"](m["classify_sources"](e,r.name)); owners={n:g.group_id for g in gs for n in g.article_ids}; print(json.dumps([dict(id="file-"+str(i),group=owners[i],region=x.region,account=x.account,op=x.operation,value=x.value) for i,x in enumerate(e,1)]))',candidate,root],{encoding:'utf8'}));
    for(const lang of ['en','ja']){
      const prefix=join(temp,layout+'-'+lang);
      execFileSync('python3',[released,root,'-o',prefix+'-released.html','--lang',lang]);
      execFileSync('python3',[candidate,root,'-o',prefix+'-single.html','--lang',lang]);
      execFileSync('python3',[candidate,root,'--output-dir',prefix+'-multi','--lang',lang]);
    }
  }
  const counts={released:0,single:0,multi:0};
  for(const [engineName,engine] of Object.entries({chromium,webkit})){
    const browser=await engine.launch({headless:true,timeout:30000});
    try{
      for(const js of [true,false])for(const width of [390,1280]){
        const context=await browser.newContext({offline:true,javaScriptEnabled:js,viewport:{width,height:800}});
        try{
          const page=await context.newPage(),errors=[],requests=[];
          page.setDefaultTimeout(10000);
          page.on('pageerror',e=>errors.push(e.message));
          page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url());});
          for(const layout of ['single','organization'])for(const lang of ['en','ja']){
            const prefix=join(temp,layout+'-'+lang);
            for(const mode of js?['released','single','multi']:['single','multi']){
              const start=pathToFileURL(mode==='multi'?join(prefix+'-multi','index.html'):prefix+'-'+mode+'.html').href;
              const releasedNav=readFileSync(prefix+'-released.html','utf8').match(/<nav id="contents"[\s\S]*?<\/nav>/)?.[0];
              assert.ok(releasedNav);
              for(const kind of kinds){
                const op='describe_'+kind;
                const expected=entries[layout].find(e=>e.op===op&&e.region==='ap-northeast-1');
                assert.ok(expected);
                const second=['subnets','volumes'].includes(kind);
                const caseLabel=[engineName,js,width,layout,lang,mode,kind].join('/');
                await page.goto(start,{waitUntil:'load'});
                let actions=0;
                let card;
                if(mode==='multi'){
                  const href='p-'+String(expected.group).padStart(5,'0')+'.html#group-'+expected.group;
                  const link=page.locator('a[href="'+href+'"]');
                  await activate(page,link,width===390);actions++;
                  await page.waitForURL(new URL(href,start).href);
                  await arrived(page,'group-'+expected.group,'#group-'+expected.group,caseLabel);
                  card=await inspect(page,expected.id,expected.value,js);
                }else{
                  const source=page.locator('#'+expected.id);
                  assert.equal(await source.count(),1);
                  const direct=page.locator('#contents a[href="#'+expected.id+'"]').first();
                  const chapter=await source.getAttribute('data-chapter');
                  const baselineDirect=releasedNav.includes('href="#'+expected.id+'"');
                  if(mode==='single'||baselineDirect)assert.ok(await direct.count(),mode+' missing direct source '+expected.id);
                  const target=await direct.count()?direct:page.locator('#contents a[href="#chapter-'+chapter+'"]').first();
                  const anchor=(await target.getAttribute('href')).slice(1);
                  await activate(page,target,width===390);actions++;
                  await arrived(page,anchor,'#'+anchor,caseLabel);
                  card=await inspect(page,expected.id,expected.value,js);
                  if(mode!=='released')assert.equal(await page.locator('#contents').evaluate(n=>getComputedStyle(n).overflowY),'visible');
                }
                assert.equal(actions,1);
                if(second){
                  const targetId='record-'+expected.id.slice(5)+'-1';
                  const direct=page.locator('#contents a[href="#'+targetId+'"]').first();
                  const baselineDirect=releasedNav.includes('data-record-link href="#'+targetId+'"');
                  if(baselineDirect)assert.ok(await direct.count(),mode+' lost baseline direct record link '+targetId);
                  const target=await direct.count()?direct:card.locator('a[href="#'+targetId+'"]').first();
                  assert.ok(await target.count(),mode+' missing second-record link '+kind);
                  const localSelection=js&&await direct.count()===0;
                  const previousHash=await page.evaluate(()=>location.hash);
                  await activate(page,target,width===390);actions++;
                  await arrived(page,targetId,localSelection?previousHash:'#'+targetId,caseLabel);
                  assert.ok(await page.locator('#'+targetId).isVisible());
                  if(js)assert.equal(await card.locator('.record-list a[href="#'+targetId+'"]').getAttribute('aria-current'),'true',caseLabel);
                  assert.ok(actions<=2);
                }
                if(mode==='multi'){
                  await activate(page,page.locator('a[href^="index.html#group-"]'),width===390);
                  await page.waitForURL(start+'#group-'+expected.group);
                  await arrived(page,'group-'+expected.group,'#group-'+expected.group,caseLabel);
                }
                counts[mode]++;
              }
            }
          }
          assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
          console.log(JSON.stringify({engine:engineName,js,width,counts}));
        }finally{await context.close();}
      }
      if(engineName==='chromium'){
        const context=await browser.newContext({offline:true,viewport:{width:1280,height:800}});
        try{
          const page=await context.newPage();
          for(const lang of ['en','ja']){
            const prefix=join(temp,'single-'+lang);
            for(const mode of ['single','multi'])for(const kind of kinds){
              const op='describe_'+kind;
              const e=entries.single.find(x=>x.op===op&&x.region==='ap-northeast-1');
              const url=mode==='single'?prefix+'-single.html':join(prefix+'-multi','p-'+String(e.group).padStart(5,'0')+'.html');
              await page.goto(pathToFileURL(url).href);
              if(mode==='single'){
                await page.locator('[data-filter=operation]').selectOption(op);
                await page.locator('[data-filter=region]').selectOption('ap-northeast-1');
              }
              const marker={vpcs:'vpc-fictional-single',subnets:'subnet-fictional-single',route_tables:'rtb-fictional-single',
                security_groups:'sg-fictional-single',instances:'i-fictional-single',volumes:'vol-fictional-single-064'}[kind];
              const all=kind==='volumes'?Array.from({length:65},(_,i)=>'vol-fictional-single-'+String(i).padStart(3,'0')):[marker];
              await pdf(page,lang+'-'+mode+'-'+kind,[...all,'ec2-'+op+'.json','ap-northeast-1',lang==='ja'?'掲載範囲':'Printed scope']);
            }
            // Empty VPC is a captured empty array, not a missing source.
            const empty=entries.single.find(x=>x.op==='describe_vpcs'&&x.region==='us-east-1');
            for(const mode of ['single','multi']){
              const url=mode==='single'?prefix+'-single.html':join(prefix+'-multi','p-'+String(empty.group).padStart(5,'0')+'.html');
              await page.goto(pathToFileURL(url).href);
              if(mode==='single'){
                await page.locator('[data-filter=operation]').selectOption('describe_vpcs');
                await page.locator('[data-filter=region]').selectOption('us-east-1');
              }
              await pdf(page,lang+'-'+mode+'-empty-vpc',['us-east-1','ec2-describe_vpcs.json',lang==='ja'?'掲載範囲':'Printed scope'],['vpc-fictional-single']);
            }
            for(const layout of ['single','organization']){
              await page.goto(pathToFileURL(join(temp,layout+'-'+lang+'-multi','index.html')).href);
              await pdf(page,lang+'-'+layout+'-overview',[lang==='ja'?'構成目次':'Contents']);
            }
            const organization=join(temp,'organization-'+lang+'-single.html');
            await page.goto(pathToFileURL(organization).href);
            await page.locator('[data-filter=account]').selectOption('000000000002');
            await page.locator('[data-filter=operation]').selectOption('describe_vpcs');
            await pdf(page,lang+'-organization-filtered',['vpc-fictional-stage','000000000002','ec2-describe_vpcs.json',lang==='ja'?'掲載範囲':'Printed scope'],['vpc-fictional-prod']);
            // Separate fixed malformed + generic source fixture.
            const root=join(temp,'2026-01-02T12-00');
            mkdirSync(join(root,'us-east-1'),{recursive:true});
            writeFileSync(join(root,'us-east-1','future-get_result.json'),'{"marker":"fictional-diagnostic-mixed"}');
            writeFileSync(join(root,'us-east-1','iam-list_roles.json'),'bad JSON');
            writeFileSync(join(root,'us-east-1','iam-list_users.json'),'{"Users":[{"UserName":"fictional-global-user"}]}');
            writeFileSync(join(root,'us-east-1','s3-list_buckets.json'),'{"Buckets":[{"Name":"fictional-bucket"}]}');
            const out=join(temp,'diagnostic-'+lang+'.html');
            try{execFileSync('python3',[candidate,root,'-o',out,'--lang',lang]);assert.fail('diagnostic exit missing');}
            catch(e){assert.equal(e.status,2);}
            await page.goto(pathToFileURL(out).href);
            await pdf(page,lang+'-generic-diagnostic',['fictional-diagnostic-mixed','iam-list_roles.json','fictional-global-user','fictional-bucket',lang==='ja'?'IAMの対象範囲：グローバル':'IAM resource scope: global',lang==='ja'?'収集リージョンはバケットの所在を示しません':'scan region does not establish bucket location']);
          }
        }finally{await context.close();}
      }
    }finally{await browser.close();}
  }
  assert.deepEqual(counts,{released:96,single:192,multi:192});
  assert.equal(pdfCount,36);
  console.log(JSON.stringify({PASS:'0.2.7 matrix',counts,pdfCount}));
}finally{rmSync(temp,{recursive:true,force:true});}
