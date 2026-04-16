/* NeverForget — Theme Toggle */

// Apply theme immediately (before render) to prevent flash
(function() {
  const stored = localStorage.getItem('nf_theme');
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const theme = stored || (prefersDark ? 'dark' : 'dark');
  if (theme === 'dark') document.documentElement.classList.add('dark');
  else document.documentElement.classList.remove('dark');
})();

function toggleTheme() {
  const isDark = document.documentElement.classList.toggle('dark');
  localStorage.setItem('nf_theme', isDark ? 'dark' : 'light');
  _updateToggleIcon();
}

function _updateToggleIcon() {
  const btn = document.getElementById('nfThemeToggle');
  if (!btn) return;
  const isDark = document.documentElement.classList.contains('dark');
  btn.innerHTML = isDark
    ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/><line x1="4.22" y1="19.78" x2="5.64" y2="18.36"/><line x1="18.36" y1="5.64" x2="19.78" y2="4.22"/></svg>'
    : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>';
}

// Inject floating toggle button
document.addEventListener('DOMContentLoaded', function() {
  var btn = document.createElement('button');
  btn.id = 'nfThemeToggle';
  btn.className = 'nf-theme-toggle';
  btn.onclick = toggleTheme;
  btn.setAttribute('aria-label', 'Toggle light/dark theme');
  btn.setAttribute('title', 'Toggle theme');
  document.body.appendChild(btn);
  _updateToggleIcon();
});

// Shared Tailwind config — call from each page's <script> after CDN loads
var NF_TAILWIND_CONFIG = {
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: {
        heading: ['"Bricolage Grotesque"', 'system-ui', 'sans-serif'],
        body: ['"DM Sans"', 'system-ui', 'sans-serif'],
      },
      colors: {
        nf: {
          bg: 'var(--nf-bg)',
          card: 'var(--nf-card)',
          'card-alt': 'var(--nf-card-alt)',
          border: 'var(--nf-border)',
          'border-h': 'var(--nf-border-hover)',
          input: 'var(--nf-input-bg)',
          'input-b': 'var(--nf-input-border)',
          text: 'var(--nf-text)',
          'text-2': 'var(--nf-text-2)',
          'text-3': 'var(--nf-text-3)',
          'text-4': 'var(--nf-text-4)',
          accent: 'var(--nf-accent)',
          'accent-h': 'var(--nf-accent-h)',
          primary: 'var(--nf-primary)',
          'primary-h': 'var(--nf-primary-h)',
        }
      }
    }
  }
};
