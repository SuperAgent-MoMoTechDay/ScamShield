import { useEffect, useRef } from "react";

interface NetworkPoint {
  x: number;
  y: number;
  depth: number;
  phase: number;
}
interface NetworkEdge {
  from: number;
  to: number;
}
interface NetworkSignal {
  from: number;
  to: number;
  departure: number;
  duration: number;
  step: number;
}

/** A sparse spatial graph. All motion stays inside this decorative canvas. */
export function AuthNetworkBackground() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context) return;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
    let width = 0;
    let height = 0;
    let points: NetworkPoint[] = [];
    let edges: NetworkEdge[] = [];
    let signals: NetworkSignal[] = [];
    let neighbors: number[][] = [];
    let activatedAt: number[] = [];
    let animationFrame = 0;
    let lastFrame = 0;
    let elapsed = 0;
    let previousTime = 0;

    const rebuild = () => {
      const bounds = canvas.getBoundingClientRect();
      width = bounds.width;
      height = bounds.height;
      const resolution = Math.min(window.devicePixelRatio || 1, 1.5);
      canvas.width = Math.round(width * resolution);
      canvas.height = Math.round(height * resolution);
      context.setTransform(resolution, 0, 0, resolution, 0, 0);
      // Repeatable composition avoids jumping to a different graph on resize.
      let seed = 7391;
      const random = () => {
        seed = (seed * 16807) % 2147483647;
        return (seed - 1) / 2147483646;
      };
      points = [];
      edges = [];
      const count = width < 640 ? 42 : 100;
      for (let index = 0; index < count; index += 1) {
        const x = random();
        const y = random();
        // Minimum spacing keeps the graph from accumulating bright knots.
        if (points.some(point => Math.hypot((point.x - x) * width, (point.y - y) * height) < 42)) continue;
        points.push({ x, y, depth: .3 + random() * .7, phase: random() * Math.PI * 2 });
      }
      const maximumLength = Math.min(230, width * .36);
      points.forEach((point, index) => {
        const neighbors = points.map((neighbor, neighborIndex) => ({
          index: neighborIndex,
          distance: Math.hypot((point.x - neighbor.x) * width, (point.y - neighbor.y) * height),
        })).filter(neighbor => neighbor.index !== index && neighbor.distance < maximumLength)
          .sort((first, second) => first.distance - second.distance)
          .slice(0, 3);
        neighbors.forEach(neighbor => {
          if (edges.some(edge => edge.from === neighbor.index && edge.to === index)) return;
          edges.push({ from: index, to: neighbor.index });
        });
      });
      neighbors = points.map(() => []);
      edges.forEach(edge => {
        neighbors[edge.from].push(edge.to);
        neighbors[edge.to].push(edge.from);
      });
      activatedAt = points.map(() => -Infinity);
      signals = [];
      // Start separate journeys in the visible margins, staggered in time.
      [.24, .55, .82].forEach((targetY, index) => {
        const candidates = edges.filter(edge => {
          const from = points[edge.from];
          const to = points[edge.to];
          return index === 1 ? from.x > .7 && to.x > .7 : from.x < .3 && to.x < .3;
        });
        candidates.sort((first, second) => Math.abs(points[first.from].y - targetY) - Math.abs(points[second.from].y - targetY));
        const edge = candidates[0];
        if (!edge) return;
        signals.push({ ...edge, departure: elapsed + index * 1.2, duration: 2.5 + index * .4, step: index });
      });
    };

    const draw = () => {
      context.clearRect(0, 0, width, height);
      const positions = points.map(point => ({
        x: point.x * width + Math.sin(elapsed * .07 + point.phase) * 5 * point.depth,
        y: point.y * height + Math.cos(elapsed * .06 + point.phase) * 4 * point.depth,
      }));
      const nodeIntensity = points.map((_, index) => {
        if (reducedMotion.matches) return 0;
        const age = elapsed - activatedAt[index];
        // Rise gently on arrival, then fade for two seconds.
        return Math.max(0, Math.min(1, age / .2)) * Math.exp(-Math.max(0, age - .2) / .8);
      });
      edges.forEach(edge => {
        const from = positions[edge.from];
        const to = positions[edge.to];
        const depth = Math.min(points[edge.from].depth, points[edge.to].depth);
        context.strokeStyle = `rgba(125, 181, 246, ${.22 + depth * .28})`;
        context.lineWidth = .75 + depth * .4;
        context.beginPath();
        context.moveTo(from.x, from.y);
        context.lineTo(to.x, to.y);
        context.stroke();
      });
      if (!reducedMotion.matches) {
        signals.forEach(signal => {
          const arrival = signal.departure + signal.duration;
          if (elapsed >= arrival) {
            activatedAt[signal.to] = arrival;
            const previous = signal.from;
            const current = signal.to;
            const side = points[current].x < .5;
            const connected = neighbors[current].filter(index => (points[index].x < .5) === side);
            const forward = connected.filter(index => index !== previous);
            const choices = forward.length ? forward : connected;
            if (!choices.length) return;
            signal.step += 1;
            signal.from = current;
            signal.to = choices[signal.step % choices.length];
            signal.departure = arrival + .65;
            signal.duration = Math.max(2, Math.hypot(
              (points[current].x - points[signal.to].x) * width,
              (points[current].y - points[signal.to].y) * height,
            ) / 42);
          }
          const progress = (elapsed - signal.departure) / signal.duration;
          if (progress < 0 || progress >= 1) return;
          const from = positions[signal.from];
          const to = positions[signal.to];
          const tail = Math.max(0, progress - .12);
          const x = from.x + (to.x - from.x) * progress;
          const y = from.y + (to.y - from.y) * progress;
          const trail = context.createLinearGradient(
            from.x + (to.x - from.x) * tail, from.y + (to.y - from.y) * tail, x, y,
          );
          trail.addColorStop(0, "rgba(155, 210, 255, 0)");
          trail.addColorStop(1, "rgba(210, 237, 255, .95)");
          context.strokeStyle = trail;
          context.shadowColor = "#7dbbff";
          context.shadowBlur = 8;
          context.lineWidth = 1.6;
          context.beginPath();
          context.moveTo(from.x + (to.x - from.x) * tail, from.y + (to.y - from.y) * tail);
          context.lineTo(x, y);
          context.stroke();
          context.shadowBlur = 0;
        });
      }
      points.forEach((point, index) => {
        const position = positions[index];
        const intensity = nodeIntensity[index];
        const radius = 1 + point.depth * 1.4 + intensity * 1.2;
        const halo = context.createRadialGradient(position.x, position.y, 0, position.x, position.y, radius * (4 + intensity * 2));
        halo.addColorStop(0, `rgba(113, 182, 255, ${.28 * point.depth + intensity * .4})`);
        halo.addColorStop(1, "rgba(113, 182, 255, 0)");
        context.fillStyle = halo;
        context.beginPath();
        context.arc(position.x, position.y, radius * (4 + intensity * 2), 0, Math.PI * 2);
        context.fill();
        context.fillStyle = `rgba(181, 218, 255, ${Math.min(1, .55 + point.depth * .4 + intensity * .45)})`;
        context.beginPath();
        context.arc(position.x, position.y, radius, 0, Math.PI * 2);
        context.fill();
      });
    };

    const tick = (time: number) => {
      animationFrame = window.requestAnimationFrame(tick);
      if (time - lastFrame < 1000 / 30) return;
      if (previousTime) elapsed += Math.min((time - previousTime) / 1000, .1);
      previousTime = time;
      lastFrame = time;
      draw();
    };
    const updatePlayback = () => {
      window.cancelAnimationFrame(animationFrame);
      previousTime = 0;
      draw();
      if (!document.hidden && !reducedMotion.matches) animationFrame = window.requestAnimationFrame(tick);
    };
    const observer = new ResizeObserver(() => { rebuild(); updatePlayback(); });
    observer.observe(canvas);
    reducedMotion.addEventListener("change", updatePlayback);
    document.addEventListener("visibilitychange", updatePlayback);
    return () => {
      window.cancelAnimationFrame(animationFrame);
      observer.disconnect();
      reducedMotion.removeEventListener("change", updatePlayback);
      document.removeEventListener("visibilitychange", updatePlayback);
    };
  }, []);

  return <canvas ref={canvasRef} className="wauth-network" aria-hidden="true" />;
}
