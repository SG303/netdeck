import { test, expect } from '@playwright/test';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const survey = resolve('../docs/survey');

test.beforeEach(async ({ page }) => {
	await page.goto(pathToFileURL(resolve(survey, 'preview.html')).href);
	await page.locator('#file').setInputFiles(resolve(survey, 'library.json'));
	await expect(page.locator('#app')).toBeVisible();
});

test('the initial interview is short and the Ekahau brief excludes procurement', async ({ page }) => {
	await expect(page.locator('#template')).toHaveValue('template.intro');
	await expect(page.locator('#phase')).toHaveValue('interview');
	await expect(page.locator('#info')).toContainText('von 15');
	await page.locator('#extra').click();
	await page.locator('#required').check();
	await expect(page.locator('#info')).toContainText('8 Pflicht');
	await page.locator('#reset').click();
	await page.locator('#template').selectOption('template.survey');
	await expect(page.locator('#phase')).toHaveValue('interview');
	await page.locator('#phase').selectOption('review');
	await page.locator('#find').fill('Ekahau');
	await expect(page.locator('#list')).toContainText('Ekahau-Projekt');
	await page.locator('#find').clear();
	await page.locator('#phase').selectOption('');
	await expect(page.locator('#info')).toContainText('von 34');
	await page.locator('#find').fill('wlan.deployment.mode');
	await expect(page.locator('#list')).toContainText('Keine Treffer');
	await page.locator('#find').clear();
	await page.locator('#domain').selectOption('commercial');
	await expect(page.locator('#list')).toContainText('Keine Treffer');
});

test('scanner dependencies respect topic consent and disappear when the trigger changes', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	const topic = page.locator('[data-topic="wlan.handheld_details"]');
	await expect(topic).toHaveAttribute('aria-pressed', 'false');
	await expect(page.locator('[data-effect="wlan.handheld_details.datasheet"]')).toHaveCount(1);
	await expect(page.locator('#effects')).not.toContainText('Füllstände');
	await topic.click();
	await expect(page.locator('#effects')).toContainText('Füllstände');
	await expect(topic).toHaveAttribute('aria-pressed', 'true');
	await expect(page.locator('#effects')).toContainText('In welcher Höhe werden Scanner');
	await page.getByLabel('Lager', { exact: true }).uncheck();
	await expect(topic).toHaveCount(0);
	await expect(page.locator('[data-effect="wlan.handheld_details.datasheet"]')).toHaveCount(1);
	await page.locator('select[data-key="wlan.clients.handheld_scanners"]').selectOption('false');
	await expect(page.locator('#hits')).toHaveText('0 Regeln ausgelöst');
});

test('unknown evidence, confirmed gaps and inactive answers produce distinct outcomes', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.locator('#example').selectOption({ label: 'NAC · Zertifikate' });
	const results = page.locator('#effects');
	await expect(results).toContainText('Zertifikatsverantwortung');
	await expect(results).not.toContainText('Warnung');
	await expect(page.locator('[data-effect="nac.cert.issuer"]')).toHaveCount(0);
	await page.locator('select[data-key="nac.cert.pki"]').selectOption('false');
	await expect(results).toContainText('Warnung');
	await page.locator('select[data-key="nac.cert.pki"]').selectOption('true');
	await expect(page.locator('[data-effect="nac.cert.issuer"]')).toBeVisible();
	await page.getByLabel('EAP-TLS', { exact: true }).uncheck();
	await expect(page.locator('[data-effect="nac.cert.issuer"]')).toHaveCount(0);
	await expect(page.locator('#hits')).toHaveText('0 Regeln ausgelöst');
	await page.locator('#example').selectOption({ label: 'Getrennte Glasfaserwege' });
	await expect(results).toContainText('Konflikt');
	await page.locator('select[data-key="passive.fiber.path"]').selectOption('unknown');
	await expect(results).not.toContainText('Konflikt');
	await expect(results).toContainText('Pendenz');
});

