<!-- Copyright (c) 2026 KyuuKyuuStone. -->
# Third-party code

**This plugin does not bundle, link or redistribute any third-party code.**

This folder exists so the packaging layout is unambiguous: any third-party code shipped with
the plugin would have to live here, and there is none.

What the plugin actually contains:

- `Content/Python/` - the bridge core, written for this product. It uses only the Python
  interpreter that ships with Unreal Engine and its standard library, plus the `unreal`
  module exposed by the engine.
- `Source/UEMCPRuntime/` - the optional editor module, written for this product. Its
  `Build.cs` depends only on Unreal Engine modules (`Core`, `CoreUObject`, `Engine`,
  `InputCore`, `Slate`, `SlateCore`, `UMG`, `ImageWrapper`, `RenderCore`, `RHI`, `Projects`,
  `ApplicationCore`, `UnrealEd`, `UMGEditor`, `BlueprintGraph`, `KismetCompiler`, `AnimGraph`).
  It compiles from source on first editor load.

Third-party software that the product **depends on but does not ship** (obtained by the user):

| Software | Why it is needed | How the user gets it |
| --- | --- | --- |
| Node.js 20 or newer | Runtime for the MCP server | Installed by the user from nodejs.org or a package manager |
| `@uemcp/server` tarball | The MCP server itself, written for this product and distributed as a separate free download | Project releases page, installed with `npm i -g ./uemcp-server-0.2.0.tgz` |
| `@modelcontextprotocol/sdk`, `express`, `zod`, `zod-to-json-schema` | Libraries used by that separately downloaded server (bundled inside its tarball, not inside this plugin) | They arrive with the server download; the plugin package never contains them |

None of the above is included in the product files, and nothing in this plugin links against
them.
