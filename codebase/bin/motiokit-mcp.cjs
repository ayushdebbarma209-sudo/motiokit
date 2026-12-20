#!/usr/bin/env node
require("./motiokit.cjs")([...process.argv.slice(2), "serve"]);
