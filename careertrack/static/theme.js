(() => {
  let saved;
  try { saved = localStorage.getItem('careertrack-theme'); } catch (_) { /* Storage is optional. */ }
  document.documentElement.dataset.bsTheme = saved || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
})();
