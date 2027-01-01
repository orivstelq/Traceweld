// Optional isolated SDK fixture. No exporter endpoint or transport.
const {
  BasicTracerProvider,
  InMemorySpanExporter,
  SimpleSpanProcessor,
} = require("@opentelemetry/sdk-trace-base");
const { JsonTraceSerializer } = require("@opentelemetry/otlp-transformer");
const { trace, ROOT_CONTEXT } = require("@opentelemetry/api");
const { writeFileSync } = require("node:fs");
async function run() {
  const memory = new InMemorySpanExporter();
  const provider = new BasicTracerProvider({
    spanProcessors: [new SimpleSpanProcessor(memory)],
  });
  const tracer = provider.getTracer("local-fixture");
  const parent = tracer.startSpan("checkout");
  const child = tracer.startSpan(
    "catalog",
    {},
    trace.setSpan(ROOT_CONTEXT, parent),
  );
  child.addEvent("lookup");
  await new Promise((resolve) => setTimeout(resolve, 12));
  child.end();
  parent.end();
  await provider.forceFlush();
  writeFileSync(
    process.argv[2],
    JsonTraceSerializer.serializeRequest(memory.getFinishedSpans()),
    { flag: "wx", mode: 0o600 },
  );
  await provider.shutdown();
}
run().catch((e) => {
  console.error(e.message);
  process.exitCode = 1;
});
