import { createHash } from "node:crypto";

const basePath = process.env.NEXT_PUBLIC_BASE_PATH || "";
if (!["", "/traceweld"].includes(basePath)) throw Error("Unexpected site path");

// Next encodes absolute requests inside the Flight loader query. Webpack
// relativizes file paths but leaves that query in its deterministic ID input.
// Keep the actual loader request and resource resolution unchanged.
class PortableFlightIds {
  apply(compiler) {
    const base = compiler.context + "/";
    const encoded = encodeURIComponent(base);
    compiler.hooks.compilation.tap("PortableFlightIds", (compilation) => {
      compilation.hooks.beforeModuleIds.tap("PortableFlightIds", (modules) => {
        const graph = compilation.chunkGraph;
        const used = new Set(
          Array.from(modules, (m) => String(graph.getModuleId(m))),
        );
        for (const mod of modules) {
          const key = mod.identifier();
          if (
            !key.includes(encoded) ||
            !/next-(flight-client-entry|client-pages)-loader\.js\?/.test(key)
          )
            continue;
          if (graph.getModuleId(mod) != null)
            throw Error("Unexpected preset entry ID");
          const portable = key
            .replaceAll(encoded, ".%2F")
            .replaceAll(base, "./");
          const id =
            "tw-" +
            createHash("sha256").update(portable).digest("hex").slice(0, 16);
          if (used.has(id)) throw Error("Duplicate portable entry ID");
          graph.setModuleId(mod, id);
          used.add(id);
        }
      });
    });
  }
}

export default {
  basePath,
  ...(/^[a-f0-9]{40}$/.test(process.env.TW_BUILD_REVISION || "")
    ? {
        generateBuildId: async () => process.env.TW_BUILD_REVISION,
        webpack(config, { dev, isServer }) {
          if (!dev && !isServer) config.plugins.push(new PortableFlightIds());
          if (!dev) config.cache = false;
          return config;
        },
      }
    : {}),
  output: "export",
  trailingSlash: true,
  devIndicators: false,
  experimental: { cpus: 2 },
  images: { unoptimized: true },
};
