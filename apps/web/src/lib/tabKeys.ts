/**
 * WAI-ARIA tabs keyboard model: which tab a key moves to. Left/Right follow the reading direction (in RTL, Right moves
 * to the previous tab), Home/End go to the first/last, and movement wraps. null when the key is not a tab key.
 */
export function nextTab(key: string, current: number, count: number, rtl = false): number | null {
  if (count <= 0) return null;
  const fwd = rtl ? "ArrowLeft" : "ArrowRight";
  const back = rtl ? "ArrowRight" : "ArrowLeft";
  if (key === fwd) return (current + 1) % count;
  if (key === back) return (current - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return null;
}
