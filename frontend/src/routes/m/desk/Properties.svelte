<script lang="ts">
	// Right-hand properties of a note (issue #25, decisions 3 to 5 and 3a).
	import { tr } from '#lib/i18n/index.svelte.ts';
	import Icon from '#lib/components/Icon.svelte';
	import Switch from '#lib/components/Switch.svelte';
	import { addWorkingDays, changedAt } from './format';
	import { KIND, STATUS, STATUSES, type Entry, type Fields, type Project } from './model';

	let {
		entry,
		fields,
		types,
		customers,
		projects,
		onfield
	}: {
		entry: Entry | null;
		fields: Fields;
		types: string[];
		customers: string[];
		projects: Project[];
		onfield: <K extends keyof Fields>(key: K, value: Fields[K]) => void;
	} = $props();

	const kind = $derived(entry?.kind === 'task' ? 'task' : 'note');
	const typeChoices = $derived(fields.type && !types.includes(fields.type) ? [...types, fields.type] : types);
	// Active projects, plus the stored one if it was closed meanwhile (decision 3a).
	const projectChoices = $derived.by(() => {
		const list = projects.filter((p) => p.id !== entry?.id);
		const parent = entry?.parent;
		if (fields.in_project && !list.some((p) => p.id === fields.in_project) && parent?.id === fields.in_project) {
			list.push({ id: parent.id, title: `${parent.title} (abgeschlossen)`, customer: '', ticket: '' });
		}
		return list;
	});

	function chooseProject(projectId: string) {
		const chosen = projects.find((p) => p.id === projectId);
		if (chosen && !fields.customer && chosen.customer) onfield('customer', chosen.customer);
		if (chosen && !fields.ticket && chosen.ticket) onfield('ticket', chosen.ticket);
		onfield('in_project', projectId || null);
	}

	function setStatus(status: string) {
		// Waiting suggests a follow-up three working days ahead (decision 12).
		if (status === 'waiting' && !fields.follow_up) onfield('follow_up', addWorkingDays(new Date(), 3));
		onfield('status', status);
	}

	function setProject(on: boolean) {
		if (on && fields.in_project) onfield('in_project', null);
		onfield('project', on);
	}
</script>

