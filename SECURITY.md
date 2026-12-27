# Security Policy

## Scope & Intended Use

Lensku Lab is designed for **browser runtime observability, Web API telemetry, deterministic replay, frontend debugging, own-site diagnostics, and compliance auditing** on systems and web applications you own or have explicit authorization to inspect.

## Reporting a Vulnerability

If you discover a security issue in Lensku Lab's patches, build scripts, or Python tooling (for example, path traversal, unintended file writes, or crash bugs in trace serialization):

1. Please **do not** open a public issue with exploit details before coordinated disclosure.
2. Email `hi@milesqi.com` with:
   - Affected commit SHA and Chromium version (`149.0.7827.200`)
   - Minimal reproduction steps or test HTML
   - Expected vs. actual behavior
3. We will acknowledge receipt and follow up with a remediation plan.

## Upstream Chromium & V8 Vulnerabilities

Vulnerabilities in upstream Chromium, Blink, or V8 unrelated to Lensku Lab's patches should be reported directly through the Chromium Security Bug Tracker.
