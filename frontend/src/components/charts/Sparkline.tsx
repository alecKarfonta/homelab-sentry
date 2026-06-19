/**
 * Tiny SVG sparkline for compact in-row rate indicators.
 */
import { palette } from "../../theme";

export function Sparkline({
  values,
  color,
  width = 80,
  height = 18,
}: {
  values: number[];
  color?: string;
  width?: number;
  height?: number;
}) {
  if (values.length < 2) {
    return (
      <svg width={width} height={height} aria-hidden>
        <line
          x1={0}
          x2={width}
          y1={height / 2}
          y2={height / 2}
          stroke={(color || palette.info) + "44"}
          strokeWidth={1}
        />
      </svg>
    );
  }
  const max = Math.max(...values, 1);
  const min = Math.min(...values, 0);
  const range = max - min || 1;
  const stepX = width / (values.length - 1);
  const points = values
    .map((v, i) => {
      const x = i * stepX;
      const y = height - ((v - min) / range) * (height - 2) - 1;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const stroke = color || palette.info;
  const areaPath = `M 0,${height} L ${points.split(" ").join(" L ")} L ${width},${height} Z`;

  return (
    <svg width={width} height={height} aria-hidden>
      <path d={areaPath} fill={stroke} fillOpacity={0.12} stroke="none" />
      <polyline
        points={points}
        fill="none"
        stroke={stroke}
        strokeWidth={1.2}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  );
}
