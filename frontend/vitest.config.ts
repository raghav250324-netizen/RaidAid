import { defineConfig, mergeConfig } from "vitest/config";
import viteConfig from "./vite.config.ts";

// Unit tests run in jsdom, offline: the API is mocked, no server is needed.
export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}", "securityHeaders.test.ts", "readability.test.ts"],
      css: false,
      restoreMocks: true,
    },
  }),
);
