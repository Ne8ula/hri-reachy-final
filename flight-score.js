const flightScore = (() => {
  const byId = id => document.getElementById(id);
  let lastAward = null, lastTable = '', lastFlight, lastReceipt = '', timer, counterFrame, displayedTotal = 0;
  function element(tag, text, className) {
    const node = document.createElement(tag);
    setInterfaceText(node, text);
    if (className) node.className = className;
    return node;
  }

  function celebrate(award) {
    const toast = byId('award-toast');
    toast.replaceChildren(element('i', '✦'), element('strong', '+' + award.points + ' pts'),
      element('span', award.mission === 1 ? 'Location found!' : 'Home planet found!'));
    toast.hidden = false;
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) {
      toast.animate([{transform:'translateY(12px) scale(.93)',opacity:0},
        {transform:'translateY(-3px) scale(1.03)',opacity:1},{transform:'translateY(0) scale(1)'}],
        {duration:430,easing:'cubic-bezier(.2,.75,.3,1)'});
      const meter = byId('score-meter');
      meter.animate([{transform:'scale(1)'},{transform:'scale(1.055)',offset:.35},{transform:'scale(1)'}],
        {duration:420,easing:'cubic-bezier(.2,.75,.3,1)'});
      meter.querySelector('.crew-insignia').animate([{transform:'rotate(-35deg) scale(.7)'},
        {transform:'rotate(12deg) scale(1.2)',offset:.6},{transform:'none'}], {duration:530});
      for (const [x, y] of [[-48,-24],[-24,-42],[12,-48],[39,-32],[51,-8]]) {
        const spark = element('b', '', 'point-spark');
        spark.setAttribute('aria-hidden','true');
        toast.append(spark);
        const burst = spark.animate([{transform:'scale(.4)',opacity:0},
          {opacity:1,offset:.2},{transform:'translate('+x+'px,'+y+'px) scale(.65)',opacity:0}],
          {duration:570,easing:'ease-out'});
        burst.onfinish = () => spark.remove();
      }
    }
    clearTimeout(timer);
    timer = setTimeout(() => { toast.hidden = true; }, 3600);
  }

  function renderTable(score) {
    const key = JSON.stringify([score.flight, score.standings]);
    if (key === lastTable) return;
    lastTable = key;
    const groups = [];
    for (const first of [1, 2]) {
      const rows = score.standings.filter(row => row.first_mission === first);
      if (!rows.length) continue;
      const group = document.createElement('section');
      group.append(element('h3', first === 1 ? 'Two-round flights' : 'Home planet practice'));
      const list = document.createElement('ol');
      let previousPoints, rank;
      rows.forEach((row, index) => {
        const line = document.createElement('li');
        if (row.points !== previousPoints || index === 0) rank = index + 1;
        previousPoints = row.points;
        line.classList.toggle('this-crew', row.flight === score.flight);
        const place = row.finished ? String(rank).padStart(2,'0') : '·';
        line.append(element('span', place, 'rank'), element('strong', row.crew),
          element('span', row.finished || row.points ? row.points + ' pts' : 'Started', 'row-score'));
        list.append(line);
      });
      group.append(list);
      groups.push(group);
    }
    byId('rankings').replaceChildren(...groups);
  }

  function render(state) {
    const score = state.score;
    const done = state.phase === 'complete';
    const total = score.awards.reduce((sum, award) => sum + award.points, 0);
    const meter = byId('score-meter');
    meter.hidden = !score.flight;
    setInterfaceText(byId('meter-crew'), score.crew);
    const sameFlight = lastFlight === score.flight;
    if (!sameFlight || displayedTotal !== total) {
      cancelAnimationFrame(counterFrame);
      const digits = byId('meter-points');
      const from = Number(digits.textContent);
      const began = performance.now();
      function tick(now) {
        const progress = Math.min(1, (now - began) / 640);
        digits.textContent = Math.round(from + (total - from) * (1 - (1 - progress) ** 3));
        if (progress < 1) counterFrame = requestAnimationFrame(tick);
      }
      if (sameFlight && total > from && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
        counterFrame = requestAnimationFrame(tick);
      } else {
        digits.textContent = total;
      }
      byId('meter-total').textContent = total + ' points';
      displayedTotal = total;
    }
    const latest = score.awards.at(-1);
    const key = latest ? score.flight + '/' + latest.mission : '';
    if (lastFlight !== score.flight) {
      byId('award-toast').hidden = true;
      clearTimeout(timer);
    }
    if (latest && lastAward !== null && key !== lastAward && lastFlight === score.flight) celebrate(latest);
    lastAward = key;
    lastFlight = score.flight;
    byId('results').hidden = !done;
    if (done && lastReceipt !== score.flight) {
      lastReceipt = score.flight;
      setInterfaceText(byId('winning-crew'), score.crew);
      byId('final-score').replaceChildren(element('strong', total), ' ', element('span', 'points earned'));
      const parts = [];
      for (const [field, title] of [['completion','Mission complete'],['discovery','Discovery bonus'],['pace','Pace bonus']]) {
        const value = score.awards.reduce((sum, award) => sum + award[field], 0);
        parts.push(element('dt',title), element('dd','+'+value));
      }
      byId('score-parts').replaceChildren(...parts);
    }
    const showTable = (done || state.phase === 'ready') && score.standings.length > 0;
    byId('leaderboard').hidden = !showTable;
    if (showTable) renderTable(score);
  }
  return {render};
})();
