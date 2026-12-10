// Step chart geometry for the "Verlauf" panel: how many baseline-reachable
// targets are reachable over time, with gaps marked.

export interface ChartInput {
	start: string;
	end: string;
	total: number;
	points: [string, number][];
	gaps: { start: string; end: string }[];
}

export interface ChartGeometry {
	line: string;
	area: string;
	gaps: { x: number; width: number }[];
	last: { x: number; y: number };
	top: number;
	bottom: number;
}

export function stepChart(input: ChartInput, width = 268, top = 18, bottom = 70): ChartGeometry {
	const t0 = new Date(input.start).getTime();
	const t1 = Math.max(new Date(input.end).getTime(), t0 + 1000);
	const x = (iso: string) => ((Math.min(Math.max(new Date(iso).getTime(), t0), t1) - t0) / (t1 - t0)) * width;
	const y = (n: number) => (input.total > 0 ? bottom - (n / input.total) * (bottom - top) : bottom);
	const f = (n: number) => n.toFixed(1);

	let count = 0;
	let d = '';
	for (const [ts, value] of input.points) {
		const px = x(ts);
		if (!d) {
			d = `M${f(px)},${f(y(value))}`;
		} else {
			d += ` H${f(px)} V${f(y(value))}`;
		}
		count = value;
	}
	if (!d) d = `M0,${f(y(0))}`;
	const lastY = y(count);
	d += ` H${f(width)}`;
	const firstX = input.points.length ? x(input.points[0][0]) : 0;
	return {
		line: d,
		area: `${d} V${bottom} H${f(firstX)} Z`,
		gaps: input.gaps
			.map((g) => ({ x: x(g.start), width: Math.max(2, x(g.end) - x(g.start)) }))
			.filter((g) => g.width > 0),
		last: { x: width, y: lastY },
		top,
		bottom
	};
}

/** Midpoint of two timestamps (for the middle axis label). */
export function midpoint(a: string, b: string): string {
	return new Date((new Date(a).getTime() + new Date(b).getTime()) / 2).toISOString();
}
