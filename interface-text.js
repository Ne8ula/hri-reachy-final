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
