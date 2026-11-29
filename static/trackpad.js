// Modo mouse: o dedo empurra um cursor, como num touchpad, em vez de ter que acertar o alvo.
// Arrastar move · toque clica · segurar parado arrasta · dois dedos: toque = direito,
// deslizar = rolar, pinça = zoom.
const MOVE = 6; // px até onde o gesto ainda conta como toque (o cursor anda mesmo assim)
const TAP_MS = 300;
const HOLD_MS = 450;
const PINCH = 30;
const SCROLL_STEP = 24;
const SPEED = 1.0;
const LEFT = 1, RIGHT = 4, WHEEL_UP = 8, WHEEL_DOWN = 16;

export function createTrackpad({ size, scale, send, zoom,
  setTimeout = globalThis.setTimeout.bind(globalThis),
  clearTimeout = globalThis.clearTimeout.bind(globalThis) }) {
  let cursor = null;
  let fingers = [];
  let gesture = null; // estado do toque atual, do primeiro dedo ao último

  const position = () => {
    const { width, height } = size();
    cursor ??= { x: width / 2, y: height / 2 };
    cursor.x = Math.min(width - 1, Math.max(0, cursor.x));
    cursor.y = Math.min(height - 1, Math.max(0, cursor.y));
    return [Math.round(cursor.x), Math.round(cursor.y)];
  };
  const emit = (mask) => send(...position(), mask);
  const click = (button) => { emit(button); emit(0); };

  const center = () => ({
    x: fingers.reduce((sum, f) => sum + f.x, 0) / fingers.length,
    y: fingers.reduce((sum, f) => sum + f.y, 0) / fingers.length,
  });
  const spread = () => (fingers.length < 2 ? 0 : Math.hypot(fingers[0].x - fingers[1].x, fingers[0].y - fingers[1].y));

  const release = () => {
    clearTimeout(gesture?.timer);
    if (gesture?.held) emit(0);
  };

  return {
    position,

    start(touches, time) {
      fingers = [...fingers.filter((f) => !touches.some((t) => t.id === f.id)), ...touches];
      if (!gesture) {
        position();
        // onde o cursor estava ao encostar: toque e "segurar" acontecem aqui, mesmo com o dedo tremendo
        gesture = { time, moved: false, count: 0, held: false, kind: null, home: { ...cursor } };
        gesture.timer = setTimeout(() => {
          if (gesture && !gesture.moved && gesture.count === 1) {
            gesture.held = true;
            cursor = { ...gesture.home };
            emit(LEFT);
          }
        }, HOLD_MS);
      }
      gesture.count = Math.max(gesture.count, fingers.length);
      gesture.origin = center();
      gesture.last = center();
      gesture.spread = gesture.lastSpread = spread();
      if (fingers.length > 1) clearTimeout(gesture.timer);
    },

    move(touches) {
      if (!gesture) return;
      fingers = fingers.map((f) => touches.find((t) => t.id === f.id) ?? f);
      const now = center();
      const distance = spread();
      if (Math.hypot(now.x - gesture.origin.x, now.y - gesture.origin.y) > MOVE
        || Math.abs(distance - gesture.spread) > PINCH) {
        if (!gesture.moved) clearTimeout(gesture.timer);
        gesture.moved = true;
      }
      // um dedo: o cursor anda desde o primeiro pixel (sem zona morta)
      if (gesture.count === 1) {
        const factor = SPEED / scale();
        position();
        cursor.x += (now.x - gesture.last.x) * factor;
        cursor.y += (now.y - gesture.last.y) * factor;
        emit(gesture.held ? LEFT : 0);
        gesture.last = now;
      } else if (gesture.moved && gesture.count === 2 && fingers.length === 2) {
        gesture.kind ??= Math.abs(distance - gesture.spread) > PINCH ? "pinch" : "scroll";
        if (gesture.kind === "pinch") {
          if (gesture.lastSpread) zoom(distance / gesture.lastSpread, now.x, now.y);
          gesture.lastSpread = distance;
        } else {
          while (Math.abs(now.y - gesture.last.y) >= SCROLL_STEP) {
            const down = now.y > gesture.last.y; // dedos para baixo: conteúdo desce (rolagem natural)
            click(down ? WHEEL_UP : WHEEL_DOWN);
            gesture.last = { x: gesture.last.x, y: gesture.last.y + (down ? SCROLL_STEP : -SCROLL_STEP) };
          }
        }
      }
    },

    // remaining: os dedos que continuam na tela
    end(remaining, time) {
      fingers = remaining;
      if (!gesture || fingers.length) return;
      release();
      if (!gesture.held && !gesture.moved && time - gesture.time < TAP_MS) {
        if (gesture.count === 1) {
          cursor = { ...gesture.home };
          click(LEFT);
        }
        else if (gesture.count === 2) click(RIGHT);
      }
      gesture = null;
    },

    cancel() {
      release();
      fingers = [];
      gesture = null;
    },
  };
}
