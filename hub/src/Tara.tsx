import { useLayoutEffect, useRef } from "react"
import { drawTara, duration, type TaraMood } from "../../storefront/lib/tara-art.mjs"

export function Tara({ mood, size }: { mood: TaraMood; size: number }) {
  const canvas = useRef<HTMLCanvasElement>(null)
  useLayoutEffect(() => {
    const element = canvas.current
    const context = element?.getContext("2d")
    if (!element || !context) return
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)")
    const pixels = Math.round(size * Math.min(3, Math.max(2, window.devicePixelRatio)))
    element.width = element.height = pixels
    let frame = 0
    const play = () => {
      cancelAnimationFrame(frame)
      const gesture = preference.matches ? "idle" : mood
      element.dataset.mascot = gesture
      const start = performance.now()
      const draw = (now: number) => {
        const seconds = (now - start) / 1000
        context.clearRect(0, 0, pixels, pixels)
        drawTara(context, gesture, seconds)
        if (seconds < duration[gesture]) frame = requestAnimationFrame(draw)
      }
      draw(start)
    }
    play()
    preference.addEventListener("change", play)
    return () => {
      cancelAnimationFrame(frame)
      preference.removeEventListener("change", play)
    }
  }, [mood, size])
  return <canvas ref={canvas} width={size} height={size} aria-hidden="true" className="tara" />
}
