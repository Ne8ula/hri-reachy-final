const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('fs');
const {execFileSync} = require('child_process');
const path = require('path');
const assert = require('assert');

(async()=>{
  const base = process.env.ASTROBOT_URL || 'http://127.0.0.1:8765';
  const out=path.resolve(process.env.ASTROBOT_CAPTURES || 'artifacts/screenshots');fs.mkdirSync(out,{recursive:true});
  const sets=JSON.parse(execFileSync(path.resolve(process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'),['-c',
    "import json; from planet_readings import FLIGHT_SETS; print(json.dumps({','.join(names):names.index(target) for flight in FLIGHT_SETS for names,target,_,_ in flight}))"],{encoding:'utf8'}));
  const answer = state => 'ABC'[sets[Object.values(state.view.names).join(',')]];
  const browser=await chromium.launch({channel:'msedge',headless:true,args:['--enable-unsafe-swiftshader']});
  const context=await browser.newContext({viewport:{width:1440,height:1000},deviceScaleFactor:1});
  const controller=await context.newPage();
  await controller.goto(base+'/controller');
  let [page]=await Promise.all([controller.waitForEvent('popup'),controller.locator('#open-projector').click()]);
  await page.setViewportSize({width:1440,height:1000});
  const errors=[];for(const tab of [page,controller]) tab.on('pageerror',e=>errors.push(e.message));
  const api=()=>page.request.get(base+'/api/state').then(r=>r.json());
  const idle=async()=>{for(let i=0;i<200;i++){const s=await api();if(['playing','ready','complete','error','tutorial','paused'].includes(s.phase)){assert.notEqual(s.phase,'error');await page.waitForTimeout(350);return s;}await page.waitForTimeout(150);}throw Error('Idle timeout');};
  async function press(selector) {
    const [response]=await Promise.all([controller.waitForResponse(r=>r.url().endsWith('/api/command')&&r.request().method()==='POST'),controller.locator(selector).click()]);
    assert(response.ok(), await response.text());
  }
  async function click(selector){await press(selector);return idle();}
  async function guide(round, inspect=false) {
    const dialog=page.getByRole('dialog');
    await dialog.waitFor();
    assert.equal(await page.locator('#guide-count').innerText(),'Step 1 of 3');
    if(inspect) {
      const before=await api();
      assert.equal(before.phase,'tutorial');
      assert(!before.view.opening);
      assert.match(before.tutorial.caption, /five minutes to get me out/i);
      assert.equal((await click('#pause-button')).phase,'paused');
      await dialog.waitFor({state:'hidden'});
      assert.equal((await click('#pause-button')).phase,'tutorial');
      await dialog.waitFor();
      assert.equal((await page.request.post(base+'/api/command',{data:{command:'A'}})).status(),409);
      assert.equal((await page.request.post(base+'/api/command',{data:{command:'help'}})).status(),409);
      await page.keyboard.press('Escape');
      assert(await dialog.isVisible());
      assert.equal(await dialog.locator('progress').count(), 0);
      assert.equal(await page.locator('#guide-copy').innerText(), before.tutorial.caption);
      await page.screenshot({path:path.join(out,'round-guide.png')});
    }
    await click('#start-button');
    if(inspect) {
      await page.setViewportSize({width:390,height:844});
      await page.reload();
      await dialog.waitFor();
      assert.equal(await page.locator('#guide-count').innerText(),'Step 2 of 3');
      assert.equal(await page.locator('#guide-worlds img').count(),3);
      const bounds = await dialog.boundingBox();
      assert(bounds.x >= 0 && bounds.x + bounds.width <= 390 && bounds.y >= 0 && bounds.y + bounds.height <= 844);
      assert.equal(await dialog.locator('button').count(),0);
      await page.screenshot({path:path.join(out,'round-guide-mobile.png')});
      await page.setViewportSize({width:1440,height:1000});
      await click('#guide-back');
      await click('#start-button');
    }
    await click('#start-button');
    await controller.getByRole('button',{name:'Start round',exact:true}).waitFor();
    const state=await click('#start-button');
    assert.equal(state.phase,'playing');
    await dialog.waitFor({state:'hidden'});
    return state;
  }
  await page.locator('#radio-intro').waitFor();
  assert.equal(await controller.locator('.monitor-glass').count(),0);
  assert.equal(await page.locator('#dot-field').count(),0);
  const backdrop = await page.evaluate(()=>{
    const dots = getComputedStyle(document.body,'::before');
    return [dots.backgroundImage, dots.backgroundSize, dots.animationName];
  });
  assert.match(backdrop[0], /radial-gradient/);
  assert.deepEqual(backdrop.slice(1), ['15px 15px','none']);
  assert.equal(await page.locator('main button,main input,dialog button').count(),0);
  assert.match(await page.locator('#radio-intro').innerText(), /radio is broken.*Show Hint for help/);
  assert.match(await page.locator('#radio-intro').innerText(), /five minutes to get me out before my supplies run out/i);
  assert.equal(await page.locator('header [role=timer] b').innerText(), '5:00');
  assert.equal(await page.locator('#launch-art img').count(),1);
  await page.getByRole('img',{name:'Saturn',exact:true}).evaluate(img=>img.decode());
  await page.screenshot({path:path.join(out,'ready.png'),fullPage:true});
  await click('#effects');
  assert.equal((await api()).effects_enabled, false);
  await controller.reload();
  await controller.locator('#effects[aria-pressed="false"]').waitFor();
  await click('#effects');
  assert.equal((await api()).effects_enabled, true);
  await click('#music');
  assert.equal((await api()).music_enabled, false);
  assert.equal((await api()).effects_enabled, true);
  await controller.reload();
  await controller.locator('#music[aria-pressed="false"]').waitFor();
  await click('#music');
  assert.equal((await api()).music_enabled, true);
  await controller.locator('#crew-name').fill('Moon Moths');
  await page.close();
  [page]=await Promise.all([controller.waitForEvent('popup'),press('#start-button')]);
  page.on('pageerror',e=>errors.push(e.message));
  await page.setViewportSize({width:1440,height:1000});
  let s=await guide(1,true);assert.equal(s.stage,'mission_1');
  assert.equal(await page.locator('#title').innerText(),'Find the Planet I’m On');
  assert(await page.locator('#density-tip').isVisible());
  assert.match(await page.locator('#density-tip').innerText(), /Did you know/);
  assert.equal(await page.locator('#density-tip').evaluate(el=>el.nextElementSibling.id),'card-prompt');
  const firstFact = await page.locator('#density-tip-copy').textContent();
  assert(firstFact.trim());
  await page.waitForFunction(previous => document.querySelector('#density-tip-copy').textContent !== previous,
    firstFact, {timeout: 13000});
  const timerText = () => page.locator('header [role=timer] b').textContent();
  assert.match(await timerText(), /^[0-4]:[0-5][0-9]$/);
  assert.equal(await page.locator('header [role=timer]').count(), 1);
  assert(await page.locator('#intro').isHidden());
  const firstNames = Object.values(s.view.names);
  const firstOpening = await page.locator('#dialogue').innerText();
  await page.waitForFunction(()=>document.querySelectorAll('model-viewer.loaded').length===3);
  async function checkCardFacts() {
    return page.locator('.planet-card').evaluateAll(cards => cards.map(card => {
      const bounds = card.getBoundingClientRect();
      const values = [...card.querySelectorAll('dd')];
      const fits = values.every(value => {
        const range = document.createRange();
        range.selectNodeContents(value);
        return [...range.getClientRects()].every(rect =>
          rect.left >= bounds.left && rect.right <= bounds.right &&
          rect.top >= bounds.top && rect.bottom <= bounds.bottom);
      });
      return {fits, width:bounds.width, bottom:bounds.bottom, font:parseFloat(getComputedStyle(values[0]).fontSize),
        temperature:values[1].textContent};
    }));
  }
  for (const width of [1440, 1280, 820, 390, 320]) {
    await page.setViewportSize({width, height:width === 1280 ? 720 : 844});
    for (const facts of await checkCardFacts()) {
      assert(facts.fits && facts.font >= 17);
      assert.doesNotMatch(facts.temperature, /[\d°]/);
      if (width === 1440) assert(facts.width > 400);
      if (width === 1280) assert(facts.bottom <= 720, 'Projector cards extend below the screen');
    }
  }
  await page.setViewportSize({width:1440,height:1000});
  await page.screenshot({path:path.join(out,'mission-1.png'),fullPage:true});
  async function scan(name) {
    const image = fs.readFileSync(path.resolve('card-jpegs',name+'.jpg'));
    for (let i = 0; i < 3; i++) {
      const r = await page.request.post(base+'/api/cards',{headers:{'Content-Type':'image/jpeg'},data:image});
      assert(r.ok(),await r.text());
    }
    return idle();
  }
  // In the first seed-11 deal, the freezing-temperature clue rules out Venus.
  await click('#hint');
  const wrong=Object.keys(s.view.names).find(letter=>s.view.names[letter]==='Venus');
  await controller.screenshot({path:path.join(out,'facilitator.png'),fullPage:true});
  assert.match(await page.locator('#card-prompt').innerText(),/Hint.*Listen Again/);
  assert.equal(await page.locator('.scan-signal i').evaluate(el=>getComputedStyle(el).animationName),'scan-orbit');
  assert.equal((await click('#pause-button')).phase,'paused');
  await page.locator('body[data-phase="paused"]').waitFor();
  const frozen = await timerText();
  await page.waitForTimeout(1200);
  assert.equal(await timerText(), frozen);
  assert.equal((await click('#pause-button')).phase,'playing');
  await press('[data-play="'+wrong+'"]');
  await page.locator('#selection[data-result="retry"]').waitFor();
  assert.match(await page.locator('#selected-message').textContent(),new RegExp(s.view.names[wrong]));
  await page.screenshot({path:path.join(out,'choice-retry.png')});
  await idle();
  await scan(wrong);
  await scan('Hint');
  await scan('Listen Again');
  assert.equal(await page.locator('#dialogue').innerText(),firstOpening);
  const correctScan=scan(answer(s));
  await page.locator('#selection[data-result="correct"]').waitFor();
  assert.match(await page.locator('#selected-name').innerText(),new RegExp(s.view.names[answer(s)]));
  await page.screenshot({path:path.join(out,'choice-correct.png')});
  s=await correctScan;
  assert.equal(s.phase,'playing');
  assert(firstNames.every(name=>!Object.values(s.view.names).includes(name)));
  assert.equal(s.view.inspected.length,0);
  assert.equal(await page.locator('#title').innerText(),'Find My Home Planet');
  await page.waitForFunction(points=>Number(document.querySelector('#meter-points').textContent)===points,s.score.awards[0].points);
  assert.equal(await page.locator('#meter-crew').innerText(),'Moon Moths');
  assert.equal(s.score.awards[0].mission,1);
  assert.equal(s.score.awards[0].wrong_choices,2);
  assert.equal(s.score.awards[0].points,58+s.score.awards[0].discovery+s.score.awards[0].pace);
  assert.equal(s.stage,'mission_2');
  assert.equal(await page.locator('.planet-card dd').count(),12);
  const names=await page.locator('.planet-card h2').evaluateAll(bs=>bs.map(b=>b.lastChild.textContent));
  assert.deepEqual(names,Object.values(s.view.names));
  await page.waitForFunction(()=>document.querySelectorAll('model-viewer.loaded').length===3);
  const model = page.locator('model-viewer').first();
  await model.scrollIntoViewIfNeeded();
  await page.waitForFunction(()=>document.querySelector('model-viewer').modelIsVisible);
  assert.equal(await page.locator('model-viewer[camera-controls]').count(),0);
  const angle = await model.evaluate(el=>el.turntableRotation);
  await page.waitForFunction(before=>Math.abs(document.querySelector('model-viewer').turntableRotation-before)>.02,angle);
  assert.equal(s.score.awards.length,1);
  assert(s.score.awards[0].discovery < 20);
  const opening=await page.locator('#dialogue').textContent();
  await page.screenshot({path:path.join(out,'mission-2.png'),fullPage:true});
  const first=await scan('Hint');
  assert.equal(first.view.inspected.length,1);
  assert.notEqual(await page.locator('#dialogue').textContent(),opening);
  s=await scan('Listen Again');
  assert.deepEqual(s.view.inspected, first.view.inspected);
  assert.equal(await page.locator('#dialogue').textContent(),opening);
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.locator('.scan-signal i').evaluate(el=>getComputedStyle(el).animationName),'none');
  await page.waitForFunction(()=>document.querySelectorAll('model-viewer[auto-rotate]').length===0);
  for(let i=2;i<=4;i++) {
    s=await click('#hint');
    assert.equal(s.view.inspected.length,i);
  }
  assert(await controller.locator('#hint').isDisabled());
  await click('#replay');
  assert.equal(await page.locator('#dialogue').textContent(),opening);
  await page.setViewportSize({width:390,height:844});await page.waitForTimeout(250);
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  for (const card of await page.locator('.planet-card').all()) {
    await card.scrollIntoViewIfNeeded();
    await card.locator('model-viewer.on-screen').waitFor();
  }
  await page.evaluate(()=>scrollTo(0,0));
  await page.waitForTimeout(300);
  await page.screenshot({path:path.join(out,'mission-2-mobile.png'),fullPage:true});
  await page.setViewportSize({width:1440,height:1000});
  s=await scan(answer(s));assert.equal(s.phase,'complete');
  assert.match(await page.locator('#intro').textContent(), /Congratulations.*home planet/);
  await page.screenshot({path:path.join(out,'completed.png'),fullPage:true});
  assert.equal(s.score.crew,'Moon Moths');
  assert.equal(s.score.awards.length,2);
  assert(await page.locator('#rankings').getByText('Moon Moths').isVisible());
  await page.reload();
  await page.locator('#results').waitFor({state:'visible'});
  assert(await page.locator('#final-score').innerText());
  await click('#restart');
  await controller.locator('#crew-name').fill('Comets');
  await click('#start-button');
  s=await guide(1);
  assert.notDeepEqual(Object.values(s.view.names), firstNames);
  const crewSets = new Set([firstNames.join(','), Object.values(s.view.names).join(',')]);
  s=await click('[data-play="'+answer(s)+'"]');
  s=await click('[data-play="'+answer(s)+'"]');
  assert.equal(s.phase,'complete');
  assert.equal(s.score.standings.filter(row=>row.finished).length,2);
  assert.equal(s.score.awards.length,2);
  assert.equal(s.score.awards[0].discovery,20);
  await page.screenshot({path:path.join(out,'session-leaderboard.png'),fullPage:true});
  for (const crew of ['Stargazers', 'Sunspots']) {
    await click('#restart');
    await controller.locator('#crew-name').fill(crew);
    await click('#start-button');
    s=await guide(1);
    crewSets.add(Object.values(s.view.names).join(','));
    for (const stage of ['mission_1', 'mission_2']) {
      assert.equal(s.stage, stage);
      for (let i=1; i<=4; i++) {
        s=await click('#hint');
        assert.equal(s.view.inspected.length, i);
      }
      s=await click('[data-play="'+answer(s)+'"]');
    }
    assert.equal(s.phase,'complete');
  }
  assert.equal(crewSets.size,4);
  assert.deepEqual(errors,[]);
  await click('#restart');assert.equal((await api()).phase,'ready');
  const receipt={checks:['separate PC and projector windows','read-only student display','matching QR and controller feedback','controller pause and resume','three-step launch guide with back and reload','shared five-minute flight clock and pause','fresh set for the next crew','six distinct worlds across two rounds','wrong-planet recovery','one point per incorrect controller or QR choice','crew counter and positive award feedback','twelve facts per round before hints','automatic planet rotation without controls','two crews and persistent results after reload','both missions with QR inputs','opening story replay after hints','four distinct hints','original stationary projector dots','reduced motion','restart','390px overflow check'],javascript_errors:errors,screenshots:['facilitator.png','choice-retry.png','choice-correct.png','ready.png','round-guide.png','round-guide-mobile.png','mission-1.png','mission-2.png','mission-2-mobile.png','completed.png','session-leaderboard.png']};
  fs.writeFileSync(path.join(out,'receipt.json'),JSON.stringify(receipt,null,2));console.log(JSON.stringify(receipt));
  await browser.close();
})().catch(e=>{console.error(e);process.exit(1);});
