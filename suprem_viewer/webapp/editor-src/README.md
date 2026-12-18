# Code editor bundle of the Wafer Fab page

`static/vendor/codemirror.js` is CodeMirror 6 with a SUPREM4 deck mode (`entry.js`), bundled into
one ES module so the viewer stays free of a build step: the built file is committed, and the server
serves it like any other static file. Node is needed only to rebuild it.

```sh
cd suprem_viewer/webapp/editor-src
npm ci            # the versions of package-lock.json
npm run build     # writes ../static/vendor/codemirror.js and codemirror.LICENSE.txt
```

`build.mjs` writes the license texts of exactly the packages esbuild bundled (all MIT) to
`static/vendor/codemirror.LICENSE.txt`. Commit the lock file, the bundle and the license file together.

What `createEditor` offers (options and methods) is documented at its definition in `entry.js`.
