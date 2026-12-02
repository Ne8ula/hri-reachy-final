// Keep the final words together visually while preserving the displayed sentence verbatim.
function setInterfaceText(element, value) {
  const text = String(value ?? '');
  if (element.textContent === text && (element.lastElementChild || !text.includes(' '))) return;
  const ending = /\S+\s+\S+\s*$/u.exec(text);
  if (!ending) {
    element.textContent = text;
    return;
  }
  const pair = document.createElement('span');
  pair.className = 'word-pair';
  pair.textContent = ending[0];
  element.replaceChildren(text.slice(0, ending.index), pair);
}

const flightClocks = document.getElementsByClassName('flight-clock');
function renderFlightClocks(state) {
  const seconds = state.seconds_left;
  const value = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
  for (const clock of flightClocks) {
    const digits = clock.querySelector('b');
    if (digits.textContent !== value) digits.textContent = value;
    clock.classList.toggle('low-time', seconds <= 10);
  }
}

// Keep one complete accessible caption while the decorative copy erases and types.
const typedStates = new WeakMap();
const reduceTyping = matchMedia('(prefers-reduced-motion: reduce)');
function setTypedText(element, text, cue = text, animate = true) {
  text = text || '';
  const previous = typedStates.get(element);
  if (previous?.cue === cue && previous.text === text) return;
  if (previous) cancelAnimationFrame(previous.frame);
  const source = document.createElement('span');
  setInterfaceText(source, text);
  const ink = document.createElement('span');
  ink.className = 'type-ink';
  ink.setAttribute('aria-hidden', 'true');
  const old = previous?.visible || '';
  const entry = {cue, text, visible: old, frame: 0};
  typedStates.set(element, entry);
  element.replaceChildren(source, ink);
  const finish = () => {
    entry.visible = text;
    source.style.opacity = '';
    ink.remove();
  };
  if (!text || !animate || reduceTyping.matches) { finish(); return; }
  source.style.opacity = '0';
  element.classList.add('typed-caption');
  const start = performance.now();
  const eraseMs = Math.min(350, old.length * 8);
  const typeMs = Math.min(1250, text.length * 21);
  function draw(now) {
    const elapsed = now - start;
    if (elapsed >= eraseMs + typeMs || reduceTyping.matches) { finish(); return; }
    entry.visible = elapsed < eraseMs
      ? old.slice(0, Math.ceil(old.length * (1 - elapsed / eraseMs)))
      : text.slice(0, Math.floor(text.length * (elapsed - eraseMs) / typeMs));
    ink.dataset.ink = entry.visible;
    entry.frame = requestAnimationFrame(draw);
  }
  draw(start);
}
