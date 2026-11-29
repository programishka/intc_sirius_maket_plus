"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState, type RefObject } from "react";
import { AdditiveBlending, Color, DynamicDrawUsage, MathUtils, NormalBlending, Vector3, type BufferGeometry } from "three";
import styles from "./neural-background.module.css";

const cameraDistance = 13;
const focus = new Vector3();

/**
 * Число узлов растёт с шириной слоя: 116 при пропорции прежней карусели (1.7), не больше 220,
 * чтобы попарный расчёт связей оставался в пределах ~24 тыс. пар за кадр. Шаг 20 не даёт
 * пересоздавать поле на каждом пикселе ресайза.
 */
function nodeCountFor(aspect: number) {
  return MathUtils.clamp(Math.round(116 * aspect / 1.7 / 20) * 20, 116, 220);
}

const pointVertex = `
  uniform float pixelRatio;
  attribute float aSize;
  attribute float aActivity;
  varying float blur;
  varying float activity;

  void main() {
    vec4 view = modelViewMatrix * vec4(position, 1.0);
    blur = smoothstep(0.25, 4.8, abs(position.z));
    activity = aActivity;
    gl_PointSize = (aSize * (1.0 + activity * 0.33) * 13.0 / -view.z + 15.0 * blur) * pixelRatio;
    gl_Position = projectionMatrix * view;
  }
`;

const pointFragment = `
  uniform vec3 farColor;
  uniform vec3 nearColor;
  uniform float opacity;
  varying float blur;
  varying float activity;

  void main() {
    float radius = length(gl_PointCoord - vec2(0.5)) * 2.0;
    float halo = exp(-radius * radius * 5.5) * (1.0 - smoothstep(0.78, 1.0, radius));
    float core = 1.0 - smoothstep(0.24, 0.40, radius);
    float strength = mix(halo * 0.36 + core * 0.84, halo * 0.33, blur);
    vec3 color = mix(farColor, nearColor, (1.0 - blur) * (0.55 + 0.45 * activity));
    gl_FragColor = vec4(color, strength * opacity);
  }
`;

const linkVertex = `
  attribute float aLight;
  varying float light;
  void main() {
    light = aLight;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const linkFragment = `
  uniform vec3 linkColor;
  uniform float opacity;
  varying float light;
  void main() { gl_FragColor = vec4(linkColor, light * opacity); }
