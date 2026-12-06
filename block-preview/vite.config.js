import { defineConfig } from 'vite';

const privatePaths = new Set(['/build.py', '/README.md']);

function denyPrivateFiles() {
  return {
    name: 'deny-private-files',
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const path = (req.url || '').split('?')[0];
        if (path.startsWith('/.cache/') || privatePaths.has(path)) {
          res.statusCode = 404;
          res.end('Not found');
          return;
        }
        next();
      });
    },
  };
}

export default defineConfig({
  base: './',
  plugins: [denyPrivateFiles()],
  server: {
    host: '0.0.0.0',
    port: 8787,
    strictPort: true,
    allowedHosts: ['.local', 'Mizutsune.local'],
    fs: { deny: ['.env', '.env.*', '*.{crt,pem}', '**/.git/**', '.cache/**'] },
  },
  preview: { host: '0.0.0.0', port: 4173 },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    chunkSizeWarningLimit: 600,
    rollupOptions: {
      output: {
        entryFileNames: 'assets/app.js',
        chunkFileNames: 'assets/[name].js',
        assetFileNames: 'assets/[name][extname]',
      },
    },
  },
});
