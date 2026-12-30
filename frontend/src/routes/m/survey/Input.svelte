<script lang="ts">
	import { tr } from '#lib/i18n/index.svelte.ts';
	import { toggle, type Question, type TableRow, type Value, type Item } from './model';

	let { q, value, objects, context, change }: {
		q: Question; value: Value; objects: Record<string, Item>; context: string;
		change: (value: Value, incomplete?: boolean) => void;
	} = $props();
	const spec = $derived(q.answer);
	const text = $derived(typeof value === 'string' ? value : '');
	const selected = $derived((value ?? []) as string[]);
	const rows = $derived((value ?? []) as TableRow[]);
	const range = $derived((value ?? [null, null]) as (number | null)[]);
	let adding = $state(false);

	function choose(id: string) {
		const exclusive = spec.exclusive_choices ?? [];
		let next = toggle(selected, id);
		if (next.includes(id)) next = exclusive.includes(id) ? [id] : next.filter(v => !exclusive.includes(v));
		change(next.length ? next : null);
	}

	function endpoint(i: number, n: number) {
		const next = [...range];
		next[i] = Number.isFinite(n) ? n : null;
		change(next.every(x => x === null) ? null : next, next.includes(null));
	}

	function cell(i: number, key: string, v: string | number) {
		const row = { ...rows[i] };
		if (typeof v === 'number' ? Number.isFinite(v) : v.trim()) row[key] = v;
		else delete row[key];
		const next = [...rows];
		next[i] = row;
		adding = false;
		const filled = next.filter(r => Object.keys(r).length);
		change(filled.length ? filled : null);
	}
</script>

{#if spec.type === 'boolean'}
	<div class="survey-line">
		{#each [true, false] as option (option)}
			<button class="btn out" class:sel={value===option} aria-pressed={value===option}
				onclick={() => change(value===option ? null : option)}>{option?tr.survey.yes:tr.survey.no}</button>
		{/each}
	</div>
{:else if spec.type === 'multiple_choice'}
	<div class="survey-choices">
		{#each spec.choices ?? [] as option (option.id)}
			<label><input type="checkbox" checked={selected.includes(option.id)} onchange={()=>choose(option.id)}/>{option.label}</label>
		{/each}
	</div>
{:else if ['single_choice','object_reference','document_request'].includes(spec.type)}
	<select aria-label={q.title} class="input" value={text} onchange={e=>change(e.currentTarget.value || null)}>
		<option value="">{tr.survey.choose}</option>
		{#if spec.type==='object_reference'}
			{#each Object.entries(objects).filter(([,o])=>o.kind==='room' && o.site===objects[context]?.site) as [id,o] (id)}
				<option value={id}>{o.name}</option>
			{:else}
				<option disabled>{tr.survey.createARoomUnderSites}</option>
			{/each}
		{:else if spec.type==='document_request'}
			<option value="available">{tr.survey.available2}</option><option value="outstanding">{tr.common.pending2}</option>
		{:else}
			{#each spec.choices ?? [] as option (option.id)}<option value={option.id}>{option.label}</option>{/each}
		{/if}
	</select>
{:else if spec.type==='long_text'}
	<textarea rows="2" aria-label={q.title} class="input" maxlength="32000" value={text} oninput={e=>change(e.currentTarget.value.trim()?e.currentTarget.value:null)}></textarea>
{:else if spec.type==='table'}
	<div class="survey-table">
		<table>
			<thead><tr>{#each spec.columns ?? [] as c (c.id)}<th>{c.label}</th>{/each}<th></th></tr></thead>
			<tbody>
				{#each Array.from({length:Math.max(1,rows.length+Number(adding))},(_,i)=>i) as i (i)}
					<tr>
						{#each spec.columns ?? [] as c (c.id)}
							{@const name=tr.survey.rowOf(c.label,i+1)}
							<td>
								{#if c.type==='single_choice'}
									<select class="input" aria-label={name} value={rows[i]?.[c.id]??''} onchange={e=>cell(i,c.id,e.currentTarget.value)}>
										<option value="">–</option>
										{#each c.choices ?? [] as x (x.id)}<option value={x.id}>{x.label}</option>{/each}
									</select>
								{:else}
									<input class="input" aria-label={name} type={c.type==='short_text'?'text':c.type} min={c.minimum} maxlength="32000" step={c.type==='number'?'any':undefined}
										value={rows[i]?.[c.id]??''} oninput={e=>cell(i,c.id,c.type==='number'?e.currentTarget.valueAsNumber:e.currentTarget.value)}/>
								{/if}
							</td>
						{/each}
						<td><button class="btn sq" aria-label={tr.survey.removeRow(i+1)} disabled={!rows[i]&&!adding}
							onclick={()=>{if(!rows[i])adding=false;else change(rows.length===1?null:rows.filter((_,j)=>j!==i));}}>×</button></td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
	<button class="btn out" disabled={!rows.length || adding || rows.length>=1000} onclick={()=>adding=true}>{tr.survey.addRow}</button>
{:else if spec.type==='range'}
	<div class="survey-line">
		{#each [tr.survey.from,tr.survey.to] as name,i (name)}
			<label>{name}<input class="input" type="number" step="any" min={spec.minimum} value={range[i]??''} oninput={e=>endpoint(i,e.currentTarget.valueAsNumber)}/></label>
		{/each}
		{spec.unit}
	</div>
	{#if value && range.includes(null)}<small>{tr.survey.rangeStillIncomplete}</small>{/if}
{:else if spec.type==='number'}
	<div class="survey-line">
		<input aria-label={q.title} class="input" type="number" step="any" min={spec.minimum} value={typeof value==='number'?value:''}
			oninput={e=>change(e.currentTarget.value===''?null:e.currentTarget.valueAsNumber)}/>{spec.unit??''}
	</div>
{:else}
	<input aria-label={q.title} class="input" type={spec.type==='date'?'date':'text'} maxlength="32000" value={text} oninput={e=>change(e.currentTarget.value.trim()?e.currentTarget.value:null)}/>
{/if}
