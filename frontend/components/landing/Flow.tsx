"use client";

import { useEffect, useRef } from "react";

// A dotted surface on each side of the copy. Only animate on pointer movement.
export default function Flow() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0,
      height = 0,
      frame = 0,
      x = -500,
      y = 0,
      strength = 0;
    function draw() {
      frame = 0;
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);
      for (const side of [-1, 1]) {
        const span = width * (width < 700 ? 0.26 : 0.36);
        for (let i = 0; i < span; i += width < 700 ? 5 : 6) {
          const u = i / span;
          const fade = 1 - Math.pow(u, 2);
          const baseX = side === 1 ? width - i : i;
          for (let j = 0; j < 58; j++) {
            const v = j / 57;
            const px = baseX + side * 36 * (v - 0.5) * fade;
            const phase = side === 1 ? 0.42 : -0.35;
            const wave = Math.sin(5.7 * u + phase + v * 2.3);
            const py =
              height *
              (0.47 +
                0.43 * u +
                0.155 * wave +
                (v - 0.5) * (0.48 - 0.26 * Math.sin(u * 7 + phase)));
            const dx = px - x,
              dy = py - y;
            const d = Math.hypot(dx, dy);
            const push = d < 140 ? strength * (1 - d / 140) ** 2 * 0.75 : 0;
            const opacity = fade * (0.18 + 0.75 * Math.sin(v * Math.PI) ** 0.6);
            ctx.fillStyle = "rgba(44,95,247," + opacity + ")";
            ctx.beginPath();
            ctx.arc(
              px + dx * push,
              py + dy * push,
              (0.65 + 0.95 * fade) * (0.6 + 0.4 * Math.sin(v * Math.PI)),
              0,
              Math.PI * 2,
            );
            ctx.fill();
          }
        }
      }
      strength *= 0.83;
      if (strength > 0.015) frame = requestAnimationFrame(draw);
    }
    function resize() {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      const ratio = Math.min(devicePixelRatio, 2);
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      ctx?.setTransform(ratio, 0, 0, ratio, 0, 0);
      cancelAnimationFrame(frame);
      draw();
    }
    function move(e: PointerEvent) {
      if (reduced.matches || e.pointerType !== "mouse") return;
      const rect = canvas.getBoundingClientRect();
      x = e.clientX - rect.left;
      y = e.clientY - rect.top;
      if (y < 0 || y > height || Math.abs(x - width / 2) < width * 0.12) return;
      strength = 1;
      if (!frame) frame = requestAnimationFrame(draw);
    }
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    window.addEventListener("pointermove", move);
    return () => {
      observer.disconnect();
      window.removeEventListener("pointermove", move);
      cancelAnimationFrame(frame);
    };
  }, []);
  return <canvas ref={ref} aria-hidden="true" />;
}
