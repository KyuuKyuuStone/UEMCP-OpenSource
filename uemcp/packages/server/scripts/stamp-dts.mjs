// Copyright (c) 2026 KyuuKyuuStone.
// SPDX-License-Identifier: MIT
// Stamp publisher copyright headers onto declaration files after tsup (Fab TRC:
// every shipped source/header file needs a commented copyright notice).
import fs from "node:fs";

const HDR = "// Copyright (c) 2026 KyuuKyuuStone.\n// SPDX-License-Identifier: MIT\n";
for (const f of ["dist/index.d.ts", "dist/internal.d.ts"]) {
  const t = fs.readFileSync(f, "utf8");
  if (!t.startsWith("// Copyright")) fs.writeFileSync(f, HDR + t);
}
console.log("stamp-dts: declaration headers stamped");