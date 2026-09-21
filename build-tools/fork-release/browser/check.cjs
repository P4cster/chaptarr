const {chromium}=require('playwright');
const fs=require('fs');const assert=require('assert');
(async()=>{
const browser=await chromium.launch({headless:true,args:['--no-sandbox']});const page=await browser.newPage({viewport:{width:1400,height:1100}});const errors=[],checks=[];
page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>new URL(r.request().url()).hostname==='127.0.0.1'?r.continue():r.abort());
const input=n=>page.locator(`input[name="${n}"]`);
const open=async name=>{await page.locator('[class*="Indexer-indexer-"]').filter({hasText:name}).locator('button').first().click();await input('audiobookCategoryRanges').waitFor();};
const save=async code=>{const wait=page.waitForResponse(r=>/\/api\/v1\/indexer\/\d+(\?|$)/.test(r.url())&&['PUT','POST'].includes(r.request().method()));await page.getByRole('button',{name:'Save',exact:true}).click();assert.equal((await wait).status(),code);};
try{
await page.goto(`http://127.0.0.1:${process.argv[2]}/settings/indexers`);
for(const kind of ['Newznab','Torznab']){
await open('Isolated '+kind);assert(await input('useManualCategoryRanges').isChecked());assert.equal(await input('audiobookCategoryRanges').inputValue(),'42-60');
await input('audiobookCategoryRanges').fill('60-42');await save(400);await page.getByText('Use comma-separated positive integer IDs or inclusive ranges (a-b), with a <= b and IDs <= 2147483647.',{exact:true}).waitFor();
let text=await page.locator('body').innerText();fs.writeFileSync(`browser-${kind}-invalid.txt`,text);assert(/range|invalid/i.test(text));await page.screenshot({path:`browser-${kind}-invalid.png`,fullPage:true});
await input('audiobookCategoryRanges').fill('42-60');await input('ebookCategoryRanges').fill('60-80');await save(400);await page.getByText('Audiobook and ebook category ranges must not overlap.',{exact:true}).waitFor();
await input('ebookCategoryRanges').fill('73, 7000-7999');await input('useManualCategoryRanges').focus();await page.keyboard.press('Space');await save(202);await input('audiobookCategoryRanges').waitFor({state:'hidden'});
await open('Isolated '+kind);assert(!(await input('useManualCategoryRanges').isChecked()));assert.equal(await input('audiobookCategoryRanges').inputValue(),'42-60');assert.equal(await input('ebookCategoryRanges').inputValue(),'73, 7000-7999');await input('useManualCategoryRanges').focus();await page.keyboard.press('Space');await input('audiobookCategoryRanges').fill('42-59, 60');await save(202);await input('audiobookCategoryRanges').waitFor({state:'hidden'});
await open('Isolated '+kind);assert(await input('useManualCategoryRanges').isChecked());assert.equal(await input('audiobookCategoryRanges').inputValue(),'42-59, 60');await page.screenshot({path:`browser-${kind}-saved.png`,fullPage:true});await page.getByRole('button',{name:'Cancel',exact:true}).click();checks.push(kind+': rendered fields, reversed/overlap errors, toggle off/save/reopen retained text, toggle on/edit/save/reopen passed');
}
assert.deepEqual(errors,[]);
for(const kind of ['Newznab','Torznab']){
await page.locator('[class*="Indexers-addIndexer-"]').click();await page.locator('[class*="AddIndexerItem-indexer-"]').filter({has:page.getByText(kind,{exact:true})}).locator('button').first().click();await input('useManualCategoryRanges').waitFor();assert(!(await input('useManualCategoryRanges').isChecked()));assert.equal(await input('audiobookCategoryRanges').inputValue(),'');assert.equal(await input('ebookCategoryRanges').inputValue(),'');await page.screenshot({path:`browser-${kind}-default.png`,fullPage:true});await page.getByRole('button',{name:'Cancel',exact:true}).click();checks.push(kind+': add dialog renders default off and empty range fields');
}
fs.writeFileSync('browser-result.json',JSON.stringify({passed:true,checks,errors},null,2));
}finally{await page.screenshot({path:'browser-final.png',fullPage:true});fs.writeFileSync('browser-final-dom.txt',await page.locator('body').innerText());fs.writeFileSync('browser-errors.json',JSON.stringify(errors,null,2));await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
