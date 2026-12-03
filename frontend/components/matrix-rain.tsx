"use client";

import { useEffect, useRef } from "react";

// Faint neon-green "matrix rain" of Hangul glyphs, fixed behind the whole app. Cards and the
// footer have opaque backgrounds, so the rain only shows between them. With reduced motion it
// does not move: one still frame is drawn instead.

const FONT_SIZE = 18;
const FRAME_MS = 70; // about 14 fps: calm, and cheap on the CPU
const TRAIL_FADE = 0.09; // how fast a glyph fades behind the head (0..1 per frame)
const GREEN = "#5cff7a"; // --sw-green, as hex: canvas colour support for oklch() is patchy
const HEAD = "#eafff0"; // the glyph at the head of a column: almost white, with a green tint

// Hangul compatibility letters (ㄱ..ㅣ) plus the syllables of the brand name: they read as Hangul
// even at 18 px and look like the original katakana rain.
const GLYPHS = [
  ...Array.from({ length: 0x3163 - 0x3131 + 1 }, (_, i) => String.fromCharCode(0x3131 + i)),
  ..."소리지기",
];

const randomGlyph = () => GLYPHS[Math.floor(Math.random() * GLYPHS.length)];

export function MatrixRain() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;
    const context = ctx;
    const canvasEl = canvas;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");

    let drops: number[] = []; // per column: the row of the head
    let heads: string[] = []; // per column: the glyph at the head
    let timer: number | undefined;
    let last = 0;
    let width = 0;
    let height = 0;

    function resize() {
      const dpr = window.devicePixelRatio || 1;
      width = window.innerWidth;
      height = window.innerHeight;
      canvasEl.width = Math.floor(width * dpr);
      canvasEl.height = Math.floor(height * dpr);
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      context.fillStyle = "black";
      context.fillRect(0, 0, width, height);
      const columns = Math.ceil(width / FONT_SIZE);
      drops = Array.from({ length: columns }, () => Math.floor(Math.random() * (height / FONT_SIZE)));
      heads = Array.from({ length: columns }, randomGlyph);
    }

    function step() {
      // Fade what is there a little, then draw the new glyph at the head of every column.
      context.fillStyle = `rgba(0, 0, 0, ${TRAIL_FADE})`;
      context.fillRect(0, 0, width, height);
      context.font = `${FONT_SIZE}px "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", monospace`;
      drops.forEach((row, column) => {
        const x = column * FONT_SIZE;
        // The old head turns green (cleared first, so the white does not show through) ...
        if (row > 0) {
          context.fillStyle = "black";
          // the glyph sits on a baseline: about 0.9 of the font size above it, 0.25 below
          context.fillRect(x, (row - 1.9) * FONT_SIZE, FONT_SIZE, FONT_SIZE * 1.15);
          context.fillStyle = GREEN;
          context.fillText(heads[column], x, row * FONT_SIZE - FONT_SIZE);
        }
        // ... and a new bright head is drawn one row further down.
        heads[column] = randomGlyph();
        context.fillStyle = HEAD;
        context.fillText(heads[column], x, row * FONT_SIZE);
        const offScreen = row * FONT_SIZE > height;
        drops[column] = offScreen && Math.random() > 0.975 ? 0 : row + 1;
      });
    }

    function tick(now: number) {
      timer = requestAnimationFrame(tick);
      if (now - last < FRAME_MS) return;
      last = now;
      step();
    }

    function stillFrame() {
      // No motion: run the animation for a while without painting it to the screen, so the
      // frame has trails of different lengths, and leave it standing.
      for (let i = 0; i < 40; i += 1) step();
    }

    function start() {
      stop();
      resize();
      if (motion.matches) stillFrame();
      else timer = requestAnimationFrame(tick);
    }

    function stop() {
      if (timer !== undefined) cancelAnimationFrame(timer);
      timer = undefined;
    }

    // A phone's address bar changes the height while scrolling: only a real change restarts.
    function onResize() {
      if (window.innerWidth !== width || window.innerHeight > height) start();
    }

    start();
    window.addEventListener("resize", onResize);
    motion.addEventListener("change", start);
    return () => {
      stop();
      window.removeEventListener("resize", onResize);
      motion.removeEventListener("change", start);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      data-matrix-rain
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 size-full opacity-[0.32]"
    />
  );
}
