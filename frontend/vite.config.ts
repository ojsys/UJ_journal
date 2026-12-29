import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Build output goes to Django's static/app/ and is committed: the cPanel host
// has no Node build step. File names are fixed (app.js / app.css) because
// Django's ManifestStaticFilesStorage adds the content hash at collectstatic.
// No code-splitting, so a bundle never refers to other JS chunks by name.
// Self-contained bundles: app.js (the /console admin) and, with
// `--mode site`, site.js (the public site), so readers don't load the admin.
const DJANGO = 'http://127.0.0.1:8000'
const proxied = ['/api', '/media', '/static', '/login', '/logout', '/password-reset',
  '/password-reset-confirm', '/admin', '/manage', '/dashboard', '/register', '/submissions',
  '/reviewers', '/assignments', '/guest-review', '/profile', '/my-assignments', '/proofs', '/auth', '/payments']

export default defineConfig(({ command, mode }) => {
  // The rich-text editor engine is a third, separate script (editor.js): pages
  // load it by URL only when they show an editor (see components/RichText.tsx).
  if (mode === 'editor') {
    return {
      build: {
        outDir: '../static/app', emptyOutDir: false, copyPublicDir: false,
        rollupOptions: {
          input: 'src/editor/core.ts',
          output: { format: 'iife', entryFileNames: 'editor.js', inlineDynamicImports: true },
        },
      },
    }
  }
  const name = mode === 'site' ? 'site' : 'app'
  return {
  plugins: [react()],
  base: command === 'build' ? './' : '/',
  build: {
    outDir: '../static/app',
    emptyOutDir: name === 'app',   // the site build runs second and adds to it
    cssCodeSplit: false,
    assetsInlineLimit: 0,
    rollupOptions: {
      input: name === 'site' ? 'src/site/main.tsx' : 'src/main.tsx',
      output: {
        entryFileNames: `${name}.js`,
        inlineDynamicImports: true,
        assetFileNames: (info) =>
          (info.names?.[0] ?? '').endsWith('.css') ? `${name}.css` : 'assets/[name][extname]',
      },
    },
  },
  server: {
    port: 5173,
    proxy: Object.fromEntries(proxied.map((p) => [p, { target: DJANGO, changeOrigin: false }])),
  },
}
})
