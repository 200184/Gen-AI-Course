package com.framework.perf;

import com.framework.core.app.AppUnderTest;
import com.framework.core.config.FrameworkConfig;
import io.gatling.javaapi.core.ChainBuilder;
import io.gatling.javaapi.core.ScenarioBuilder;
import io.gatling.javaapi.core.Simulation;
import io.gatling.javaapi.http.HttpProtocolBuilder;

import java.time.Duration;

import static io.gatling.javaapi.core.CoreDsl.StringBody;
import static io.gatling.javaapi.core.CoreDsl.exec;
import static io.gatling.javaapi.core.CoreDsl.global;
import static io.gatling.javaapi.core.CoreDsl.jsonPath;
import static io.gatling.javaapi.core.CoreDsl.rampUsers;
import static io.gatling.javaapi.core.CoreDsl.scenario;
import static io.gatling.javaapi.http.HttpDsl.http;
import static io.gatling.javaapi.http.HttpDsl.status;

/**
 * Load test for the Users API. Users, duration and thresholds come from perf.* config.
 *
 * Run against the embedded demo app:
 *   mvn -pl perf-tests gatling:test -Dgatling.simulationClass=com.framework.perf.UsersApiSimulation
 * Run against a real environment:
 *   mvn -pl perf-tests gatling:test -Dapp.baseUrl=https://qa.example.com -Dperf.users=50
 */
public class UsersApiSimulation extends Simulation {

    private static final int USERS = FrameworkConfig.getInt("perf.users", 10);
    private static final int DURATION_SECONDS = FrameworkConfig.getInt("perf.durationSeconds", 30);
    private static final int P95_MS = FrameworkConfig.getInt("perf.p95Ms", 500);
    private static final double MIN_SUCCESS_PERCENT = FrameworkConfig.getDouble("perf.minSuccessPercent", 99);

    private final HttpProtocolBuilder protocol = http
            .baseUrl(AppUnderTest.baseUrl())
            .acceptHeader("application/json")
            .contentTypeHeader("application/json");

    private final ChainBuilder listUsers = exec(
            http("GET /api/users").get("/api/users").check(status().is(200)));

    private final ChainBuilder createAndReadUser = exec(
                    http("POST /api/users")
                            .post("/api/users")
                            .body(StringBody("{\"name\":\"Load User\",\"email\":\"load-#{randomInt()}@perf.example.com\"}"))
                            .check(status().is(201), jsonPath("$.id").saveAs("userId")))
            .pause(Duration.ofMillis(100))
            .exec(http("GET /api/users/{id}")
                    .get("/api/users/#{userId}")
                    .check(status().is(200)));

    private final ScenarioBuilder journey = scenario("Users API journey")
            .exec(listUsers)
            .pause(Duration.ofMillis(200), Duration.ofMillis(800))
            .exec(createAndReadUser);

    {
        setUp(journey.injectOpen(rampUsers(USERS).during(Duration.ofSeconds(Math.max(1, DURATION_SECONDS / 3)))))
                .protocols(protocol)
                .assertions(
                        global().successfulRequests().percent().gte(MIN_SUCCESS_PERCENT),
                        global().responseTime().percentile(95).lte(P95_MS));
    }
}
