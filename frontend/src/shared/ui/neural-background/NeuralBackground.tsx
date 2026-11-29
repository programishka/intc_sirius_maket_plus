"use client";

import dynamic from "next/dynamic";
import { Component, type ReactNode } from "react";
import styles from "./neural-background.module.css";

const NeuralLayer = dynamic(() => import("./NeuralField").then(module => module.NeuralLayer), { ssr: false });

/** Если сцена упала, секция остаётся с ровным фоном. */
class BackgroundBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false };

  static getDerivedStateFromError() { return { failed: true }; }

  render() {
    return this.state.failed ? <div aria-hidden="true" className={styles.layer} /> : this.props.children;
  }
}

/**
 * Анимированная сеть узлов на фоне секции. Фон задаёт сама секция (position: relative; isolation: isolate),
 * сеть рисует только узлы и связи и не рисуется без WebGL и при уменьшенном движении.
 * `invert` — фиолетовые узлы для светлого фона, без него — светлые для тёмного.
 */
export function NeuralBackground({ invert = false }: { invert?: boolean }) {
  return <BackgroundBoundary><NeuralLayer invert={invert} /></BackgroundBoundary>;
}
