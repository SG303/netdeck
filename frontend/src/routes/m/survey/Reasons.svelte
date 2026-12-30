<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { label, type Question, type Reason, type Data } from './model';

	let { reasons, qs, data, jump }: { reasons: Reason[]; qs: Record<string, Question>; data: Data; jump: (key: string) => void } = $props();

	function value(key: string) {
		const [, id] = key.split(':');
		const a = data.answers[key] ?? data.answers['project:' + id];
		if (!a || a.state === 'unanswered') return tr.common.open;
		if (a.state === 'unknown') return tr.survey.unknown;
		if (a.state === 'clarify') return tr.survey.clarify;
		if (a.state === 'na') return tr.survey.notApplicable;
		const spec = qs[id].answer;
		const v = a.value;
		if (spec.type === 'document_request') return v === 'available' ? tr.survey.available2 : tr.common.pending2;
		if (typeof v === 'boolean') return v ? tr.survey.yes : tr.survey.no;
		if (spec.choices) return spec.choices.filter(c => Array.isArray(v) ? (v as string[]).includes(c.id) : v === c.id).map(c => c.label).join(', ');
		if (Array.isArray(v)) return spec.type === 'range' ? (v as number[]).join(' – ') + ' ' + spec.unit : v.length + tr.survey.entries;
		return String(v ?? '') + (spec.unit ? ' ' + spec.unit : '');
	}
</script>
<details class="survey-reasons">
	<summary>{tr.survey.why(reasons[0].title)}{reasons.length>1?' +'+(reasons.length-1):''}</summary>
	{#each reasons as reason,i (i)}
		{#if reasons.length>1}<b>{reason.title}</b>{/if}
		{#each reason.inputs as key (key)}
			{@const [ctx,id]=key.split(':')}
			<button class="survey-ref" onclick={()=>jump(key)}>{label(data,ctx)} · {qs[id].title} <strong>{value(key)}</strong></button>
		{/each}
	{/each}
</details>
