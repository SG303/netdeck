<script lang="ts">
	import { label, type Question, type Reason, type Data } from './model';

	let { reasons, qs, data, jump }: { reasons: Reason[]; qs: Record<string, Question>; data: Data; jump: (key: string) => void } = $props();

	function value(key: string) {
		const [, id] = key.split(':');
		const a = data.answers[key] ?? data.answers['project:' + id];
		if (!a || a.state === 'unanswered') return 'Offen';
		if (a.state === 'unknown') return 'Unbekannt';
		if (a.state === 'clarify') return 'Abklären';
		if (a.state === 'na') return 'Nicht zutreffend';
		const spec = qs[id].answer;
		const v = a.value;
		if (spec.type === 'document_request') return v === 'available' ? 'Vorhanden' : 'Ausstehend';
		if (typeof v === 'boolean') return v ? 'Ja' : 'Nein';
		if (spec.choices) return spec.choices.filter(c => Array.isArray(v) ? (v as string[]).includes(c.id) : v === c.id).map(c => c.label).join(', ');
		if (Array.isArray(v)) return spec.type === 'range' ? (v as number[]).join(' – ') + ' ' + spec.unit : v.length + ' Einträge';
		return String(v ?? '') + (spec.unit ? ' ' + spec.unit : '');
	}
</script>
<details class="survey-reasons">
	<summary>Warum? · {reasons[0].title}{reasons.length>1?' +'+(reasons.length-1):''}</summary>
	{#each reasons as reason,i (i)}
		{#if reasons.length>1}<b>{reason.title}</b>{/if}
		{#each reason.inputs as key (key)}
			{@const [ctx,id]=key.split(':')}
			<button class="survey-ref" onclick={()=>jump(key)}>{label(data,ctx)} · {qs[id].title} <strong>{value(key)}</strong></button>
		{/each}
	{/each}
</details>
