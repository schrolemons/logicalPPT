"use strict";

const { execFile } = require("node:child_process");
const path = require("node:path");

async function analyze(script, filename, source, signal) {
  const runtimes = process.platform === "win32" ? [["py", "-3"], ["python"], ["python3"]] : [["python3"], ["python"]];
  let failure;
  for (const [command, ...prefix] of runtimes) {
    try {
      return await new Promise((resolve, reject) => {
        const args = [...prefix, "-I", "-B", "-X", "utf8", script, "--filename=" + filename, "--format", "json", "-"];
        const child = execFile(command, args, {
          cwd: path.dirname(script), windowsHide: true, encoding: "utf8", maxBuffer: 8 * 1024 * 1024,
          timeout: 10000, signal, shell: false
        }, (error, stdout, stderr) => {
          if (error && error.code !== 2) return reject(error);
          try {
            const result = JSON.parse(stdout);
            if (result.schema !== "pptlogic-lint/1") throw new Error("检查器返回了未知的诊断格式。");
            resolve(result);
          } catch (parseError) {
            reject(new Error(stderr.trim() || parseError.message));
          }
        });
        child.stdin.on("error", () => {}); // A cancelled or unavailable child may close stdin first.
        child.stdin.end(source, "utf8");
      });
    } catch (error) {
      if (signal.aborted) throw error;
      failure = error;
      if (error.code !== "ENOENT" && error.code !== 9009) break;
    }
  }
  throw new Error("无法启动离线检查器。请确认Python 3可用。 " + (failure?.message || ""));
}

module.exports = { analyze };
