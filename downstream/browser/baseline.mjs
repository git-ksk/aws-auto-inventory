// SPDX-License-Identifier: Apache-2.0
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {writeFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {join} from 'node:path';
const sha='c0b3b98a90810af4b763a80788a1beb70f1abf54';
const digest='b71cdbb329b193d63d9abcb4ced509b3c74e004c2927440022fc9e345c842508';
export function baseline(repo,temp){
  const git=(...args)=>execFileSync('git',args,{cwd:repo,stdio:['ignore','pipe','pipe']});
  try{git('cat-file','-e',sha+'^{commit}');}
  catch{
    // Public immutable revision, no credentials, no checkout or execution
    // of baseline code until its exact renderer bytes have been verified.
    git('fetch','--no-tags','--depth=1','https://github.com/git-ksk/aws-auto-inventory.git',sha);
  }
  const data=git('show',sha+':downstream/report.py');
  assert.equal(createHash('sha256').update(data).digest('hex'),digest);
  const path=join(temp,'released-026.py');writeFileSync(path,data);
  return path;
}
