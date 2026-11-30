const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('fs');
const {execFileSync} = require('child_process');
const path = require('path');
const assert = require('assert');

(async()=>{
  const out=path.resolve('artifacts/screenshots');fs.mkdirSync(out,{recursive:true});
  const answers=JSON.parse(execFileSync(path.resolve('.venv/Scripts/python.exe'),['-c',
    'import json; from study import StudySession; s=StudySession(seed=11); print(json.dumps(dict(code=[r.name for r in s.game.signals], planet=s.planet.answer)))'],{encoding:'utf8'}));
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:1000},deviceScaleFactor:1});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const api=()=>page.request.get('http://127.0.0.1:8765/api/state').then(r=>r.json());
  const idle=async()=>{for(let i=0;i<200;i++){const s=await api();if(['playing','ready','complete','error'].includes(s.phase)){assert.notEqual(s.phase,'error');await page.waitForTimeout(350);return s;}await page.waitForTimeout(150);}throw Error('Idle timeout');};
  async function click(selector){await page.locator(selector).waitFor({state:'visible'});await Promise.all([page.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),page.locator(selector).click()]);return idle();}
  await page.goto('http://127.0.0.1:8765');await page.locator('#start:not([disabled])').waitFor();
  let s=await click('#start');assert.equal(s.stage,'mission_1');
  assert(s.cues.length>=6);assert(await page.evaluate(()=>audio?.state==='running'));
  await page.screenshot({path:path.join(out,'mission-1.png'),fullPage:true});
  await click('#ready');
  for(const letter of answers.code)await click(`.answer[data-cmd="${letter==='A'?'B':'A'}"]`);
  s=await api();assert.equal(s.stage,'mission_1');
  await click('#ready');for(const letter of answers.code)s=await click(`.answer[data-cmd="${letter}"]`);
  assert.equal(s.stage,'mission_2');assert.deepEqual(s.view.candidates,{A:{},B:{},C:{}});
  assert.deepEqual(await page.locator('.planet-card h2').allTextContents(), Object.values(s.view.names));
  // Record the first real clue reveal directly from the rendered globe.
  await page.evaluate(()=>{
    window.revealClip=new Promise(resolve=>{
      const observer=new MutationObserver(()=>{
        if(!document.querySelector('.new-clue'))return;
        observer.disconnect();
        const canvas=document.querySelector('.planet-art canvas');
        const frames=[];
        const start=performance.now();
        function sample(now){
          if(now-start>=frames.length*50)frames.push(canvas.toDataURL().split(',')[1]);
          if(frames.length<21)requestAnimationFrame(sample);
          else resolve(frames);
        }
        requestAnimationFrame(sample);
      });
      observer.observe(document.querySelector('#planets'),{childList:true});
    });
  });
  s=await click('#hint');
  assert.equal(s.view.inspected.length,1);
  const firstClue=s.view.inspected[0];
  for(const values of Object.values(s.view.candidates))assert.match(values[firstClue],/^[A-Za-z]+$/);
  const globePixel=()=>page.locator('.planet-art canvas').first().evaluate(c=>c.toDataURL());
  const turning=await globePixel();
  await page.waitForTimeout(950);
  const rest=await globePixel();
  assert.notEqual(turning,rest,'Surface should turn during reveal');
  const frames=await page.evaluate(()=>window.revealClip);
  assert(new Set(frames).size>5);
  const frameDir=path.resolve('artifacts/qa/reveal-frames');
  fs.mkdirSync(frameDir,{recursive:true});
  frames.forEach((frame,i)=>fs.writeFileSync(path.join(frameDir,String(i).padStart(2,'0')+'.png'),Buffer.from(frame,'base64')));
  s=await click('#replay');
  assert.deepEqual(s.view.inspected,[firstClue]);
  assert.equal(await globePixel(),rest,'Replaying a clue should not spin');
  await page.emulateMedia({reducedMotion:'reduce'});
  s=await click('#hint');
  assert.equal(s.view.inspected.length,2);
  assert.equal(await globePixel(),rest,'Reduced motion should show the stationary planet');
  assert.equal(await page.locator('.new-clue').count(),3);
  await page.emulateMedia({reducedMotion:'no-preference'});
  await click('#hint');s=await click('#hint');
  assert.equal(s.view.inspected.length,4);
  assert(await page.locator('#hint').isDisabled());
  await page.waitForTimeout(900);
  await page.screenshot({path:path.join(out,'mission-2.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.waitForTimeout(250);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.screenshot({path:path.join(out,'mission-2-mobile.png'),fullPage:true});
  await page.setViewportSize({width:1440,height:1000});
  s=await click(`#planets [data-cmd="${answers.planet}"]`);assert.equal(s.phase,'complete');
  assert.match(await page.locator('#intro').textContent(), /Congratulations.*both missions/);
  await page.screenshot({path:path.join(out,'completed.png'),fullPage:true});
  assert.deepEqual(errors,[]);
  await click('#restart');assert.equal((await api()).phase,'ready');
  const receipt={checks:['automatic handoff after the correct rhythm code','wrong-code recovery','rhythm browser audio context and cues','hidden planet clues','planet names','direct planet submission and congratulations','restart','390px overflow check','clue reveal spin','no spin on repeat','reduced motion'],javascript_errors:errors,screenshots:fs.readdirSync(out).filter(n=>n.endsWith('.png'))};
  fs.writeFileSync(path.join(out,'receipt.json'),JSON.stringify(receipt,null,2));console.log(JSON.stringify(receipt));
  await browser.close();
})().catch(e=>{console.error(e);process.exit(1);});
