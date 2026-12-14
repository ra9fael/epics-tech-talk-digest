import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// Relative base so the build works under the GitHub Pages project
// subpath (ra9fael.github.io/epics-tech-talk-digest/) and anywhere else.
export default defineConfig({
  base: "./",
  plugins: [vue()],
});
