// Offline page: check every 3 s whether netdeck answers again, then reload.
(function () {
	var seconds = 3;
	var label = document.getElementById('countdown');
	function check() {
		fetch('/api/health', { cache: 'no-store' })
			.then(function (r) {
				if (r.ok) location.reload();
			})
			.catch(function () {});
	}
	document.getElementById('retry').addEventListener('click', check);
	setInterval(function () {
		seconds -= 1;
		if (seconds <= 0) {
			seconds = 3;
			check();
		}
		label.textContent = 'Nächster Versuch in ' + seconds + ' s';
	}, 1000);
})();
