// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {mkdtempSync, mkdirSync, writeFileSync, rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, dirname} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
import {chromium, webkit} from 'playwright';

const repo = fileURLToPath(new URL('../../', import.meta.url));
const temp = mkdtempSync(join(tmpdir(), 'inventory-browser-'));
const snapshot = join(temp, 'organization-2026-01-01T12-00');
const values = [
  ['000000000001/2026-01-01T12-01/ap-northeast-1/ec2-describe_instances.json', {Name:'東京 synthetic', nested:[false,null,{},[]], hostile:'</pre><script>window.injected=true</script><img src="https://example.invalid/x">'}],
  ['000000000002/2026-01-01T12-01/us-east-1/s3-list_buckets.json', [{Name:'Virginia synthetic', Enabled:true},{Enabled:false,Name:'second'}]],
  ['000000000002/2026-01-01T12-01/us-east-1/future-service-get_settings.json', {Name:'Unknown service', count:17}],
];
try {
  for (const [relative, value] of values) {
    const path = join(snapshot, relative);
    mkdirSync(dirname(path), {recursive:true});
    writeFileSync(path, JSON.stringify(value));
  }
  const reports = {}, multiReports = {};
  for (const lang of ['en','ja']) {
    reports[lang] = join(temp, lang+'.html');
    execFileSync('python3',[join(repo,'downstream/report.py'),snapshot,'-o',reports[lang],'--lang',lang]);
    multiReports[lang] = join(temp,'multi-'+lang);
    execFileSync('python3',[join(repo,'downstream/report.py'),snapshot,'--output-dir',multiReports[lang],'--lang',lang]);
  }
  const lazyRoot=join(temp,'2026-01-02T12-00');
  const lazyDir=join(lazyRoot,'us-east-1');
  mkdirSync(lazyDir,{recursive:true});
  for(const count of [10,20,65]){
    const records=Array.from({length:count},(_,i)=>({InstanceId:'i-fictional-'+i,State:{Name:'running'},Tags:[{Key:'Name',Value:'東京 lazy'}],...Object.fromEntries(Array.from({length:30},(_,j)=>['Parameter'+j,'value-'+j]))}));
    const raw=JSON.stringify({Reservations:[{Instances:records}],'hostile<key>':'</code><img src="https://example.invalid/lazy">',literal:'NUM_MARKER',escaped:'a\\b"c',empty:[],nil:null}).replace('"NUM_MARKER"','900719925474099312345');
    writeFileSync(join(lazyDir,'ec2-get_'+count+'.json'),raw);
  }
  writeFileSync(join(lazyDir,'limits-get_rows.json'),JSON.stringify(Array.from({length:41},()=>Array.from({length:50},(_,i)=>i))));
  writeFileSync(join(lazyDir,'limits-get_nodes.json'),JSON.stringify(Array.from({length:50000},()=>0)));
  const lazyReport=join(temp,'lazy.html');
  execFileSync('python3',[join(repo,'downstream/report.py'),lazyRoot,'-o',lazyReport,'--lang','en']);
  const compactReport=join(temp,'compact.html');
  execFileSync('python3',['-c','import runpy,sys,pathlib; m=runpy.run_path(sys.argv[1]); r=pathlib.Path(sys.argv[2]); pathlib.Path(sys.argv[3]).write_text(m["render_compact"](m["read_snapshot"](r),r.name,"ja",with_scope=True),encoding="utf-8")',join(repo,'downstream/report.py'),snapshot,compactReport]);
  const metadataRoot=join(temp,'organization-2026-01-03T12-00');
  mkdirSync(metadataRoot);
  writeFileSync(join(metadataRoot,'accounts.json'),JSON.stringify([{id:'000000000001'}]));
  const metadataReports={};
  for(const lang of ['en','ja']){
    for(const mode of ['normal','compact','legacy']){
      const report=join(temp,`metadata-${lang}-${mode}.html`);
      metadataReports[`${lang}-${mode}`]=report;
      if(mode==='normal')execFileSync('python3',[join(repo,'downstream/report.py'),metadataRoot,'-o',report,'--lang',lang]);
      else execFileSync('python3',['-c','import runpy,sys,pathlib; m=runpy.run_path(sys.argv[1]); r=pathlib.Path(sys.argv[2]); pathlib.Path(sys.argv[3]).write_text(m["render_compact"](m["read_snapshot"](r),r.name,sys.argv[4],with_scope=sys.argv[5]=="compact"),encoding="utf-8")',join(repo,'downstream/report.py'),metadataRoot,report,lang,mode]);
    }
  }
  const reliabilityRoot=join(temp,'2026-01-04T12-00'),reliabilityDir=join(reliabilityRoot,'us-east-1');
  mkdirSync(reliabilityDir,{recursive:true});
  const deep=Array.from({length:38}).reduce(v=>({nested:v}),'x'.repeat(60));
  for(const [name,val] of Object.entries({a:'a  b',b:'a b',c:'copy コピー ✓',deep,deep_lazy:{deep,bulk:Array(300).fill(1)},page:Array.from({length:300},(_,i)=>i),overflow:Array(50000).fill(0),boundary:Array(49999).fill(0)}))
    writeFileSync(join(reliabilityDir,'test-get_'+name+'.json'),JSON.stringify(val));
  const reliabilityReports={};
  for(const lang of ['en','ja'])for(const mode of ['normal','compact','legacy']){
    const path=join(temp,`reliability-${lang}-${mode}.html`);
    reliabilityReports[`${lang}-${mode}`]=path;
    if(mode==='normal')execFileSync('python3',[join(repo,'downstream/report.py'),reliabilityRoot,'-o',path,'--lang',lang]);
    else execFileSync('python3',['-c','import runpy,sys,pathlib; m=runpy.run_path(sys.argv[1]); r=pathlib.Path(sys.argv[2]); pathlib.Path(sys.argv[3]).write_text(m["render_compact"](m["read_snapshot"](r),r.name,sys.argv[4],with_scope=sys.argv[5]=="compact"),encoding="utf-8")',join(repo,'downstream/report.py'),reliabilityRoot,path,lang,mode]);
  }
  const termRoot=join(temp,'2026-01-05T12-00'),termDir=join(termRoot,'us-east-1');
  mkdirSync(termDir,{recursive:true});
  writeFileSync(join(termDir,'ec2-describe_security_groups.json'),JSON.stringify([
    {GroupId:'sg-first',IpPermissions:[{IpProtocol:'tcp',FromPort:443,IpRanges:[{CidrIp:'10.0.0.0/8',Description:'first peer'},{CidrIp:'192.0.2.0/24',Description:'second peer'}]},{IpProtocol:'-1'}],Unknown:{arr:[{v:1},[2]]}},
    {GroupId:'sg-literal',Description:'[0] $[0]["IpPermissions"] No recognized field Not present キーなし 該当する既知項目なし quote:"x" slash:\\path\nlinebreak',IpPermissions:[{IpProtocol:'udp',FromPort:53}]}
  ]));
  const largeNavRoot=join(temp,'2026-01-06T12-00'),largeNavDir=join(largeNavRoot,'us-east-1');
  mkdirSync(largeNavDir,{recursive:true});
  writeFileSync(join(largeNavDir,'ec2-describe_vpcs.json'),JSON.stringify(
    Array.from({length:26},(_,i)=>({VpcId:'vpc-nav-'+i,...(i%2?{State:'available'}:{IsDefault:false})}))));
  const largeNavReport=join(temp,'large-nav.html');
  execFileSync('python3',[join(repo,'downstream/report.py'),largeNavRoot,'-o',largeNavReport]);
  const termReports={};
  for(const lang of ['en','ja']){
    termReports[lang]=join(temp,'terms-'+lang+'.html');
    execFileSync('python3',[join(repo,'downstream/report.py'),termRoot,'-o',termReports[lang],'--lang',lang]);
  }
  const demoSite=join(temp,'public-demo');
  const demoBuild=execFileSync('python3',[join(repo,'downstream/demo/build_demo.py'),demoSite],{encoding:'utf8'}).trim();
  const demoVersion=demoBuild.match(/v(\d+\.\d+\.\d+)$/)?.[1];
  assert.ok(demoVersion);
  const engines = {chromium,webkit};
  const selected = process.env.REPORT_BROWSER;
  if (selected && !Object.hasOwn(engines,selected)) throw Error('Unsupported REPORT_BROWSER');
  for (const [name, engine] of Object.entries(engines).filter(([name])=>!selected||name===selected)) {
    const browser = await engine.launch({headless:true,timeout:30000});
    try {
      const demoContext=await browser.newContext({offline:true,viewport:{width:390,height:800}});
      try {
        const page=await demoContext.newPage(),errors=[],requests=[];
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
        await page.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('denied')}}}));
        await page.goto(pathToFileURL(join(demoSite,'index.html')).href);
        assert.ok((await page.locator('body').innerText()).includes('v'+demoVersion));
        for(const kind of ['single','organization'])for(const lang of ['en','ja']){
          await page.goto(pathToFileURL(join(demoSite,'index.html')).href);
          const folder=kind+'-'+lang;
          await page.locator('a[href="'+folder+'/index.html"]').click();
          const indexURL=pathToFileURL(join(demoSite,folder,'index.html')).href;
          await page.waitForURL(indexURL);
          assert.match(await page.locator('header').innerText(),lang==='ja'?/すべて架空/:/Fictional sample data only/);
          assert.equal(await page.locator('#contents a').count(),kind==='single'?12:27);
          const link=page.locator('#contents a').first();
          const href=await link.getAttribute('href');
          await link.click();
          await page.waitForURL(new URL(href,indexURL).href);
          assert.equal(await page.locator('article').count(),1);
          assert.match(await page.locator('header').innerText(),lang==='ja'?/すべて架空/:/Fictional sample data only/);
          await page.locator('a[href^="index.html#group-"]').click();
          await page.waitForURL(indexURL+'#'+href.split('#')[1]);
        }
        for(const lang of ['en','ja']){
          await page.goto(pathToFileURL(termReports[lang]).href);
          const card=page.locator('article');
          assert.ok(await card.locator('[data-service-aware]').isVisible());
          for(const term of ['[0]','$[0]["IpPermissions"]','No recognized field','Not present','キーなし','該当する既知項目なし','quote:"x"','slash:\\path','\\\\path\\nlinebreak']){
            await card.locator('.record-nav input').fill(term);
            const matches=card.locator('.record-list tbody tr:visible');
            assert.equal(await matches.count(),1,term);
            assert.ok((await matches.innerText()).includes('sg-literal'),term);
          }
          await card.locator('.record-nav input').fill('10.0.0.0/8');
          assert.ok((await card.locator('.record-list tbody tr:visible').innerText()).includes('sg-first'));
          // Both peers belong to the same observed permission, and each
          // description must remain adjacent to its own address, not paired
          // with another peer by a flattened renderer.
          const sourceCell=card.locator('.record-detail:visible .nested-sheet').first()
            .locator('tbody tr').first().locator('td[data-label="'+(lang==='ja'?'通信元':'Source')+'"]');
          const peerPairs=await sourceCell.locator('.cell-value').evaluateAll(cells=>cells.map(c=>[
            c.querySelector('.field-path code').textContent,JSON.parse(c.querySelector('.literal').textContent)]));
          assert.deepEqual(peerPairs,[
            ['$[0]["IpPermissions"][0]["IpRanges"][0]["CidrIp"]','10.0.0.0/8'],
            ['$[0]["IpPermissions"][0]["IpRanges"][0]["Description"]','first peer'],
            ['$[0]["IpPermissions"][0]["IpRanges"][1]["CidrIp"]','192.0.2.0/24'],
            ['$[0]["IpPermissions"][0]["IpRanges"][1]["Description"]','second peer']
          ]);
          assert.deepEqual(await sourceCell.locator('.cell-value .literal').allTextContents(),
            ['"10.0.0.0/8"','"first peer"','"192.0.2.0/24"','"second peer"']);
          // Direct navigation restores a record hidden by local search or
          // a switched view without changing global file scope.
          const secondLink=page.locator('#contents [data-record-link]').nth(1);
          assert.ok(await secondLink.isVisible());
          const secondId=(await secondLink.getAttribute('href')).slice(1);
          await card.locator('[data-view=raw]').click();
          await secondLink.focus();await page.keyboard.press('Enter');
          assert.ok(await page.locator('#'+secondId).isVisible());
          assert.ok((await page.locator('#'+secondId).innerText()).includes('sg-literal'));
          assert.equal(await card.locator('pre').isVisible(),false);
          assert.equal(await card.locator('.record-nav input').inputValue(),'');
          await card.locator('[data-lazy]').click();
          await secondLink.click();
          assert.ok(await page.locator('#'+secondId).isVisible());
          assert.equal(await card.locator('.lazy').isVisible(),false);
          await page.reload();
          assert.ok(await page.locator('#'+secondId).isVisible());
          // A hidden history target must remain pending across global
          // filtering, without overriding the user's file selection.
          const firstId=(await page.locator('#contents [data-record-link]').first().getAttribute('href')).slice(1);
          await page.locator('#contents [data-record-link]').first().click();
          await page.locator('#q').fill('no-such-file-xyz');
          assert.equal(await card.isVisible(),false);
          assert.equal(await page.evaluate(()=>new Promise(resolve=>{
            window.addEventListener('hashchange',()=>resolve(location.hash),{once:true});
            history.back();
          })),'#'+secondId);
          assert.equal(await card.isVisible(),false);
          await page.locator('#q').fill('');
          assert.ok(await page.locator('#'+secondId).isVisible());
          assert.equal(await page.locator('#'+firstId).isVisible(),false);
          // A subsequent unrelated history target cancels the pending request.
          await page.locator('#q').fill('no-such-file-xyz');
          for(const id of [firstId,'chapter-1']){
            assert.equal(await page.evaluate(target=>new Promise(resolve=>{
              window.addEventListener('hashchange',()=>resolve(location.hash),{once:true});
              location.hash=target;
            }),id),'#'+id);
          }
          await page.locator('#q').fill('');
          assert.ok(await page.locator('#'+secondId).isVisible());
          // A kind-level link must restore its parameter list, even when
          // no individual link is available (the same handler is used).
          const kindLink=page.locator('#contents [data-design-file-link]').first();
          await card.locator('[data-view=raw]').click();
          await kindLink.focus();await page.keyboard.press('Enter');
          assert.ok(await card.locator('.record-list').isVisible());
          await card.locator('[data-lazy]').click();
          await kindLink.click();
          assert.ok(await card.locator('.record-list').isVisible());
          assert.equal(await card.locator('.lazy').isVisible(),false);

        }
        await page.goto(pathToFileURL(largeNavReport).href);
        const largeNav=page.locator('article');
        assert.ok(await page.locator('#contents .nav-limit').isVisible());
        assert.equal(await page.locator('#contents [data-record-link]').count(),0);
        assert.equal(await largeNav.locator('.record-list tbody tr:visible').count(),25);
        for(const mode of ['raw','lazy']){
          await largeNav.locator(mode==='raw'?'[data-view=raw]':'[data-lazy]').click();
          await page.locator('#contents [data-design-file-link]').click();
          assert.ok(await largeNav.locator('.record-list').isVisible());
          assert.equal(await largeNav.locator('.record-list tbody tr:visible').count(),25);
        }
        for(const kind of ['single','organization'])for(const lang of ['en','ja']){
          await page.goto(pathToFileURL(join(demoSite,'index.html')).href);
          await page.locator('a[href="'+kind+'-'+lang+'.html"]').click();
          assert.match(await page.locator('header').innerText(),lang==='en'?/Fictional sample data only/:/すべて架空/);
          assert.equal(await page.locator('article').count(),kind==='single'?12:27);
          if(kind==='single'){
            const query=page.locator('#q');
            await query.fill('vol-fictional-single-064');
            const hitFile=page.locator('article[data-operation=describe_volumes][data-region=ap-northeast-1]');
            assert.match(await hitFile.locator('.record-detail:visible').innerText(),/vol-fictional-single-064/);
            assert.ok(await hitFile.locator('.term-hit:visible').count()>0);
            assert.match(await hitFile.locator('.output-scope').innerText(),/65/);
            await hitFile.locator('.record-nav input').fill('vol-fictional-single-000');
            await query.fill('no-such-file-028');
            await query.fill('vol-fictional-single-064');
            assert.match(await hitFile.locator('.record-detail:visible').innerText(),/vol-fictional-single-064/);
            await query.fill('vol-fictional-single-06');
            await hitFile.locator('.match-note button').last().click();
            assert.match(await hitFile.locator('.record-detail:visible').innerText(),/vol-fictional-single-060/);
            await query.fill('absent-028-fictional');
            assert.ok(await page.locator('#contents').isHidden());
            await page.locator('#reset').click();
            assert.equal(await hitFile.locator('.record-list tbody tr:visible').count(),25);
            assert.match(await hitFile.locator('.record-detail:visible').innerText(),/vol-fictional-single-000/);
            assert.ok(await page.locator('#contents').isVisible());
            assert.equal(await page.locator('article[data-operation=describe_instances] a.reference').count(),0);
            assert.ok(await page.locator('article[data-operation=describe_instances] button.reference').count()>0);
          }else{
            const source=page.locator('article[data-operation=describe_instances]').first();
            const links=source.locator('a.reference');
            assert.ok(await links.count()>0);
            assert.ok(await links.evaluateAll(items=>items.every(a=>{
              const origin=a.closest('article').dataset;
              const dest=document.getElementById(a.hash.slice(1)).closest('article').dataset;
              return origin.account===dest.account&&origin.region===dest.region;
            })));
          }
          const vpc=page.locator('article[data-operation=describe_vpcs]').first();
          assert.ok(await vpc.locator('.record-detail .sheet').first().isVisible());
          assert.match(await vpc.locator('.record-detail .record-title').first().innerText(),/"fictional-[^"]+" · "vpc-fictional-[^"]+" · VPC 1/);
          assert.equal(await vpc.locator('h2').first().innerText(),'VPC');
          assert.equal(await vpc.locator('h2').first().getAttribute('data-resource-kind'),'vpc');
          assert.ok((await vpc.locator('.provenance').innerText()).includes('ec2 / describe_vpcs'));
          assert.ok((await vpc.locator('.record-detail').first().innerText()).includes('10.0.0.0/16'));
          const subnet=page.locator('article[data-operation=describe_subnets]').first();
          for(const [card,headings,values] of [
            [vpc,lang==='ja'?['基本構成','アドレス設計','取得済みDNS・DHCP設定','タグ','その他の取得済み設定']:
                ['Basic configuration','Address design','Observed DNS and DHCP settings','Tags','Other observed settings'],
              ['10.0.0.0/16','10.1.0.0/16','2001:db8::/56','associated','dopt-fictional']],
            [subnet,lang==='ja'?['配置','アドレス設計','IP割当']:['Placement','Address design','IP assignment'],
              ['240','2001:db8:0:1::/64','true','false']]
          ]){
            assert.equal(await card.locator('[data-design-refined]').count(),1);
            const detail=card.locator('.record-detail:visible');
            assert.deepEqual(await detail.locator('.profile-section').allTextContents(),headings);
            const visibleText=await detail.innerText();
            for(const v of values)assert.ok(visibleText.includes(v),'missing design setting '+v);
            assert.ok(await detail.locator('.technical-key').count()>0);
            assert.equal(await detail.locator('.technical-key:visible').count(),0);
            for(const table of await detail.locator('.nested-sheet').all()){
              const heads=await table.locator('thead tr.column-heading').innerText();
              assert.ok(!heads.includes(lang==='ja'?'その他・追加設定':'Other observed fields'));
            }
            await page.locator('#technical').check();
            assert.ok(await detail.locator('.technical-key:visible').count()>0);
            await page.locator('#technical').uncheck();
          }

          for(const [card,keys] of [[vpc,['CidrBlockAssociationSet','Ipv6CidrBlockAssociationSet']],
                                      [subnet,['Ipv6CidrBlockAssociationSet']]]){
            for(const key of keys){
              await card.locator('.record-nav input').fill(key);
              assert.ok(await card.locator('.record-list tbody tr:visible').count()>0);
              assert.ok(await card.locator('.record-detail:visible .nested-sheet').count()>0);
            }
            await card.locator('.record-nav input').fill('');
          }
          assert.ok(await page.locator('.chapter-index').isVisible());
          for(const width of [390,1280]){
            await page.setViewportSize({width,height:800});
            const geometry=await page.locator('#contents').evaluate(n=>({
              height:n.clientHeight,scroll:n.scrollHeight,overflow:getComputedStyle(n).overflowY,
              documentWidth:document.documentElement.scrollWidth,width:innerWidth
            }));
            assert.ok(geometry.scroll<=geometry.height+2,JSON.stringify(geometry));
            assert.equal(geometry.overflow,'visible');
            assert.ok(geometry.documentWidth<=geometry.width+2,JSON.stringify(geometry));
          }
          await page.setViewportSize({width:390,height:800});
          assert.equal(await page.locator('#contents [data-group-link]').count(),
            await page.locator('[data-group-heading]').count());
          const s3Group=page.locator('article[data-service=s3][data-operation=list_buckets]').first();
          assert.equal(await s3Group.getAttribute('data-subject-domain'),'storage');
          assert.equal(await page.locator('article[data-service=iam][data-operation=list_roles]').first().getAttribute('data-subject-domain'),'security');
          assert.ok(await page.locator('.chapter:visible').count()>1);
          assert.ok(await page.locator('.design-scope').count()>0);
          assert.ok((await page.locator('#contents').innerText()).includes(lang==='ja'?'ネットワーク設計':'Network'));
          await page.locator('[data-filter=operation]').selectOption('describe_route_tables');
          for(const link of await page.locator('#contents [data-file-link]:visible').all()){
            const n=await link.getAttribute('data-file-link');
            assert.equal(await page.locator('#file-'+n).getAttribute('data-operation'),'describe_route_tables');
          }
          assert.ok(await page.locator('#contents [data-record-link]:visible').count()>0);
          await page.locator('[data-filter=operation]').selectOption('');

          const sg=page.locator('article[data-operation=describe_security_groups]').first();
          const rt=page.locator('article[data-operation=describe_route_tables]').first();
          const ec2=page.locator('article[data-operation=describe_instances]').first();
          const volumeDetail=page.locator('article[data-operation=describe_volumes][data-region=us-east-1]').first();
          for(const [card, expected] of [[sg,['443','2001:db8::/64','sg-fictional-admin','pl-fictional','-1']],
            [rt,['0.0.0.0/0','nat-fictional','tgw-fictional','blackhole','subnet-fictional']],
            [ec2,['t3.micro','10.0.1.10','sg-fictional','/dev/xvda','vol-fictional']],
            [volumeDetail,['30','3000','125','true','/dev/sdf']]]){
            assert.equal(await card.locator('[data-service-aware]').count(),1);
            const text=await card.locator('.record-detail:visible').innerText();
            for(const v of expected)assert.ok(text.includes(v), 'missing displayed setting '+v);
            assert.ok(await card.locator('.nested-sheet:visible').count()>0);
          }
          const sgTables=sg.locator('.nested-sheet');
          const inboundHeaders=await sgTables.nth(0).locator('thead tr:last-child').innerText();
          const outboundHeaders=await sgTables.nth(1).locator('thead tr:last-child').innerText();
          assert.ok(inboundHeaders.includes(lang==='ja'?'通信元':'Source'));
          assert.ok(!inboundHeaders.includes(lang==='ja'?'通信先':'Destination'));
          assert.ok(outboundHeaders.includes(lang==='ja'?'通信先':'Destination'));
          assert.ok(!outboundHeaders.includes(lang==='ja'?'通信元':'Source'));
          assert.ok(inboundHeaders.includes('ICMP'));
          const routeTable=rt.locator('.nested-sheet').filter({has:page.locator('thead .column-heading th').filter({hasText:lang==='ja'?'ターゲット':'Target'})});
          assert.equal(await routeTable.count(),1);
          const routeHeaders=await routeTable.locator('thead tr:last-child').innerText();
          for(const label of (lang==='ja'?['宛先','ターゲット','ルート状態']:['Destination','Target','Route state']))assert.ok(routeHeaders.includes(label));
          assert.deepEqual(await rt.locator('.record-detail:visible .profile-section').allTextContents(),
            lang==='ja'?['基本構成','関連付け','経路一覧','ルート伝播','タグ']:['Basic configuration','Associations','Routes','Route propagation','Tags']);
          assert.ok((await rt.locator('.record-detail:visible').innerText()).includes('vgw-fictional'));
          for(const [card,keys] of [[rt,['Routes','Associations','PropagatingVgws','NatGatewayId','DestinationCidrBlock']],
                                   [sg,['IpPermissions','IpPermissionsEgress','IpProtocol','IpRanges','CidrIp','UserIdGroupPairs']]]){
            assert.equal(await card.locator('[data-design-refined]').count(),1);
            for(const key of keys){
              await card.locator('.record-nav input').fill(key);
              assert.ok(await card.locator('.record-list tbody tr:visible').count()>0,key);
            }
            await card.locator('.record-nav input').fill('');
          }

          for(const [card,headings,keys,values] of [
            [ec2,lang==='ja'?['基本構成','ネットワーク','ストレージ','セキュリティ・IAM設定','インスタンスメタデータ（IMDS）','運用設定','タグ']:
              ['Basic configuration','Network','Storage','Security and IAM','Instance metadata (IMDS)','Operations','Tags'],
              ['MetadataOptions','HttpPutResponseHopLimit','IamInstanceProfile','NetworkInterfaces','PrivateIpAddresses','Groups','DeleteOnTermination'],
              ['profile-fictional','required','applied','10.0.1.10','example-private']],
            [volumeDetail,lang==='ja'?['基本構成','性能','暗号化','アタッチ先']:['Basic configuration','Performance','Encryption','Attachments'],
              ['Attachments','DeleteOnTermination','Iops','Throughput'],['30','3000','125','/dev/sdf','false']]
          ]){
            assert.equal(await card.locator('[data-design-refined]').count(),1);
            const detail=card.locator('.record-detail:visible');
            const actual=await detail.locator('.profile-section').allTextContents();
            assert.deepEqual(actual.slice(0,headings.length),headings);
            const visible=await detail.innerText();
            for(const value of values)assert.ok(visible.includes(value),value);
            for(const key of keys){
              await card.locator('.record-nav input').fill(key);
              assert.ok(await card.locator('.record-list tbody tr:visible').count()>0,key);
            }
            await card.locator('.record-nav input').fill('');
          }
          assert.ok((await volumeDetail.locator('.record-detail:visible').innerText()).includes('GiB'));
          assert.ok((await volumeDetail.locator('.record-detail:visible').innerText()).includes('MiB/s'));
          assert.ok((await volumeDetail.locator('.source-wrapper').innerText()).includes('fictional-continuation'));
          assert.ok((await vpc.locator('.record-detail:visible').innerText()).includes('FutureSetting'));
          // No generated missing marker becomes a record-search hit.
          await sg.locator('.record-nav input').fill(lang==='ja'?'該当する既知項目なし':'No recognized field');
          assert.equal(await sg.locator('.record-list tbody tr:visible').count(),0);
          for(const term of ['[0]','$["SecurityGroups"][0]["IpPermissions"]']){
            await sg.locator('.record-nav input').fill(term);
            assert.equal(await sg.locator('.record-list tbody tr:visible').count(),0);
          }
          await sg.locator('.record-nav input').fill('2001:db8::/64');
          assert.equal(await sg.locator('.record-list tbody tr:visible').count(),1);
          await sg.locator('.record-nav input').fill('');
          // Mobile table is reflowed rather than horizontally clipped.
          assert.equal(await sgTables.first().evaluate(t=>t.scrollWidth<=t.clientWidth+2),true);
          assert.equal(await sgTables.first().locator('tbody td').first().evaluate(t=>getComputedStyle(t).display),'block');
          await sg.locator('[data-lazy]').click();
          assert.equal(await sg.locator('[data-lazy]').innerText(),lang==='ja'?'サービス別設定表に戻る':'Return to service-aware sheets');
          assert.ok(await sg.locator('.lazy').isVisible());
          assert.equal(await sg.locator('[data-service-aware]').isVisible(),false);
          await sg.locator('[data-lazy]').click();
          assert.ok(await sg.locator('[data-service-aware]').isVisible());
          const refinedCards=[vpc,subnet,sg,rt,ec2,volumeDetail];
          for(const card of refinedCards){
            const headers=card.locator('[data-design-refined] .print-section-heading');
            assert.ok(await headers.count()>0);
            assert.equal(await card.locator('.print-section-heading:visible').count(),0);
          }
          await page.emulateMedia({media:'print'});
          for(const card of refinedCards){
            const tables=card.locator('[data-design-refined] .record-detail .sheet,[data-design-refined] .record-detail .nested-sheet');
            assert.ok(await tables.count()>0);
            for(const table of await tables.all()){
              assert.ok(await table.locator('thead .print-section-heading').isVisible());
              assert.ok(await table.locator('thead .print-record-heading').isVisible());
            }
            assert.equal(await card.locator('[data-design-refined] .profile-section:visible,[data-design-refined] .nested-title:visible,[data-design-refined] .screen-table-note:visible').count(),0);
          }
          const printedRules=sg.locator('.nested-sheet').first().locator('thead .print-section-heading');
          assert.ok((await printedRules.innerText()).includes(lang==='ja'?'インバウンドルール':'Inbound rules'));
          assert.ok((await printedRules.innerText()).includes('ICMP'));
          assert.ok(await sg.locator('.nested-sheet').first().isVisible());
          assert.ok(await volumeDetail.locator('.source-wrapper').isVisible());
          for(const card of refinedCards){
            const actual=await card.locator('[data-service-aware]').evaluate(panel=>{
              return [...panel.querySelectorAll('.literal')].map(l=>{
                const owner=l.closest('.cell-value')||l.closest('tr');
                const path=owner.querySelector('.field-path code');
                return [path.textContent,l.textContent,l.getClientRects().length>0];
              });
            });
            const source=JSON.parse(await card.locator('pre').textContent());
            const expected=[];
            function walk(v,path='$'){
              if(v!==null&&typeof v==='object'&&Object.keys(v).length){
                for(const [k,x] of Object.entries(v))walk(x,path+'['+(Array.isArray(v)?k:JSON.stringify(k))+']');
              }else expected.push([path,JSON.stringify(v),true]);
            }
            walk(source);
            assert.deepEqual(actual.sort((a,b)=>a[0].localeCompare(b[0])),expected.sort((a,b)=>a[0].localeCompare(b[0])));
          }
          await page.emulateMedia({media:'screen'});
          await page.locator('[data-filter=service]').selectOption('rds');
          assert.equal(await page.locator('article:visible').count(),kind==='single'?1:2);
          await page.locator('#q').fill('fictional-db');
          assert.equal(await page.locator('article:visible').count(),kind==='single'?1:2);
          await page.locator('article:visible [data-copy]').first().click();
          await page.waitForFunction(()=>getSelection().toString().includes('fictional-db'));
          await page.emulateMedia({media:'print'});
          assert.match(await page.locator('header').innerText(),lang==='en'?/Fictional sample data only/:/すべて架空/);
          assert.ok(await page.locator('article:visible .sheet').first().isVisible());
          assert.equal(await page.locator('article:visible pre').first().isVisible(),false);
          await page.emulateMedia({media:'screen'});
          await page.locator('#q').fill('');
          await page.locator('[data-filter=service]').selectOption('');
          const volumes=page.locator('article[data-operation=describe_volumes][data-region=ap-northeast-1]').first();
          assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),25);
          assert.equal(await volumes.locator('.record-detail').count(),65);
          const matrix=volumes.locator('.compact[data-complete-matrix]');
          const canonical=JSON.parse(await volumes.locator('pre').textContent());
          const fields=await matrix.locator('thead tr:last-child th code').allTextContents();
          assert.deepEqual(fields.map(JSON.parse),Object.keys(canonical[0]));
          const actualRows=await matrix.locator('tbody tr').evaluateAll(rows=>rows.map(row=>({
            ordinal:row.querySelector('th').textContent,
            values:[...row.querySelectorAll('td code')].map(cell=>cell.textContent)
          })));
          assert.deepEqual(actualRows,canonical.map((record,i)=>({
            ordinal:String(i+1),values:Object.keys(canonical[0]).map(k=>JSON.stringify(record[k]))
          })));
          assert.equal(await volumes.locator('.record-detail:visible').count(),1);
          assert.equal(await volumes.locator('pre').isVisible(),false);
          // Deliberately mutate non-search presentation text before a new
          // document initializes: verified semantic markers, not CSS roles,
          // define the searchable regions. Also verify source exclusion.
          assert.equal(await volumes.locator('.record-detail [data-record-term]').count(),130);
          assert.equal(await volumes.locator('.print-source[data-record-term]').count(),0);
          await volumes.locator('[data-next]').click();
          assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),25);
          await volumes.locator('[data-next]').click();
          assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),15);
          await volumes.locator('.record-list tbody tr:visible a').last().click();
          assert.match(await volumes.locator('.record-detail:visible').innerText(),/064/);
          await volumes.locator('.record-nav input').fill('000');
          // Wait for observable search state, not a transient count immediately
          // after browser focus/input dispatch. A lost query still fails.
          try {
            await page.waitForFunction(c=>c.querySelector('.record-nav [role=status]').textContent==='1–1 / 1',await volumes.elementHandle());
          } catch (error) {
            console.error('Record search failure',name,kind,lang,await volumes.evaluate(c=>({
              query:c.querySelector('.record-nav input').value,
              status:c.querySelector('.record-nav [role=status]').textContent,
              visibleRows:c.querySelectorAll('.record-list tbody tr:not([hidden])').length,
              selected:c.querySelector('.record-detail:not([hidden]) h3')?.textContent,
              hash:location.hash,activeTag:document.activeElement?.tagName,
              activeType:document.activeElement?.getAttribute('type')
            })),{pageErrors:errors});
            throw error;
          }
          assert.equal(await volumes.locator('.record-nav input').inputValue(),'000');
          assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),1);
          assert.match(await volumes.locator('.record-detail:visible').innerText(),/000/);
          if(kind==='organization'){
            const other=page.locator('article[data-operation=describe_volumes][data-region=ap-northeast-1]').last();
            assert.equal(await other.locator('.record-nav input').inputValue(),'');
            assert.equal(await other.locator('.record-list tbody tr:visible').count(),25);
            // The account ID occurs in the print-only provenance header, not
            // the volume's settings; it must not match every record.
            const account=await volumes.getAttribute('data-account');
            await volumes.locator('.record-nav input').fill(account);
            assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),0);
            assert.equal(await volumes.locator('.record-detail:visible').count(),0);
            await page.locator('#q').fill(account);
            assert.ok(await volumes.isVisible());
            assert.equal(await other.isVisible(),false);
            await page.locator('#q').fill('');
          }
          await volumes.locator('.record-nav input').fill('');
          while(await volumes.locator('[data-prev]').isEnabled())await volumes.locator('[data-prev]').click();
          await volumes.locator('[data-next]').click();
          await volumes.locator('[data-next]').click();
          // Verify selection and search in the same event turn: click and search within one
          // event turn, then drain navigation events before checking the result.
          await volumes.evaluate(c=>{
            const links=[...c.querySelectorAll('.record-list tbody a')];
            links[63].click();
            const input=c.querySelector('.record-nav input');
            input.value='000';input.dispatchEvent(new Event('input',{bubbles:true}));
          });
          await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
          assert.equal(await volumes.locator('.record-list tbody tr:visible').count(),1);
          assert.equal(await volumes.locator('.record-nav input').inputValue(),'000');
          assert.match(await volumes.locator('.record-detail:visible').innerText(),/000/);
          await volumes.locator('.record-nav input').fill('no-match-unique');
          assert.equal(await volumes.locator('.record-detail:visible').count(),0);
          await page.emulateMedia({media:'print'});
          assert.equal(await volumes.locator('.compact[data-complete-matrix] tbody tr:visible').count(),65);
          assert.equal(await volumes.locator('.record-detail:visible').count(),0);
          assert.equal(await volumes.locator('.record-list').isVisible(),false);
          assert.equal(await volumes.locator('pre').isVisible(),false);
          await page.emulateMedia({media:'screen'});
          await page.locator('#print-details').check();
          await page.emulateMedia({media:'print'});
          assert.equal(await volumes.locator('.record-detail:visible').count(),65);
          assert.equal(await volumes.locator('.compact').isVisible(),false);
          await page.emulateMedia({media:'screen'});
          await page.locator('#print-details').uncheck();
          await volumes.locator('.record-nav input').fill('');
          assert.equal(await volumes.locator('.record-detail:visible').count(),1);
          const path=vpc.locator('.sheet .field-path').first();
          assert.equal(await path.isVisible(),false);
          await page.locator('#technical').check();
          assert.equal(await path.isVisible(),true);
          await page.locator('#technical').uncheck();
          if(lang==='ja'){
            await page.locator('#q').fill('割当ストレージ');
            assert.equal(await page.locator('article:visible').count(),kind==='single'?1:2);
          }
          await page.locator('#q').fill('no-matching-file-unique');
          assert.equal(await page.locator('#no-results').isVisible(),true);
          await page.locator('#reset').click();
          assert.equal(await page.locator('article:visible').count(),kind==='single'?12:27);
          assert.equal(await page.locator('#no-results').isVisible(),false);
          assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        }
        assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
        console.log('PASS',name,'public demo index, four reports, mobile, search, filters, copy, print, lazy, offline');
      } finally {await demoContext.close();}
      for(const js of [true,false]){
        const context=await browser.newContext({offline:true,javaScriptEnabled:js,viewport:{width:390,height:800}});
        try{
          const page=await context.newPage(), errors=[],requests=[];
          page.on('pageerror',e=>errors.push(e.message));
          page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
          for(const lang of ['en','ja']){
            const index=pathToFileURL(join(multiReports[lang],'index.html')).href;
            await page.goto(index);
            assert.equal(await page.locator('article,pre,#q').count(),0);
            assert.equal(await page.locator('script').count(),0);
            const links=await page.locator('#contents a').evaluateAll(as=>as.map(a=>a.getAttribute('href')));
            assert.equal(links.length,3);
            assert.equal(new Set(links).size,3);
            assert.ok(links.every(h=>/^p-\d{5}\.html#group-\d+$/.test(h)));
            await page.emulateMedia({media:'print'});
            assert.ok(await page.locator('#contents').isVisible());
            await page.emulateMedia({media:'screen'});
            const got={};
            for(const href of links){
              const a=page.locator('a[href="'+href+'"]');
              await a.focus();await page.keyboard.press('Enter');
              await page.waitForURL(new URL(href,index).href);
              assert.equal(await page.locator('article').count(),1);
              const card=page.locator('article'),id=await card.getAttribute('id');
              assert.equal(await page.locator('#'+href.split('#')[1]).count(),1);
              assert.ok(!Object.hasOwn(got,id));
              got[id]=JSON.parse(await card.locator('pre.raw').textContent());
              assert.match(await page.locator('.page-scope').innerText(),lang==='ja'?/このページ内/:/only to this page/);
              if(js){
                await page.locator('#q').fill('absent-marker-unique');
                assert.equal(await card.isVisible(),false);
                await page.locator('#reset').click();
                assert.equal(await card.isVisible(),true);
                await page.emulateMedia({media:'print'});
                assert.match(await page.locator('.print-scope').innerText(),/1\/1/);
                await page.emulateMedia({media:'screen'});
              }else{
                assert.ok(await card.locator('pre.raw').isVisible());
                assert.equal(await page.locator('.controls').isVisible(),false);
              }
              const back=page.locator('a[href^="index.html#group-"]');
              await back.click();
              await page.waitForURL(index+'#'+href.split('#')[1]);
            }
            const sourceOrder=[...values].sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
            assert.deepEqual(got,Object.fromEntries(sourceOrder.map(([,v],i)=>['file-'+(i+1),v])));
            assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2));
          }
          assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
          console.log('PASS',name,'multi-page relative links, exact source coverage, print/search scope, offline, JS='+js);
        }finally{await context.close();}
      }
      const metadataContext=await browser.newContext({offline:true,javaScriptEnabled:false});
      try {
        const page=await metadataContext.newPage();
        for(const [key,report] of Object.entries(metadataReports)){
          await page.goto(pathToFileURL(report).href);
          const notice=key.startsWith('ja')?/メタデータ(?:のパス)?のみ/:/(?:Only metadata paths observed|Metadata paths only)/;
          assert.match(await page.locator('header').innerText(),notice);
          assert.deepEqual(JSON.parse(await page.locator('pre').textContent()),[{id:'000000000001'}]);
          await page.emulateMedia({media:'print'});
          assert.match(await page.locator('header').innerText(),notice);
          assert.equal(await page.locator('pre').isVisible(),!key.endsWith('-normal'));
          if(key.endsWith('-normal'))assert.ok(await page.locator('.sheet').isVisible());
          await page.emulateMedia({media:'screen'});
        }
      } finally {await metadataContext.close();}
      for (const lang of ['en','ja']) {
        const context = await browser.newContext({offline:true});
        try {
          const requests = [], errors = [];
          await context.route(/^https?:\/\//, async route => { requests.push(route.request().url()); await route.abort(); });
          const page = await context.newPage();
          page.setDefaultTimeout(5000);
          page.on('request', req => { if (/^https?:/.test(req.url())) requests.push(req.url()); });
          page.on('pageerror', err => errors.push(err.message));
          await page.addInitScript(() => {
            // Exercise file:// clipboard-denied selection fallback deterministically.
            Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('denied');}}});
          });
          await page.goto(pathToFileURL(reports[lang]).href,{waitUntil:'load'});
          assert.equal(await page.locator('html').getAttribute('lang'),lang);
          assert.equal(await page.locator('article').count(),3);
          assert.match(await page.locator('h1').innerText(),lang==='ja'?/構成情報/:/inventory report/);
          // Classifier changes presentation order, never source identity.
          const parsed = await page.locator('article').evaluateAll(cards=>
            cards.map(c=>[c.id,JSON.parse(c.querySelector('pre.raw').textContent)]));
          assert.equal(new Set(parsed.map(([id])=>id)).size,values.length);
          const sourceOrder=[...values].sort((a,b)=>a[0]<b[0]?-1:a[0]>b[0]?1:0);
          assert.deepEqual(Object.fromEntries(parsed),
            Object.fromEntries(sourceOrder.map(([,v],i)=>['file-'+(i+1),v])));
          assert.deepEqual(parsed.map(([id])=>id),['file-1','file-3','file-2']);
          assert.equal(await page.locator('img').count(),0);
          assert.equal(await page.evaluate(()=>typeof window.injected),'undefined');
          assert.equal(await page.locator('article .structured:visible').count(),3);
          const first = page.locator('article').first();
          assert.equal(await first.locator('pre').isVisible(),false);
          assert.equal(await first.locator('.sheet').count(),1);
          assert.ok(await first.locator('.sheet .literal').first().isVisible());
          assert.match(await first.locator('.sheet').innerText(),/東京 synthetic/);
          const toc=page.locator('.chapter-index a').first();
          await toc.focus();
          await page.keyboard.press('Enter');
          assert.ok((await page.evaluate(()=>location.hash)).startsWith('#chapter-'));
          assert.ok(await page.locator('.chapter:visible').count()>0);
          const tableCard = page.locator('article[data-service=s3]');
          await tableCard.locator('button[data-view=table]').click();
          assert.equal(await tableCard.locator('table tbody tr:visible').count(),2);
          assert.equal(await tableCard.locator('.compact table tbody tr').nth(1).locator('td').nth(1).innerText(),'false');
          await tableCard.locator('button[data-view=raw]').click();
          assert.equal(await tableCard.locator('pre').isVisible(),true);
          await tableCard.locator('button[data-view=parameters]').click();
          assert.equal(await tableCard.locator('pre').isVisible(),false);
          await page.emulateMedia({media:'print'});
          assert.equal(await tableCard.locator('pre').isVisible(),false);
          assert.equal(await tableCard.locator('.structured').isVisible(),true);
          assert.equal(await tableCard.locator('.sheet').count(),2);
          assert.match(await tableCard.locator('.sheet').last().innerText(),/false/);
          await page.emulateMedia({media:'screen'});
          assert.equal(await tableCard.locator('pre').isVisible(),false);
          const visible = () => page.locator('article:visible').count();
          await page.locator('#q').fill('false');
          assert.equal(await visible(),2);
          await page.locator('#q').fill('東京');
          assert.equal(await visible(),1);
          await page.locator('#q').fill('');
          await page.locator('[data-filter=account]').selectOption('000000000002');
          assert.equal(await visible(),2);
          await page.locator('[data-filter=region]').selectOption('ap-northeast-1');
          assert.equal(await visible(),0);
          await page.locator('[data-filter=region]').selectOption('');
          await page.locator('[data-filter=service]').selectOption('future-service');
          assert.equal(await visible(),1);
          await page.locator('[data-filter=operation]').selectOption('get_settings');
          assert.equal(await visible(),1);
          await page.locator('article:visible button[data-copy]').click();
          await page.waitForFunction(()=>window.getSelection().toString().includes('Unknown service'));
          await page.locator('#q').focus();
          assert.equal(await page.locator('#q').evaluate(e=>document.activeElement===e),true);
          await page.emulateMedia({media:'print'});
          assert.equal(await page.locator('.controls').isVisible(),false);
          assert.equal(await page.locator('article:visible pre').isVisible(),false);
          assert.ok(await page.locator('article:visible .sheet').first().isVisible());
          assert.equal(await page.locator('.chapter:visible').count(),1);
          assert.match(await page.locator('.print-scope').innerText(),/1\/3/);
          assert.match(await page.locator('.print-scope').innerText(),/000000000002/);
          assert.match(await page.locator('.print-scope').innerText(),/future-service/);
          assert.match(await page.locator('.print-scope').innerText(),/get_settings/);
          await page.emulateMedia({media:'screen'});
          await page.locator('#q').fill('no <img src=evil>');
          assert.match(await page.locator('.print-scope').innerText(),/0\/3/);
          assert.match(await page.locator('.print-scope').innerText(),/no <img src=evil>/);
          assert.equal(await page.locator('img').count(),0);
          await page.locator('#q').fill('');
          assert.match(await page.locator('.print-scope').innerText(),/1\/3/);
          assert.deepEqual(requests,[]);
          assert.deepEqual(errors,[]);
          console.log('PASS',name,lang,'file://, values, search, four filters, copy fallback, print, no HTTP requests');
        } finally { await context.close(); }
      }
      const reliabilityContext=await browser.newContext({offline:true,viewport:{width:390,height:800}});
      try{
        const page=await reliabilityContext.newPage(),errors=[],requests=[];
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
        await page.addInitScript(()=>{
          window.writes=[];window.pending=[];
          Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:t=>new Promise((resolve,reject)=>{window.writes.push(t);window.pending.push({resolve,reject});})}});
        });
        for(const lang of ['en','ja'])for(const mode of ['normal','compact','legacy']){
          await page.goto(pathToFileURL(reliabilityReports[`${lang}-${mode}`]).href);
          const card=n=>page.locator('article[data-operation=get_'+n+']'), q=page.locator('#q');
          const label=await card('a').locator('[data-copy]').textContent();
          const visible=()=>page.locator('article:visible').evaluateAll(es=>es.map(e=>e.dataset.operation));
          for(const term of ['a  b','a b']){
            await q.fill(term);
            assert.deepEqual(await visible(),[term==='a  b'?'get_a':'get_b']);
            await page.emulateMedia({media:'print'});
            if(mode!=='legacy')assert.ok((await page.locator('.print-scope').innerText()).includes(JSON.stringify(term)));
            assert.equal(await page.locator('article:visible pre').isVisible(),mode!=='normal');
            if(mode==='normal')assert.ok(await page.locator('article:visible .sheet').isVisible());
            await page.emulateMedia({media:'screen'});
          }
          await q.fill('');
          for(const term of ['copy','コピー','✓']){
            await q.fill(term);assert.deepEqual(await visible(),['get_c']);
          }
          await q.fill('');
          await card('a').locator('[data-copy]').click();
          await page.waitForFunction(()=>window.pending.length===1);
          assert.equal(await card('b').locator('[data-copy]').isDisabled(),true);
          await page.evaluate(()=>window.pending.shift().resolve());
          await page.waitForFunction(()=>document.querySelector('article[data-operation=get_a] [data-copy]').textContent.endsWith(' ✓'));
          await card('a').locator('[data-copy]').click();
          await page.waitForFunction(()=>window.pending.length===1);
          assert.equal(await card('a').locator('[data-copy]').textContent(),label);
          await page.evaluate(()=>window.pending.shift().reject(Error('denied')));
          await page.waitForFunction(()=>!document.querySelector('article[data-operation=get_a] [data-copy]').disabled);
          assert.match(await card('a').locator('[data-copy]').textContent(),lang==='ja'?/手動コピー/:/copy manually/);
          assert.equal(await page.evaluate(()=>window.getSelection().toString()),'"a  b"');
          await card('b').locator('[data-copy]').click();
          await page.waitForFunction(()=>window.pending.length===1);
          assert.equal(await card('a').locator('[data-copy]').textContent(),label);
          await page.evaluate(()=>window.pending.shift().resolve());
          await page.waitForFunction(()=>document.querySelector('article[data-operation=get_b] [data-copy]').textContent.endsWith(' ✓'));
          for(const term of ['copy','コピー','✓']){
            await q.fill(term);assert.deepEqual(await visible(),['get_c']);
          }
          await q.fill('');
          if(mode==='normal'){
            const p=card('page'),overflow=card('overflow'),boundary=card('boundary');
            await p.locator('[data-lazy]').click();
            await p.locator('.lazy-nav button').nth(1).click();
            await overflow.locator('[data-lazy]').click();
            assert.equal(await p.locator('.lazy').isVisible(),true);
            assert.equal(await p.locator('.lazy-nav [role=status]').textContent(),'51–100 / 300');
            assert.equal(await overflow.locator('[data-lazy]').isVisible(),false);
            await boundary.locator('[data-lazy]').click();
            assert.equal(await boundary.locator('.lazy').isVisible(),true);
            assert.equal(await page.locator('.lazy:visible').count(),1);
            await boundary.locator('[data-lazy]').click();
            await card('deep').locator('details').evaluateAll(ds=>ds.forEach(d=>d.open=true));
            const literal=card('deep').locator('.literal').last();
            const bounds=await literal.boundingBox();
            assert.ok(bounds && bounds.x+bounds.width<=390,JSON.stringify(bounds));
            const deepLazy=card('deep_lazy');
            await deepLazy.locator('[data-lazy]').click();
            for(let depth=0;depth<39;depth++){
              const next=deepLazy.locator('.lazy details:not([open])').first();
              await next.locator('summary').click();
              await page.waitForFunction(()=>[...document.querySelectorAll('article[data-operation=get_deep_lazy] details[open]')].every(d=>d.querySelector(':scope > div').childNodes.length>0));
            }
            const deepValue=deepLazy.locator('.lazy code').filter({hasText:'x'.repeat(60)});
            const lazyBounds=await deepValue.boundingBox();
            assert.ok(lazyBounds && lazyBounds.x+lazyBounds.width<=390,JSON.stringify(lazyBounds));
          }
        }
        assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
        console.log('PASS',name,'scope whitespace, copy single-flight/retry, stable search, failed lazy switch and mobile depth');
      } finally {await reliabilityContext.close();}
      const compactContext=await browser.newContext({offline:true});
      try{
        const page=await compactContext.newPage(),errors=[],requests=[];
        page.on('pageerror',e=>errors.push(e.message));
        page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
        await page.goto(pathToFileURL(compactReport).href);
        assert.match(await page.locator('.print-scope').innerText(),/3\/3/);
        await page.locator('[data-filter=region]').selectOption('us-east-1');
        await page.emulateMedia({media:'print'});
        assert.equal(await page.locator('article:visible').count(),2);
        assert.match(await page.locator('.print-scope').innerText(),/2\/3/);
        assert.match(await page.locator('.print-scope').innerText(),/us-east-1/);
        assert.equal(await page.locator('.controls').isVisible(),false);
        assert.deepEqual(errors,[]);assert.deepEqual(requests,[]);
        console.log('PASS',name,'scoped compact print');
      }finally{await compactContext.close();}
      const lazyContext=await browser.newContext({offline:true});
      try{
        const page=await lazyContext.newPage(),errors=[],requests=[];
        page.setDefaultTimeout(5000);
        page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
        await page.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async()=>{throw Error('denied')}}}));
        await page.goto(pathToFileURL(lazyReport).href);
        const card=n=>page.locator('article[data-operation=get_'+n+']');
        for(const n of [10,20,65]){
          const c=card(n);
          await c.locator('[data-lazy]').click();
          assert.equal(await page.locator('.lazy:visible').count(),1);
          assert.equal(await c.locator('pre').isVisible(),false);
          assert.equal(await c.locator('.lazy').getByText('900719925474099312345',{exact:true}).count(),1);
          assert.equal(await c.locator('.lazy img').count(),0);
          const a=c.locator('.lazy details').first();
          await a.locator('summary').first().click();
          const b=a.locator('details').first();await b.locator('summary').first().click();
          const d=b.locator('details').first();await d.locator('summary').first().click();
          const first=d.locator(':scope > div > dl > dd > details').first();await first.locator('summary').first().click();
          await first.getByText('"i-fictional-0"',{exact:true}).waitFor();
          if(n===65){
            await d.locator('button').filter({hasText:/^Next$/}).first().click();
            const last=d.locator(':scope > div > dl > dd > details').last();await last.locator('summary').first().click();
            await last.getByText('"i-fictional-64"',{exact:true}).waitFor();
            assert.equal(await d.getByText('51–65 / 65',{exact:true}).count(),1);
            await d.locator('summary').first().click();
            await page.waitForFunction(()=>document.querySelector('article[data-operation=get_65] .lazy details details details').querySelectorAll('[data-lazy-row]').length===0);
          }
        }
        await page.locator('#q').fill('i-fictional-64');assert.equal(await page.locator('article:visible').count(),1);
        await page.locator('#q').fill('');
        await page.emulateMedia({media:'print'});assert.equal(await card(65).locator('pre').isVisible(),true);assert.equal(await page.locator('.lazy:visible').count(),0);
        await page.emulateMedia({media:'screen'});
        await card(65).locator('button[data-copy]').click();
        await page.waitForFunction(()=>window.getSelection().toString().includes('900719925474099312345'));
        assert.equal(await page.locator('.lazy:visible').count(),0);
        const rows=page.locator('article[data-operation=get_rows]');
        await rows.locator('[data-lazy]').click();
        await rows.locator('.lazy details').evaluateAll(ds=>ds.forEach(d=>d.open=true));
        await rows.getByText('Display limit.',{exact:false}).first().waitFor();
        assert.ok(await rows.locator('[data-lazy-row]').count()<=2000);
        await rows.locator('.lazy details').first().evaluate(d=>d.open=false);
        await page.waitForFunction(()=>document.querySelector('article[data-operation=get_rows] .lazy details').querySelectorAll('[data-lazy-row]').length===0);
        await rows.locator('button:visible').filter({hasText:/^Retry$/}).first().click();
        assert.ok(await rows.locator('[data-lazy-row]').count()<=2000);
        const tooMany=page.locator('article[data-operation=get_nodes]');
        await tooMany.locator('[data-lazy]').click();
        assert.equal(await tooMany.locator('pre').isVisible(),true);
        assert.equal(await page.locator('.lazy:visible').count(),1);
        assert.equal(await rows.locator('.lazy').isVisible(),true);
        assert.equal(await tooMany.locator('[data-lazy]').isVisible(),false);
        assert.match(await tooMany.locator('.view-fallback').innerText(),/limit or parse error/);
        assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);
        console.log('PASS',name,'lazy EC2 10/20/65, pagination, fidelity, single active tree, row/node limits, raw copy, print, offline');
      }finally{await lazyContext.close();}
      if (name === 'chromium') {
        const actual = await browser.newContext({offline:true, permissions:['clipboard-read','clipboard-write']});
        try {
          const page = await actual.newPage();
          await page.goto(pathToFileURL(reports.en).href);
          const expected = await page.locator('pre').first().textContent();
          await page.locator('article button[data-copy]').first().click();
          await page.waitForFunction(()=>document.querySelector('article button[data-copy]').textContent.endsWith(' ✓'));
          assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),expected);
          const pdf = await page.pdf({format:'A4'});
          assert.equal(pdf.subarray(0,5).toString(),'%PDF-');
          assert.ok(pdf.length>1000);
          // Actual Chromium print output for the public 65-volume fixture.
          // Chromium's pinned PDF writer emits uncompressed Page dictionaries;
          // count those only, not the Pages tree or arbitrary text.
          const pageCount=pdf=>[...pdf.toString('latin1').matchAll(/\/Type\s*\/Page\b/g)].length;
          await page.goto(pathToFileURL(join(demoSite,'single-ja.html')).href);
          await page.locator('[data-filter=operation]').selectOption('describe_volumes');
          await page.locator('[data-filter=region]').selectOption('ap-northeast-1');
          const volumes=page.locator('article[data-operation=describe_volumes][data-region=ap-northeast-1]').first();
          await volumes.locator('.record-nav input').fill('064');
          const options={format:'A4',printBackground:true,margin:{top:'12mm',bottom:'12mm',left:'10mm',right:'10mm'}};
          const dense=await page.pdf(options);
          await page.locator('#print-details').check();
          const details=await page.pdf(options);
          const densePages=pageCount(dense),detailPages=pageCount(details);
          assert.ok(densePages>0&&detailPages>0,'PDF page dictionaries not found');
          assert.ok(densePages<detailPages,'complete matrix should be denser than individual sheets');
          console.log('PASS chromium native clipboard and PDF generation; A4 matrix/detail pages',densePages,detailPages);
        } finally { await actual.close(); }
      }
      const nojs = await browser.newContext({javaScriptEnabled:false,offline:true});
      try {
        const page=await nojs.newPage();
        await page.goto(pathToFileURL(reports.en).href);
        assert.equal(await page.locator('article:visible').count(),3);
        assert.match(await page.locator('pre').first().innerText(),/東京/);
        assert.equal(await page.locator('.controls').isVisible(),false);
        assert.equal(await page.locator('button[data-copy]:visible').count(),0);
        await page.goto(pathToFileURL(lazyReport).href);
        assert.equal(await page.locator('button[data-lazy]:visible').count(),0);
        assert.equal(await page.locator('pre:visible').count(),5);
        await page.goto(pathToFileURL(join(demoSite,'single-ja.html')).href);
        const volumes=page.locator('article[data-operation=describe_volumes][data-region=ap-northeast-1]').first();
        assert.equal(await volumes.locator('.record-detail:visible').count(),65);
        assert.ok(await volumes.locator('pre').isVisible());
        assert.equal(await volumes.locator('.record-nav').isVisible(),false);
        assert.equal(await page.locator('[data-service-aware]:visible').count(),6);
        for(const card of await page.locator('article:has([data-service-aware])').all()){
          assert.ok(await card.locator('pre').isVisible());
          assert.ok(await card.locator('.record-detail:visible').count()>0);
          assert.equal(await card.locator('[data-lazy]').isVisible(),false);
        }
        console.log('PASS',name,'no JavaScript, all 65 records, six enhanced sheets and canonical raw');
      } finally { await nojs.close(); }
    } finally { await browser.close(); }
  }
} finally { rmSync(temp,{recursive:true,force:true}); }