test('a WLAN extension checks access ports and distinguishes both sides of an AP migration', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.locator('#example').selectOption({ label: 'WLAN-Erweiterung' });
	for (const key of ['lan.ports.additional', 'lan.resilience.power', 'passive.copper.outlets']) {
		await expect(page.locator(`[data-effect="${key}"]`)).toHaveCount(1);
	}
	await page.locator('#example').selectOption({ label: 'AirEngine · Wechsel in die Cloud' });
	await expect(page.locator('[data-effect="vendor.air.change"]')).toBeVisible();
	await page.uncheck('input[data-key="wlan.deployment.mode"][value="cloud"]');
	await page.check('input[data-key="wlan.deployment.mode"][value="ac"]');
	await expect(page.locator('[data-effect="vendor.air.change"]')).toHaveCount(0);
	await expect(page.locator('[data-effect="vendor.air.ac"]')).toBeVisible();
});

test('each specialist agenda starts with a short interview and offers a separate inventory', async ({ page }) => {
	for (const [id, min, max] of [
		['intro', 10, 15], ['survey', 15, 20], ['expand', 15, 25], ['wifi_expand', 15, 25],
		['replace', 20, 30], ['wifi_refresh', 20, 30], ['access', 20, 30],
		['access_move', 20, 30], ['core', 20, 30], ['new_wifi', 20, 30], ['ot', 20, 30],
		['logistics', 15, 25], ['cloud', 15, 25], ['visit', 10, 20], ['full', 30, 40]
	] as const) {
		await page.locator('#template').selectOption('template.' + id);
		await expect(page.locator('#phase')).toHaveValue('interview');
		const n = Number((await page.locator('#info').innerText()).match(/von (\d+)/)?.[1]);
		expect(n, id).toBeGreaterThanOrEqual(min);
		expect(n, id).toBeLessThanOrEqual(max);
	}
	await page.locator('#phase').selectOption('technical');
	await expect(page.locator('#list summary').first()).toBeVisible();
});

test('a hybrid target and a denied cloud approval conflict, missing evidence does not', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.selectOption('#example', 'rule.management.target_cloud_management.allowed_no');
	await page.check('input[value="hybrid"]');
	const approval = page.locator('select[data-key="management.cloud.allowed"]');
	await approval.selectOption('unknown');
	await expect(page.locator('#effects')).not.toContainText('Konflikt');
	await approval.selectOption('false');
	await expect(page.locator('#effects')).toContainText('Konflikt', { timeout: 1000 });
});

test('Cisco WLAN migration captures the current C9800 and the target Meraki network', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.selectOption('#example', { label: 'WLAN · Herstellerwechsel' });
	for (const key of ['vendor.c9800.controller', 'vendor.c9800.tags', 'wlan.deployment.forward']) {
		await expect(page.locator(`[data-effect="${key}"]`)).toBeVisible({ timeout: 1000 });
	}
	await expect(page.locator('[data-effect="vendor.c9800.mode"]')).toHaveCount(0);
});

test('unconfirmed needs do not open port, certificate or hosting inventories', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.selectOption('#example', { label: 'WLAN-Erweiterung' });
	await page.uncheck('input[value="wlan"]');
	await page.check('input[value="nac"]');
	await expect(page.locator('[data-effect="lan.ports.additional"]')).toHaveCount(0, { timeout: 1000 });
	await expect(page.locator('[data-effect="services.ip.available"]')).toHaveCount(0);
	await page.uncheck('input[value="expand"]');
	await page.check('input[value="new"]');
	await expect(page.locator('[data-effect="site.layout.structure"]')).toHaveCount(0);
	await page.check('input[value="lan"]');
	await expect(page.locator('[data-effect="site.layout.structure"]')).toHaveCount(1);
	await page.selectOption('#example', 'rule.nac.byod_yes');
	await page.selectOption('select[data-key="nac.exceptions.byod"]', 'true');
	await expect(page.locator('[data-effect="nac.cert.enrol"]')).toHaveCount(0);
	await page.selectOption('#example', 'rule.management.resource');
	await page.check('input[value="external"]');
	await expect(page.locator('[data-effect="management.platform.resources"]')).toHaveCount(0);
});

