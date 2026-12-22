export function readBase64(file: File): Promise<string> {
	return new Promise((ok, fail) => {
		const reader = new FileReader();
		reader.onload = () => ok((reader.result as string).split(',', 2)[1]);
		reader.onerror = () => fail(new Error('Datei konnte nicht gelesen werden.'));
		reader.readAsDataURL(file);
	});
}
