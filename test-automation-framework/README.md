# Test Automation Framework

One Maven project for functional, API, database and performance testing, written in Java 21.

| Module | Tool | What it covers |
|---|---|---|
| `framework-core` | JUnit-free helpers | Config resolution, test data, JSON, retry, and the embedded demo app under test |
| `ui-tests` | Playwright for Java | Browser tests with page objects, failure screenshots and traces |
| `api-tests` | REST Assured + JSON schema | REST endpoints, status codes, payloads, schema validation |
| `db-tests` | JDBC (H2 default, PostgreSQL optional) | Constraints, transactions, queries against the database |
| `perf-tests` | Gatling (Java DSL) | Load simulations with response-time and success-rate assertions |

## Prerequisites

- JDK 21 and Maven 3.9+
- For UI tests: Playwright downloads its browser the first time it runs. If the machine cannot reach the download host, point `ui.browser.executablePath` at an installed Chrome or Chromium binary.

## Quick start

```bash
# Everything, against the embedded demo app (no servers needed)
mvn test

# Only smoke tests across all modules
mvn test -Dtest.groups=smoke

# Only one module
mvn -pl api-tests test
```

The embedded demo app is an in-process HTTP server with an HTML login flow and a JSON API. It starts automatically on a free port when `app.baseUrl` is not set.

## Pointing the suites at a real environment

Every setting can be overridden. Highest priority first: JVM property, environment variable, `-Denv=<name>` file, then `framework.properties`.

```bash
mvn test -Dapp.baseUrl=https://qa.example.com -Ddemo.username=qa_user -Ddemo.password=***
```

Environment variables use the upper-case key with `_` for `.`, for example `APP_BASEURL`.

To keep per-environment settings, add `framework-qa.properties` to `framework-core/src/main/resources/` and run `mvn test -Denv=qa`.

## Key settings

| Key | Default | Purpose |
|---|---|---|
| `app.baseUrl` | blank (embedded app) | System under test |
| `ui.browser` | `chromium` | `chromium`, `firefox` or `webkit` |
| `ui.headless` | `true` | Headless browser |
| `ui.browser.executablePath` | blank | Use a local browser binary |
| `api.token` | blank | Bearer token sent with every API request |
| `db.url` / `db.user` / `db.password` | in-memory H2 | JDBC connection |
| `perf.users` / `perf.durationSeconds` | `10` / `30` | Load shape |
| `perf.p95Ms` / `perf.minSuccessPercent` | `500` / `99` | Performance thresholds |

## Database tests against PostgreSQL

Start PostgreSQL, then:

```bash
mvn -pl db-tests test -Ddb.url=jdbc:postgresql://localhost:5432/qa -Ddb.user=qa -Ddb.password=qa
```

The schema in `db-tests/src/main/resources/db/schema.sql` uses standard SQL. `DbClient.isViolation()` maps constraint types to the SQLState codes each database uses, so the same assertions pass on H2 and PostgreSQL.

## Performance tests

```bash
# Embedded demo app, 20 users over 30 seconds
mvn -pl perf-tests gatling:test -Dgatling.simulationClass=com.framework.perf.UsersApiSimulation -Dperf.users=20

# Real environment
mvn -pl perf-tests gatling:test -Dgatling.simulationClass=com.framework.perf.UsersApiSimulation -Dapp.baseUrl=https://qa.example.com
```

The run fails when the p95 response time exceeds `perf.p95Ms` or the success rate drops below `perf.minSuccessPercent`. The HTML report is written to `perf-tests/target/gatling/`.

## Where artifacts go

- Surefire reports: `<module>/target/surefire-reports/`
- UI failure screenshots: `ui-tests/target/screenshots/`
- UI failure traces (open with `npx playwright show-trace <file>`): `ui-tests/target/traces/`
- Gatling reports: `perf-tests/target/gatling/`

## Adding tests

- **UI:** add a page object in `ui-tests/src/main/java/com/framework/ui/pages/` extending `BasePage`, then a class extending `BaseUiTest` under `ui-tests/src/test/java/`.
- **API:** use `ApiClient.create()` and REST Assured assertions. Put JSON schemas in `api-tests/src/test/resources/schemas/`.
- **DB:** extend `BaseDbTest`, which resets the schema before each test. Put SQL in `db-tests/src/main/resources/db/`.
- **Performance:** copy `UsersApiSimulation` and change the scenario. Thresholds come from config.

Tag tests with `@Tag("smoke")`, `@Tag("regression")` and so on, then select them with `-Dtest.groups=<tag expression>`.

## Roadmap (not built yet)

Accessibility (axe-core via Playwright), contract testing, mobile (Appium), security scanning, CI workflow, and Allure reporting.
