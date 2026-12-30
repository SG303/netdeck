<script lang="ts">
	// Alt+T: a task note from anywhere in netdeck; the page stays (decision 10).
	import { tick } from 'svelte';
	import { api, ApiError } from '#lib/api.ts';
	import Dialog from '#lib/components/Dialog.svelte';
	import { toast } from '#lib/toast.svelte.ts';
	import { CLIENT, type Entry } from './model';
	import { deskKeys } from './shortcuts.svelte';

	let title = $state('');
	let customer = $state('');
	let customers = $state<string[]>([]);
	let error = $state('');
	let busy = $state(false);
	let titleInput = $state<HTMLInputElement>();

	$effect(() => {
		if (!deskKeys.newTask) return;
		title = '';
		customer = '';
		error = '';
		void api.get<string[]>('/api/m/desk/customers').then((names) => (customers = names));
		void tick().then(() => titleInput?.focus());
	});

	async function save(event: SubmitEvent) {
		event.preventDefault();
		if (!title.trim() || busy) return;
		busy = true;
		try {
			const task = await api.post<Entry>('/api/m/desk/entries', {
				kind: 'task',
				title,
				customer,
				client: CLIENT
			});
			deskKeys.newTask = false;
			toast('Task erstellt', { label: 'Öffnen', href: `/m/desk/note/${task.id}` });
		} catch (e) {
			error = e instanceof ApiError ? e.message : 'Speichern fehlgeschlagen.';
		} finally {
			busy = false;
		}
	}
</script>

<Dialog bind:open={deskKeys.newTask} title="Neuer Task">
	<form id="desk-new-task" class="form" onsubmit={save}>
		<label for="desk-task-title">Titel</label>
		<input
			id="desk-task-title"
			bind:this={titleInput}
			bind:value={title}
			class="input"
			placeholder="Was ist zu tun?"
			maxlength="300"
			autocomplete="off"
		/>
		<label for="desk-task-customer">Kunde</label>
		<input
			id="desk-task-customer"
			bind:value={customer}
			class="input"
			list="desk-task-customers"
			placeholder="Kunde suchen oder eingeben"
			maxlength="200"
			autocomplete="off"
		/>
		<datalist id="desk-task-customers">
			{#each customers as name (name)}<option value={name}></option>{/each}
		</datalist>
		<p class="hint">Ticket, Person, Status und Nachfassdatum kannst du später in der Task-Notiz ergänzen.</p>
		{#if error}<p class="err" role="alert">{error}</p>{/if}
	</form>
	{#snippet actions()}
		<button type="button" class="btn out" onclick={() => (deskKeys.newTask = false)}>
			Abbrechen <span class="kbd">Esc</span>
		</button>
		<button type="submit" class="btn pri" form="desk-new-task" disabled={!title.trim() || busy}>
			Speichern <span class="kbd on">Enter</span>
		</button>
	{/snippet}
</Dialog>

<style>
	.form {
		display: flex;
		flex-direction: column;
		gap: 6px;
	}
	label {
		color: var(--soft);
		margin-top: 6px;
	}
	.form .input {
		width: 100%;
		height: 34px;
	}
	.hint {
		margin-top: 10px;
	}
	.err {
		color: var(--critical);
	}
	.kbd.on {
		color: var(--accent-on);
		border-color: color-mix(in srgb, var(--accent-on) 40%, transparent);
	}
</style>
