<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { midpoint, stepChart } from '../chart';
	import { clock } from '../format';
	import type { SessionDetail } from '../types';

	let { detail }: { detail: SessionDetail } = $props();

	const start = $derived(detail.session.baseline_at ?? detail.session.created_at);
	const end = $derived(detail.session.closed_at ?? detail.timeline.end);
	const total = $derived(detail.timeline.baseline_up);
	const now = $derived(detail.timeline.points.at(-1)?.[1] ?? 0);
	const geo = $derived(
		stepChart({
			start,
			end,
			total,
			points: detail.timeline.points,
			gaps: detail.gaps.filter((g) => g.end > start)
		})
	);
	const label = $derived(
		tr.ping.reachableDevicesFromToAt(clock(start), clock(end), total, now)
	);
</script>

<div class="trend">
	<div class="th"><span class="k">{tr.ping.history}</span><span class="v">{tr.ping.ofReachable(now, total)}</span></div>
	<svg viewBox="0 0 268 84" role="img" aria-label={label}>
		<defs>
			<pattern id="hatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
				<rect width="1.5" height="4" fill="var(--soft)" />
			</pattern>
		</defs>
		<line x1="0" x2="268" y1={geo.top} y2={geo.top} stroke="var(--soft)" stroke-dasharray="2 3" stroke-width="1" />
		<line x1="0" x2="268" y1={geo.bottom} y2={geo.bottom} stroke="var(--line-strong)" stroke-width="1" />
		<path d={geo.area} fill="var(--accent)" opacity=".12" />
		<path d={geo.line} fill="none" stroke="var(--accent)" stroke-width="2" stroke-linejoin="round" />
		{#each geo.gaps as gap, i (i)}
			<rect x={gap.x} y={geo.top} width={gap.width} height={geo.bottom - geo.top} fill="url(#hatch)" opacity=".7" />
		{/each}
		<circle cx={geo.last.x} cy={geo.last.y} r="4" fill="var(--accent)" stroke="var(--surface)" stroke-width="2" />
		<text x="2" y={geo.top - 4} font-size="10.5" fill="var(--soft)">{tr.ping.reachableBefore(total)}</text>
	</svg>
	<div class="ax">
		<span>{clock(start)}</span><span>{clock(midpoint(start, end))}</span>
		<span>{detail.session.closed_at ? clock(end) : tr.ping.now(clock(end))}</span>
	</div>
	{#if detail.gaps.length}
		<div class="cap">
			{tr.ping.hatched} {detail.gaps.map((g) => tr.ping.to(clock(g.start), clock(g.end))).join(', ')} {tr.ping.notMeasured}
		</div>
	{/if}
</div>

<style>
	.trend {
		margin: 2px 0 4px;
	}
	.th {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		min-height: 30px;
	}
	.k {
		color: var(--soft);
	}
	.v {
		font-weight: 500;
	}
	svg {
		display: block;
		width: 100%;
		height: auto;
		overflow: visible;
	}
	.ax {
		display: flex;
		justify-content: space-between;
		color: var(--soft);
		font-size: 11px;
		margin-top: 4px;
	}
	.cap {
		color: var(--soft);
		font-size: 12px;
		margin-top: 8px;
		line-height: 1.45;
	}
</style>
