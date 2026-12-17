import { describe, expect, it } from 'vitest';
import { imageSource, linkTarget } from './policy';

const HASH = '0123456789abcdef'.repeat(4);

describe('imageSource', () => {
	it('accepts only hashed Desk images', () => {
		expect(imageSource(`images/${HASH}.png`)).toBe(`/api/m/desk/images/${HASH}.png`);
		expect(imageSource(`../images/${HASH}.webp`)).toBe(`/api/m/desk/images/${HASH}.webp`);
	});
	it.each([
		'https://example.com/x.png',
		`https://example.com/images/${HASH}.png`,
		`//example.com/images/${HASH}.png`,
		`images/${HASH}.svg`,
		`images/${HASH}.png?x=1`,
		`images/${HASH.toUpperCase()}.png`,
		`images/../${HASH}.png`,
		'images/plan.png',
		'data:image/png;base64,AAAA'
	])('leaves %s as text', (url) => expect(imageSource(url)).toBeNull());
});

describe('linkTarget', () => {
	it.each(['desk:3f0c2a44', 'http://example.com', 'https://example.com/a', 'mailto:noc@example.com'])(
		'opens %s',
		(url) => expect(linkTarget(url)).toBe(url)
	);
	it.each(['javascript:alert(1)', 'data:text/html,x', 'file:///etc/hosts', '/settings', 'www.example.com'])(
		'leaves %s as text',
		(url) => expect(linkTarget(url)).toBeNull()
	);
});
