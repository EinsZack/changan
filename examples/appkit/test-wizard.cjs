// From the server repository: node examples/appkit/test-wizard.cjs tmp/intake
const {chromium}=require('../../web/node_modules/playwright'), path=require('path'), fs=require('fs'), assert=require('node:assert/strict');
(async()=>{
 const root=path.resolve(process.argv[2]), b=await chromium.launch({args:['--no-sandbox']});
 try {
 const page=await b.newPage({viewport:{width:1300,height:880}});page.setDefaultTimeout(5000);page.on('pageerror',console.error);page.on('dialog',d=>d.accept());
 await page.goto('file://'+root+'/AppKit/02-应用打包助手.html');
 async function save(btn,filename){const [item]=await Promise.all([page.waitForEvent('download'),page.click('#'+btn)]);await item.saveAs(root+'/check/'+filename)}
 await page.screenshot({path:root+'/AppKit/wizard.png'});
 await save('save','binary.zip');await save('draft','draft.json');
 await page.fill('#appid','BAD-ID');await page.click('#save');assert.match(await page.innerText('#msg'),/ID/);
 await page.click('#demo1');await page.fill('#appid','lab-photo-bright');await save('save','bright.zip');
 await page.click('#demo2');await save('save','batch.zip');
 await page.click('#demo0');await page.fill('#appid','lab-bw-guide');await save('save','test.zip');
 await page.setInputFiles('#saved',root+'/check/draft.json');await page.fill('#ref','test/repo/team-binary@sha256:'+'b'.repeat(64));await save('final','test-final.json');
 if(fs.existsSync(root+'/check/published.json')){
 let app=JSON.parse(fs.readFileSync(root+'/check/published.json'));await page.setInputFiles('#saved',root+'/check/published-draft.json');await page.fill('#ref',app.image);await save('final','real.json');assert.deepEqual(JSON.parse(fs.readFileSync(root+'/check/real.json')),app);
 }
 console.log('Wizard downloads OK');
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
