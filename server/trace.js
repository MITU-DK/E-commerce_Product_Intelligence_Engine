import { trace, SpanKind } from '@opentelemetry/api';

export async function configure() {
  if (!process.env.OTEL_EXPORTER_OTLP_ENDPOINT) return;
  const { NodeSDK } = await import('@opentelemetry/sdk-node');
  const { OTLPTraceExporter } = await import('@opentelemetry/exporter-trace-otlp-http');
  const sdk = new NodeSDK({ traceExporter: new OTLPTraceExporter() });
  sdk.start();
  process.once('SIGTERM', () => sdk.shutdown().finally(() => process.exit(0)));
}
export function observe(req, res, next) {
  trace.getTracer('facet').startActiveSpan('gateway ' + req.method, { kind: SpanKind.SERVER }, (span) => {
    res.once('close', () => {
      span.updateName(req.method + ' ' + (req.route?.path || 'unknown'));
      span.setAttribute('http.response.status_code', res.statusCode);
      span.end();
    });
    next();
  });
}
