// Tiny logger that no-ops in production builds. Replaces direct console calls.
const isDev = process.env.NODE_ENV !== "production";

export const logger = {
  error: (...args) => { if (isDev) console.error(...args); },
  warn:  (...args) => { if (isDev) console.warn(...args); },
  info:  (...args) => { if (isDev) console.info(...args); },
  log:   (...args) => { if (isDev) console.log(...args); },
};
