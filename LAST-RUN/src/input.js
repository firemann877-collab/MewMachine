// Keyboard, pointer-locked mouse, and standard gamepad input.
// Keyboard remains available; gamepad state is merged into the same controls.
export class Input {
  constructor(canvas) {
    this.canvas = canvas;
    this.held = new Set();
    this.keyboardHeld = new Set();
    this.pressed = new Set();
    this.mouseDX = 0;
    this.mouseDY = 0;
    this.fireHeld = false;
    this.firePressed = false;
    this.mouseFireHeld = false;
    this.locked = false;
    this.padKeys = new Set();
    this.padAxes = [0, 0, 0, 0];
    this.padConnected = false;
    this.activePadIndex = -1;
    this.padFire = false;
    this.padFirePressed = false;
    this.lastPadButtons = [];

    addEventListener('keydown', (e) => {
      if (e.repeat) return;
      const k = normalizeKey(e);
      this.held.add(k);
      this.keyboardHeld.add(k);
      this.pressed.add(k);
      if (['Space', 'Tab'].includes(e.code)) e.preventDefault();
    });
    addEventListener('keyup', (e) => { const k = normalizeKey(e); this.keyboardHeld.delete(k); if (!this.padKeys.has(k)) this.held.delete(k); });
    addEventListener('blur', () => { this.held.clear(); this.keyboardHeld.clear(); this.padKeys.clear(); this.mouseFireHeld = false; this.fireHeld = false; });

    addEventListener('mousemove', (e) => {
      if (!this.locked) return;
      this.mouseDX += e.movementX;
      this.mouseDY += e.movementY;
    });
    addEventListener('mousedown', (e) => {
      if (e.button !== 0 || !this.locked) return;
      this.mouseFireHeld = true;
      this.fireHeld = true;
      this.firePressed = true;
    });
    addEventListener('mouseup', (e) => { if (e.button === 0) { this.mouseFireHeld = false; this.fireHeld = this.padFire; } });

    document.addEventListener('pointerlockchange', () => {
      this.locked = document.pointerLockElement === canvas;
      if (!this.locked) this.fireHeld = false;
    });
    addEventListener('gamepadconnected', () => { this.padConnected = true; });
    addEventListener('gamepaddisconnected', () => { this.padConnected = false; this.padKeys.clear(); });
  }

  lock() {
    if (this.locked) return;
    try {
      const r = this.canvas.requestPointerLock?.();
      r?.catch?.(() => {});
    } catch { /* ignore */ }
  }

  // Poll once at the start of each animation frame.
  pollGamepad() {
    const pads = navigator.getGamepads?.();
    const pad = pads && Array.from(pads).find(p => p && p.connected);
    const previous = this.padKeys;
    const next = new Set();
    this.padConnected = !!pad;
    this.activePadIndex = pad ? pad.index : -1;
    this.padFirePressed = false;
    if (!pad) {
      for (const k of previous) this.held.delete(k);
      for (const k of this.keyboardHeld) this.held.add(k);
      this.padKeys = next;
      this.activePadIndex = -1;
      this.padAxes = [0, 0, 0, 0];
      this.padFire = false;
      this.fireHeld = this.mouseFireHeld;
      return;
    }

    const dz = v => Math.abs(v) < 0.18 ? 0 : (Math.abs(v) - 0.18) / 0.82 * Math.sign(v);
    const a = pad.axes || [];
    this.padAxes = [dz(a[0] || 0), dz(a[1] || 0), dz(a[2] || 0), dz(a[3] || 0)];
    const buttons = pad.buttons || [];
    const down = i => !!buttons[i]?.pressed || (buttons[i]?.value || 0) > 0.65;
    const map = [[0,'f'],[1,'Space'],[2,'q'],[3,'1'],[4,'2'],[13,'3'],[9,'Escape'],[10,'ShiftLeft']];
    for (const [i,k] of map) if (down(i)) next.add(k);
    if (this.padAxes[0] < -0.2) next.add('a');
    if (this.padAxes[0] > 0.2) next.add('d');
    if (this.padAxes[1] < -0.2) next.add('w');
    if (this.padAxes[1] > 0.2) next.add('s');

    for (const k of previous) this.held.delete(k);
    for (const k of this.keyboardHeld) this.held.add(k);
    for (const k of next) {
      this.held.add(k);
      if (!previous.has(k)) this.pressed.add(k);
    }
    this.padKeys = next;

    // Right stick steers the camera; mouse input and gamepad input coexist.
    this.mouseDX += this.padAxes[2] * 9;
    this.mouseDY += this.padAxes[3] * 7;

    const triggerFire = down(7);
    this.padFire = down(5) || triggerFire;
    this.padFirePressed = this.padFire && !this.lastPadFire;
    this.lastPadFire = this.padFire;
    this.fireHeld = this.mouseFireHeld || this.padFire;
    this.firePressed = this.firePressed || this.padFirePressed;
  }

  consume() {
    this.pressed.clear();
    this.firePressed = false;
    this.mouseDX = 0;
    this.mouseDY = 0;
    this.fireHeld = this.mouseFireHeld || this.padFire;
  }

  axis(neg, pos) {
    const keyboard = (this.keyboardHeld.has(pos) ? 1 : 0) - (this.keyboardHeld.has(neg) ? 1 : 0);
    if (keyboard) return keyboard;
    if (neg === 'a' && pos === 'd') return this.padAxes[0];
    if (neg === 's' && pos === 'w') {
      const pad = this.activePadIndex >= 0 ? navigator.getGamepads?.()?.[this.activePadIndex] : null;
      const trigger = (pad?.buttons?.[7]?.value || 0) - (pad?.buttons?.[6]?.value || 0);
      return Math.abs(this.padAxes[1]) > 0.01 ? -this.padAxes[1] : Math.max(-1, Math.min(1, trigger));
    }
    return 0;
  }
}

function normalizeKey(e) {
  if (/^Key[A-Z]$/.test(e.code)) return e.code.slice(3).toLowerCase();
  if (/^Digit[0-9]$/.test(e.code)) return e.code.slice(5);
  return e.code;
}
