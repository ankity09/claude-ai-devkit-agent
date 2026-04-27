import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['var(--font-sans)'],
        display: ['var(--font-display)'],
        mono: ['var(--font-mono)'],
        brand: ['var(--font-brand)'],
      },
      colors: {
        background: 'var(--background)',
        foreground: 'var(--foreground)',
        primary: 'var(--primary)',
        'primary-hover': 'var(--primary-hover)',
        'primary-foreground': 'var(--primary-foreground)',
        secondary: 'var(--secondary)',
        'secondary-foreground': 'var(--secondary-foreground)',
        muted: 'var(--muted)',
        'muted-foreground': 'var(--muted-foreground)',
        border: 'var(--border)',
        input: 'var(--input)',
        ring: 'var(--ring)',
        destructive: 'var(--destructive)',
        success: 'var(--success)',
        warning: 'var(--warning)',
        'code-bg': 'var(--code-bg)',
      },
      borderRadius: {
        db: 'var(--radius)',
        'db-sm': 'var(--radius-sm)',
        'db-md': 'var(--radius-md)',
        'db-lg': 'var(--radius-lg)',
        'db-xl': 'var(--radius-xl)',
        'db-full': 'var(--radius-full)',
      },
      boxShadow: {
        'db-xs': 'var(--shadow-db-xs)',
        'db-sm': 'var(--shadow-db-sm)',
        'db-md': 'var(--shadow-db-md)',
        'db-lg': 'var(--shadow-db-lg)',
        'db-xl': 'var(--shadow-db-xl)',
      },
    },
  },
  plugins: [],
};

export default config;
