export type TaraMood = "idle" | "thinking" | "success" | "wave" | "signoff";
export const duration: Record<TaraMood, number>;
export function drawTara(context: CanvasRenderingContext2D, mood?: TaraMood, seconds?: number, scale?: number): void;