`;

/** Цвета сети. Светлые узлы складываются с тёмным фоном, фиолетовые ложатся поверх светлого. */
type Palette = { far: Color; near: Color; link: Color; opacity: number; blending: typeof AdditiveBlending | typeof NormalBlending };

const glowPalette: Palette = {
  far: new Color(0.24, 0.68, 1.0), near: new Color(0.68, 0.96, 1.0), link: new Color(0.40, 0.75, 1.0),
  opacity: 1, blending: AdditiveBlending,
};

function accentPalette(accent: string): Palette {
  const color = new Color(accent);
  return { far: color, near: color, link: color, opacity: 0.55, blending: NormalBlending };
}

type Pointer = { x: number; y: number; active: boolean };

/** Узлы задаются в долях экрана (с небольшим выходом за край), поэтому края заполнены так же, как центр. */
function createField(nodeCount: number) {
  let seed = 521;
  function random() {
    seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const nodes = Array.from({ length: nodeCount }, (_, index) => ({
    // Каждая полоса ширины получает узел со случайным смещением, в том числе у краёв.
    sx: (index + random()) / nodeCount * 1.1 - 0.55,
    sy: random() * 1.1 - 0.55,
    z: index % 3 === 0 ? (random() - 0.5) * 1.8 : random() * 9 - 4.8,
    phase: random() * Math.PI * 2,
  }));
  const linkVertices = nodeCount * (nodeCount - 1);
  return {
    nodes,
    points: new Float32Array(nodeCount * 3),
    activity: new Float32Array(nodeCount),
    sizes: Float32Array.from(nodes, () => 5.5 + random() * 3.5),
    links: new Float32Array(linkVertices * 3),
    light: new Float32Array(linkVertices),
  };
}

function NeuralField({ pointer, palette }: { pointer: RefObject<Pointer>; palette: Palette }) {
  const particles = useRef<BufferGeometry>(null);
  const connections = useRef<BufferGeometry>(null);
  const aspect = useThree(state => state.size.width / Math.max(1, state.size.height));
  const nodeCount = nodeCountFor(aspect);
  const field = useMemo(() => createField(nodeCount), [nodeCount]);
  const uniforms = useMemo(() => ({
    pixelRatio: { value: 1 },
    farColor: { value: palette.far }, nearColor: { value: palette.near }, opacity: { value: palette.opacity },
  }), [palette]);
  const linkUniforms = useMemo(() => ({ linkColor: { value: palette.link }, opacity: { value: palette.opacity } }), [palette]);
  const cursor = useRef(new Vector3());

  useFrame(({ camera, viewport, clock, gl }, delta) => {
    if (!particles.current || !connections.current) return;
    const { nodes, points, activity, links, light } = field;
    const { width, height } = viewport.getCurrentViewport(camera, focus);
    const span = Math.min(width, height);
    const target = pointer.current;
    const time = clock.elapsedTime;
    cursor.current.x = MathUtils.damp(cursor.current.x, target.x * width / 2, 11, delta);
    cursor.current.y = MathUtils.damp(cursor.current.y, target.y * height / 2, 11, delta);
    cursor.current.z = MathUtils.damp(cursor.current.z, Number(target.active), 7, delta);
    uniforms.pixelRatio.value = gl.getPixelRatio();

    for (let index = 0; index < nodes.length; index++) {
      const node = nodes[index];
      const z = node.z + Math.sin(node.phase + time * 0.32) * 0.38;
      // Видимая область растёт с удалённостью от камеры: так узел любой глубины остаётся в своей доле экрана.
      const depth = (cameraDistance - z) / cameraDistance;
      const x = node.sx * width * depth + Math.sin(node.phase + time * 0.42) * 0.34;
      const y = node.sy * height * depth + Math.cos(node.phase + time * 0.51) * 0.30;
      const dx = cursor.current.x - x;
      const dy = cursor.current.y - y;
      const distance = Math.hypot(dx, dy, z * 0.65);
      const pull = (1 - MathUtils.smoothstep(distance, span * 0.03, span * 0.26)) * cursor.current.z;
      const offset = index * 3;
      points[offset] = x + dx * pull * 0.36;
      points[offset + 1] = y + dy * pull * 0.36;
      points[offset + 2] = z * (1 - pull * 0.42);
      activity[index] = pull;
    }

    let vertex = 0;
    for (let first = 0; first < nodes.length; first++) {
      const a = first * 3;
      for (let second = first + 1; second < nodes.length; second++) {
        const b = second * 3;
        const dx = points[a] - points[b];
        const dy = points[a + 1] - points[b + 1];
        const dz = points[a + 2] - points[b + 2];
        const response = (activity[first] + activity[second]) / 2;
        const reach = span * (0.20 + response * 0.16);
        const distance = Math.hypot(dx, dy, dz * 0.75);
        if (distance >= reach) continue;
        const strength = (1 - distance / reach) * (0.65 + response * 1.10);
        for (const offset of [a, b]) {
          links[vertex * 3] = points[offset];
          links[vertex * 3 + 1] = points[offset + 1];
          links[vertex * 3 + 2] = points[offset + 2];
          light[vertex++] = strength * (1 - MathUtils.smoothstep(Math.abs(points[offset + 2]), 0.3, 4.8) * 0.86);
        }
      }
    }
    particles.current.attributes.position.needsUpdate = true;
    particles.current.attributes.aActivity.needsUpdate = true;
    connections.current.attributes.position.needsUpdate = true;
    connections.current.attributes.aLight.needsUpdate = true;
    connections.current.setDrawRange(0, vertex);
  });

  return (
    <>
      <lineSegments key={`links-${nodeCount}`} frustumCulled={false}>
        <bufferGeometry ref={connections}>
          <bufferAttribute attach="attributes-position" args={[field.links, 3]} usage={DynamicDrawUsage} />
          <bufferAttribute attach="attributes-aLight" args={[field.light, 1]} usage={DynamicDrawUsage} />
        </bufferGeometry>
        <shaderMaterial key={palette.blending} uniforms={linkUniforms} vertexShader={linkVertex} fragmentShader={linkFragment} transparent depthWrite={false} blending={palette.blending} />
      </lineSegments>
      <points key={`points-${nodeCount}`} frustumCulled={false} renderOrder={1}>
        <bufferGeometry ref={particles}>
          <bufferAttribute attach="attributes-position" args={[field.points, 3]} usage={DynamicDrawUsage} />
          <bufferAttribute attach="attributes-aSize" args={[field.sizes, 1]} />
          <bufferAttribute attach="attributes-aActivity" args={[field.activity, 1]} usage={DynamicDrawUsage} />
        </bufferGeometry>
        <shaderMaterial key={palette.blending} uniforms={uniforms} vertexShader={pointVertex} fragmentShader={pointFragment} transparent depthWrite={false} blending={palette.blending} />
      </points>
    </>
  );
}

/**
 * Слой сети: заполняет родительскую секцию на всю ширину окна и слушает указатель на ней.
 * `invert` — светлый режим: узлы и связи цвета акцента UI kit на светлом фоне.
 */
export function NeuralLayer({ invert = false }: { invert?: boolean }) {
  const surface = useRef<HTMLDivElement>(null);
  const pointer = useRef<Pointer>({ x: 0, y: 0, active: false });
  const [animate, setAnimate] = useState(false);
  const [visible, setVisible] = useState(true);
  const [ready, setReady] = useState(false);
  const [accent, setAccent] = useState<string | null>(null);
  const palette = useMemo(() => invert && accent ? accentPalette(accent) : glowPalette, [invert, accent]);

  useEffect(() => {
    const layer = surface.current;
    const section = layer?.parentElement;
    if (!layer || !section) return;
    setAccent(getComputedStyle(layer).getPropertyValue("--color-accent").trim() || null);

    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    let supportsWebGL: boolean | undefined;
    function updateMotion() {
      if (preference.matches) {
        setAnimate(false);
        setReady(false);
        return;
      }
      if (supportsWebGL === undefined) {
        const context = document.createElement("canvas").getContext("webgl2");
        supportsWebGL = context !== null;
        context?.getExtension("WEBGL_lose_context")?.loseContext();
      }
      setAnimate(supportsWebGL);
    }
    updateMotion();
    preference.addEventListener("change", updateMotion);

    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting));
    observer.observe(layer);

    function follow(event: PointerEvent) {
      if (event.pointerType === "touch" || !layer) return;
      const rect = layer.getBoundingClientRect();
      pointer.current = {
        x: (event.clientX - rect.left) / rect.width * 2 - 1,
        y: 1 - (event.clientY - rect.top) / rect.height * 2,
        active: true,
      };
    }
    function leave() { pointer.current.active = false; }
    section.addEventListener("pointermove", follow, { passive: true });
    section.addEventListener("pointerleave", leave);
    return () => {
      preference.removeEventListener("change", updateMotion);
      observer.disconnect();
      section.removeEventListener("pointermove", follow);
      section.removeEventListener("pointerleave", leave);
    };
  }, []);

  return (
    <div ref={surface} className={styles.layer} data-live={animate && ready} aria-hidden="true">
      {animate && (!invert || accent) && <Canvas camera={{ position: [0, 0, cameraDistance], fov: 47 }} dpr={[1, 1.5]}
        frameloop={visible ? "always" : "never"} fallback={null} onCreated={() => setReady(true)}
        gl={{ alpha: true, antialias: false, powerPreference: "low-power" }}>
        <NeuralField pointer={pointer} palette={palette} />
      </Canvas>}
    </div>
  );
}
