"use client"

import { useLayoutEffect, useRef } from "react"
import { drawTara, duration, type TaraMood } from "@/lib/tara-art.mjs"

export default function Tara({ mood = "idle", size = 64 }: { mood?: TaraMood; size?: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useLayoutEffect(() => {
    const element = canvas.current
    const context = element?.getContext("2d")
    if (!element || !context) return
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)")
    const pixels = Math.round(size * Math.min(3, Math.max(2, window.devicePixelRatio)))
    element.width = element.height = pixels
    let frame = 0

    function play() {
      cancelAnimationFrame(frame)
      if (!element || !context) return
      const gesture = reduce.matches ? "idle" : mood
      element.dataset.mascot = gesture
      const start = performance.now()
      const show = (now: number) => {
        const elapsed = (now - start) / 1000
        context.clearRect(0, 0, pixels, pixels)
        drawTara(context, gesture, elapsed)
        if (elapsed < duration[gesture]) frame = requestAnimationFrame(show)
      }
      show(start)
    }
    play()
    reduce.addEventListener("change", play)
    return () => {
      cancelAnimationFrame(frame)
      reduce.removeEventListener("change", play)
    }
  }, [mood, size])

  return <canvas ref={canvas} data-mascot="idle" aria-hidden="true" width={size} height={size}
    style={{ display: "block", flexShrink: 0, width: `var(--tara-size, ${size}px)`, height: `var(--tara-size, ${size}px)` }} />
}