<aside class="props" aria-label={tr.desk.properties}>
	<h2>{tr.desk.properties}</h2>
	<div class="grid">
		{#if kind === 'note'}
			<label for="desk-type">{tr.common.type}</label>
			<select
				id="desk-type"
				class="input"
				value={fields.type}
				onchange={(e) => onfield('type', e.currentTarget.value)}
			>
				<option value="">{tr.desk.noType}</option>
				{#each typeChoices as name (name)}<option value={name}>{name}</option>{/each}
			</select>
		{/if}

		<label for="desk-customer">{tr.common.customer}</label>
		<input
			id="desk-customer"
			class="input"
			list="desk-customers"
			value={fields.customer}
			oninput={(e) => onfield('customer', e.currentTarget.value)}
			maxlength="200"
			autocomplete="off"
		/>
		<datalist id="desk-customers">
			{#each customers as name (name)}<option value={name}></option>{/each}
		</datalist>

		<label for="desk-ticket">{tr.desk.ticket}</label>
		<input
			id="desk-ticket"
			class="input"
			value={fields.ticket}
			oninput={(e) => onfield('ticket', e.currentTarget.value)}
			maxlength="100"
			autocomplete="off"
			spellcheck="false"
		/>

		<label for="desk-person">{tr.desk.person}</label>
		<input
			id="desk-person"
			class="input"
			value={fields.person}
			oninput={(e) => onfield('person', e.currentTarget.value)}
			maxlength="200"
			autocomplete="off"
		/>

		<label for="desk-status">{tr.common.status}</label>
		<select
			id="desk-status"
			class="input"
			value={fields.status}
			onchange={(e) => setStatus(e.currentTarget.value)}
		>
			{#each STATUSES[kind] as key (key)}<option value={key}>{STATUS[key]}</option>{/each}
		</select>

		{#if kind === 'task'}
			{#if fields.status === 'waiting'}
				<label for="desk-follow-up">{tr.desk.followUp}</label>
				<input
					id="desk-follow-up"
					class="input"
					type="date"
					value={fields.follow_up ?? ''}
					onchange={(e) => onfield('follow_up', e.currentTarget.value || null)}
				/>
			{/if}
			<span class="lbl">{tr.desk.focus}</span>
			<span><Switch checked={fields.starred} label={tr.desk.focus} onchange={(on: boolean) => onfield('starred', on)} /></span>
		{:else}
			<span class="lbl">{tr.desk.isAProject}</span>
			<span><Switch checked={fields.project} label={tr.desk.isAProject} onchange={setProject} /></span>
		{/if}

		{#if !fields.project}
			<label for="desk-parent">
				{tr.common.project}
				{#if fields.in_project}
					<a class="open" href="/m/desk/note/{fields.in_project}" title={tr.desk.openProject} aria-label={tr.desk.openProject}
						><Icon name="external" /></a
					>
				{/if}
			</label>
			<select
				id="desk-parent"
				class="input"
				value={fields.in_project ?? ''}
				onchange={(e) => chooseProject(e.currentTarget.value)}
			>
				<option value="">{tr.desk.noProject}</option>
				{#each projectChoices as p (p.id)}<option value={p.id}>{p.title}</option>{/each}
			</select>
		{/if}
	</div>

	{#if fields.project && entry}
		<section class="members">
			<h3>{tr.desk.relatedNotes2} <span class="q">{entry.members.length}</span></h3>
			{#each entry.members as member (member.id)}
				<a class="member" href="/m/desk/note/{member.id}">
					<Icon name={member.kind === 'task' ? 'check' : 'note'} />
					<span class="name">{member.title}</span>
					<span class="meta">{KIND[member.kind]}</span>
					<span class="meta when">{changedAt(member.modified)}</span>
				</a>
			{:else}
				<p class="hint">{tr.desk.chooseThisProjectUnderProject}</p>
			{/each}
		</section>
	{/if}

	{#if entry}
		<dl class="dates">
			<dt>{tr.desk.created}</dt>
			<dd>{changedAt(entry.created)}</dd>
			<dt>{tr.common.changed}</dt>
			<dd>{changedAt(entry.modified)}</dd>
		</dl>
	{/if}
</aside>

<style>
	.props {
		width: 300px;
		flex: none;
		border-left: 1px solid var(--line);
		background: var(--surface);
		padding: 18px 20px;
		overflow: auto;
	}
	h2 {
		font-size: 14px;
		font-weight: 600;
		margin-bottom: 14px;
	}
	.grid {
		display: grid;
		grid-template-columns: 82px minmax(0, 1fr);
		gap: 8px 10px;
		align-items: center;
	}
	label,
	.lbl {
		color: var(--soft);
		display: inline-flex;
		align-items: center;
		gap: 6px;
	}
	.grid .input {
		width: 100%;
	}
	.open {
		color: var(--soft);
		display: inline-flex;
	}
	.open:hover {
		color: var(--accent);
	}
	.open :global(.i) {
		width: 13px;
		height: 13px;
	}
	.members {
		margin-top: 22px;
		padding-top: 16px;
		border-top: 1px solid var(--line);
	}
	h3 {
		font-size: 13px;
		font-weight: 600;
		margin-bottom: 8px;
	}
	.member {
		display: grid;
		grid-template-columns: 16px minmax(0, 1fr) auto;
		grid-template-areas: 'icon name name' 'icon meta when';
		column-gap: 10px;
		padding: 7px 6px;
		margin: 0 -6px;
		border-radius: 6px;
		color: var(--soft);
	}
	.member:hover {
		background: var(--hover);
	}
	.member :global(.i) {
		grid-area: icon;
		margin-top: 2px;
	}
	.name {
		grid-area: name;
		color: var(--ink);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.meta {
		grid-area: meta;
		font-size: 12px;
	}
	.meta.when {
		grid-area: when;
	}
	.dates {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 6px 10px;
		margin-top: 22px;
		padding-top: 16px;
		border-top: 1px solid var(--line);
		color: var(--soft);
		font-size: 12px;
	}
	.dates dd {
		text-align: right;
		color: var(--soft);
	}
</style>