test('platform filters and optional questions preserve the selected interview', async ({ page }) => {
	await page.selectOption('#template', 'template.wifi_expand');
	const info = page.locator('#info');
	const start = await info.innerText();
	await page.check('#additions');
	await expect(info).not.toHaveText(start);
	await page.uncheck('#additions');
	for (const vendor of ['cisco', 'extreme', 'huawei']) {
		await page.selectOption('#vendor', vendor);
		await expect(page.locator('#list summary').first()).toBeVisible();
		await page.selectOption('#vendor', '');
		await expect(info).toHaveText(start);
	}
});

test('a survey needs consent and a local Catalyst configuration needs no Dashboard proof', async ({ page }) => {
	await page.locator('[data-tab=simulation]').click();
	await page.selectOption('#example', { label: 'Ekahau · Messauftrag' });
	const effects = page.locator('#effects');
	await expect(effects).not.toContainText('Messfläche');
	await expect(page.locator('select[data-key="wlan.survey.method"]')).toHaveCount(0);
	await page.locator('[data-topic="wlan.survey"]').click();
	await expect(page.locator('select[data-key="wlan.survey.method"]')).toHaveCount(1);
	await page.selectOption('#example', 'rule.vendor.dash');
	const dash = page.locator('select[data-key="vendor.dashboard.source"]');
	const proof = page.locator('[data-effect="vendor.dashboard.proof"]');
	await dash.selectOption('cloud');
	await expect(proof).toBeVisible();
	for (const answer of ['device', 'open', 'unknown']) {
		await dash.selectOption(answer);
		await expect(proof).toHaveCount(0);
	}
});

test('only the target WLAN platform determines cloud prerequisites', async ({ page }) => {
	await page.click('[data-tab=simulation]');
	await page.selectOption('#example', { label: 'WLAN · Herstellerwechsel' });
	const target = page.locator('input[data-key="wlan.deployment.mode"]');
	const internet = page.locator('[data-effect="management.cloud.internet"]');
	for (const platform of ['meraki', 'xiq', 'cloud']) {
		await target.and(page.locator('[value="' + platform + '"]')).check();
		for (const id of ['management.cloud.region', 'management.cloud.internet',
			'services.dependencies.breakout', 'services.dependencies.proxy']) {
			await expect(page.locator(`[data-effect="${id}"]`)).toHaveCount(1);
		}
		await target.and(page.locator('[value="' + platform + '"]')).uncheck();
	}
	await page.uncheck('input[data-key="wlan.deployment.current"][value="c9800"]');
	await page.check('input[data-key="wlan.deployment.current"][value="meraki"]');
	await page.check('input[data-key="wlan.deployment.mode"][value="c9800"]');
	await expect(internet).toHaveCount(0);
	await expect(page.locator('[data-effect="vendor.meraki.policies"]')).toBeVisible();
	await page.click('#nextCount');
	await page.selectOption('select[data-key="vendor.c9800.capacity"]', 'unknown');
	await expect(page.locator('#effects')).toContainText('C9800-Kapazität');
	await expect(page.locator('#effects')).not.toContainText('Konflikt');
});

test('only relevant power details appear, including the reduced PoE budget', async ({ page }) => {
	await page.click('[data-tab=simulation]');
	await page.selectOption('#example', 'rule.lan.power_yes');
	const power = page.locator('select[data-key="lan.resilience.power"]');
	const priority = page.locator('[data-effect="power.poe.priority"]');
	await power.selectOption('true');
	await expect(page.locator('[data-effect="power.poe.shed"]')).toHaveCount(1);
	await page.click('#nextCount');
	const shed = page.locator('select[data-key="power.poe.shed"]');
	await shed.selectOption('false');
	await expect(priority).toHaveCount(1);
	await expect(page.locator('[data-effect="power.poe.survive"]')).toBeVisible();
	await shed.selectOption('true');
	await expect(priority).toHaveCount(0);
	await power.selectOption('false');
	await expect(page.locator('[data-effect^="power.poe."]')).toHaveCount(0);
});

