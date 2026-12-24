#!/usr/bin/env node
// PostToolUse hook (Edit|Write|MultiEdit): after Claude edits a script or JSON file, check
// that it still parses — node --check for JS, ast.parse for Python (writes no .pyc), JSON.parse
// for JSON. On a syntax error it exits 2 so Claude sees the message (the edit itself stays).
// Missing interpreters are skipped silently: the hook must never block work.
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

let raw = "";
for await (const chunk of process.stdin) raw += chunk;
let file;
try { file = (JSON.parse(raw).tool_input || {}).file_path; } catch { process.exit(0); }
if (!file) process.exit(0);
const root = process.env.CLAUDE_PROJECT_DIR || process.cwd();
file = path.resolve(root, file);
const ext = path.extname(file).toLowerCase();

function fail(msg) {
  process.stderr.write(`Syntax check failed for ${path.relative(root, file)}:\n${msg.trim()}\n`);
  process.exit(2);
}

if ([".js", ".mjs", ".cjs"].includes(ext)) {
  const r = spawnSync(process.execPath, ["--check", file], { encoding: "utf8" });
  if (r.status !== 0 && r.stderr) fail(r.stderr);
} else if (ext === ".py") {
  const code = "import ast,sys; ast.parse(open(sys.argv[1],encoding='utf-8').read(), sys.argv[1])";
  for (const py of ["python3", "python"]) {
    const r = spawnSync(py, ["-c", code, file], { encoding: "utf8" });
    if (r.error || r.status === 9009) continue;          // not installed / Windows store stub
    if (r.status !== 0 && /(SyntaxError|IndentationError|TabError)/.test(r.stderr)) fail(r.stderr);
    break;
  }
} else if (ext === ".json" || ext === ".webmanifest") {
  try { JSON.parse(readFileSync(file, "utf8")); } catch (e) { fail(String(e.message)); }
}
process.exit(0);
