// Pinça amplia a imagem no celular; com zoom, dois dedos movem a imagem.
// O noVNC avisa os gestos por eventos no canvas. Capturando antes dele, evitamos que a
// pinça vire Ctrl+rolagem no PC. Em 1x, dois dedos continuam rolando no PC.
export function attachZoom(viewport, screen) {
  let zoom = 1;
  let start = null;

  const apply = (value) => {
    zoom = Math.min(4, Math.max(1, value));
    screen.style.width = screen.style.height = `${zoom * 100}%`;
  };

  const handle = (event) => {
    const { type, clientX, clientY, magnitudeX, magnitudeY } = event.detail;
    if (type !== "pinch" && !(type === "twodrag" && zoom > 1)) return;
    event.stopPropagation();
    if (event.type === "gesturestart") {
      const box = viewport.getBoundingClientRect();
      const x = clientX - box.left;
      const y = clientY - box.top;
      start = {
        zoom, x, y,
        // ponto da imagem (em escala 1x) que está sob os dedos
        imageX: (viewport.scrollLeft + x) / zoom,
        imageY: (viewport.scrollTop + y) / zoom,
        distance: Math.hypot(magnitudeX, magnitudeY) || 1,
        left: viewport.scrollLeft, top: viewport.scrollTop,
      };
    } else if (event.type === "gesturemove" && start) {
      if (type === "pinch") {
        apply(start.zoom * Math.hypot(magnitudeX, magnitudeY) / start.distance);
        viewport.scrollLeft = start.imageX * zoom - start.x;
        viewport.scrollTop = start.imageY * zoom - start.y;
      } else {
        viewport.scrollLeft = start.left - magnitudeX;
        viewport.scrollTop = start.top - magnitudeY;
      }
    }
  };

  for (const name of ["gesturestart", "gesturemove", "gestureend"]) {
    viewport.addEventListener(name, handle, true);
  }
  return {
    reset: () => apply(1),
    // amplia mantendo parado o ponto (x, y) da janela
    zoomBy(factor, x, y) {
      const box = viewport.getBoundingClientRect();
      const imageX = (viewport.scrollLeft + x - box.left) / zoom;
      const imageY = (viewport.scrollTop + y - box.top) / zoom;
      apply(zoom * factor);
      viewport.scrollLeft = imageX * zoom - (x - box.left);
      viewport.scrollTop = imageY * zoom - (y - box.top);
    },
    // rola a imagem para o ponto (x, y) não ficar fora nem colado na borda
    reveal(x, y) {
      const box = viewport.getBoundingClientRect();
      const margin = Math.min(48, box.width / 4, box.height / 4);
      viewport.scrollLeft += Math.min(0, x - box.left - margin) + Math.max(0, x - box.right + margin);
      viewport.scrollTop += Math.min(0, y - box.top - margin) + Math.max(0, y - box.bottom + margin);
    },
  };
}
