#!/usr/bin/env node
const { spawn } = require("node:child_process");
const path = require("node:path");

function launch(args) {
  const python = process.env.MOTIOKIT_PYTHON ||
    (process.platform === "win32" ? "python" : "python3");
  const script = path.join(__dirname, "..", "motion.py");
  const child = spawn(python, ["-B", script, ...args], { stdio: "inherit" });
  child.on("error", (error) => {
    console.error(`Cannot start Python. Set MOTIOKIT_PYTHON to a Python 3.9+ executable. ${error.message}`);
    process.exitCode = 1;
  });
  for (const signal of ["SIGTERM", "SIGINT"]) {
    process.on(signal, () => child.kill(signal));
  }
  child.on("exit", (code) => { process.exitCode = code ?? 1; });
}

if (require.main === module) launch(process.argv.slice(2));
module.exports = launch;
