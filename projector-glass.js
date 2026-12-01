/* Ambient projector graphics. Game state only signals a change of transmission. */
const projectorGlass = (() => {
  const rim = document.getElementById('tube-rim');
  const glass = rim.getContext('2d');
  const beam = document.getElementById('scan-beam');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let transmission, sweep;

  // The glass bulges toward the middle of each edge, like a convex picture tube.
  function drawRim() {
    if (!glass) return;
    const width = Math.max(1, rim.clientWidth);
    const height = Math.max(1, rim.clientHeight);
    const density = Math.min(window.devicePixelRatio || 1, 2);
    rim.width = Math.round(width * density);
    rim.height = Math.round(height * density);
    glass.setTransform(rim.width / width, 0, 0, rim.height / height, 0, 0);
    const bend = Math.min(14, width * .012, height * .016);
    const corner = bend * 2.5;
    const edge = bend + 2;
    const farX = width - edge, farY = height - edge;
    const outline = new Path2D();
    outline.moveTo(edge + corner, edge);
    outline.quadraticCurveTo(width / 2, 2 - bend, farX - corner, edge);
    outline.quadraticCurveTo(farX, edge, farX, edge + corner);
    outline.quadraticCurveTo(width - 2 + bend, height / 2, farX, farY - corner);
    outline.quadraticCurveTo(farX, farY, farX - corner, farY);
    outline.quadraticCurveTo(width / 2, height - 2 + bend, edge + corner, farY);
    outline.quadraticCurveTo(edge, farY, edge, farY - corner);
    outline.quadraticCurveTo(2 - bend, height / 2, edge, edge + corner);
    outline.quadraticCurveTo(edge, edge, edge + corner, edge);
    outline.closePath();

    const surround = new Path2D(outline);
    surround.rect(0, 0, width, height);
    glass.fillStyle = '#0c0c12';
    glass.fill(surround, 'evenodd');
    glass.save();
    glass.clip(outline);
    glass.lineWidth = bend * 1.3;
    glass.strokeStyle = '#080b114f';
    glass.stroke(outline);
    glass.lineWidth = 2;
    glass.strokeStyle = '#91aaa653';
    glass.stroke(outline);
    glass.restore();
  }

  new ResizeObserver(drawRim).observe(rim);
  function cancelHiddenScan() {
    if (document.hidden || reduced.matches) sweep?.cancel();
  }
  reduced.addEventListener('change', cancelHiddenScan);
  document.addEventListener('visibilitychange', cancelHiddenScan);

  return {
    tune(scene) {
      if (scene === transmission) return;
      transmission = scene;
      if (reduced.matches || document.hidden) return;
      sweep?.cancel();
      sweep = beam.animate([
        {transform:'translateY(-100%)', opacity:0},
        {opacity:.75, offset:.16},
        {opacity:.65, offset:.8},
        {transform:'translateY(100vh)', opacity:0}
      ], {duration:460, easing:'linear'});
    }
  };
})();
