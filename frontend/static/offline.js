// Offline page: check every 3 s whether netdeck answers again, then reload.
(function () {
	var seconds = 3;
	var label = document.getElementById('countdown');
	var next = 'Nächster Versuch in ';
	var stored = {};
	try {
		stored = JSON.parse(localStorage.getItem('netdeck.ui') || '{}');
	} catch {
		// no storage: the page stays German
	}
	if (stored.language === 'en') {
		next = 'Next attempt in ';
		document.documentElement.lang = 'en';
		document.title = 'netdeck is not running';
		document.querySelector('h1').textContent = document.title;
		document.querySelector('p').textContent =
			'Start netdeck from the Start menu (Windows) or the app menu (Linux). Nothing is measured while netdeck is not running. Open sessions continue afterwards; the gap appears as “not measured”.';
		document.getElementById('retry').textContent = 'Check again';
	}
	function check() {
		fetch('/api/health', { cache: 'no-store' })
			.then(function (r) {
				if (r.ok) location.reload();
			})
			.catch(function () {});
	}
	document.getElementById('retry').addEventListener('click', check);
	function show() {
		label.textContent = next + seconds + ' s';
	}
	show();
	setInterval(function () {
		seconds -= 1;
		if (seconds <= 0) {
			seconds = 3;
			check();
		}
		show();
	}, 1000);
})();