test('measured port usage is required only for usage-based sizing', async ({ page }) => {
	await page.click('[data-tab=simulation]');
	await page.selectOption('#example', 'rule.lan.used');
	const strategy = page.locator('select[data-key="lan.ports.strategy"]');
	await strategy.selectOption('used');
	const usage = page.locator('[data-effect="lan.ports.used"]');
	await expect(usage).toHaveCount(1);
	await expect(usage).toContainText('Pflichtfrage');
	for (const value of ['manual', 'like', 'outlets', 'patched']) {
		await strategy.selectOption(value);
		await expect(usage).toHaveCount(0);
	}
});

test('budget scope follows disclosure and needs release before customer export', async ({ page }) => {
	await page.click('#reset');
	await page.fill('#find', 'commercial.budget.scope');
	await page.locator('#list summary').first().click();
	await expect(page.locator('#list')).toContainText('Vor Export entscheiden');
	await page.click('[data-tab=simulation]');
	await page.selectOption('#example', 'rule.commercial.budget');
	const status = page.locator('select[data-key="commercial.budget.status"]');
	const scope = page.locator('[data-effect="commercial.budget.scope"]');
	await status.selectOption('indicative');
	await expect(scope).toHaveCount(1);
	await status.selectOption('undisclosed');
	await expect(scope).toHaveCount(0);
});

test('focused technical lists keep access dependencies and hide conditional details', async ({ page }) => {
	for (const [key, limit] of [['wifi_expand', 24], ['replace', 50]] as const) {
		await page.selectOption('#template', 'template.' + key);
		const summary = await page.locator('#summary').innerText();
		expect(Number(summary.match(/(\d+) für Aufnahme/)?.[1])).toBeLessThanOrEqual(limit);
		await page.selectOption('#phase', 'technical');
		for (const id of ['lan.resilience.power', 'lan.ports.additional', 'core.links.capacity']) {
			await page.fill('#find', id);
			await expect(page.locator('#list summary').first()).toBeVisible();
		}
		for (const id of ['power.poe.budget', 'power.ups.independent', 'passive.rack.utilization']) {
			await page.fill('#find', id);
			await expect(page.locator('#list')).toContainText('Keine Treffer');
		}
		await page.fill('#find', '');
	}
});

test('compact inventory can be expanded without bypassing PoE prerequisites', async ({ page }) => {
	await page.selectOption('#template', 'template.wifi_expand');
	await page.selectOption('#phase', 'technical');
	await page.fill('#find', 'passive.rack.depth');
	await expect(page.locator('#list')).toContainText('Keine Treffer');
	await page.check('#additions');
	await expect(page.locator('#list summary').first()).toBeVisible();
	await page.fill('#find', 'power.poe.budget');
	await expect(page.locator('#list')).toContainText('Keine Treffer');
	await page.selectOption('#phase', 'interview');
	await expect(page.locator('#additions')).not.toBeChecked();
});

test('catalog and rule test render without parsing HTML strings', async ({ page }) => {
	await page.evaluate(() => {
		const policy = document.createElement('meta');
		policy.httpEquiv = 'Content-Security-Policy';
		policy.content = "require-trusted-types-for 'script'";
		document.head.append(policy);
	});
	await page.locator('[data-tab="rules"]').click();
	await expect(page.locator('[data-tab="rules"]')).toHaveAttribute('aria-pressed', 'true');
	await page.locator('#list summary').first().click();
	await page.locator('#list [data-open="simulate"]').first().click();
	await expect(page.locator('#inputs fieldset').first()).toBeVisible();
});
